# Exercise the scanner path with generated data; no patient or phantom files are needed.
using Bios214Recon, KomaMRIBase, KomaMRIFiles
using KomaMRIFiles: MRIFiles

function precompile_reconstruction()
    mktempdir() do directory
        for family in ("radial","spiral"), acceleration in (1,2,4)
            path=joinpath(@__DIR__,"$(family)_bssfp_2d_R$acceleration.seq")
            seq=read_seq(path;verify_signature=true,verbose=false)
            labels=get_labels(seq)
            _,k=get_kspace(seq)
            profiles=MRIFiles.Profile[]
            offset=0
            for b in findall(is_ADC_on,seq.ADC)
                n=seq.ADC[b].N
                coordinates=k[offset+1:offset+n,1:2].*reshape(seq.DEF["FOV"][1:2],1,2)
                signal=ComplexF32.(exp.(-0.003 .* vec(sum(abs2,coordinates;dims=2))))
                data=hcat(signal,signal.*ComplexF32(0.8cis(0.3)))
                head=MRIFiles.AcquisitionHeader(number_of_samples=n,active_channels=2,
                    available_channels=2,flags=labels[b].REF==1 ? UInt64(1)<<19 : UInt64(0),
                    idx=MRIFiles.EncodingCounters(kspace_encode_step_1=Int(labels[b].LIN)))
                push!(profiles,MRIFiles.Profile(head,zeros(Float32,0,n),data))
                offset+=n
            end
            params=Dict{String,Any}("trajectory"=>"cartesian",
                "encodedSize"=>[128,128,1],"reconSize"=>[128,128,1],
                "encodedFOV"=>[256.0,256.0,10.0],"reconFOV"=>[256.0,256.0,10.0])
            raw=MRIFiles.RawAcquisitionData(params,profiles)
            source=joinpath(directory,"input.h5")
            rm(source;force=true)
            MRIFiles.save(MRIFiles.ISMRMRDFile(source),raw)
            raw=Bios214Recon.load_raw(source)
            result=Bios214Recon.reconstruct(raw,path;coil_threshold_percent=10.0)
            Bios214Recon.save_results(joinpath(directory,"output.npz"),result)
            if family=="radial" && acceleration==1
                result=Bios214Recon.reconstruct(raw,path;coil_threshold_percent=40.0,inspect_coils=true)
                Bios214Recon.save_results(joinpath(directory,"inspect.npz"),result)
            end
        end
    end
end

precompile_reconstruction()
