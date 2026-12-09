using PackageCompiler
create_sysimage([:OpenReconRuntime, :BartIO]; project=@__DIR__,
    sysimage_path=joinpath(@__DIR__, "recon.so"), cpu_target="generic",
    include_transitive_dependencies=false,
    precompile_execution_file=joinpath(@__DIR__, "precompile.jl"))
