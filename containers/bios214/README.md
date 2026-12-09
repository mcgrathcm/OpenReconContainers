# BIOS 214 reconstruction containers

- [bios214-radial](bios214-radial/OpenReconREADME.md): fixed radial reconstruction.
- [bios214-recon](bios214-recon/OpenReconREADME.md): six radial/spiral NUFFT and
  PICS examples, with coil inspection, a [reference-only sequence](bios214-recon/coil_reference_2d.seq),
  and its [reference generator](bios214-recon/reference/README.md).
- [bios214-lab8](bios214-lab8/README.md): editable single-reconstruction container
  for local student testing. No sysimage or scanner ZIP.
- [bios214-multirecon](bios214-multirecon/README.md): scanner master template with
  a method dropdown and sysimage. Contains blank methods, not student submissions.

From the repository root:

```sh
bash build.sh bios214/bios214-lab8
bash package.sh bios214/bios214-multirecon
```

The folder grouping changes source paths only. Recipe names, TCP configuration
IDs and published GHCR image names stay unchanged. Outputs go to
`dist/bios214/<recipe-name>/`.
