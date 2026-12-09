# OpenReconClient

Julia TCP client for sending Koma/MRD acquisitions to an OpenRecon Docker
container and receiving reconstructed images. Requires Docker and a Julia
environment with `KomaMRIFiles` installed. No Python client is needed.

From the repository root, with `raw` returned by a Koma simulation:

```julia
include("OpenReconClient/OpenReconClient.jl")

OpenReconClient.start(image="ghcr.io/mcgrathcm/bios214-radial:0.1.4")
image = OpenReconClient.recon(raw; config="bios214radial")
OpenReconClient.stop()
```

Choose an image and config matching your acquisition. The example selects the
published fixed-radial reconstruction. You can also use an image built locally
with this repository's `build.sh`. Always pass `image` explicitly; the copied
client's no-argument default still selects the older radial `0.1.2-build-3` image.

`start` pulls a missing image, launches it for Linux amd64 and chooses an available
host port. Use `port=9003` to choose a port. The image must start an MRD server on
container port 9002. Repeated `recon` calls reuse the running container. Call
`stop` before changing the image or port; no input files are mounted.

For a method returning multiple images, use `full=true`:

```julia
images = OpenReconClient.recon(raw; config="myrecon", full=true, timeout=600,
    config_additional=raw"""{"parameters":{"coilthreshold":20}}""")
```

Each result has `.image`, `.header` and `.metadata`. With `full=true`, image arrays
always have dimensions `[channel,z,y,x]`. Without it, exactly one output is required;
a single-channel 2D image is returned as a `[y,x]` matrix. Header geometry and the
transmitted numeric type are preserved. `config_additional` sends optional UI
parameters as JSON using the same IDs as the scanner.

Raw acquisition headers, trajectories and coil samples are sent unchanged. The
client does not validate sequence-specific sample counts, labels or trajectories;
those are the reconstruction's responsibility. This client sends acquisitions
and metadata; it does not send waveform or supplementary-image messages.
