"""MC-PROD1: direct SP reduced-isotherm engineering candidate.

No FE member, damage law or postcritical branch. Explicit geometric and
constitutive conventions; no automatic regulatory admission.
"""
import math
import numpy as np
from rc_fire.integration import mc_r2_reduced as red
from rc_fire.integration import mc_r3_reconciliation as mc3
from rc_fire.mechanics.critical_isotherm import _action_plane,_bar_layout_scope
from rc_fire.thermal.sp2026_annex_k_field import build_annex_k_snapshot,sample_annex_k_temperature
from rc_fire.thermal.normative import RectangularExposure,temperature_rectangle,critical_temperature_C,square_four_face_reduced_section
from rc_fire.materials.normative import resolve_materials,Reinforcement,FIRE_TEMP,CONCRETE_K,CONCRETE_BETA
from rc_fire.materials.sp2026_fire import steel_at_sp_fire
from rc_fire.mechanics.mc_prod_nominal import effective_creep_coefficient_sp5

METHOD="MC_PROD1_DIRECT_SP_REDUCED_ENGINEERING"
WITHIN="ENGINEERING_CHECK_WITHIN"
EXCEEDED="ENGINEERING_CRITERION_NOT_SATISFIED"
UNKNOWN="NOT_EVALUATED_OR_UNRESOLVED"

def require(ok,reason):
    if not ok:raise ValueError(reason)
def number(v,name,positive=False):
    v=float(v);require(math.isfinite(v) and (not positive or v>0),name);return v

def weighted_properties(g,bars,ex,coeff,t,critical,axis,mat,*,order=8,basis="table9"):
    # Integrate temperature-dependent strength and modulus over the already
    # reduced geometry. Plane-section strain is constant across each strip.
    require(basis in ("table9","mathcad_ambient"),"explicit retained concrete basis")
    zn=[];un=[];weights=[];ids=[]
    xg,wg=np.polynomial.legendre.leggauss(order)
    for i,(z,w,dz) in enumerate(zip(g["z"],g["quadrature_half_width"],g["quadrature_dz"])):
        intervals=[(-w,w)]
        for bar in bars:
            delta=z-bar["z"]
            if abs(delta)>=bar["r"]:continue
            q=math.sqrt(bar["r"]**2-delta**2)
            a,b=bar["u"]-q,bar["u"]+q;remaining=[]
            for lo,hi in intervals:
                if b<=lo or a>=hi:remaining.append((lo,hi));continue
                if lo<a:remaining.append((lo,a))
                if b<hi:remaining.append((b,hi))
            intervals=remaining
        for lo,hi in intervals:
            if hi<=lo:continue
            un.extend((lo+hi)/2+(hi-lo)/2*xg)
            weights.extend((hi-lo)/2*wg*dz)
            zn.extend([z]*order);ids.extend([i]*order)
    u,z,A,idx=map(np.asarray,(un,zn,weights,ids))
    b,h=ex.b_mm,ex.h_mm
    x,y=(u*1000+b/2,z*1000+h/2) if axis=="x" else (z*1000+b/2,u*1000+h/2)
    T,scope=temperature_rectangle(ex,coeff,t,x,y)
    require(not np.any(scope["outside_approximation_C"]) and np.max(T)<=critical+1e-6,
            "RETAINED_TEMPERATURE_OUTSIDE_CRITICAL_CONTOUR")
    require(np.max(abs(np.bincount(idx,weights=A,minlength=len(g["A"]))-g["A"]))<1e-12,"NET_STRIP_AREA_MISMATCH")
    c=mat["concrete"];fam=mat["fire_family"]
    kc=np.interp(T,FIRE_TEMP,CONCRETE_K[fam]) if basis=="table9" else np.ones_like(T)
    beta=np.interp(T,FIRE_TEMP,CONCRETE_BETA[fam]) if basis=="table9" else np.ones_like(T)
    f=c["f_ck_MPa"]*kc;E=c["E_cm_GPa"]*1000/1.2*beta
    F=np.bincount(idx,weights=A*f,minlength=len(g["A"]))
    fc=np.divide(F,g["A"],out=np.zeros_like(F),where=g["A"]>0)
    return {"fc_strip":fc,"fc_mean":float(F.sum()/g["area"]),
        "EI_bend":float(1000*np.dot(A*E,z*z)),
        "EI_other":float(1000*np.dot(A*E,u*u)),
        "concrete_axial_kN":float(1000*F.sum()),"temperature_min_C":float(np.min(T)),
        "temperature_max_C":float(np.max(T)),"strength_basis":basis}

def nominal(N,*,fck,fcmean,A,I,EIc,EIs,L,mu,phi):
    l0=L*mu;slender=l0/math.sqrt(I/A);n=N/(1000*A*fcmean)
    k1=math.sqrt(fck/20);k2=min(.2,n*slender/170);kc=k1*k2/(1+phi)
    B=kc*EIc+EIs;Ncr=math.pi**2*B/l0**2
    return {"l0_m":l0,"slenderness":slender,"n":n,"k1":k1,"k2":k2,"phi_eff":phi,
            "kc":kc,"EIc_kNm2":EIc,"EIs_kNm2":EIs,"B_kNm2":B,"Ncrit_kN":Ncr,
            "N_over_Ncrit":N/Ncr,"eta":1/(1-N/Ncr) if N<Ncr else None}

def _assess_axis(column,t,*,action_contract,creep_by_axis,area_method,retained_basis="table9",
           bar_distance_convention="clear",strips=48,order=8,forced_axis=None):
    out={"method":METHOD,"t":float(t),"state":UNKNOWN,"normative_claim":False,
         "actual_t_R_minutes":None,"actual_U_t":None,"production_admitted":False}
    try:
        require(all(action_contract.get(k) is True for k in red.CONTRACT),"ACTION_CONTRACT_REQUIRED")
        require(area_method in ("contour","k27_cross"),"EXPLICIT_GEOMETRY_REQUIRED")
        require(type(strips) is int and 8<=strips<=256 and type(order) is int and 2<=order<=32,"integration settings")
        axis,issues=_action_plane(column)
        if forced_axis in ("x","y") and issues==["BENDING_SYMMETRY_PLANE_NOT_ESTABLISHED_PURE_AXIAL"]:
            axis=forced_axis;issues=[]
        require(axis is not None,";".join(issues))
        issues=_bar_layout_scope(column,axis);require(not issues,";".join(issues))
        f=build_annex_k_snapshot(column,t,bar_distance_convention=bar_distance_convention)
        require(set(f["exposed_faces"])=={"left","right","bottom","top"},"FOUR_FACE_SYMMETRIC_HEATING_REQUIRED")
        m=resolve_materials(column);require(m["status"]=="resolved_for_property_lookup","MATERIAL_INPUTS")
        c=m["concrete"];s=m["steel"];family=m["fire_family"]
        require(family==f["material_family"] and c["f_ck_MPa"]<=50,"ORDINARY_HEAVY_CONCRETE_REQUIRED")
        crit=critical_temperature_C(column["concrete"],family);require(crit is not None,"CRITICAL_TEMPERATURE")
        b,h=number(column["b_mm"],"b",True),number(column["h_mm"],"h",True)
        ex=RectangularExposure(b,h,tuple(f["exposed_faces"]));co=f["annex_k_coefficients"]
        steel=Reinforcement(grade=column["steel_grade"],**((column.get("material_spec") or {}).get("steel") or {}))
        bars=[]
        for bar in column["bars"]:
            x,y,d=map(float,(bar["x_mm"],bar["y_mm"],bar["diameter_mm"]))
            T=sample_annex_k_temperature(f,x,y,bar_diameter_mm=d);hot=steel_at_sp_fire(steel,T,normal=s)
            u,z=((x-b/2)/1000,(y-h/2)/1000) if axis=="x" else ((y-h/2)/1000,(x-b/2)/1000)
            r=d/2000
            require(all(math.hypot(u-v["u"],z-v["z"])>=r+v["r"] for v in bars),"OVERLAPPING_BARS")
            bars.append({"id":str(bar["id"]),"u":u,"z":z,"r":r,"A":math.pi*r*r,
                         "T_C":T,"fy":hot.strength_MPa,"E":hot.elastic_modulus_MPa})
        require(len({v["id"] for v in bars})==len(bars),"DUPLICATE_BAR_IDS")
        g=red._geometry(ex,co,float(t),crit,axis,bars,strips,area_method=area_method)
        p=weighted_properties(g,bars,ex,co,t,crit,axis,m,order=order,basis=retained_basis)
        L=number(column["length_m"],"L",True);eu=c["eps_cu2_permille"]/1000
        Ncap=p["concrete_axial_kN"]+1000*sum(v["A"]*min(v["fy"],eu*v["E"]) for v in bars)
        rows=[]
        for sec in column["sections"]:
            N=number(sec["N_kN"],"N",True);pos=number(sec["z_m"],"z")
            require(0<=pos<=L,"SECTION_POSITION_OUTSIDE_COLUMN")
            M=number(sec["M"+axis+"_kNm"],"M")
            # SP5 8.1.1.5: original physical section height; max is a
            # minimum eccentricity floor, not an added moment/load factor.
            emin=max((h if axis=="x" else b)/30000,.020)
            M0=math.copysign(max(abs(M),N*emin),M if M else 1.)
            rigid={}
            for a,I,EI,coord in ((axis,g["Ix"],p["EI_bend"],"z"),("y" if axis=="x" else "x",g["Iy"],p["EI_other"],"u")):
                phi=number(creep_by_axis[a],"phi");require(phi>=0,"NEGATIVE_CREEP")
                EIs=1000*sum(v["E"]*(v["A"]*v[coord]**2+math.pi*v["r"]**4/4) for v in bars)
                rigid[a]=nominal(N,fck=c["f_ck_MPa"],fcmean=p["fc_mean"],A=g["area"],I=I,EIc=EI,EIs=EIs,L=L,
                                 mu=number(column["mu_"+a],"mu",True),phi=phi)
            ratios={"axial":N/Ncap,"nominal_x":rigid["x"]["N_over_Ncrit"],"nominal_y":rigid["y"]["N_over_Ncrit"]}
            cap=None;M2=None;U=None
            if ratios["axial"]>1 or max(ratios["nominal_x"],ratios["nominal_y"])>=1:
                state=EXCEEDED;limit="AXIAL_STRENGTH" if ratios["axial"]>1 else "NOMINAL_STABILITY_DOMAIN"
            else:
                cap=red.capacity(g,bars,N,p["fc_strip"],c["eps_c2_permille"]/1000,eu,c["n_parabola"])
                require(cap["status"]=="BOUNDED_SECTION_CAPACITY","SECTION_CAPACITY_UNRESOLVED")
                M2=M0*rigid[axis]["eta"];MR=cap["M_Rd_kNm"]
                if MR<=0:
                    state=EXCEEDED;limit="NO_POSITIVE_BENDING_RESISTANCE"
                else:
                    ratios["bending"]=abs(M2)/MR;U=max(ratios.values())
                    state=WITHIN if U<=1 else EXCEEDED;limit=max(ratios,key=ratios.get)
            rows.append({"id":str(sec["id"]),"bending_axis":axis,"N_kN":N,"M_input_kNm":M,"minimum_eccentricity_m":emin,
                "M0_kNm":M0,"M2_kNm":M2,"N_section_limit_kN":Ncap,"nominal":rigid,
                "capacity":cap,"ratios":ratios,"engineering_utilization":U,"utilization_lower_bound":max(ratios.values()),
                "state":state,"governing_check":limit})
        require(len({r["id"] for r in rows})==len(rows),"DUPLICATE_SECTION_IDS")
        state=EXCEEDED if any(r["state"]==EXCEEDED for r in rows) else WITHIN
        return {**out,"state":state,"axis":axis,"area_method":area_method,"retained_basis":retained_basis,
            "critical_C":crit,"sections":rows,"bars":bars,"gross_area_m2":g["gross_area"],"net_area_m2":g["area"],
            "I_bending_m4":g["Ix"],"I_other_m4":g["Iy"],"K27":square_four_face_reduced_section(ex,co,t,crit),
            "concrete":{k:v for k,v in p.items() if k!="fc_strip"},"thermal_provenance":f["annex_k_provenance"],
            "engineering_utilization":max(r["engineering_utilization"] for r in rows) if all(r["engineering_utilization"] is not None for r in rows) else None,
            "utilization_lower_bound":max(r["utilization_lower_bound"] for r in rows),
            "interpretations":["REDUCED_SECTION_NO_LOCAL_DIFFERENTIAL_THERMAL_STRESS","NET_RETAINED_AREA_AND_INERTIA",
                "STRENGTH_MEAN_FOR_NOMINAL_N","TEMPERATURE_WEIGHTED_NOMINAL_EI","MINIMUM_ECCENTRICITY_ORIGINAL_DEPTH",
                "OUT_OF_PLANE_STABILITY_CHECK_NOT_BIAXIAL_RESISTANCE","K27_SHAPE_OR_CONTOUR_SELECTION_REQUIRES_REVIEW"]}
    except (ValueError,TypeError,KeyError,ArithmeticError) as e:
        return {**out,"reason":str(e)}

def assess(column,t,**options):
    """Zero input moments: independent minimum-eccentricity checks in both
    planes, without changing loads. Existing scope guards apply in each.
    This is an engineering envelope, not biaxial resistance or normative R.
    """
    axis,issues=_action_plane(column)
    if issues!=["BENDING_SYMMETRY_PLANE_NOT_ESTABLISHED_PURE_AXIAL"]:
        return _assess_axis(column,t,**options)
    # Check layout in both planes before starting the expensive solver.
    errors={a:_bar_layout_scope(column,a) for a in ("x","y")}
    if any(errors.values()):
        q=_assess_axis(column,t,**options)
        q["reason"]="BENDING_SYMMETRY_PLANE_NOT_ESTABLISHED_PURE_AXIAL;PURE_AXIAL_TWO_PLANE_SCOPE;"+ ";".join(k for a in ("x","y") for k in errors[a])
        q["pure_axial_scope_by_axis"]=errors
        return q
    checks={a:_assess_axis(column,t,forced_axis=a,**options) for a in ("x","y")}
    unknown=[a for a,v in checks.items() if v["state"]==UNKNOWN]
    if unknown:
        q=dict(checks[unknown[0]])
        q["reason"]="PURE_AXIAL_TWO_PLANE_UNRESOLVED;"+ ";".join(v.get("reason","") for a,v in checks.items() if a in unknown)
        q["pure_axial_axis_checks"]=checks
        return q
    def rank(v):
        return (v["state"]==EXCEEDED,v.get("utilization_lower_bound") or 0.)
    q=dict(max(checks.values(),key=rank))
    # Section-level governing rows may differ between axes.
    rows=[]
    for i in range(len(q["sections"])):
        rows.append(dict(max((checks[a]["sections"][i] for a in checks),key=rank)))
    q.update(sections=rows,pure_axial_independent_planes=True,pure_axial_axis_checks=checks,
        state=EXCEEDED if any(v["state"]==EXCEEDED for v in rows) else WITHIN,
        engineering_utilization=max(v["engineering_utilization"] for v in rows) if all(v["engineering_utilization"] is not None for v in rows) else None,
        utilization_lower_bound=max(v["utilization_lower_bound"] for v in rows))
    return q


def history(column,*,end_minute,required_minutes,**options):
    require(type(end_minute) is int and type(required_minutes) is int and 0<=required_minutes<=end_minute<=column["fire_minutes"],"whole minute window")
    rows=[];last=None;bracket=None;unknown=None
    for t in range(end_minute+1):
        q=assess(column,t,**options)
        rows.append({"t":t,"state":q["state"],"U_engineering":q.get("engineering_utilization"),
                     "U_lower_bound":q.get("utilization_lower_bound"),"reason":q.get("reason"),
                     "governing_checks":[r["governing_check"] for r in q.get("sections",[])]})
        if q["state"]==WITHIN:last=t
        elif q["state"]==EXCEEDED:
            if last==t-1:bracket=[last,t]
            break
        else:unknown=t;break
    annex=mc3.spalling(column)
    required="WITHIN_SAMPLED_ENGINEERING_CHECKS" if last is not None and last>=required_minutes else (
        "ENGINEERING_CRITERION_NOT_SATISFIED" if rows[-1]["state"]==EXCEEDED and rows[-1]["t"]<=required_minutes else "NOT_ESTABLISHED")
    return {"method":METHOD,"rows":rows,"last_within_minute":last,"first_unknown_minute":unknown,
            "engineering_limit_interval_min":bracket,"engineering_whole_minute_limit":last if bracket else None,
            "required_minutes":required_minutes,"required_engineering_check":required,"annex_l":annex,
            "production_admitted":False,"actual_t_R_minutes":None,"normative_claim":False,
            "remaining_review":["GEOMETRY_K27_CONTOUR_AND_EARLY_TIME","REDUCED_SECTION_THERMAL_STRESS_INTERPRETATION",
               "HOT_NOMINAL_STIFFNESS_ADAPTATION","K5_K11_AND_INTERPOLATION","PROJECT_ACTIONS_BOND_ANCHORAGE_SPALLING"]}
