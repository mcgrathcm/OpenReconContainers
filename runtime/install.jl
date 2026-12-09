using Pkg
Pkg.instantiate()
# Keep dependency caches in a layer independent of recon.jl and UI settings.
Pkg.precompile(collect(keys(Pkg.project().dependencies)))
using BartIO
BartIO.bart(0, "version")
