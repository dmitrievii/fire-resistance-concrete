"""MC-R5 independent section-constraint and stiffness diagnostics.

No strain-limit relaxation, irreversible damage law or production R claim.
The zero-eigenstrain variant is a counterfactual, never an admitted solution.
"""
import math
import copy
import numpy as np
from numpy.polynomial.legendre import leggauss
from rc_fire.integration import sp_prod1_engineering as prod
from rc_fire.mechanics.sp_prod1_bounded_section import Section, PASS, FAIL, UNKNOWN
from rc_fire.thermal.sp2026_annex_k_field import build_annex_k_snapshot, sample_annex_k_temperature
from rc_fire.thermal.normative import RectangularExposure, heating_depth_m, temperature_rectangle
from rc_fire.materials.normative import (resolve_materials, Reinforcement,
    FIRE_TEMP, CONCRETE_K, CONCRETE_BETA)
from rc_fire.materials.sp2026_fire import concrete_free_thermal_strain_sp, steel_at_sp_fire


def active_front(column, t, *, count=65, convention="clear"):
    """Sample exact 800 C active-side contour of K.10 in nonoverlap square.
    No extra temperature/strength cutoff. At 800 C concrete is still active.
    """
    if type(count) is not int or count<3: raise ValueError("front count >=3")
    f=build_annex_k_snapshot(column,t,bar_distance_convention=convention)
    co=f["annex_k_coefficients"]; b=float(column["b_mm"])/1000
    if abs(b-float(column["h_mm"])/1000)>1e-10 or len(f["exposed_faces"])!=4:
        raise ValueError("square four-sided comparator only")
    H=b/2; l=heating_depth_m(co["a_red_m2_h"],t)
    off=co["phi_1"]*math.sqrt(co["a_red_m2_h"])
    if l>H+off: raise ValueError("overlapping heat layers")
    if l<=off: return []
    q=(800.-20.)/1200
    p=lambda x:max(0.,1-(x+off)/l)**2
    p0=p(0.)
    if 2*p0-p0*p0<q: return []
    xlo=max(0.,l*(1-math.sqrt(q))-off)
    xhi=H if p0>=q else min(H,l*(1-math.sqrt(max(0.,(q-p0)/(1-p0))))-off)
    if xhi<xlo: return []
    points={}
    bars=column["bars"]
    for x in np.linspace(xlo,xhi,count):
        px=p(float(x))
        py=(q-px)/(1-px)
        if not -1e-10<=py<=1+1e-10: continue
        y=l*(1-math.sqrt(max(0.,min(1.,py))))-off
        if not -1e-10<=y<=H+1e-10: continue
        y=max(0.,min(H,y))
        for xx,yy in ((x,y),(y,x)):
            for a in (xx,b-xx):
                for z in (yy,b-yy):
                    a_mm,z_mm=1000*a,1000*z
                    if any(math.hypot(a_mm-v["x_mm"],z_mm-v["y_mm"])<
                           v["diameter_mm"]/2 for v in bars):continue
                    T=sample_annex_k_temperature(f,a_mm,z_mm)
                    if abs(T-800.)>1e-6: raise ValueError("front temperature residual")
                    points[(round(a_mm,8),round(z_mm,8))]={
                        "kind":"concrete_800C_front","x_mm":a_mm,"y_mm":z_mm,
                        "temperature_C":800.,"temperature_residual_C":T-800.,
                        "free_strain_permille":1000*concrete_free_thermal_strain_sp(800.,f["material_family"])}
    return list(points.values())


def rebuild(sec, g, front=(), *, zero_eigenstrain=False):
    """Same material inventory, optional extra active-side strain constraints."""
    D=list(sec.D);d=list(sec.d);meta=copy.deepcopy(sec.constraint_metadata)
    for p in front:
        D.append([1.,2*p["y_mm"]/1000/g["h"]-1,2*p["x_mm"]/1000/g["b"]-1])
        d.append(sec.epsu-p["free_strain_permille"]);meta.append(copy.deepcopy(p))
    th,ths=sec.th,sec.ths
    if zero_eigenstrain:
        th=np.zeros_like(th);ths=np.zeros_like(ths)
        d=[10. if p["kind"]=="steel_tension" else sec.epsu for p in meta]
        for p in meta:p["free_strain_permille"]=0.
    s=Section(sec.C,sec.A,sec.fc,th,sec.B,sec.As,sec.fy,sec.E,ths,D,d,sec.eps2,sec.epsu,sec.n)
    s.constraint_metadata=meta
    return s


def nominal_state(g,column,N):
    return {a:prod.nominal(g,N,float(column["length_m"]),float(column["mu_"+a]),
                          (a,column["_mc5_creep"][a])) for a in ("x","y")}


def checked(sec,g,column,actions,*,factor=1.):
    """Recompute nominal stiffness at the actual scaled N, not frozen eta."""
    N,Mx,My=[float(v)*factor for v in actions]
    if N<=0:raise ValueError("positive compression required")
    axes=nominal_state(g,column,N)
    row={"factor":factor,"N_kN":N,"M0_kNm":[Mx,My],"nominal":axes,
         "status":"UNKNOWN","actual_U_t":None,"normative_claim":False}
    if N>g["hot_axial_total_kN"]+1e-6:
        return {**row,"status":"AXIAL_STRENGTH_UPPER_BOUND_EXCEEDED"}
    if any(v["eta"] is None for v in axes.values()):
        return {**row,"status":"NOMINAL_DOMAIN_UNRESOLVED"}
    M2=[Mx*axes["x"]["eta"],My*axes["y"]["eta"]]
    target=[N,M2[0]/(g["h"]/2),M2[1]/(g["b"]/2)]
    result=sec.check(target)
    result["governing_constraint"]=prod.governing_constraint(sec,result)
    uncon=result.get("unrestricted_equilibrium_diagnostic")
    if uncon is not None:uncon["governing_constraint"]=prod.governing_constraint(sec,uncon)
    return {**row,"status":result["status"],"M2_kNm":M2,"section":result}


def prepare_case(column,t,grid,creep,convention="clear"):
    c=copy.deepcopy(column);c["_mc5_creep"]={a:float(creep[a]) for a in ("x","y")}
    if min(c["_mc5_creep"].values())<0:raise ValueError("negative creep")
    sec,g=prod.prepare(c,t,grid,convention)
    return c,sec,g


def audit(column,t,actions,*,grid,creep,convention="clear",counterfactual=False,front_count=65):
    c,sec,g=prepare_case(column,t,grid,creep,convention)
    front=active_front(c,t,count=front_count,convention=convention)
    enriched=rebuild(sec,g,front) if front else sec
    out={"t":t,"grid":grid,"front_count":len(front),"base":checked(sec,g,c,actions),
         "front":checked(enriched,g,c,actions),"geometry":g,
         "actual_t_R_minutes":None,"normative_claim":False}
    if counterfactual:
        out["zero_eigenstrain_counterfactual"]=checked(rebuild(sec,g,front,zero_eigenstrain=True),g,c,actions)
    return out


def stiffness_reference(column,t,*,order=192,convention="clear"):
    """Independent tensor Gauss quadrature plus polar bar-hole subtraction.
    Uses existing table interpolation and >800 C user zero-tail, not a new law.
    No production routing. Discontinuity convergence must be assessed.
    """
    if type(order) is not int or not 16<=order<=512:raise ValueError("quadrature order 16..512")
    f=build_annex_k_snapshot(column,t,bar_distance_convention=convention)
    mat=resolve_materials(column)
    if mat["status"]!="resolved_for_property_lookup":raise ValueError("unresolved material")
    family=mat["fire_family"];c=mat["concrete"];s=mat["steel"]
    if family not in CONCRETE_BETA or c["f_ck_MPa"]>50:raise ValueError("ordinary heavy concrete")
    b,h=float(column["b_mm"])/1000,float(column["h_mm"])/1000
    ex=RectangularExposure(b*1000,h*1000,tuple(f["exposed_faces"]))
    co=f["annex_k_coefficients"]
    if len(ex.faces)!=4:raise ValueError("four-sided reference")
    def integral(x,y,A):
        T,meta=temperature_rectangle(ex,co,t,x*1000,y*1000)
        if np.any(meta["outside_approximation_C"]):raise ValueError("temperature outside domain")
        k=np.where(T>800,0.,np.interp(T,FIRE_TEMP,CONCRETE_K[family]))
        beta=np.where(T>800,0.,np.interp(T,FIRE_TEMP,CONCRETE_BETA[family]))
        ec=c["E_cm_GPa"]*1000/1.2*beta
        return np.array([np.sum(A),1000*c["f_ck_MPa"]*np.sum(A*k),
                         1000*np.sum(A*ec*(y-h/2)**2),1000*np.sum(A*ec*(x-b/2)**2)])
    z,w=leggauss(order);X,Y=np.meshgrid((z+1)*b/2,(z+1)*h/2,indexing="xy")
    A=np.outer(w,w)*b*h/4
    v=integral(X,Y,A)
    steel=Reinforcement(column["steel_grade"],**((column.get("material_spec") or {}).get("steel") or {}))
    EIs={"x":0.,"y":0.};Ic={"x":b*h**3/12,"y":h*b**3/12};steel_cap=0.
    z,w=leggauss(20);ang=np.arange(128)*2*math.pi/128
    for bar in column["bars"]:
        x,y,r=bar["x_mm"]/1000,bar["y_mm"]/1000,bar["diameter_mm"]/2000
        rr=(z+1)*r/2
        xx=x+rr[:,None]*np.cos(ang);yy=y+rr[:,None]*np.sin(ang)
        weights=(rr*w*r/2)[:,None]*np.full((1,len(ang)),2*math.pi/len(ang))
        v-=integral(xx,yy,weights)
        As=math.pi*r*r;own=math.pi*r**4/4
        T=sample_annex_k_temperature(f,x*1000,y*1000,bar_diameter_mm=2*r*1000)
        m=steel_at_sp_fire(steel,T,s)
        steel_cap+=1000*As*m.strength_MPa
        for a,p in (("x",y-h/2),("y",x-b/2)):
            I=As*p*p+own;Ic[a]-=I;EIs[a]+=1000*m.elastic_modulus_MPa*I
    return {"b":b,"h":h,"Ac":float(v[0]),"Ic":Ic,"EIc":{"x":float(v[2]),"y":float(v[3])},
        "EIs":EIs,"hot_axial_concrete_kN":float(v[1]),"hot_axial_total_kN":float(v[1])+steel_cap,
        "fck":float(c["f_ck_MPa"]),"order":order,"normative_claim":False}


def load_path(column,t,actions,*,grid,creep,factors,convention="clear"):
    c,sec,g=prepare_case(column,t,grid,creep,convention)
    front=active_front(c,t,convention=convention)
    sec=rebuild(sec,g,front) if front else sec
    factors=[float(v) for v in factors]
    if not factors or min(factors)<=0 or any(b<=a for a,b in zip(factors,factors[1:])):
        raise ValueError("positive strictly increasing factors")
    rows=[checked(sec,g,c,actions,factor=f) for f in factors]
    return {"t":t,"grid":grid,"rows":rows,"eta_recomputed_for_each_load":True,
            "actual_global_capacity":None,"actual_t_R_minutes":None,"normative_claim":False}


def event_ledger(rows):
    """Remember adverse instantaneous events; never a material damage state."""
    first=None;reentries=[];last=None
    for row in rows:
        t=row["t"];status=row["front"]["status"]
        if last is not None and t<=last:raise ValueError("strict time order")
        if status!=PASS and first is None:first={"t":t,"status":status}
        if first is not None and status==PASS:reentries.append(t)
        last=t
    return {"first_nonwithin":first,"later_within_times":reentries,
            "irreversible_damage_model_implemented":False,
            "physical_recovery_established":False,"actual_t_R_minutes":None}
