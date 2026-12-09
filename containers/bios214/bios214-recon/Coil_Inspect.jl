using Bios214Recon: reconstruct

# All six sequences share this Cartesian REF block and image geometry.
recon(raw; metadata_xml, coil_threshold_percent=10) = reconstruct(raw,
    joinpath(@__DIR__, "radial_bssfp_2d_R1.seq"); coil_threshold_percent, inspect_coils=true)
