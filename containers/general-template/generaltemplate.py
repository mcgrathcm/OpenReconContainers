"""Cartesian streaming tests; ordinary 2D/3D use the shared batch runtime."""
import json
import logging
import os
import subprocess
import tempfile
from pathlib import Path
from time import perf_counter

import ismrmrd
import julia_runtime as bridge

MODES = {"bssfp_2d_20slices_REP.seq": "flag",
         "bssfp_2d_20slices_SLC.seq": "slice"}


def sequence_dimensions(path):
    definitions = {}
    active = False
    for line in path.read_text().splitlines():
        line = line.strip()
        if line.startswith("["):
            active = line == "[DEFINITIONS]"
        elif active and line and not line.startswith("#"):
            key, value = line.split(maxsplit=1)
            definitions[key] = value.split()
    return int(definitions["Ny"][0]), len(definitions["SlicePositions"])


def frame_index(acquisition, mode):
    return int(acquisition.idx.repetition if mode == "flag" else acquisition.idx.slice)


def complete_frame(frame, lines):
    if len(frame) != lines or sorted(int(a.idx.kspace_encode_step_1) for a in frame) != list(range(lines)):
        raise ValueError(f"Incomplete or repeated Cartesian lines: expected LIN=0:{lines-1} exactly once")


def stream_frames(connection, mode, lines, slices, emit, report):
    frame, current, completed = [], None, set()
    received = 0
    excluded = (ismrmrd.ACQ_IS_NOISE_MEASUREMENT, ismrmrd.ACQ_IS_PARALLEL_CALIBRATION,
                ismrmrd.ACQ_IS_PHASECORR_DATA, ismrmrd.ACQ_IS_NAVIGATION_DATA,
                ismrmrd.ACQ_IS_DUMMYSCAN_DATA)
    for item in connection:
        if item is None:
            break
        if not isinstance(item, ismrmrd.Acquisition) or any(item.is_flag_set(flag) for flag in excluded):
            continue
        index = frame_index(item, mode)
        if not 0 <= index < slices:
            raise ValueError(f"Unexpected slice/repetition index {index}; expected 0:{slices-1}")
        if not received:
            report(f"event=first_readout REP={item.idx.repetition} SLC={item.idx.slice} acquisition_ticks={item.acquisition_time_stamp}")
        received += 1
        if item.is_flag_set(ismrmrd.ACQ_LAST_IN_MEASUREMENT):
            report(f"event=last_in_measurement_received received={received} acquisition_ticks={item.acquisition_time_stamp}")
        if frame and index != current:
            if mode == "flag":
                raise ValueError(f"REP changed before LAST_IN_SLICE for frame {current}")
            complete_frame(frame, lines)
            report(f"event=frame_complete frame={current} trigger=SLC_change received={received}")
            emit(frame, current)
            completed.add(current)
            frame = []
        if index in completed:
            raise ValueError(f"Repeated completed frame {index}")
        current = index
        frame.append(item)
        if len(frame) > lines:
            raise ValueError(f"Too many readouts before completion of frame {current}")
        if mode == "flag" and item.is_flag_set(ismrmrd.ACQ_LAST_IN_SLICE):
            complete_frame(frame, lines)
            report(f"event=frame_complete frame={current} trigger=LAST_IN_SLICE received={received}")
            emit(frame, current)
            completed.add(current)
            frame = []
    report(f"event=input_end received={received} emitted={len(completed)}")
    if frame:
        if mode == "flag":
            raise ValueError(f"Input ended without LAST_IN_SLICE for frame {current}")
        complete_frame(frame, lines)
        report(f"event=frame_complete frame={current} trigger=end_of_stream received={received}")
        emit(frame, current)
        completed.add(current)
    if len(completed) != slices:
        raise ValueError(f"Expected {slices} slices, reconstructed {len(completed)}")


def process(connection, config, metadata):
    label = json.loads((bridge.ROOT / "OpenReconLabel.json").read_text())
    params = bridge.parameters(label, config)
    mode = MODES.get(params["sequence"])
    if mode is None:
        return bridge.process(connection, config, metadata)
    started = perf_counter()
    worker = None
    def report(message):
        message = f"OPENRECON_STREAM elapsed_seconds={perf_counter()-started:.3f} {message}"
        logging.info(message)
        connection.send_logging("INFO", message)
    try:
        lines, slices = sequence_dimensions(bridge.ROOT / "assets" / params["sequence"])
        settings = json.loads((bridge.ROOT / "runtime.json").read_text())
        command = ["julia", "--startup-file=no", f"--threads={settings['julia_threads']},0", "--gcthreads=1,0"]
        if settings["sysimage"]:
            command.append(f"--sysimage={bridge.ROOT / 'recon.so'}")
        command += [f"--project={bridge.ROOT}", str(bridge.ROOT / "stream.jl")]
        environment = {**os.environ, "OMP_NUM_THREADS": str(settings["bart_threads"]),
                       "OPENBLAS_NUM_THREADS": "1", "OMP_WAIT_POLICY": "PASSIVE"}
        worker = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True, bufsize=1, env=environment)
        def wait_for(marker):
            for line in worker.stdout:
                line = line.rstrip()
                if line == marker:
                    return
                logging.info("Julia: %s", line)
                if line.startswith("OPENRECON_TIMING"):
                    report(line)
            raise RuntimeError(f"Julia worker stopped before {marker}; exit={worker.wait()}")
        ready = False
        counters, series_uids = {}, {}
        with tempfile.TemporaryDirectory(prefix="cartesian-stream-") as workspace:
            def emit(frame, index):
                nonlocal ready
                if not ready:
                    wait_for("OPENRECON_WORKER_READY")
                    ready = True
                    report("event=worker_ready")
                with tempfile.TemporaryDirectory(prefix=f"frame-{index}-", dir=workspace) as directory:
                    headers = bridge.receive(connection, directory, params, config, items=frame)
                    worker.stdin.write(directory + "\n")
                    worker.stdin.flush()
                    wait_for("OPENRECON_FRAME_DONE")
                    count = bridge.send_results(connection, directory, headers,
                                                counters=counters, series_uids=series_uids)
                    report(f"event=image_sent frame={index} images={count} image_index={counters[1]}")
            report(f"event=start mode={mode} sequence={params['sequence']} slices={slices} lines={lines}")
            stream_frames(connection, mode, lines, slices, emit, report)
        report(f"event=complete images={counters.get(1, 0)}")
    except Exception as error:
        logging.exception("Multislice streaming failed")
        connection.send_logging("ERROR", str(error))
        raise
    finally:
        if worker is not None:
            if worker.poll() is None:
                worker.terminate()
            worker.wait()
        connection.send_close()
