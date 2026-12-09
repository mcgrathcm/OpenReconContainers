# bios214recon 0.1.4

Select the reconstruction matching the acquired sequence. Each method loads its
bundled `.seq` for trajectory and image geometry; no sequence mount is needed.

| Scanner dropdown / Julia script | Local client config | Imaging readouts |
| --- | --- | ---: |
| Radial 1x | `radial1x` | 202 |
| Radial 2x | `radial2x` | 101 |
| Radial 4x | `radial4x` | 51 |
| Spiral 1x | `spiral1x` | 20 |
| Spiral 2x | `spiral2x` | 10 |
| Spiral 4x | `spiral4x` | 5 |
| Coil_Inspect | `Coil_Inspect` | REF only |

The standalone [coil_reference_2d.seq](coil_reference_2d.seq) contains only the
shared Cartesian reference and its preparation, without the 2 s wait or imaging
readouts. Use `Coil_Inspect` for REF-only input. The cleaned-up
[reference generator](reference/README.md) is provided separately from the Docker build.

Input is MRD raw data over TCP 9002. The full Cartesian reference is identified
by the MRD parallel-calibration flag. LIN associates each acquisition with its
trajectory in the selected sequence, including skipped LIN values for accelerated
scans. All six methods expect their complete reference and imaging acquisitions.

The six imaging methods return four 128 × 128 magnitude images in one series, in this order:

1. Coil-reference SOS, with Hann filtering.
2. SOS-normalized sensitivity magnitude for the coil with the highest total reference-image energy (the same map used by PICS).
3. Density-weighted adjoint NUFFT (`nufft -a`), combined with SOS.
4. L2 PICS reconstruction (lambda 0.1, 200 iterations) using SOS-normalized complex coil sensitivities.

Adjoint weights come from 2D Voronoi cell areas clipped to the sampled convex
hull, with repeated sample locations sharing a cell. The same coordinate-only
algorithm handles every trajectory. PICS fits the original samples without
density weighting.

Magnitude images are scaled independently to 0–4095. All have a 256 × 256 mm FOV and
10 mm slice thickness. The Julia scripts share `recon.jl`. Their output contract
is a collection of `(; image, fov_mm, reference, description)` records: `image`
is indexed `[y,x]`, `fov_mm` is `(x,y,z)`, and `reference` selects a 1-based input
profile supplying scanner geometry. `description`, `image_type` (MRD enum, default magnitude) and `fixed_scale` (unit-range input, default false) are optional.

```julia
OpenReconClient.start(image="openrecon_research_bios214recon:v0.1.4")
images = OpenReconClient.recon(raw; config="spiral2x", full=true)
OpenReconClient.stop()
```

Use `full=true` to receive all four image records locally. Scanner dropdown
selection sends the same config through `parameters.config`. Default: Radial 1x.
Disable Prio Recon on the scanner.

## Coil inspection and threshold

The **Coil threshold** control applies to every method: 1–99% of peak reference
SOS, default 10%. Enclosed holes are filled before masking the complex normalized
sensitivities used by PICS. Background connected to an image edge stays outside.

`Coil_Inspect` uses only the Cartesian REF block shared by the six sequences.
It accepts REF-only input and skips imaging reconstruction. For C coils it returns
2 + 2C images, all 128 × 128, in one series:

1. Reference SOS.
2. Mask: outside = 0, hole-filled = 2047.5, original threshold support = 4095.
3. M1, P1, M2, P2, ...: magnitude and phase of the final normalized sensitivities.

Phase is wrapped: -π to +π maps to 0–4095 within the mask; outside is zero.
Phase images carry the MRD phase image type. Mask and phase use fixed scaling
and Quantitative metadata to preserve their values. Magnitudes retain per-image
peak scaling. Image comments identify the coil and component.

The scanner sends the threshold in `parameters.coilthreshold`. Locally:

```julia
images = OpenReconClient.recon(raw; config="Coil_Inspect", full=true,
    config_additional=raw"""{"parameters":{"coilthreshold":40}}""")
```

The same parameter message works with any of the six imaging configs. No client
change is required. The inspection method expects the common 64 × 64 REF block
and geometry bundled with these sequences.

Build the scanner ZIP with `bash package.sh bios214/bios214-recon`. Research use only.

Stage timings are sent to the scanner over MRD and written to the container log.
They separate acquisition receipt, Julia startup/imports, sequence/trajectory,
coil reference, Voronoi weighting, adjoint NUFFT, PICS and image transfer.
CPU visibility, affinity and cgroup limits are logged to diagnose scanner resource limits.

The scanner package requests 16 CPU cores and 8192 MB RAM. Julia and BART/OpenMP
use 16 threads; BLAS stays at one thread to avoid nested parallelism. A portable
AMD64 sysimage is trained during the build on generated MRD data for all six
trajectories and coil inspection, including MRD loading and image serialization.
No external training data or runtime mounts are required.
Rebuild the image after changing the shared reconstruction package so its sysimage
is regenerated with the updated code.
