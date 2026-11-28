"""MC-R7 separate TKP advanced route. Numerical witnesses, not certification."""
import copy
import math
import numpy as np
from rc_fire.thermal.tkp_heat import (solve_tkp_2d_heat, select_tkp_snapshot,
    sample_tkp_temperature, reference_annex_a_boundary, standard_fire_gas_temperature)
from rc_fire.materials.tkp_en1992_fire import (concrete_parameters,
    reinforcement_parameters, reinforcement_stress, concrete_free_thermal_strain,
    GAMMA_M_FI)
from rc_fire.mechanics.tkp_thermomechanical_fibres import prepare_tkp_fibres,TKPBeamSectionLaw
from rc_fire.mechanics.sp_prod1_geometry import circle_rectangle_area
from rc_fire.member.coupled import solve_coupled_beam,EndSupport
from rc_fire.member.sp2026_global_stability import inspect_solved_member_global_stability,STABLE
from rc_fire.member.uls import _node_curvature
from rc_fire.integration import sp_prod1_engineering as direct

TKP="TKP_EN1992_1_2_2009_ADVANCED"
SP="DIRECT_SP2026"
WITHIN="SAMPLED_STABLE_MEMBER_WITNESS"
OVER="DISCRETE_AXIAL_STRENGTH_UPPER_BOUND_EXCEEDED"
UNKNOWN="UNRESOLVED"

def prepare_heat(column, *, times, grid, dt, moisture):
    if any(type(t) is not int or t<0 for t in times) or not times or max(times)<=0:
        raise ValueError("explicit nonnegative whole-minute observations")
    if len(set(times))!=len(times) or list(times)!=sorted(times):
        raise ValueError("ordered unique time observations")
    c=copy.deepcopy(column);c["fire_minutes"]=max(times)
    return solve_tkp_2d_heat(c,boundary=reference_annex_a_boundary(moisture_mass_pct=moisture),
         cell_count_x=grid,cell_count_y=grid,max_step_minutes=dt,sample_times_minutes=[t for t in times if t>0])

def snapshot(heat,t):
    if heat.get("thermal_method")!="TKP_4.3.2_FVM":
        raise ValueError("TKP heat source only")
    if t!=0:return select_tkp_snapshot(heat,t)
    g=heat["grid"];nx,ny=g["nx"],g["ny"]
    return {**heat,"fire_minutes":0.,"snapshot":{"time_minutes":0.,
         "boundary_max_C":20.,"grid_temperature_C":[[20.]*nx for _ in range(ny)],
         "surface_temperature_C":{k:[20.]*(ny if k in ("left","right") else nx)
             for k in ("left","right","top","bottom")}}}

class NetTKP:
    """Net area quadrature; same TKP material law, with extra boundary checks."""
    def __init__(self,column,field,grid,route,ductility):
        if field.get("thermal_method")!="TKP_4.3.2_FVM":
            raise ValueError("no mixed thermal/material route")
        p=prepare_tkp_fibres(column,field,grid=grid,production_route=route,
                              ductility_class=ductility,high_temperature_tail="reject")
        self.p=p
        A=p.area.copy();dx=p.b_m/grid;dy=p.h_m/grid
        bars=column["bars"]
        for i,v in enumerate(bars):
            x,y,r=v["x_mm"]/1000,v["y_mm"]/1000,v["diameter_mm"]/2000
            for other in bars[:i]:
                if math.hypot(x-other["x_mm"]/1000,y-other["y_mm"]/1000)<r+other["diameter_mm"]/2000-1e-12:
                    raise ValueError("overlapping bars")
            holes=np.array([circle_rectangle_area(x,y,r,xx-dx/2,xx+dx/2,yy-dy/2,yy+dy/2)
                            for xx,yy in zip(p.x,p.y)])
            if abs(holes.sum()-math.pi*r*r)>1e-10:raise ValueError("bar hole area mismatch")
            A-=holes
        if min(A)<-1e-12:raise ValueError("negative net concrete area")
        self.area=np.maximum(A,0.)
        if abs(self.area.sum()+p.bar_area.sum()-p.b_m*p.h_m)>1e-10:raise ValueError("net area mismatch")
        self.C=np.stack((np.ones(len(A)),p.v,p.u),axis=1)
        self.B=np.stack((np.ones(len(p.bar_area)),p.bar_v,p.bar_u),axis=1)
        self.scale=np.array([1.,p.h_m/2,p.b_m/2])
        cp=[concrete_parameters(float(T),aggregate=p.aggregate) for T in p.theta_c]
        if any(not v.full_stress_strain_defined for v in cp):raise ValueError("concrete curve gap")
        self.fc=np.array([p.fck_MPa*v.k_c/GAMMA_M_FI for v in cp])
        self.ep=np.array([v.eps_c1 for v in cp]);self.eu=np.array([v.eps_cu1 for v in cp])
        self.steel=[reinforcement_parameters(float(T),fyk_MPa=p.fyk_MPa,Es_MPa=p.Es_MPa,
            production_route=route,ductility_class=ductility) for T in p.theta_s]
        # All perimeter nodes of both fibre and heat grids; corner is a
        # disclosed thermal interpolation, not a separately resolved flux.
        gx=field["grid"];xs=sorted(set(np.linspace(0,p.b_m,grid+1).tolist()+[(i+.5)*gx["dx_mm"]/1000 for i in range(gx["nx"])]))
        ys=sorted(set(np.linspace(0,p.h_m,grid+1).tolist()+[(i+.5)*gx["dy_mm"]/1000 for i in range(gx["ny"])]))
        points=list({(x,y) for x in xs for y in (0.,p.h_m)}|{(x,y) for x in (0.,p.b_m) for y in ys})
        T=[sample_tkp_temperature(field,min(p.b_m*1000,max(0.,x*1000)),min(p.h_m*1000,max(0.,y*1000))) for x,y in points]
        self.D=np.array([[1.,2*y/p.h_m-1,2*x/p.b_m-1] for x,y in points])
        self.thb=np.array([concrete_free_thermal_strain(v,aggregate=p.aggregate) for v in T])
        self.eub=np.array([concrete_parameters(v,aggregate=p.aggregate).eps_cu1 for v in T])
        if not np.all(np.isfinite(self.eub)):raise ValueError("unresolved boundary strain")
        self.axial_upper=float(1000*(self.area@self.fc+p.bar_area@np.array([v.f_sy_MPa for v in self.steel])))
    def __getattr__(self,key):
        return getattr(self.p,key)
    def force_and_tangent(self,q,*,include_maps=False):
        p=self.p;q=np.asarray(q,dtype=float)
        ec=self.C@q+p.eps_th_c;es=self.B@q+p.eps_th_s
        z=np.maximum(ec,0)/self.ep
        den=2+z**3
        asc=(ec>0)&(ec<=self.ep)
        desc=(ec>self.ep)&(ec<self.eu)
        sc=np.where(asc,3*self.fc*z/den,np.where(desc,self.fc*(self.eu-ec)/(self.eu-self.ep),0.))
        dc=np.where(asc,3*self.fc/self.ep*(2-2*z**3)/den**2,np.where(desc,-self.fc/(self.eu-self.ep),0.))
        steel=[reinforcement_stress(float(e),float(T),fyk_MPa=p.fyk_MPa,Es_MPa=p.Es_MPa,
              production_route=p.production_route,ductility_class=p.ductility_class) for e,T in zip(es,p.theta_s)]
        ss,ds=np.asarray(steel).T
        F=(self.C.T@(1000*self.area*sc)+self.B.T@(1000*p.bar_area*ss))*self.scale
        J=((self.C.T*(1000*self.area*dc))@self.C+(self.B.T*(1000*p.bar_area*ds))@self.B)*self.scale[:,None]
        rc=float(max(0.,np.max(ec[self.area>0]/self.eu[self.area>0])))
        rb=float(max(0.,np.max((self.D@q+self.thb)/self.eub)))
        rs=float(np.max(abs(es)/np.array([v.eps_su for v in self.steel])))
        ratio=max(rc,rb,rs)
        return F,J,{"critical_mechanical_strain_ratio":ratio,
            "strain_limits_satisfied":bool(ratio<=1.),"model_only_strain_limits_satisfied":bool(ratio<=1.),
            "max_concrete_mechanical_compression":float(max(0.,max(ec),max(self.D@q+self.thb))),
            "max_steel_mechanical_strain_abs":float(max(abs(es))),
            "boundary_above_full_concrete_curve":False,"boundary_ratio":rb,"concrete_ratio":rc,
            "steel_ratio":rs,"normative_claim":False}

def member_at(section,*,length,N,Mx,My,nodes,imperfection_mm,factor=1.):
    """Explicit synthetic pin-ended UDL case, NOT a reconstruction of K18."""
    if not all(math.isfinite(float(x)) for x in (length,N,Mx,My,imperfection_mm,factor)) or min(length,N,factor)<=0 or imperfection_mm<0:
        raise ValueError("finite positive benchmark actions and geometry")
    if type(nodes) is not int or nodes<3 or nodes%2!=1:raise ValueError("odd node count >=3")
    n=nodes;z=np.linspace(0,length,n);N=N*factor
    out={"factor":factor,"N_kN":N,"axial_upper_kN":section.axial_upper,"status":UNKNOWN,
         "actual_U_t":None,"actual_t_R_minutes":None,"normative_claim":False}
    if N>section.axial_upper+1e-6:return {**out,"status":OVER}
    q=np.tile(np.array([Mx,My])*8/length**2*factor,(n,1))
    imper=np.zeros(4*n)
    # Documented initial sine bow in y (weak axis for synthetic benchmark).
    imper[2*n::2]=imperfection_mm/1000*np.sin(np.pi*z/length)
    imper[2*n+1::2]=imperfection_mm/1000*np.pi/length*np.cos(np.pi*z/length)
    zero=np.zeros(4*n);support=EndSupport("pinned")
    law=TKPBeamSectionLaw(section)
    try:
        r=solve_coupled_beam(z,N,law_at_gauss=lambda i,j:law,left=support,right=support,
            distributed_load_kNpm=q,nodal_forces=zero,initial_imperfection=imper)
        if r["status"] not in ("evaluated_diagnostic","strain_limits_exceeded_diagnostic"):
            return {**out,"solver_status":r["status"],"reason":r.get("reason")}
        stability=inspect_solved_member_global_stability(r,z,N,lambda i,j:law,left=support,right=support,
            distributed_load_kNpm=q,nodal_forces=zero,initial_imperfection=imper)
        gauss=max(v["critical_mechanical_strain_ratio"] for v in r["integration_stations"])
        endpoints=[]
        for i in range(n):
            for side in ("left","right"):
                if (side=="left" and i==0) or (side=="right" and i==n-1):continue
                _,_,m=law.evaluate(_node_curvature(r,z,i,side),N)
                endpoints.append(m["critical_mechanical_strain_ratio"])
        ratio=max(gauss,max(endpoints))
        return {**out,"status":WITHIN if stability["status"]==STABLE and ratio<=1 else UNKNOWN,
              "solver_status":r["status"],"stability":stability["status"],"ratio":ratio,
              "gauss_ratio":gauss,"endpoint_ratio":max(endpoints),
              "equilibrium_residual":r["relative_equilibrium_residual"],
              "wx_mm":1000*r["total_w_x_m"][n//2],"wy_mm":1000*r["total_w_y_m"][n//2],
              "global_tangent_min":stability.get("smallest_global_tangent_eigenvalue")}
    except (ValueError,ArithmeticError,np.linalg.LinAlgError) as exc:return {**out,"reason":str(exc)}

def evaluate(column,heat,t,*,grid,route,ductility,actions,nodes=5,imperfection_mm=10.,factors=(1.,)):
    c=copy.deepcopy(column);c["fire_minutes"]=t
    field=snapshot(heat,t)
    s=NetTKP(c,field,grid,route,ductility)
    factors=tuple(float(v) for v in factors)
    if not factors or min(factors)<=0 or any(b<=a for a,b in zip(factors,factors[1:])):raise ValueError("ordered positive factors")
    rows=[member_at(s,length=c["length_m"],N=actions[0],Mx=actions[1],My=actions[2],
                    nodes=nodes,imperfection_mm=imperfection_mm,factor=f) for f in factors]
    N=actions[0];upper=s.axial_upper/N
    # Stable points are observed equilibrium witnesses, not connected-path
    # lower bounds or proof of chronological survival.
    return {"t":t,"route":TKP,"grid":grid,"nodes":nodes,"rows":rows,
        "max_observed_stable_factor":max((r["factor"] for r in rows if r["status"]==WITHIN),default=None),
        "axial_only_factor_upper":upper,"utilization_lower_bound_axial_only":1/upper,
        "concrete_area_m2":float(s.area.sum()),"boundary_C":s.boundary_max_C,
        "gas_C":standard_fire_gas_temperature(t),"bars_C":s.theta_s.tolist(),
        "center_C":sample_tkp_temperature(field,c["b_mm"]/2,c["h_mm"]/2),
        "actual_U_t":None,"actual_t_R_minutes":None,"normative_claim":False,
        "history_law_qualified":False,"benchmark":"PIN_PIN_UDL_EXPLICIT_SINE_BOW"}

def summarize(rows,required_minutes):
    if not rows or rows[0]["t"]!=0 or any(b["t"]<=a["t"] for a,b in zip(rows,rows[1:])):
        raise ValueError("chronological history beginning at zero")
    statuses=[]
    for r in rows:
        a=[v for v in r["rows"] if v["factor"]==1.]
        if len(a)!=1:raise ValueError("one applied action per time")
        statuses.append((r["t"],a[0]["status"]))
    first=next(({"t":t,"status":s} for t,s in statuses if s!=WITHIN),None)
    upper=next((t for t,s in statuses if s==OVER),None)
    return {"required_minutes":required_minutes,"samples":statuses,"first_nonwithin":first,
        "first_proven_discrete_axial_overload_sample":upper,
        "required_sample":next((s for t,s in statuses if t==required_minutes),None),
        "all_samples_within_to_required":any(t==required_minutes for t,s in statuses) and all(s==WITHIN for t,s in statuses if t<=required_minutes),
        "whole_minute_coverage":all(b[0]-a[0]==1 for a,b in zip(statuses,statuses[1:])),
        "actual_t_R_minutes":None,"actual_U_t":None,"normative_claim":False}

def select_route(column,*,route,t,options):
    """Explicit choice; no fallback or shared temperature field."""
    if route==SP:
        if "heat" in options:raise ValueError("direct SP rejects external TKP field")
        return {"route":SP,"result":direct.assess(column,t,**options),"fallback":False}
    if route==TKP:
        opts=dict(options);heat=opts.pop("heat")
        return {"route":TKP,"result":evaluate(column,heat,t,**opts),"fallback":False}
    raise ValueError("explicit recognized normative route required")
