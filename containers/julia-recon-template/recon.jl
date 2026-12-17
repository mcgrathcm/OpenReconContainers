"""
    recon(raw; params, context)

INPUT
  raw.profiles: acquisitions in received order, without selection or gridding.
    p.data [sample, coil], p.head original MRD header/counters/flags/geometry,
    p.traj received trajectory (possibly empty). Repeated LIN/AVG are retained.
    Sample counts may vary. MRD counters are zero-based; Julia indices are one-based.
  raw.params: decoded MRD metadata. Availability depends on what was transmitted.
  params: Dict of UI values; declared defaults/types/ranges come from OpenReconLabel.json.
    Unrecognized parameters are also retained.
  context.metadata_xml: original MRD metadata XML.
  context.waveforms: records with header dictionary and data[sample, channel].
  context.extra_messages: received text and image records; image data[channel,z,y,x].
  context.events: ordered {kind,index} records into profiles, waveforms, extra_messages.
  context.config: original configuration payload.
  context.raw_file: temporary MRD HDF5 file; available until this call completes.
  context.assets_dir: bundled assets, for example an optional .seq file.
  Pulseq labels absent from the MRD stream cannot be recovered by the runtime.

OUTPUT
  Return a vector of image records, each with:
    image: real finite matrix [y,x] or volume [y,x,z].
    fov_mm: (extent_x, extent_y, extent_z); for 2D, extent_z is slice thickness.
    reference: one-based acquisition index supplying default position/orientation.
  Optional fields:
    description, image_type (1=magnitude, 2=phase), series_index, slice,
    fixed_scale (false: peak -> 4095; true: 0..1 -> 0..4095), metadata (dictionary).
  Each logical output defaults to its own series. Values are clipped to 0..4095;
  a zero image remains zero. Volumes are normalized once, across all slices.
  3D requires position_mm (volume centre), read_dir, phase_dir, slice_dir (unit vectors).
    These describe increasing x, y, z indices, respectively. No scanner-specific flips
    are applied. Verify 3D orientation/positions on the scanner before relying on them.
  volume_mode="volume" sends one 3D MRD image; "slices" sends positioned 2D planes.
    Slices mode assumes contiguous, uniformly spaced slices. For other geometries,
    return individual 2D records with explicit position_mm/direction vectors.
  The deployment build embeds this file; rebuild its sysimage after editing it.
"""
function recon(raw; params, context)
    n = params["matrix"]
    # Replace this blank output with your reconstruction. Bundled sequence files
    # can be read from context.assets_dir; no sequence file is required here.
    image = fill(Float32(params["background"]), n, n)
    result = (; image, fov_mm=(256.0, 256.0, 8.0), reference=1,
        description=params["description"], fixed_scale=true)
    return params["secondimage"] ? [result, merge(result, (; description="Second image"))] : [result]
end
