# Coil-reference sequence source

[build_coil_reference_2d.jl](build_coil_reference_2d.jl) is a cleaned-up reference
copy of the coil-reference generator from MRISequenceBuildingBlocks.jl. It is
separate from the Docker build and is not a self-contained Julia environment.
It requires MRISequenceBuildingBlocks.jl (the original used source `d34c1ed`),
KomaMRIBase 0.15.2 and KomaMRIFiles 0.12.0 in your sequence-design environment.

```julia
include("build_coil_reference_2d.jl")
seq = build_coil_reference_2d()
write_seq(seq, "coil_reference_2d.seq")
```

The ready-to-use file is [../coil_reference_2d.seq](../coil_reference_2d.seq).
It contains the same reference prefix as all six radial/spiral examples,
including RF/gradient spoiling, preparation, REF=1 and LIN=0:63. It has no
following 2 s wait or imaging block.

| Parameter | Value |
| --- | --- |
| FOV / matrix | 256 × 256 mm / 64 × 64 (4 mm resolution) |
| Slice / flip angle | 10 mm / 5° |
| RF | 500 µs sinc, TBW 4 |
| Readout | 64 samples, 1.024 ms window |
| TE / TR | 1.822 / 3.700 ms |
| Preparation | 13 ramp + 68 full-flip TRs, ADC disabled |
| Total duration | 536.5 ms |

The source retains timing/hardware checks and omits local paths and TSV reports.
The standalone file is an acquisition-side resource; reconstruction still uses
the existing bundled sequences. Choose `Coil_Inspect` to reconstruct REF-only
input with the `bios214-recon` container.
