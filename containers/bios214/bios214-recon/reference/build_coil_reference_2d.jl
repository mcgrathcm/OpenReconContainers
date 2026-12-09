# Reference source only; not run by the Docker build.
# Adapted from MRISequenceBuildingBlocks.jl/examples/coil_reference_2d/generate.jl.
using MRISequenceBuildingBlocks, KomaMRIBase, KomaMRIFiles
import KomaMRIBase.PulseDesigner as PD

"""
    build_coil_reference_2d(sys=Scanner(limits=HardwareLimits(Gmax=40e-3, Smax=70.0)))

Build the Cartesian reference used before the radial/spiral examples:
256 mm FOV, 64 × 64 matrix, 10 mm slice, 5° flip and 117° RF/ADC spoiling.
Includes 13 flip-ramp TRs and at least 250 ms of full-flip preparation, with ADC
disabled, followed by 64 acquired lines. REF=1 throughout; acquired LIN=0:63.
Returns the sequence without writing files. No post-reference delay is added.
"""
function build_coil_reference_2d(sys=Scanner(limits=HardwareLimits(Gmax=40e-3, Smax=70.0)))
    fov, matrix, slice_thickness = (0.256, 0.256), (64, 64), 0.010
    flip_degrees, increment = 5, deg2rad(117)
    pulse = PD.build_sinc_pulse(deg2rad(flip_degrees); duration=500e-6,
        slice_thickness, time_bw_product=4, apodization=0.46,
        use=Excitation(), sys)
    excitation = pulse[1]
    # Overlap the slice rephaser with the readout/phase prephasers.
    fixed_area = ntuple(axis -> area(pulse.GR[axis, 2]), 3)
    spoil_area = (2 / (γ * 0.004), 0.0, 2 / (γ * slice_thickness))
    kernel = sgre_base(fov, matrix, sys, 1 / (64 * 16e-6); fixed_area, spoil_area)
    line = kernel(0)
    adc_block = only(findall(is_ADC_on, line.ADC))
    adc = line.ADC[adc_block]
    rf_center_time = excitation.RF[1, 1].delay + rf_center(excitation.RF[1, 1])
    tr = dur(excitation) + dur(line)
    te = dur(excitation) - rf_center_time + sum(line.DUR[1:adc_block-1]) +
        adc.delay + 32dwell(adc)
    n_ramp = 13
    n_prep = n_ramp + ceil(Int, 0.250 / tr)
    seq = Sequence(sys)
    for shot in 1:n_prep+64
        imaging = shot > n_prep
        ky = imaging ? shot - n_prep - 33 : 0
        phase = mod(increment * (shot - 1) * shot / 2, 2π)
        rf = copy(excitation)
        rf.RF[1, 1] = min(shot / n_ramp, 1.0) * cis(phase) * rf.RF[1, 1]
        readout = cis(phase) * kernel(ky)
        if !imaging
            for block in eachindex(readout.ADC)
                readout.ADC[block] = ADC(0, 0.0)
                empty!(readout.EXT[block])
            end
        end
        seq += rf + readout
    end
    push!(seq.EXT[1], PD.make_label(:SET, :REF, 1))
    merge!(seq.DEF, Dict(
        "Name" => "coil_reference_2d", "FOV" => [fov..., slice_thickness],
        "Nx" => 64, "Ny" => 64, "TE" => te, "TR" => tr,
        "FlipAngle" => flip_degrees, "SliceThickness" => slice_thickness,
        "BandwidthPerPixel" => 1 / (64dwell(adc)), "RfSpoilIncrement" => increment,
        "ReferenceMatrix" => [64, 64], "ReferenceDuration" => dur(seq)))
    check_timing(seq, sys)
    check_hw_limits(seq, sys)
    return seq
end
