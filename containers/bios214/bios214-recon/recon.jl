using BartIO, KomaMRIBase, KomaMRIFiles
include("density.jl")

function log_timing(stage, started; details="")
    seconds=round((time_ns()-started)/1e9;digits=3)
    println("OPENRECON_TIMING $stage seconds=$seconds $details")
    flush(stdout)
end

"""Fill enclosed holes while preserving background connected to the image edges."""
function fill_mask_holes(mask)
    exterior=falses(size(mask))
    pending=CartesianIndex{2}[]
    for i in CartesianIndices(mask)
        if !mask[i] && (i[1] in (1,size(mask,1)) || i[2] in (1,size(mask,2)))
            exterior[i]=true
            push!(pending,i)
        end
    end
    while !isempty(pending)
        i=pop!(pending)
        for step in (CartesianIndex(-1,0),CartesianIndex(1,0),CartesianIndex(0,-1),CartesianIndex(0,1))
            j=i+step
            if checkbounds(Bool,mask,j) && !mask[j] && !exterior[j]
                exterior[j]=true
                push!(pending,j)
            end
        end
    end
    return .!exterior
end

"""Reconstruct the reference and imaging data using the selected bundled sequence."""
function reconstruct(raw, sequence_path; coil_threshold_percent=10, inspect_coils=false)
    started=time_ns()
    log_timing("sequence/trajectory start",started;details="sequence=$(basename(sequence_path))")
    1<=coil_threshold_percent<=99 || throw(ArgumentError("Coil threshold must be between 1 and 99 percent."))
    seq=read_seq(sequence_path;verify_signature=true,verbose=false)
    fov=Float64.(seq.DEF["FOV"])
    @assert fov[1:2]≈[0.256,0.256]
    nx,ny=Int(seq.DEF["Nx"]),Int(seq.DEF["Ny"])
    rx,ry=Int.(seq.DEF["ReferenceMatrix"])
    labels=get_labels(seq)
    blocks=findall(is_ADC_on,seq.ADC)
    ranges=Dict{Int,UnitRange{Int}}()
    offset=0
    for b in blocks
        ranges[b]=offset+1:offset+seq.ADC[b].N
        offset+=seq.ADC[b].N
    end
    _,k=get_kspace(seq)
    @assert maximum(abs,k[:,3])<1e-6
    by_label=Dict((Int(labels[b].REF),Int(labels[b].LIN))=>b for b in blocks)
    @assert length(by_label)==length(blocks)
    log_timing("sequence/trajectory complete",started;details="matrix=$(nx)x$(ny) ADC_blocks=$(length(blocks))")
    started=time_ns()
    calibration_flag=UInt64(1)<<19
    reference=filter(p->p.head.flags & calibration_flag != 0,raw.profiles)
    @assert length(reference)==ry
    nc=size(first(reference).data,2)
    log_timing("coil reference start",started;details="readouts=$(length(reference)) coils=$nc threshold=$coil_threshold_percent%")
    reference_kspace=zeros(ComplexF32,rx,ry,1,nc)
    filled=falses(rx,ry)
    for p in reference
        b=by_label[(1,Int(p.head.idx.kspace_encode_step_1))]
        coordinates=k[ranges[b],1:2].*reshape(fov[1:2],1,2)
        indices=round.(Int,coordinates).+reshape([rx÷2+1,ry÷2+1],1,2)
        @assert maximum(abs,coordinates-round.(coordinates))<1e-4
        @assert size(p.data)==(size(indices,1),nc)
        for s in axes(indices,1)
            ix,iy=indices[s,:]
            @assert !filled[ix,iy]
            reference_kspace[ix,iy,1,:]=p.data[s,:]
            filled[ix,iy]=true
        end
    end
    @assert all(filled)
    # Taper the acquired reference grid before zero-padding and SOS normalization.
    # A DC-centred periodic Hann suppresses ringing at the cost of calibration resolution.
    wx=Float32.(0.5 .* (1 .+ cospi.(2 .* (collect(0:rx-1).-rx÷2)./rx)))
    wy=Float32.(0.5 .* (1 .+ cospi.(2 .* (collect(0:ry-1).-ry÷2)./ry)))
    reference_kspace .*= reshape(wx,rx,1,1,1).*reshape(wy,1,ry,1,1)
    # Interpolate low-resolution complex reference images onto the imaging grid.
    padded=BartIO.bart(1,"resize -c 0 $nx 1 $ny",reference_kspace)
    reference_coils=reshape(BartIO.bart(1,"fft -i -u 3",padded),nx,ny,1,nc)
    reference_sos=sqrt.(sum(abs2,reference_coils;dims=4))
    initial=dropdims(reference_sos;dims=(3,4)) .> (coil_threshold_percent/100)*maximum(reference_sos)
    support=fill_mask_holes(initial)
    # Cancel common object magnitude; preserve relative complex coil phase.
    sensitivities=reference_coils./max.(reference_sos,eps(Float32)*maximum(reference_sos))
    sensitivities .*= reshape(support,nx,ny,1,1)
    log_timing("coil reference/mask complete",started;details="mask_pixels=$(count(support))")
    started=time_ns()
    if inspect_coils
        geometry=findfirst(p->p === first(reference),raw.profiles)
        mask=Float32.(initial).+0.5f0.*(support .& .!initial)
        images=[(;image=dropdims(reference_sos;dims=(3,4)),description="Coil reference SOS",image_type=1,fixed_scale=false),
                (;image=mask,description="Coil mask: 0 outside, 0.5 hole-filled, 1 original",image_type=1,fixed_scale=true)]
        for c in 1:nc
            s=sensitivities[:,:,1,c]
            push!(images,(;image=abs.(s),description="M$c: SOS-normalized coil $c magnitude",image_type=1,fixed_scale=false))
            phase=((angle.(s).+Float32(pi))./(2Float32(pi))).*support
            push!(images,(;image=phase,description="P$c: coil $c phase; 0..4095 = -pi..pi in mask",image_type=2,fixed_scale=true))
        end
    else
        imaging=sort(filter(p->p.head.flags & calibration_flag == 0,raw.profiles);by=p->p.head.idx.kspace_encode_step_1)
        @assert length(imaging)==count(b->labels[b].REF==0,blocks)
        ns=size(first(imaging).data,1)
        ni=length(imaging)
        trajectory=zeros(ComplexF32,3,ns,ni)
        data=zeros(ComplexF32,1,ns,ni,nc)
        for (i,p) in enumerate(imaging)
            b=by_label[(0,Int(p.head.idx.kspace_encode_step_1))]
            @assert size(p.data)==(ns,nc) && length(ranges[b])==ns
            # BART coordinates are cycles across the nominal FOV, without extra OS scaling.
            trajectory[:,:,i]=permutedims(k[ranges[b],:].*reshape(fov,1,3))
            data[1,:,i,:]=p.data
        end
        trajectory[3,:,:].=0
        log_timing("imaging data prepared",started;details="samples=$ns readouts=$ni coils=$nc")
        started=time_ns()
        log_timing("Voronoi DCF start",started)
        weights=voronoi_weights(trajectory)
        log_timing("Voronoi DCF complete",started)
        started=time_ns()
        weights=normalize_density(trajectory,weights,(nx,ny))
        log_timing("DCF point-response normalization complete",started)
        started=time_ns()
        coil_images=reshape(BartIO.bart(1,"nufft -a -x$nx:$ny:1",trajectory,data.*weights),nx,ny,1,nc)
        sos=dropdims(sqrt.(sum(abs2,coil_images;dims=4));dims=(3,4))
        log_timing("adjoint NUFFT/SOS complete",started)
        started=time_ns()
        log_timing("PICS start",started;details="L2 lambda=0.1 iterations=200")
        # Density compensation belongs to the adjoint; PICS fits the original samples.
        pics=reshape(BartIO.bart(1,"pics -S -l2 -r0.1 -i200 -t",trajectory,data,sensitivities),nx,ny)
        log_timing("PICS complete",started)
        coil=argmax(vec(sum(abs2,reference_coils;dims=(1,2,3))))
        geometry=findfirst(p->p === first(imaging),raw.profiles)
        magnitudes=(dropdims(reference_sos;dims=(3,4)),abs.(sensitivities[:,:,1,coil]),sos,abs.(pics))
        descriptions=("Coil reference SOS","SOS-normalized coil $coil sensitivity magnitude","Density-weighted adjoint NUFFT SOS","L2 PICS (lambda=0.1)")
        images=[(;image,description,image_type=1,fixed_scale=false) for (image,description) in zip(magnitudes,descriptions)]
    end
    @assert all(r->size(r.image)==(nx,ny) && all(isfinite,r.image),images)
    return [(;image=permutedims(Float32.(r.image)),fov_mm=Tuple(1000 .* fov),
              reference=geometry,r.description,r.image_type,r.fixed_scale) for r in images]
end
