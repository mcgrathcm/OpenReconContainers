module OpenReconRuntime

using JSON, NPZ
using KomaMRIFiles: MRIFiles

const ROOT = normpath(joinpath(@__DIR__, ".."))

module Reconstruction end
const reconstruction_loaded = Ref(false)

function load_reconstruction()
    if !reconstruction_loaded[]
        Base.include(Reconstruction, joinpath(ROOT, "recon.jl"))
        reconstruction_loaded[] = true
    end
    return nothing
end

load_raw(path) = MRIFiles.RawAcquisitionData(MRIFiles.ISMRMRDFile(path))

function load_input(directory)
    request = JSON.parsefile(joinpath(directory, "request.json"))
    has_arrays = !isempty(request["waveforms"]) || any(item -> haskey(item, "data_key"), request["extra_messages"])
    arrays = has_arrays ? npzread(joinpath(directory, "supplementary.npz")) : Dict{String,Any}()
    waveforms = [(; header=item["header"], data=arrays[item["data_key"]]) for item in request["waveforms"]]
    extras = [haskey(item, "data_key") ? merge(item, Dict("data" => arrays[item["data_key"]])) : item
        for item in request["extra_messages"]]
    raw_file = joinpath(directory, "input.h5")
    context = (; metadata_xml=read(joinpath(directory, "metadata.xml"), String),
        waveforms, extra_messages=extras, events=request["events"],
        config=request["config"], raw_file, assets_dir=joinpath(ROOT, "assets"))
    return (; raw=load_raw(raw_file), params=request["params"], context)
end

function reconstruct(raw; params, context)
    load_reconstruction()
    return Base.invokelatest() do
        Reconstruction.recon(raw; params, context)
    end
end

function save_results(directory, results)
    isempty(results) && throw(ArgumentError("Return at least one image record"))
    arrays = Dict{String,Any}()
    records = Dict{String,Any}[]
    for (i, result) in enumerate(results)
        image = result.image
        ndims(image) in (2, 3) && !isempty(image) && eltype(image) <: Real ||
            throw(ArgumentError("image must be a nonempty real 2D or 3D array"))
        values = Float32.(image)
        all(isfinite, values) || throw(ArgumentError("image must be finite after Float32 conversion"))
        key = "image_$i"
        arrays[key] = values
        record = Dict{String,Any}("data_key" => key)
        for name in keys(result)
            name == :image && continue
            record[string(name)] = getproperty(result, name)
        end
        push!(records, record)
    end
    npzwrite(joinpath(directory, "output.npz"), arrays)
    open(io -> JSON.print(io, records), joinpath(directory, "output.json"), "w")
end

function log_timing(stage, started; details="")
    seconds = round((time_ns() - started) / 1e9; digits=3)
    println("OPENRECON_TIMING $stage seconds=$seconds $details")
    flush(stdout)
end

end
