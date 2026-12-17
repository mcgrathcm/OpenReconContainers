using BartIO, KomaMRIFiles

"""
    recon(raw; params, context)

Centered Cartesian inverse FFT and sum-of-squares for cartesian-sGRE.seq/bssfp_3d.seq.
Set params["sequence"] to the filename under context.assets_dir.
MRD LIN/PAR are zero-based ky/kz indices; each readout runs from negative to
positive kx. Input samples must already be receiver-demodulated.
Returns one runtime image record: image[y,x] in 2D or image[y,x,z] in 3D.
"""
function recon(raw; params, context)
    seq = read_seq(joinpath(context.assets_dir, params["sequence"]);
        verify_signature=true, verbose=false)
    nx, ny, nz = (Int(seq.DEF["Nx"]), Int(seq.DEF["Ny"]), Int(get(seq.DEF, "Nz", 1)))
    length(raw.profiles) == ny * nz ||
        error("Expected $(ny*nz) imaging readouts for $(params["sequence"])")
    nc = size(first(raw.profiles).data, 2)
    kspace = zeros(ComplexF32, nx, ny, nz, nc)
    filled = falses(ny, nz)
    for profile in raw.profiles
        ky = Int(profile.head.idx.kspace_encode_step_1) + 1
        kz = Int(profile.head.idx.kspace_encode_step_2) + 1
        size(profile.data) == (nx, nc) || error("Readout sample/coil count mismatch")
        filled[ky, kz] && error("Repeated LIN/PAR; this example reconstructs one fully sampled frame")
        kspace[:, ky, kz, :] .= profile.data
        filled[ky, kz] = true
    end
    all(filled) || error("Incomplete Cartesian grid")

    # BART axis flags select x/y in 2D and x/y/z in 3D; coil is never transformed.
    spatial_dims = nz == 1 ? 2 : 3
    fft_axes = sum(1 << (axis - 1) for axis in 1:spatial_dims)
    coils = reshape(BartIO.bart(1, "fft -i -u $fft_axes", kspace), nx, ny, nz, nc)
    sos = sqrt.(dropdims(sum(abs2, coils; dims=4); dims=4))
    image = permutedims(sos, (2, 1, 3)) # Cartesian [x,y,z] -> runtime [y,x,z].
    nz == 1 && (image = dropdims(image; dims=3))

    head = first(raw.profiles).head
    result = (; image, fov_mm=Tuple(1000 .* seq.DEF["FOV"]), reference=1,
        description="Cartesian $(spatial_dims)D IFFT SOS",
        position_mm=Tuple(head.position), read_dir=Tuple(head.read_dir),
        phase_dir=Tuple(head.phase_dir), slice_dir=Tuple(head.slice_dir),
        volume_mode=get(params, "volume_mode", "slices"))
    if haskey(seq.DEF, "SlicePositions")
        index = endswith(params["sequence"], "_REP.seq") ? head.idx.repetition : head.idx.slice
        count = length(seq.DEF["SlicePositions"])
        0 <= index < count || error("Slice index outside the bundled sequence")
        result = merge(result, (; slice=Int(head.idx.slice),
            description="Cartesian multislice 2D IFFT SOS",
            metadata=Dict("NumberOfSlices"=>string(count), "ImagesInAcquisition"=>string(count),
                "slice_count"=>string(count), "partition_count"=>"1")))
    end
    return [result]
end
