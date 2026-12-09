using PackageCompiler

create_sysimage([:Bios214MultiRecon, :BartIO, :DelaunayTriangulation];
    project=@__DIR__, sysimage_path=joinpath(@__DIR__,"recon.so"),
    include_transitive_dependencies=false, cpu_target="generic",
    precompile_execution_file=joinpath(@__DIR__,"precompile.jl"))
