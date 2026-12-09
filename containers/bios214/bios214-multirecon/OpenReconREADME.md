# bios214-multirecon 0.1.0

Multi-reconstruction scanner template. **Recon 1**, **Recon 2** and
**Coil_Inspect** currently return blank images. Replace the method scripts and
delay-only sequences, then rebuild before scanning. No student submissions or
training captures are bundled.

Select the method matching the acquired sequence. **Coil threshold** is shared by
all methods (1–99%, default 10%); the placeholders do not use it. Imaging methods
return SOS then PICS. Coil inspection may return a stack. Images are independently
scaled to 0–4095. Disable **Prio Recon**.

Requests 16 logical CPUs and 8192 MB RAM. BART uses 16 threads; Julia and BLAS use
one. Includes a portable sysimage, passive OpenMP waits and stage timing logs.
No host mounts are required. See the source README for the reconstruction
interface, method registry and build-only warm-up inputs.
