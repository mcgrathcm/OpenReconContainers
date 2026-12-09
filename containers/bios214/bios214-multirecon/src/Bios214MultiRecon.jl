module Bios214MultiRecon

using KomaMRIFiles: MRIFiles
using NPZ, TOML

const ROOT = normpath(joinpath(@__DIR__, ".."))
Base.include_dependency(joinpath(ROOT, "methods.toml"))
const REGISTRY = TOML.parsefile(joinpath(ROOT, "methods.toml"))
const METHODS = REGISTRY["methods"]
const RECONS = Dict{String,Module}()

# Include each reconstruction script in its own package submodule. These definitions
# become part of the sysimage; the scanner package must be rebuilt after edits.
for method in METHODS
    name = Symbol("Method_", method["id"])
    @eval module $name end
    implementation = getfield(@__MODULE__, name)
    Base.include(implementation, joinpath(ROOT, "methods", method["id"], "recon.jl"))
    RECONS[method["id"]] = implementation
end

function reconstruct(raw, method; metadata_xml="", coil_threshold_percent=10)
    haskey(RECONS, method) || throw(ArgumentError("Unknown reconstruction method: $method"))
    1 <= coil_threshold_percent <= 99 || throw(ArgumentError("Coil threshold must be between 1 and 99 percent."))
    results = getfield(RECONS[method], :recon)(raw; metadata_xml, coil_threshold_percent)
    if method != "coil_inspect"
        length(results) == 2 || error("$method must return SOS then PICS (two images)")
    end
    return results
end

load_raw(path) = MRIFiles.RawAcquisitionData(MRIFiles.ISMRMRDFile(path))

function save_results(path, results)
    output = Dict{String,Any}("count"=>length(results))
    for (i, result) in enumerate(results)
        output["image_$i"] = result.image
        output["fov_mm_$i"] = collect(result.fov_mm)
        output["reference_$i"] = result.reference
        output["description_$i"] = collect(codeunits(get(result, :description, "")))
        output["image_type_$i"] = get(result, :image_type, 1)
        output["fixed_scale_$i"] = get(result, :fixed_scale, false)
    end
    npzwrite(path, output)
end

function log_timing(stage, started; details="")
    seconds = round((time_ns()-started)/1e9; digits=3)
    println("OPENRECON_TIMING $stage seconds=$seconds $details")
    flush(stdout)
end

end
