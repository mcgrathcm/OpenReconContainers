# Run in the template project; no Docker, sysimage compilation or simulation.
using Test

@testset "Editable reconstruction loading" begin
    mktempdir() do directory
        mkpath(joinpath(directory, "src"))
        mkpath(joinpath(directory, "assets"))
        source = joinpath(directory, "src", "OpenReconRuntime.jl")
        cp(joinpath(@__DIR__, "..", "src", "OpenReconRuntime.jl"), source)
        reconstruction = joinpath(directory, "recon.jl")
        asset = joinpath(directory, "assets", "value.txt")
        context = (; assets_dir=dirname(asset))
        write(asset, "2")
        # Loading the stable module must succeed with no recon.jl present.
        first_worker = Module(:FirstWorker)
        Base.include(first_worker, source)
        Base.invokelatest() do
            first_runtime = first_worker.OpenReconRuntime
            @test !first_runtime.reconstruction_loaded[]
            @test !isdefined(first_runtime.Reconstruction, :recon)
            write(reconstruction, """
                recon(raw; params, context) = [(;
                    image=fill(params["gain"] * parse(Float32, read(joinpath(context.assets_dir, "value.txt"), String)), 2, 3),
                    fov_mm=(30.0, 20.0, 1.0))]
                """)
            result = only(first_runtime.reconstruct(nothing; params=Dict("gain"=>3), context))
            @test all(==(6), result.image)
            @test first_runtime.reconstruction_loaded[]
            # UI values and sequence/asset contents are consumed at call time.
            write(asset, "4")
            result = only(first_runtime.reconstruct(nothing; params=Dict("gain"=>5), context))
            @test all(==(20), result.image)
        end
        write(reconstruction, """
            recon(raw; params, context) = [(; image=fill(7f0, 2, 3), fov_mm=(30.0,20.0,1.0))]
            """)
        # A new worker sees edited source rather than a baked reconstruction.
        next_worker = Module(:NextWorker)
        Base.include(next_worker, source)
        Base.invokelatest() do
            result = only(next_worker.OpenReconRuntime.reconstruct(nothing; params=Dict(), context))
            @test all(==(7), result.image)
        end
    end
end
