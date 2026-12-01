# Student reconstruction entry point. Replace the blank image with your code.
# Keep this file and sequence.seq together in /opt/recon/julia/ in the container.
using KomaMRIFiles: read_seq

"""
    recon(raw; metadata_xml="", coil_threshold_percent=10)

INPUTS
------
raw :: KomaMRIFiles.MRIFiles.RawAcquisitionData
    raw.profiles is a nonempty vector of acquisitions in received order.
    For each p = raw.profiles[i]:
      p.data       ComplexF32 matrix [sample, received coil]. Sample counts may
                   differ between acquisitions. No gridding or coil combination
                   has been performed. Repeated counters are retained.
      p.head       Original MRD acquisition header, including flags, encoding
                   counters, position, read_dir, phase_dir, and slice_dir.
      p.head.idx   MRD counters such as kspace_encode_step_1 (LIN),
                   kspace_encode_step_2, average, slice, contrast, phase,
                   repetition, set, segment, and user. Counters are zero-based;
                   Julia array indices are one-based. Available/populated fields
                   depend on the sender; arbitrary Pulseq labels are not
                   automatically added to the MRD header.
      p.traj       Received trajectory, if any; it may be empty. Do not assume
                   the scanner supplies the trajectory.
    raw.params is the decoded MRD metadata dictionary. Matrix/FOV and other
    available fields describe what the sender supplied; inspect before using.

metadata_xml :: String
    Original MRD metadata XML, also used to construct raw.params. The container
    supplies it; the empty default allows direct notebook calls.

coil_threshold_percent :: Real
    Container setting in percent, from 1 to 99; default 10. Available for the
    supplied coil estimator. This blank reconstruction does not use it.

sequence.seq
    Local Pulseq file beside recon.jl. Loaded below on every call and available
    as seq for your reconstruction. The bundled delay-only placeholder is not
    an acquisition sequence. Replace it with your exported sequence. Its events
    and definitions do not affect the blank image returned here.

OUTPUT
------
Return a vector containing one or more image records (named tuples).
For this 2D exercise, each record has:
    image        Real, finite, nonempty matrix [row, column] = [y, x]. It is
                 converted to Float32 for transmission. Return real image values
                 (magnitude, masks, rescaled phase), not complex coil data.
                 Image dimensions set the output matrix;
                 acquisitions and output images need not have matching shapes.
    fov_mm       (FOV_x, FOV_y, slice_thickness), in millimetres; all positive.
    reference    One-based index into raw.profiles. The corresponding acquisition
                 supplies position/orientation and other image header fields.
    description  Short display label (optional; default "").
    image_type   MRD image type (optional; default 1 = magnitude; 2 = phase).
    fixed_scale  false: scale each image independently so its positive maximum
                 becomes 4095. An all-zero image stays zero. true: interpret
                 values as fractions of full scale (0..1 maps to 0..4095).
                 Values outside 0..4095 are clipped after scaling. Default false.

Append another record to return another image. Return the adjoint SOS baseline
first in your completed reconstruction. No manual conversion to 0..4095 is needed.
The container sends the returned images over TCP; no image files need be written.
"""
function recon(raw; metadata_xml="", coil_threshold_percent=10)
    seq = read_seq(joinpath(@__DIR__, "sequence.seq"); verify_signature=true, verbose=false)

    # Write your reconstruction here. seq is intentionally unused by this template.
    image = zeros(Float32, 128, 128)

    return [(;
        image,
        fov_mm = (256.0, 256.0, 10.0),
        reference = 1, # first received acquisition; choose the imaging acquisition in your recon
        description = "Placeholder: blank image",
        image_type = 1,
        fixed_scale = false,
    )]
end
