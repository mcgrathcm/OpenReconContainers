"""Shared MRD -> Julia -> MRD runtime. Reconstruction logic belongs in recon.jl."""
import ctypes
import json
import logging
import math
import os
import subprocess
import tempfile
import uuid
from pathlib import Path
from time import perf_counter

import ismrmrd
import numpy as np

ROOT = Path(os.environ.get("JULIA_PROJECT", "/opt/recon/julia"))


def parameters(label, config):
    received = config.get("parameters", {}) if isinstance(config, dict) else {}
    if not isinstance(received, dict):
        raise ValueError("parameters must be an object")
    result = dict(received)  # Unrecognized parameters remain available to Julia.
    for definition in label["parameters"]:
        key, kind = definition["id"], definition["type"]
        value = received.get(key, definition["default"])
        if kind == "int":
            if isinstance(value, bool) or str(value).strip().lstrip("+-").isdigit() is False:
                raise ValueError(f"{key} must be an integer")
            value = int(value)
        elif kind == "double":
            if isinstance(value, bool):
                raise ValueError(f"{key} must be a number")
            value = float(value)
            if not math.isfinite(value):
                raise ValueError(f"{key} must be finite")
        elif kind == "boolean":
            if isinstance(value, bool):
                pass
            elif str(value).lower() in ("true", "false", "1", "0"):
                value = str(value).lower() in ("true", "1")
            else:
                raise ValueError(f"{key} must be a Boolean")
        elif kind in ("string", "choice"):
            if not isinstance(value, str):
                raise ValueError(f"{key} must be a string")
            if kind == "choice" and value not in [item["id"] for item in definition["values"]]:
                raise ValueError(f"{key} is not a listed choice")
        else:
            raise ValueError(f"Unsupported parameter type: {kind}")
        if kind in ("int", "double") and not definition["minimum"] <= value <= definition["maximum"]:
            raise ValueError(f"{key} is outside its allowed range")
        result[key] = value
    return result


def header_dict(header):
    def convert(value):
        if isinstance(value, ctypes.Array):
            return [convert(item) for item in value]
        if isinstance(value, ctypes.Structure):
            return {name: convert(getattr(value, name)) for name, *_ in value._fields_}
        return value
    return convert(header)


def receive(connection, directory, params, config, *, items=None):
    """Preserve acquisitions, waveforms, input images and text, including order."""
    directory = Path(directory)
    source = directory / "input.h5"
    headers, waveforms, extras, events, arrays = [], [], [], [], {}
    xml = connection.metadata_xml
    dataset = ismrmrd.Dataset(str(source), "dataset")
    try:
        dataset.write_xml_header(xml.encode("utf-8"))
        for item in connection if items is None else items:
            if item is None:
                break
            if isinstance(item, ismrmrd.Acquisition):
                dataset.append_acquisition(item)
                headers.append(item.getHead())
                events.append(dict(kind="acquisition", index=len(headers)))
            elif isinstance(item, ismrmrd.Waveform):
                dataset.append_waveform(item)
                key = f"waveform_{len(waveforms) + 1}"
                arrays[key] = np.array(item.data.T, copy=True)  # [sample, channel]
                waveforms.append(dict(header=header_dict(item.getHead()), data_key=key))
                events.append(dict(kind="waveform", index=len(waveforms)))
            elif isinstance(item, ismrmrd.Image):
                dataset.append_image(f"image_{item.image_series_index}", item)
                key = f"image_{len(extras) + 1}"
                arrays[key] = np.array(item.data, copy=True)  # [channel, z, y, x]
                extras.append(dict(kind="image", header=header_dict(item.getHead()),
                                   metadata_xml=item.attribute_string, data_key=key))
                events.append(dict(kind="extra", index=len(extras)))
            elif isinstance(item, str):
                extras.append(dict(kind="text", text=item))
                events.append(dict(kind="extra", index=len(extras)))
            else:
                raise ValueError(f"Unsupported decoded MRD message: {type(item).__name__}")
    finally:
        dataset.close()
    if not headers:
        raise ValueError("At least one acquisition is required for raw reconstruction")
    np.savez(directory / "supplementary.npz", **arrays)
    (directory / "metadata.xml").write_text(xml, encoding="utf-8")
    request = dict(params=params, config=config, waveforms=waveforms,
                   extra_messages=extras, events=events)
    (directory / "request.json").write_text(json.dumps(request, allow_nan=False), encoding="utf-8")
    return headers


def geometry(record, acquisition):
    head = acquisition.getHead()
    for field, key in (("position", "position_mm"), ("read_dir", "read_dir"),
                       ("phase_dir", "phase_dir"), ("slice_dir", "slice_dir")):
        if key in record:
            values = np.asarray(record[key], dtype=float)
            if values.shape != (3,) or not np.isfinite(values).all():
                raise ValueError(f"{key} must contain three finite values")
            setattr(head, field, tuple(values))
    acquisition.setHead(head)
    return head


def send_results(connection, directory, headers, *, counters=None, series_uids=None):
    """Convert image[y,x,z] to MRD [channel,z,y,x], with explicit volume geometry."""
    directory = Path(directory)
    records = json.loads((directory / "output.json").read_text())
    counters = {} if counters is None else counters
    series_uids = {} if series_uids is None else series_uids
    sent = 0
    with np.load(directory / "output.npz", allow_pickle=False) as arrays:
        for index, record in enumerate(records, 1):
            pixels = np.array(arrays[record["data_key"]], dtype=np.float32, copy=True)
            if pixels.ndim not in (2, 3) or not pixels.size or not np.isfinite(pixels).all():
                raise ValueError("Return a nonempty finite 2D or 3D real array")
            if any(size > 65535 for size in pixels.shape):
                raise ValueError("MRD image dimensions must fit in UInt16")
            reference = record.get("reference", 1)
            if not isinstance(reference, int) or not 1 <= reference <= len(headers):
                raise ValueError("reference must index the received acquisitions (one-based)")
            fov = np.asarray(record["fov_mm"], dtype=float)
            if fov.shape != (3,) or not np.isfinite(fov).all() or (fov <= 0).any():
                raise ValueError("fov_mm must contain three positive finite extents")
            is_volume = pixels.ndim == 3
            if is_volume:
                required = ("position_mm", "read_dir", "phase_dir", "slice_dir")
                if any(key not in record for key in required):
                    raise ValueError("3D outputs require an explicit centre and direction vectors")
                basis = np.array([record[key] for key in required[1:]], dtype=float)
                if basis.shape != (3, 3) or not np.allclose(basis @ basis.T, np.eye(3), atol=1e-4):
                    raise ValueError("3D direction vectors must be orthonormal")
            acquisition = ismrmrd.Acquisition(headers[reference - 1])
            origin = geometry(record, acquisition)
            peak = 1.0 if record.get("fixed_scale", False) else float(pixels.max())
            if peak > 0:
                pixels *= np.float32(4095 / peak)
            np.clip(pixels, 0, 4095, out=pixels)
            mode = record.get("volume_mode", "volume")
            if mode not in ("volume", "slices"):
                raise ValueError("volume_mode must be volume or slices")
            nz = pixels.shape[2] if is_volume else 1
            packed = pixels.transpose(2, 0, 1) if is_volume else pixels[np.newaxis]
            planes = [packed[k:k+1] for k in range(nz)] if is_volume and mode == "slices" else [packed]
            series = record.get("series_index", index)
            if not isinstance(series, int) or not 1 <= series <= 65535:
                raise ValueError("series_index must be in 1..65535")
            uid = series_uids.setdefault(series, f"2.25.{uuid.uuid4().int}")
            for k, plane in enumerate(planes):
                image = ismrmrd.Image.from_array(np.ascontiguousarray(plane), acquisition=acquisition, transpose=False)
                image.image_type = record.get("image_type", 1)
                image.image_series_index = series
                counters[series] = counters.get(series, 0) + 1
                image.image_index = counters[series]
                head = image.getHead()
                output_fov = fov.copy()
                if is_volume and mode == "slices":
                    spacing = fov[2] / nz
                    head.position = tuple(np.asarray(origin.position) + (k - (nz - 1) / 2) * spacing * np.asarray(origin.slice_dir))
                    head.slice = k
                    output_fov[2] = spacing
                else:
                    head.slice = record.get("slice", 0)
                head.field_of_view = tuple(output_fov)
                image.setHead(head)
                image.field_of_view = tuple(ctypes.c_float(value) for value in output_fov)
                description = record.get("description", "Julia reconstruction")
                meta = dict(DataRole="Image", ImageComments=description,
                            SeriesDescription=description, SeriesInstanceUID=uid,
                            SOPInstanceUID=f"2.25.{uuid.uuid4().int}",
                            ImageProcessingHistory=["OPENRECON", "JULIA"],
                            Keep_image_geometry=1, WindowCenter="2048", WindowWidth="4096",
                            ImageRowDir=list(head.read_dir), ImageColumnDir=list(head.phase_dir),
                            ImageSliceNormDir=list(head.slice_dir), SlicePosLightMarker=list(head.position),
                            NumberOfSlices=str(nz),
                            ImagesInAcquisition=str(nz), SliceNo=str(head.slice))
                if is_volume:
                    # Explicit spatial geometry, including when a volume is sent
                    # as positioned planes rather than one packed MRD image.
                    meta.update(VolumetricProperties="VOLUME",
                                VolumeBasedCalculationTechnique="NONE",
                                partition_count="1", slice_count=str(nz))
                meta.update(record.get("metadata", {}))
                image.attribute_string = ismrmrd.Meta(meta).serialize()
                connection.send_image(image)
                sent += 1
    return sent


def run_julia(directory, report):
    settings = json.loads((ROOT / "runtime.json").read_text())
    command = ["julia", "--startup-file=no", f"--threads={settings['julia_threads']},0", "--gcthreads=1,0"]
    if settings["sysimage"]:
        command.append(f"--sysimage={ROOT / 'recon.so'}")
    command += [f"--project={ROOT}", str(ROOT / "run.jl"), str(directory)]
    environment = {**os.environ, "OMP_NUM_THREADS": str(settings["bart_threads"]),
                   "OPENBLAS_NUM_THREADS": "1", "OMP_WAIT_POLICY": "PASSIVE"}
    with subprocess.Popen(command, env=environment, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, bufsize=1) as child:
        for line in child.stdout:
            if "OPENRECON_TIMING " in line:
                report(line.rstrip())
            else:
                logging.info("Julia: %s", line.rstrip())
        if child.wait():
            raise subprocess.CalledProcessError(child.returncode, command)


def process(connection, config, metadata):
    started = perf_counter()
    def report(message):
        logging.info(message)
        connection.send_logging("INFO", message)
    try:
        label = json.loads((ROOT / "OpenReconLabel.json").read_text())
        params = parameters(label, config)
        with tempfile.TemporaryDirectory(prefix="julia-recon-") as directory:
            headers = receive(connection, directory, params, config)
            report(f"OPENRECON_TIMING receive complete seconds={perf_counter()-started:.3f} acquisitions={len(headers)}")
            run_julia(directory, report)
            sent = send_results(connection, directory, headers)
            report(f"OPENRECON_TIMING complete seconds={perf_counter()-started:.3f} images={sent}")
    except Exception as error:
        logging.exception("Julia reconstruction failed")
        connection.send_logging("ERROR", str(error))
        raise
    finally:
        connection.send_close()
