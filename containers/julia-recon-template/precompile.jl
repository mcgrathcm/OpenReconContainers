# One tiny synthetic workload. Replace deliberately if your recon needs real input.
using OpenReconRuntime, JSON, NPZ, BartIO
using KomaMRIFiles: MRIFiles

mktempdir() do directory
    head = MRIFiles.AcquisitionHeader(number_of_samples=8, active_channels=1, available_channels=1,
        read_dir=(1f0, 0f0, 0f0), phase_dir=(0f0, 1f0, 0f0), slice_dir=(0f0, 0f0, 1f0))
    profile = MRIFiles.Profile(head, zeros(Float32, 0, 8), zeros(ComplexF32, 8, 1))
    metadata = Dict{String,Any}("trajectory"=>"cartesian", "encodedSize"=>[8,1,1], "reconSize"=>[8,1,1],
        "encodedFOV"=>[256.0,256.0,8.0], "reconFOV"=>[256.0,256.0,8.0])
    raw = MRIFiles.RawAcquisitionData(metadata, [profile])
    MRIFiles.save(MRIFiles.ISMRMRDFile(joinpath(directory, "input.h5")), raw)
    write(joinpath(directory, "metadata.xml"), MRIFiles.GeneralParametersToXML(deepcopy(metadata)))
    defaults_path = joinpath(@__DIR__, "defaults.json")
    isfile(defaults_path) || (defaults_path = joinpath(@__DIR__, "generated", "defaults.json"))
    defaults = JSON.parsefile(defaults_path)
    request = Dict("params"=>defaults, "config"=>Dict("parameters"=>defaults),
        "waveforms"=>[Dict("header"=>Dict("channels"=>1), "data_key"=>"waveform_1")],
        "extra_messages"=>[Dict("kind"=>"text", "text"=>"Synthetic warm-up")],
        "events"=>[Dict("kind"=>"acquisition", "index"=>1)])
    open(io -> JSON.print(io, request), joinpath(directory, "request.json"), "w")
    npzwrite(joinpath(directory, "supplementary.npz"), Dict("waveform_1"=>zeros(UInt32, 4, 1)))
    input = OpenReconRuntime.load_input(directory)
    results = OpenReconRuntime.reconstruct(input.raw; input.params, input.context)
    OpenReconRuntime.save_results(directory, results)
    # Exercise 3D serialization without running another reconstruction.
    volume = (; image=zeros(Float32, 3, 4, 2), fov_mm=(40.0, 30.0, 20.0), reference=1,
        position_mm=(0.0,0.0,0.0), read_dir=(1.0,0.0,0.0), phase_dir=(0.0,1.0,0.0), slice_dir=(0.0,0.0,1.0))
    OpenReconRuntime.save_results(directory, [volume])
    BartIO.bart(1, "fft -i -u 3", zeros(ComplexF32, 4, 4))
end
