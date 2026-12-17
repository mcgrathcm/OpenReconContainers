# Dependency-only workload: deliberately never reads recon.jl, UI defaults or assets.
using OpenReconRuntime, BartIO, FFTW, HDF5, JSON, KomaMRIBase, KomaMRIFiles, NPZ
using LinearAlgebra, SparseArrays, Statistics

x = zeros(ComplexF32, 8, 8)
FFTW.ifft(x)
BartIO.bart(1, "fft -i -u 3", x)
mean(abs2, x)
sparse(Matrix{Float32}(I, 4, 4)) * ones(Float32, 4)
JSON.parse(JSON.json(Dict("example"=>1)))
mktempdir() do directory
    path = joinpath(directory, "example.npz")
    NPZ.npzwrite(path, Dict("image"=>zeros(Float32, 4, 4)))
    NPZ.npzread(path)
    HDF5.h5open(joinpath(directory, "example.h5"), "w") do file
        file["image"] = zeros(Float32, 4, 4)
    end
end
@assert !OpenReconRuntime.reconstruction_loaded[]
