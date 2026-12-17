using PackageCompiler, TOML

mode = isempty(ARGS) ? "deployment" : only(ARGS)
mode in ("baseline", "deployment") || error("Expected baseline or deployment")
deps = TOML.parsefile(joinpath(@__DIR__, "Project.toml"))["deps"]
common = [:BartIO, :FFTW, :HDF5, :JSON, :KomaMRIBase, :KomaMRIFiles, :NPZ,
          :LinearAlgebra, :SparseArrays, :Statistics]
packages = [:OpenReconRuntime; filter(name -> haskey(deps, string(name)), common)]
workload = mode == "baseline" ? "precompile_baseline.jl" : "precompile.jl"
if mode == "deployment"
    # Load reconstruction before PackageCompiler applies its recorded precompile
    # statements. This file is modified only inside the deployment build image.
    path = joinpath(@__DIR__, "src", "OpenReconRuntime.jl")
    source = read(path, String)
    write(path, replace(source, r"\nend\s*$" => "\nload_reconstruction()\n\nend\n"))
end
create_sysimage(packages; project=@__DIR__,
    sysimage_path=joinpath(@__DIR__, "recon.so"), cpu_target="generic",
    include_transitive_dependencies=false,
    precompile_execution_file=joinpath(@__DIR__, workload))
