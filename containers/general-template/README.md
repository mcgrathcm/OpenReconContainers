# General Template

Shared source for three Linux amd64 targets. Default: 128 × 128 Cartesian sGRE
SOS, 256 mm FOV, 10 mm slice thickness.

## Variants

| Target | Custom sysimage | Purpose |
| --- | --- | --- |
| `general-template-reference` | None | Simplest build and fallback |
| `general-template-sysimage` | Runtime and common packages | Editable recon with precompiled dependencies |
| `general-template-deployment` | Runtime, packages and reconstruction | Final deployment |

Reference and baseline load `recon.jl` in each new worker/connection. Deployment
embeds it and rebuilds the sysimage. The baseline can reuse its sysimage after
recon, sequence or UI edits; package/runtime changes require recompilation.
Every scanner update needs a rebuilt container and ZIP.

## Files to edit

These install under `/opt/recon/julia/` inside the image:

- `recon.jl`: implement `recon(raw; params, context)`.
- `assets/`: bundled sequences; update the `sequence` choices/default in the label.
- `OpenReconLabel.json`: UI parameters, resource requests and container metadata.
- `Project.toml` / `Manifest.toml`: pinned packages.
- `precompile.jl`: deployment workload; update it to exercise your recon.

Add UI parameters with unique IDs; values arrive as `params["id"]`. Supported
types: choice, int, double, boolean, string. Keep `config` as the entry-point
selector; use another choice parameter for algorithms.

Under `reconstruction` in the label, `min_count_required_cpu_cores` and
`min_required_memory` (MB) default to 16 and 8192. BART uses the requested CPU
count. These request scanner resources, not Docker Desktop limits.
`build.yaml` sets `julia_threads`; Julia and BLAS default to one thread.

## Reconstruction I/O

`raw` is `MRIFiles.RawAcquisitionData`. Each `raw.profiles[i]` contains
`data[sample,coil]`, `head` (MRD header) and `traj` (possibly empty). Batch input
preserves acquisition order, counters, flags, geometry and variable readout lengths.
Decoded scanner XML is in `raw.params`.

`params` contains validated UI values/defaults and unrecognized keys. `context`
contains `metadata_xml`, `waveforms`, `extra_messages`, `events` (stream order),
`config`, `raw_file` (temporary MRD file) and `assets_dir`. Pulseq definitions
absent from the scanner stream must come from the bundled sequence.

Return a nonempty vector of named tuples, each with:

- `image`: finite real array, `[y,x]` or `[y,x,z]`.
- `fov_mm`: positive x/y/z extents; z is slice thickness for 2D.

Each record defaults to a separate series and independent peak scaling to 0–4095;
a volume is scaled once. `reference` defaults to 1, selecting the one-based input
acquisition for geometry. Optional fields include `description`, `series_index`,
`slice` and `metadata`.

For 3D, supply `position_mm` (volume centre) and orthonormal `read_dir`, `phase_dir`,
`slice_dir` vectors for increasing x/y/z indices. `volume_mode="volume"` sends one
MRD volume; `"slices"` sends planes spaced by `fov_mm[3] / size(image,3)`.
The supplied recon uses `"slices"`.

## Build

From the repository root: `bash build.sh <target> [base-image]` builds an image;
`bash package.sh <target> [base-image]` also creates the scanner ZIP/PDF.
See the [repository README](../../README.md) for prerequisites.

Omit `base-image` to build from source. For baseline reuse, select
`general-template-sysimage` and supply a matching baseline image tag or digest.
Project, Manifest and runtime must match. Deployment may inherit the environment
but always rebuilds its sysimage.

Edit source files here, not generated recipes in `build/recipes/<target>/`.
Packages go to `dist/<target>/`.

## Run

TCP port: 9002. Use [OpenReconClient](../../OpenReconClient/README.md) with
`config="generaltemplate"`. Local UI values use `config_additional` JSON under
`parameters`. Code and sequences are bundled; no host mounts are needed.

On the scanner, disable **Prio Recon** and select the matching acquisition mode.
Ordinary 2D/3D modes wait for input to end. REP multislice emits on `LAST_IN_SLICE`;
SLC mode emits when SLC changes, flushing the final slice at end-of-stream.
Slice geometry comes from input headers. Validate geometry/display on the scanner.
Timings and failures appear in the OpenRecon log.
