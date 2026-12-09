# OpenReconContainers

Julia MRI reconstruction containers built with the pinned Neurocontainers builder.
Images are published to GHCR; scanner ZIPs are published to
[Releases](https://github.com/mcgrathcm/OpenReconContainers/releases).

Sources:

    containers/
        julia-recon-template/    General Julia runtime and I/O example
        bios214/                Course recipes
            bios214-radial/
            bios214-recon/
            bios214-lab8/
            bios214-multirecon/
    OpenReconClient/            Julia TCP client for local reconstruction
    runtime/                    Shared runtime for the general template
    packaging/                  Scanner packaging helpers
    vendor/openrecon/           Pinned scanner packaging resources

See the [general template](containers/julia-recon-template/README.md) or
[BIOS 214 recipes](containers/bios214/README.md). Use the
[Julia TCP client](OpenReconClient/README.md) to send Koma/MRD data to a container.

## Build

Requires Docker with Linux amd64 support, Git and uv. Scanner packaging also
requires 7z. Pass the recipe path relative to `containers/`:

```sh
bash build.sh julia-recon-template
bash build.sh bios214/bios214-lab8
bash package.sh bios214/bios214-multirecon
```

`build.sh` builds and checks the image. `package.sh` also creates the scanner ZIP
and PDF under `dist/<recipe-path>/`. Images retain their recipe names, for example
`bios214-lab8:0.1.0`; the `bios214/` source folder is not part of the image name.

## Publish

Run **Actions → Build OpenRecon release → Run workflow** and select the recipe.
The workflow publishes to `ghcr.io/<owner>/<recipe-name>:<version>`. Scanner
recipes also publish ZIP/PDF release assets; Lab 8 publishes only the Docker image.
Bump the container version before each release; published versions are not reused.

Build output, local archives and MRD training captures are excluded from Git.
