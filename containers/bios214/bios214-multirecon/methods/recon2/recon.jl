# Replace this placeholder and sequence.seq with your reconstruction and sequence.
# raw.profiles retains arrival order, MRD headers, counters and data[sample, coil].
# metadata_xml is the original MRD metadata; coil_threshold_percent is the shared UI value.
# Return image[y,x], fov_mm=(x,y,slice_thickness), and a one-based reference profile.
using KomaMRIFiles: read_seq

function recon(raw; metadata_xml="", coil_threshold_percent=10)
    seq = read_seq(joinpath(@__DIR__, "sequence.seq"); verify_signature=true, verbose=false)
    # The delay-only sequence and threshold are intentionally unused by this placeholder.
    result = (; image=zeros(Float32, 128, 128), fov_mm=(256.0, 256.0, 10.0), reference=1)
    return [(; result..., description="Recon 2: placeholder SOS"),
            (; result..., description="Recon 2: placeholder PICS")]
end
