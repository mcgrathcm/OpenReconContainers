# Keep the compiled reconstruction loaded across all slice jobs in a connection.
using OpenReconRuntime
OpenReconRuntime.load_reconstruction()
println("OPENRECON_WORKER_READY")
flush(stdout)
for directory in eachline(stdin)
    started = time_ns()
    input = OpenReconRuntime.load_input(directory)
    results = OpenReconRuntime.reconstruct(input.raw; input.params, input.context)
    OpenReconRuntime.save_results(directory, results)
    OpenReconRuntime.log_timing("frame complete", started; details="acquisitions=$(length(input.raw.profiles))")
    println("OPENRECON_FRAME_DONE")
    flush(stdout)
end
