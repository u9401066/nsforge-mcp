# Fixed generic-input models, no eval of user expressions. Run with --startup-file=no.
using StructuralIdentifiability
using Logging, Random
pkgversion(StructuralIdentifiability) == v"0.6.1" || error("unreviewed solver")
length(ARGS) == 1 || error("select a forcing model")
mode = only(ARGS)
Random.seed!(42)
disable_logging(Logging.Info)

# States are compartment amounts. u is a known, sufficiently exciting function.
# In the unit-gain model states are divided by input mass scale.
if mode == "known_input"
    ode = @ODEmodel(
        x1'(t) = -(CL+Q)/Vc*x1(t) + Q/Vp*x2(t) + u(t),
        x2'(t) = Q/Vc*x1(t) - Q/Vp*x2(t),
        y(t) = x1(t)/Vc
    )
elseif mode == "unknown_input_scale"
    ode = @ODEmodel(
        x1'(t) = -(CL+Q)/Vc*x1(t) + Q/Vp*x2(t) + D*u(t),
        x2'(t) = Q/Vc*x1(t) - Q/Vp*x2(t),
        y(t) = x1(t)/Vc
    )
elseif mode == "unit_gain"
    ode = @ODEmodel(
        x1'(t) = -(CL+Q)/Vc*x1(t) + Q/Vp*x2(t) + u(t),
        x2'(t) = Q/Vc*x1(t) - Q/Vp*x2(t),
        y(t) = x1(t)
    )
else
    error("unsupported forcing model")
end
answer = assess_identifiability(ode, funcs_to_check=ode.parameters,
    prob_threshold=0.99, loglevel=Logging.Warn)
# Only fixed identifier names and classification symbols are interpolated.
pairs_json = sort(["\"$(k)\":\"$(v)\"" for (k,v) in answer])
println("""{"schema":"nsforge.pk-ode/v1","forcing":"$mode","runtime":"$VERSION","solver":"StructuralIdentifiability.jl 0.6.1","prob_threshold":0.99,"seed":42,"scope":"Generic known exciting waveform, generic initial states, single experiment","parameters":{$(join(pairs_json, ","))},"formal":"unchecked"}""")
