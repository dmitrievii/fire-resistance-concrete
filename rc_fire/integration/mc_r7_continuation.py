"""MC-R7 continuation witness; accepts indefinite Newton TRIAL tangents.

Numerical continuation in displacement only, not irreversible constitutive
history. A converged unstable equilibrium is diagnostic, not physical collapse.
"""
import numpy as np
from rc_fire.member.coupled import _beam_assembly,_boundary_matrix,EndSupport
from rc_fire.member.sp2026_global_stability import (check_global_equilibrium_tangent,STABLE)
from rc_fire.member.uls import _node_curvature
from rc_fire.mechanics.tkp_thermomechanical_fibres import TKPBeamSectionLaw
from rc_fire.integration import mc_r7_dual_route as mc7

def solve_seeded(z,N,law,*,q,imperfection,seed=None,max_iterations=40):
    n=len(z);support=EndSupport("pinned");nodal=np.zeros(4*n)
    fixed,springs=_boundary_matrix(support,support,n)
    free=np.array([i for i in range(4*n) if i not in fixed],dtype=int)
    d=np.zeros(4*n) if seed is None else np.asarray(seed,dtype=float).copy()
    if d.shape!=(4*n,) or not np.all(np.isfinite(d)):raise ValueError("compatible finite displacement seed")
    for i,v in fixed.items():d[i]=v
    def state(x):
        fi,K,G,F,stations=_beam_assembly(z,N,lambda i,j:law,x,imperfection,q,nodal)
        res=fi-N*G@(x+imperfection)+springs*x-F
        T=(K-N*G+np.diag(springs))[np.ix_(free,free)]
        r=res[free];scale=max(1.,np.linalg.norm(F[free]),np.linalg.norm(fi[free]))
        return r,T,float(np.linalg.norm(r)/scale),stations
    nonpositive_trials=0
    for it in range(max_iterations):
        try:r,T,error,stations=state(d)
        except (ValueError,ArithmeticError,np.linalg.LinAlgError) as exc:
            return {"status":"UNRESOLVED_SECTION_TRIAL","reason":str(exc)}
        eig=float(np.linalg.eigvalsh((T+T.T)/2)[0])
        if eig<=0:nonpositive_trials+=1
        if error<1e-7:
            g=check_global_equilibrium_tangent(z,N,lambda i,j:law,left=support,right=support,
                distributed_load_kNpm=q,nodal_forces=nodal,initial_imperfection=imperfection,
                displacements=d)
            result={"w_x_m":d[:2*n:2].tolist(),"theta_x_rad":d[1:2*n:2].tolist(),
                    "w_y_m":d[2*n::2].tolist(),"theta_y_rad":d[2*n+1::2].tolist()}
            ratios=[v["critical_mechanical_strain_ratio"] for v in stations]
            try:
                for i in range(n):
                    for side in ("left","right"):
                        if side=="left" and i==0 or side=="right" and i==n-1:continue
                        _,_,meta=law.evaluate(_node_curvature(result,z,i,side),N)
                        ratios.append(meta["critical_mechanical_strain_ratio"])
            except (ValueError,ArithmeticError,np.linalg.LinAlgError) as exc:
                return {"status":"UNRESOLVED_ENDPOINT","reason":str(exc),"stability":g["status"]}
            ratio=max(ratios)
            return {"status":mc7.WITHIN if g["status"]==STABLE and ratio<=1 else mc7.UNKNOWN,
                    "stability":g["status"],"ratio":ratio,"equilibrium_residual":error,
                    "global_tangent_min":g.get("smallest_global_tangent_eigenvalue"),
                    "relative_tangent_min":g.get("smallest_relative_global_tangent_eigenvalue"),
                    "wx_mm":1000*(d+imperfection)[n//2*2],
                    "wy_mm":1000*(d+imperfection)[2*n+n//2*2],
                    "iterations":it,"nonpositive_newton_trials":nonpositive_trials,
                    "d":d.tolist()}
        try:step=np.linalg.solve(T,-r)
        except np.linalg.LinAlgError:return {"status":"UNRESOLVED_SINGULAR_TRIAL"}
        found=False
        for fac in (1.,.5,.25,.125,.0625,.03125,.015625,.0078125):
            trial=d.copy();trial[free]+=fac*step
            try:_,_,err,_=state(trial)
            except (ValueError,ArithmeticError,np.linalg.LinAlgError):continue
            if err<error*(1-1e-6):d=trial;found=True;break
        if not found:return {"status":"UNRESOLVED_NEWTON_LINE_SEARCH","relative_residual":error,
                              "trial_tangent_min":eig,"nonpositive_newton_trials":nonpositive_trials}
    return {"status":"UNRESOLVED_ITERATION_LIMIT"}

def history(column,heat,*,times,grid,route,ductility,actions,nodes=5,imperfection_mm=10.):
    if not times or times[0]!=0 or any(b<=a for a,b in zip(times,times[1:])):
        raise ValueError("ordered observations starting at zero")
    import copy
    L=float(column["length_m"]);N,Mx,My=actions;n=nodes;z=np.linspace(0,L,n)
    q=np.tile(np.array([Mx,My])*8/L**2,(n,1));imper=np.zeros(4*n)
    imper[2*n::2]=imperfection_mm/1000*np.sin(np.pi*z/L)
    imper[2*n+1::2]=imperfection_mm/1000*np.pi/L*np.cos(np.pi*z/L)
    seed=None;rows=[];first=None
    for t in times:
        c=copy.deepcopy(column);c["fire_minutes"]=t
        s=mc7.NetTKP(c,mc7.snapshot(heat,t),grid,route,ductility)
        if N>s.axial_upper+1e-6:
            result={"status":mc7.OVER}
        else:
            result=solve_seeded(z,N,TKPBeamSectionLaw(s),q=q,imperfection=imper,seed=seed)
        result["t"]=t;result["axial_upper_kN"]=s.axial_upper
        result["seed_from_previous_stable_sample"]=seed is not None
        if result["status"]==mc7.WITHIN:
            seed=result.pop("d")
        else:
            result.pop("d",None)
            if first is None:first=t
            # Rejected trial does not replace last stable displacement.
        rows.append(result)
    return {"rows":rows,"first_nonwithin":first,
        "last_within_before_first_nonwithin":max((r["t"] for r in rows if r["status"]==mc7.WITHIN and (first is None or r["t"]<first)),default=None),
        "constitutive_history_qualified":False,"actual_U_t":None,"actual_t_R_minutes":None,"normative_claim":False}
