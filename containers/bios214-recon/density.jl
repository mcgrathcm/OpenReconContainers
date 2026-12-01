using LinearAlgebra, Random
import DelaunayTriangulation as DT

"""2D Voronoi areas clipped to the sampled convex hull, shared among repeated points."""
function voronoi_weights(trajectory)
    @assert maximum(abs,trajectory[3,:,:])<1e-6
    k=reshape(Float64.(real.(trajectory[1:2,:,:])),2,:)
    groups=Dict{Tuple{Float64,Float64},Int}()
    points=Tuple{Float64,Float64}[]
    counts=Int[]
    mapping=Int[]
    for j in axes(k,2)
        key=(round(k[1,j];digits=5),round(k[2,j];digits=5))
        i=get(groups,key,0)
        if i==0
            push!(points,(k[1,j],k[2,j]))
            push!(counts,0)
            i=length(points)
            groups[key]=i
        end
        counts[i]+=1
        push!(mapping,i)
    end
    rng=MersenneTwister(20261126)
    tri=DT.triangulate(points;rng)
    cells=DT.voronoi(tri;clip=true,rng)
    areas=[DT.get_area(cells,i) for i in eachindex(points)]
    @assert all(isfinite,areas) && minimum(areas)>0
    weights=areas[mapping]./counts[mapping]
    @assert isapprox(sum(weights),DT.get_area(tri);rtol=1e-5)
    return reshape(Float32.(weights),1,size(trajectory,2),size(trajectory,3))
end

"""Set the global DCF scale so a unit point's weighted-adjoint response peaks at one."""
function normalize_density(trajectory,weights,matrix)
    nx,ny=matrix
    point=zeros(ComplexF32,nx,ny)
    point[nx÷2+1,ny÷2+1]=1
    samples=BartIO.bart(1,"nufft",trajectory,point)
    psf=reshape(BartIO.bart(1,"nufft -a -x$nx:$ny:1",trajectory,samples.*weights),nx,ny)
    gain=real(psf[nx÷2+1,ny÷2+1])
    @assert gain>0
    return weights./gain
end
