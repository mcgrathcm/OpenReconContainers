# OpenReconContainers

MRI reconstruction containers built with Neurocontainers and packaged for OpenRecon.

[Releases](https://github.com/mcgrathcm/OpenReconContainers/releases) provide
scanner ZIPs. Container images are published to GHCR for local use.

## Build

Requires Docker with Linux amd64 support, Git, uv and 7z.

```bash
bash package.sh bios214-radial
```

Outputs: scanner ZIP and PDF in `dist/bios214-radial/`.
Container sources: `containers/<name>/`.

`bios214-recon` provides six sequence-matched radial and spiral NUFFT/PICS
methods. Build it with `bash package.sh bios214-recon`.

`bios214-lab8` provides the editable student reconstruction template. Build it
with `bash build.sh bios214-lab8`. It is published as a Docker image only;
see [its README](containers/bios214-lab8/README.md) for the input/output contract
and local testing workflow.

## Publish

Run **Actions → Build OpenRecon release → Run workflow** and select a container.
The workflow publishes images to GHCR. Scanner containers also publish their
ZIP/PDF to Releases; `bios214-lab8` skips scanner packaging.
Bump the container version before each release; published versions are not reused.
