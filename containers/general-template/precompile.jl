# Warm batch and one-slice streaming result paths with synthetic two-coil data.
using OpenReconRuntime, KomaMRIFiles, JSON
using KomaMRIFiles: MRIFiles

defaults_path = joinpath(@__DIR__, "defaults.json")
isfile(defaults_path) || (defaults_path = joinpath(@__DIR__, "generated", "defaults.json"))
defaults = JSON.parsefile(defaults_path)
for filename in ("cartesian-sGRE.seq", "bssfp_3d.seq", "bssfp_2d_20slices_REP.seq", "bssfp_2d_20slices_SLC.seq")
    seq = read_seq(joinpath(@__DIR__, "assets", filename); verify_signature=true, verbose=false)
    nx, ny, nz = (Int(seq.DEF["Nx"]), Int(seq.DEF["Ny"]), Int(get(seq.DEF, "Nz", 1)))
    ncoils = 2 # Include the coil dimension in FFT output during compilation.
    profiles = MRIFiles.Profile[]
    for z in 1:nz, y in 1:ny
        head = MRIFiles.AcquisitionHeader(number_of_samples=nx, active_channels=ncoils,
            available_channels=ncoils, center_sample=nx÷2,
            read_dir=(1f0,0f0,0f0), phase_dir=(0f0,1f0,0f0), slice_dir=(0f0,0f0,1f0),
            idx=MRIFiles.EncodingCounters(kspace_encode_step_1=y-1, kspace_encode_step_2=z-1))
        push!(profiles, MRIFiles.Profile(head, zeros(Float32,0,nx), zeros(ComplexF32,nx,ncoils)))
    end
    fov = 1000 .* seq.DEF["FOV"]
    metadata = Dict{String,Any}("trajectory"=>"cartesian", "encodedSize"=>[nx,ny,nz],
        "reconSize"=>[nx,ny,nz], "encodedFOV"=>fov, "reconFOV"=>fov)
    raw = MRIFiles.RawAcquisitionData(metadata, profiles)
    mktempdir() do directory
        MRIFiles.save(MRIFiles.ISMRMRDFile(joinpath(directory,"input.h5")), raw)
        write(joinpath(directory,"metadata.xml"), MRIFiles.GeneralParametersToXML(deepcopy(metadata)))
        params = merge(defaults, Dict("sequence"=>filename))
        request = Dict("params"=>params, "config"=>Dict("parameters"=>params),
            "waveforms"=>[], "extra_messages"=>[],
            "events"=>[Dict("kind"=>"acquisition", "index"=>i) for i in eachindex(profiles)])
        open(io->JSON.print(io,request), joinpath(directory,"request.json"), "w")
        input = OpenReconRuntime.load_input(directory)
        results = OpenReconRuntime.reconstruct(input.raw; input.params, input.context)
        OpenReconRuntime.save_results(directory, results)
    end
end
