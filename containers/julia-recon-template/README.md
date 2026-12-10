# Julia OpenRecon template

Edit `recon.jl` to implement the reconstruction. It receives every acquisition in
arrival order and returns one or more images. The default returns a blank image.
The shared TCP/MRD bridge lives in `../../runtime/`; reconstruction code stays here.

```julia
function recon(raw; params, context)
    image = zeros(Float32, 128, 128)  # Replace with reconstruction.
    return [(; image, fov_mm=(256.0, 256.0, 8.0), reference=1,
        description="Reconstruction")]
end
```

## Input and output

`raw` is `MRIFiles.RawAcquisitionData`. Each `raw.profiles[i]` contains
`data[sample, coil]`, the MRD acquisition header (`head`) and the received
trajectory (`traj`, possibly empty). Counters, flags, user fields, geometry,
repeated LIN/AVG and variable acquisition lengths are retained. Nothing is
selected, averaged, sorted or reshaped into an assumed scan matrix.

`params` is a dictionary of UI parameter values, with defaults and validation
from `OpenReconLabel.json`. Unknown parameter keys are retained too.

`context` provides the original metadata XML, waveform headers and arrays,
received text/images, their stream order, the original configuration payload,
the temporary MRD file path, and `assets_dir`. See the docstring in `recon.jl`
for field names and array layouts. The runtime cannot supply scanner metadata
or Pulseq labels that were never transmitted.

Return a vector of named tuples. Each must provide a real finite `image[y,x]`
and `fov_mm=(x_extent,y_extent,slice_thickness)`. `reference` selects the
one-based acquisition supplying default position and direction vectors.
Each output defaults to a separate series, with independent peak scaling to
0–4095. Set `fixed_scale=true` for inputs already scaled to 0–1. Zero stays zero.

For a volume use `image[y,x,z]`, full-volume FOV, and explicit geometry:

```julia
(; image=volume, fov_mm=(256.0,256.0,160.0), reference=1,
   position_mm=(0.0,0.0,0.0),  # Volume centre in scanner coordinates.
   read_dir=(1.0,0.0,0.0), phase_dir=(0.0,1.0,0.0), slice_dir=(0.0,0.0,1.0),
   volume_mode="slices")
```

`volume_mode="volume"` sends one 3D MRD image; `"slices"` sends uniformly spaced,
positioned 2D planes. Both normalize the entire volume once. Directions describe
increasing x, y and z indices. No scanner-specific flips are applied. Array order
and MRD serialization are tested locally; scanner orientation and volume display
still require an asymmetric 3D test on the scanner. Use the slice mode as an
alternative transport to test, not as a guarantee of scanner compatibility.

## UI and resources

Add parameters to `OpenReconLabel.json`; `params["parameter_id"]` receives them
without a matching Python switch. Choice, integer, double, Boolean and string
parameters are supported. The reserved `config` choice selects this entry point;
add another choice parameter to select algorithms within `recon.jl`.

Scanner resource requests are also in **OpenReconLabel.json**:

```json
"min_count_required_cpu_cores": 16,
"min_required_memory": 8192
```

Memory is in MB. Preparation derives BART thread count from the CPU request.
Julia defaults to one thread, BLAS to one, and OpenMP waits are passive, matching
the working scanner setup. These label values request scanner resources; they
do not set Docker Desktop's memory limit. In `build.yaml`, `julia_threads` and
`use_sysimage` control Julia threading and sysimage creation.

## Build

From the repository root, with Docker, Git and uv installed:

```sh
bash build.sh julia-recon-template
```

This uses the pinned Neurocontainers builder and produces
`julia-recon-template:0.1.0` for Linux amd64. Scanner packaging is a separate,
optional command requiring 7z: `bash package.sh julia-recon-template`.

Dependencies are pinned in `Project.toml` and `Manifest.toml`. Preparation stages
the shared runtime and regenerates settings from the label. Optional files under
`assets/` are bundled and available through `context.assets_dir`; no sequence is
required by the placeholder. Keep this folder under `containers/` so preparation
can locate the shared runtime and schema. When copying it, change the recipe
name, label identity and fulltest name together.

The portable sysimage is enabled by default. Dependency installation and image
compilation are serial; reconstruction edits preserve the dependency build layer.
`precompile.jl` supplies a tiny synthetic workload. Replace it with a suitable
representative workload when implementing a real reconstruction. Rebuild after
changing code, assets, UI defaults or dependencies. Bump the version in the label,
recipe and fulltest together, and regenerate `params.sh` with `prepare.py` before
publishing. Never edit the ignored generated runtime copies directly.

Timing stages and failures are forwarded to the OpenRecon log. A failed request
closes the connection. No host files or mounts are needed at runtime.

## Local TCP use

Use the repository's [Julia TCP client](../../OpenReconClient/README.md).
From the repository root, with an MRD `raw` acquisition:

```julia
include("OpenReconClient/OpenReconClient.jl")
OpenReconClient.start(image="julia-recon-template:0.1.0")
images = OpenReconClient.recon(raw; config="juliarecon", full=true,
    config_additional="{\"parameters\":{\"matrix\":64,\"secondimage\":true}}")
OpenReconClient.stop()
```

The configuration keys are the same as on the scanner. The template makes no
sequence-specific sample-count, trajectory or matrix-size assumptions.
It validates the UI values and the output array/geometry contract.
