using Bios214Recon: reconstruct

recon(raw; metadata_xml, coil_threshold_percent=10) = reconstruct(raw, joinpath(@__DIR__, "radial_bssfp_2d_R4.seq"); coil_threshold_percent)
