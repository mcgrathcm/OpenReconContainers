# Julia reconstruction template 0.1.0

This example returns a blank 2D image. Replace `recon.jl` with your reconstruction
and rebuild before scanner use. Disable **Prio Recon**.

UI parameters are defined in `OpenReconLabel.json` and passed to Julia by ID.
The example offers image size, background, a second image and a description.
It requests 16 logical CPUs and 8192 MB RAM. BART uses 16 threads; Julia and
BLAS use one. A portable sysimage and passive OpenMP waits are enabled.

Return one or more image records with finite real arrays, FOV and a reference
acquisition. Outputs are independently scaled to 0–4095. Zero images stay zero.
The runtime also supports 3D volumes or positioned 2D slices with explicit
geometry; scanner orientation/display validation is still required.

Acquisition headers and ordering are retained, including repeated counters and
variable sample counts. Original metadata XML, waveform data, received text and
images are available to Julia. Timing and failures appear in the OpenRecon log.
No runtime host mounts are required. See the source README and `recon.jl` for
the full input/output contract and build instructions.
