"""Preserve MRD acquisitions and return the selected Julia reconstruction images."""
import ctypes
import logging
import os
import subprocess
import tempfile
from pathlib import Path
from time import perf_counter

import constants
import ismrmrd
import numpy as np


def process(connection, config, metadata, *, method):
    started = perf_counter()

    def report(message):
        message = f"bios214-multirecon [{method}]: {message}"
        logging.info(message)
        connection.send_logging(constants.MRD_LOGGING_INFO, message)

    try:
        parameters = config.get("parameters", {}) if isinstance(config, dict) else {}
        threshold = float(parameters.get("coilthreshold", 10))
        if not np.isfinite(threshold) or not 1 <= threshold <= 99:
            raise ValueError("Coil threshold must be between 1 and 99 percent.")
        report(f"Starting; coil threshold={threshold:g}%; CPUs visible={os.cpu_count()}; "
               f"CPU affinity={len(os.sched_getaffinity(0))}; "
               f"OMP_NUM_THREADS={os.environ.get('OMP_NUM_THREADS')}; "
               f"OPENBLAS_NUM_THREADS={os.environ.get('OPENBLAS_NUM_THREADS')}")
        for name in ("/sys/fs/cgroup/cpu.max", "/sys/fs/cgroup/cpu/cpu.cfs_quota_us",
                     "/sys/fs/cgroup/cpu/cpu.cfs_period_us"):
            if Path(name).is_file():
                report(f"CPU limit {name}={Path(name).read_text().strip()}")
        with tempfile.TemporaryDirectory(prefix="student-recon-") as directory:
            source = Path(directory) / "input.h5"
            target = Path(directory) / "output.npz"
            xml = Path(directory) / "metadata.xml"
            xml.write_text(connection.metadata_xml, encoding="utf-8")
            headers = []
            dataset = ismrmrd.Dataset(str(source), "dataset")
            try:
                dataset.write_xml_header(connection.metadata_xml.encode("utf-8"))
                for item in connection:
                    if item is None:
                        break
                    if isinstance(item, ismrmrd.Acquisition):
                        dataset.append_acquisition(item)
                        headers.append(item.getHead())
            finally:
                dataset.close()
            report(f"Receive/write complete: {len(headers)} acquisitions in {perf_counter()-started:.3f} s")

            julia_started = perf_counter()
            report("Launching Julia (1 thread, BART 16 threads, sysimage); waiting for process entry")
            command = [
                "julia", "--startup-file=no", "--threads=1,0", "--gcthreads=1,0",
                "--sysimage=/opt/recon/julia/recon.so",
                "--project=/opt/recon/julia", "/opt/recon/julia/run.jl",
                str(source), str(target), str(xml), method, str(threshold),
            ]
            with subprocess.Popen(command, env={**os.environ, "OMP_WAIT_POLICY": "PASSIVE"},
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, bufsize=1) as process:
                for line in process.stdout:
                    line = line.rstrip()
                    if "OPENRECON_TIMING " in line:
                        report(f"Julia +{perf_counter()-julia_started:.3f} s: "
                               + line.split("OPENRECON_TIMING ", 1)[1])
                    else:
                        logging.info("Julia: %s", line)
                returncode = process.wait()
                if returncode:
                    raise subprocess.CalledProcessError(returncode, command)
            report(f"Julia process complete in {perf_counter()-julia_started:.3f} s")

            sending_started = perf_counter()
            with np.load(target) as result:
                count = int(result["count"].item())
                for i in range(1, count + 1):
                    pixels = np.ascontiguousarray(result[f"image_{i}"], dtype=np.float32)
                    fov = np.asarray(result[f"fov_mm_{i}"], dtype=np.float32).reshape(-1)
                    reference = int(result[f"reference_{i}"].item())
                    if pixels.ndim not in (2, 3) or not np.isfinite(pixels).all():
                        raise ValueError("Return a finite 2D or 3D image.")
                    if fov.size != 3 or not np.isfinite(fov).all() or (fov <= 0).any():
                        raise ValueError("Return fov_mm=(x, y, z) with positive finite values.")
                    if not 1 <= reference <= len(headers):
                        raise ValueError("reference must be a 1-based index into raw.profiles.")
                    fixed_scale = bool(result[f"fixed_scale_{i}"].item())
                    peak = 1.0 if fixed_scale else float(pixels.max())
                    if peak > 0:
                        pixels *= np.float32(4095 / peak)
                    np.clip(pixels, 0, 4095, out=pixels)
                    acquisition = ismrmrd.Acquisition(headers[reference - 1])
                    image = ismrmrd.Image.from_array(pixels, acquisition=acquisition, transpose=False)
                    image.image_type = int(result[f"image_type_{i}"].item())
                    image.image_index = i
                    image.image_series_index = 1
                    image.field_of_view = tuple(ctypes.c_float(value) for value in fov)
                    head = image.getHead()
                    image.attribute_string = ismrmrd.Meta({
                        "DataRole": ["Image", "Quantitative"] if fixed_scale else "Image",
                        "ImageComments": bytes(result[f"description_{i}"].tolist()).decode("utf-8"),
                        "ImageProcessingHistory": ["OPENRECON", "JULIA"],
                        "Keep_image_geometry": 1,
                        "WindowCenter": "2048",
                        "WindowWidth": "4096",
                        "CoilThresholdPercent": str(threshold),
                        "ImageRowDir": [str(value) for value in head.read_dir],
                        "ImageColumnDir": [str(value) for value in head.phase_dir],
                    }).serialize()
                    connection.send_image(image)
            report(f"Converted/sent {count} images in "
                   f"{perf_counter()-sending_started:.3f} s; total={perf_counter()-started:.3f} s")
    except Exception as error:
        logging.exception("bios214-multirecon [%s] failed after %.3f s", method, perf_counter()-started)
        connection.send_logging(constants.MRD_LOGGING_ERROR, f"bios214-multirecon [{method}]: {error}")
        raise
    finally:
        connection.send_close()
