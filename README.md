# OpenReconContainers

Julia MRI reconstruction containers built with the pinned Neurocontainers builder.
Start with the [General Template](containers/general-template/README.md) for
reconstruction I/O, UI parameters, resources and sysimage options.

    containers/
        general-template/       Shared source for three General Template variants
        julia-recon-template/    Blank-image template
        bios214/                Course recipes
    OpenReconClient/            Julia TCP client
    runtime/                    Shared Julia/MRD bridge
    packaging/                  Scanner packaging helpers
    vendor/openrecon/           Pinned packaging resources

## Build

Requires Docker with Linux amd64 support, Git and uv; scanner packaging also
requires 7z. Run from the repository root:

- `bash build.sh <recipe>` builds and checks the Docker image.
- `bash package.sh <recipe>` also produces the scanner ZIP and PDF in `dist/<recipe>/`.

Recipe paths are relative to `containers/`. The General Template uses the three
target names listed in its README. Generated recipes and build output stay in
`build/` and must not be edited.

## Use

Download a scanner ZIP from
[Releases](https://github.com/mcgrathcm/OpenReconContainers/releases).
For local Docker, pull the GHCR image or
extract the ZIP's tarball and load it with `docker load -i <image.tar>`.
The [Julia TCP client](OpenReconClient/README.md) sends Koma/MRD data to the server.
