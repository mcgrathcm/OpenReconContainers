# Train on the same MRD read -> selected recon -> image serialization path used
# on the scanner. Real methods require representative MRD input in methods.toml.
using Bios214MultiRecon
using KomaMRIBase
using KomaMRIFiles: MRIFiles
using BartIO

function precompile_reconstructions()
    BartIO.bart(0, "version")
    mktempdir() do directory
        for method in Bios214MultiRecon.METHODS
            id = method["id"]
            if haskey(method, "warmup")
                # prepare.py stages this build-only copy; the host file is retained.
                source = joinpath(@__DIR__, "warmup", "$id.h5")
                isfile(source) || error("Missing staged warm-up data for $id")
            elseif get(method, "placeholder", false)
                profile = MRIFiles.Profile(
                    MRIFiles.AcquisitionHeader(number_of_samples=1, active_channels=1,
                        available_channels=1), zeros(Float32,0,1), zeros(ComplexF32,1,1))
                params = Dict{String,Any}("trajectory"=>"cartesian",
                    "encodedSize"=>[128,128,1], "reconSize"=>[128,128,1],
                    "encodedFOV"=>[256.0,256.0,10.0], "reconFOV"=>[256.0,256.0,10.0])
                source = joinpath(directory, "$id.h5")
                MRIFiles.save(MRIFiles.ISMRMRDFile(source), MRIFiles.RawAcquisitionData(params,[profile]))
            else
                error("Add representative MRD warm-up data for $id before building")
            end
            started = time_ns()
            raw = Bios214MultiRecon.load_raw(source)
            xml = MRIFiles.GeneralParametersToXML(deepcopy(raw.params))
            for threshold in (10.0, 40.0)
                results = Bios214MultiRecon.reconstruct(raw, id;
                    metadata_xml=xml, coil_threshold_percent=threshold)
                Bios214MultiRecon.save_results(joinpath(directory,"$id.npz"), results)
            end
            Bios214MultiRecon.log_timing("sysimage warm-up complete", started; details="method=$id")
        end
    end
end

precompile_reconstructions()
