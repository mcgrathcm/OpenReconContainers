# BIOS 214 Lab 8 reconstruction container

Build from the repository root with `bash build.sh bios214/bios214-lab8`.
The default image loads a delay-only `sequence.seq` and returns a blank 128 × 128 image.
`recon.jl` documents the full input/output contract. The placeholder sequence is not for scanning.

Load the [Julia TCP client](../../../OpenReconClient/README.md) with
`include("OpenReconClient/OpenReconClient.jl")` from the repository root.
Start with `OpenReconClient.start(image="bios214-lab8:0.1.0")`.
Copy `recon.jl` and the `.seq` file it reads into `/opt/recon/julia/` in the
running container, for example using Docker Desktop's Files tab or `docker cp`.
The template reads `sequence.seq`; keep the filename referenced by your reconstruction.

Call `OpenReconClient.recon(raw; config="bios214lab8", full=true, timeout=600)`.
For each returned result, `dropdims(result.image; dims=(1,2))` gives the Julia image.
You can replace the files and reconstruct again without restarting the server.
Finish with `OpenReconClient.stop()`.

The reconstruction implements `recon(raw; metadata_xml, coil_threshold_percent=10)`
and returns a vector of named tuples with `image` (rows × columns),
`fov_mm=(x,y,z)`, `reference` (a 1-based index into `raw.profiles`), `description`,
`image_type=1`, and `fixed_scale=false`. Each image is independently scaled to
0–4095 for transmission. The first image should be your adjoint SOS baseline.

Raw data arrives over TCP; no files are mounted. Your copied files are lost when
the container is removed, so retain your host copies. Julia dependencies are
precompiled normally. No sysimage is used; reconstruction code is loaded afresh on each request.

The GitHub release workflow accepts `bios214/bios214-lab8` and builds/publishes only
the Docker image to `ghcr.io/mcgrathcm/bios214-lab8:0.1.0`; it skips scanner
ZIP/PDF packaging and GitHub release assets for this container.
