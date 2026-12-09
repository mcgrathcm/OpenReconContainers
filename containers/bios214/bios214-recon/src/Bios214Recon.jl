module Bios214Recon

using KomaMRIFiles: MRIFiles
using NPZ
include("../recon.jl")

load_raw(path) = MRIFiles.RawAcquisitionData(MRIFiles.ISMRMRDFile(path))

function save_results(path, results)
    output=Dict{String,Any}("count"=>length(results))
    for (i,result) in enumerate(results)
        output["image_$i"]=result.image
        output["fov_mm_$i"]=collect(result.fov_mm)
        output["reference_$i"]=result.reference
        output["description_$i"]=collect(codeunits(get(result,:description,"")))
        output["image_type_$i"]=get(result,:image_type,1)
        output["fixed_scale_$i"]=get(result,:fixed_scale,false)
    end
    npzwrite(path,output)
end

end
