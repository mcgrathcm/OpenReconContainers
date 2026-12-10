# BIOS 214 multi-reconstruction template

The scanner dropdown contains **Recon 1**, **Recon 2** and **Coil_Inspect**.
All are placeholders. Recon 1/2 return two blank images labelled SOS and PICS;
Coil_Inspect returns one blank image. No student code, acquisition sequences or
training captures are included.

## Add a reconstruction

1. Replace `methods/recon1/recon.jl` and its `sequence.seq`, or add a method folder.
2. Update `methods.toml` with the method ID, display name and default selection.
3. For a real reconstruction, remove `placeholder = true` and set
   `warmup = "training/recon1.h5"` to a representative MRD capture. Training files
   are build-only and ignored by Git. Placeholders use tiny synthetic input.
4. Build from the repository root:

   ```sh
   bash package.sh bios214/bios214-multirecon
   ```

Preparation regenerates dropdown entries, Python selectors and build assets from
`methods.toml`. The portable sysimage includes each method in its own module;
rebuild after changing code, sequences, the registry or dependencies. The bundled
delay-only `.seq` files are valid placeholders and must not be used for scanning.

## Reconstruction interface

```julia
function recon(raw; metadata_xml="", coil_threshold_percent=10)
    # raw.profiles: original arrival order, headers and data[sample, coil].
    # Read your bundled sequence relative to @__DIR__.
    image = zeros(Float32, 128, 128)
    baseline = (; image, fov_mm=(256.0,256.0,10.0), reference=1,
        description="SOS")
    regularized = (; baseline..., description="PICS")
    return [baseline, regularized]
end
```

Imaging methods return exactly two 2D images: SOS then PICS. The reserved
`coil_inspect` method may return a larger stack. Each record supplies a real
`image[y,x]`, `fov_mm=(x,y,slice_thickness)` in mm, and a one-based input
`reference` for scanner geometry. Optional `description`, `image_type` and
`fixed_scale` fields match the Lab 8 interface. Images scale independently to
0–4095; zero remains zero. `fixed_scale=true` maps 0–1 to 0–4095.

Every method receives the same **Coil threshold** setting, 1–99%, default 10%.
The placeholders accept it without estimating coils. Methods receive the raw
acquisitions and original metadata XML; this course bridge forwards acquisitions
only. Use the general Julia template for waveform and supplementary-message access.

## Scanner and local use

The scanner requests 16 logical CPUs and 8192 MB RAM. Julia and BLAS use one
thread, BART uses 16, and OpenMP waits are passive. Build compilation is serial.
Timing stages are sent to the OpenRecon log. Disable **Prio Recon** on the scanner.
No runtime host mounts are needed.

Use the [Julia TCP client](../../../OpenReconClient/README.md) from the repository
root. Select the `methods.toml` ID as the TCP config:

```julia
include("OpenReconClient/OpenReconClient.jl")
OpenReconClient.start(image="bios214-multirecon:0.1.0")
images = OpenReconClient.recon(raw; config="recon1", full=true, timeout=600,
    config_additional=raw"""{"parameters":{"coilthreshold":20}}""")
OpenReconClient.stop()
```

The scanner ZIP and PDF are written to `dist/bios214/bios214-multirecon/`.
The image built directly by `build.sh` has the name shown above; the packaged
scanner image is `openrecon_research_bios214-multirecon:v0.1.0`.
