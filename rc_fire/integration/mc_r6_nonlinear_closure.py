"""MC-R6 source-domain adjudication, diagnostic full curve and member witness.

The short-term SP5 Eq6.13 is not an irreversible fire constitutive law.
Fixed ambient hot strain coordinates and characteristic-strength mapping are
explicit conditional hypotheses. No fitted strain/softening/damage law.
"""
import math
import numpy as np
from scipy.optimize import brentq
from rc_fire.materials.normative import resolve_materials,FIRE_TEMP,CONCRETE_K,CONCRETE_BETA
from rc_fire.thermal.sp2026_annex_k_field import build_annex_k_snapshot
from rc_fire.thermal.normative import RectangularExposure,temperature_rectangle,heating_depth_m
from rc_fire.integration import mc_r5_strain_stiffness as mc5
from rc_fire.integration import sp_prod1_engineering as prod
from rc_fire.member.coupled import solve_coupled_beam,EndSupport
from rc_fire.member.sp2026_global_stability import inspect_solved_member_global_stability

MEAN="SP5_MEAN_HOT_HYPOTHESIS"
CHAR="SP2026_CHARACTERISTIC_FULL_CURVE_HYPOTHESIS"
BASES=(MEAN,CHAR)

def parameters(normal,family,T,basis):
    T=float(T)
    if not math.isfinite(T) or T<20 or family not in CONCRETE_BETA or basis not in BASES:
        raise ValueError("invalid full-curve input")
    if normal["f_ck_MPa"]>50:raise ValueError("ordinary heavy concrete only")
    e1=normal["eps_c1_permille"]/1000
    fcm=normal["f_cm_MPa"];eu=min(3.5,2.8+27*((98-fcm)/100)**4)/1000
    E0=22000*(fcm/10)**.3
    f0=fcm if basis==MEAN else normal["f_ck_MPa"]
    base={"temperature_C":T,"basis":basis,"peak_strain":e1,"ultimate_strain":eu,
          "ambient_nonlinear_E_MPa":E0,"normative_hot_strains":False}
    if T>800:
        return {**base,"state":"USER_ZERO_ABOVE_800","f_MPa":0.,"E_MPa":0.,"k":None}
    strength=float(np.interp(T,FIRE_TEMP,CONCRETE_K[family]))
    beta=float(np.interp(T,FIRE_TEMP,CONCRETE_BETA[family]))
    f=f0*strength;E=E0*beta;a=1.1*E/f;k=a*e1;z=eu/e1
    den=1+(k-2)*z
    valid=k>1 and den>0 and k>=z-1e-12
    return {**base,"state":"SHAPE_ADMISSIBLE_CONDITIONAL" if valid else "FULL_DOMAIN_INVALID",
            "f_MPa":f,"E_MPa":E,"k":k,"z_u":z,"denominator_at_ultimate":den,
            "nonnegative_compression_at_ultimate":bool(k>=z-1e-12),
            "minimum_peak_strain_if_fixed_ultimate_hypothesis":math.sqrt(eu/a),
            "hypothetical_peak_interval_nonempty":bool(a*eu>1),
            "hot_peak_strain_selected":False}

def invalid_intervals(normal,family,basis):
    # k(T)>=z is sufficient for k>1 and positive denominator on [0,z]
    # since z>1 and 1+(z-2)*z=(z-1)^2>0. k is ratio of two linear
    # table interpolants on each temperature interval, hence monotone there.
    cuts=list(FIRE_TEMP)
    def residual(T):
        p=parameters(normal,family,T,basis)
        return p["k"]-p["z_u"]
    for a,b in zip(FIRE_TEMP,FIRE_TEMP[1:]):
        if residual(a)*residual(b)<0:cuts.append(brentq(residual,a,b,xtol=1e-10))
    cuts=sorted(set(cuts));out=[]
    for a,b in zip(cuts,cuts[1:]):
        if residual((a+b)/2)<0:
            if out and abs(out[-1][1]-a)<1e-9:out[-1][1]=b
            else:out.append([a,b])
    return out

def strict_stress(p,e):
    e=float(e)
    if not math.isfinite(e):raise ValueError("finite strain")
    if p["state"]=="USER_ZERO_ABOVE_800":return 0.,0.
    if p["state"]!="SHAPE_ADMISSIBLE_CONDITIONAL":raise ValueError("full curve invalid on entire domain")
    if e>p["ultimate_strain"]+1e-12:raise ValueError("strain outside full curve")
    if e<=0:return 0.,0.
    z=e/p["peak_strain"];k=p["k"];den=1+(k-2)*z;f=p["f_MPa"]
    return f*(k*z-z*z)/den,f/p["peak_strain"]*(k-2*z-(k-2)*z*z)/den**2

def field_audit(column,t,*,basis,order=128,convention="clear"):
    f=build_annex_k_snapshot(column,t,bar_distance_convention=convention)
    m=resolve_materials(column)
    if m["status"]!="resolved_for_property_lookup":raise ValueError("unresolved material")
    normal=m["concrete"];family=m["fire_family"]
    b,h=float(column["b_mm"]),float(column["h_mm"])
    ex=RectangularExposure(b,h,tuple(f["exposed_faces"]))
    co=f["annex_k_coefficients"];l=heating_depth_m(co["a_red_m2_h"],t)
    if set(ex.faces)!={"left","right","bottom","top"} or l>min(b,h)/2000+co["phi_1"]*math.sqrt(co["a_red_m2_h"]):
        raise ValueError("nonoverlap symmetric four-face field only")
    # Continuous field includes every temperature between its cold centre
    # and hot corner. Exact interval overlap, not sampled-cell admission.
    maxT=float(temperature_rectangle(ex,co,t,0,0)[0])
    minT=float(temperature_rectangle(ex,co,t,b/2,h/2)[0])
    intervals=invalid_intervals(normal,family,basis)
    overlaps=[[max(lo,minT),min(hi,maxT,800.)] for lo,hi in intervals
              if max(lo,minT)<min(hi,maxT,800.)]
    z,w=np.polynomial.legendre.leggauss(order);X,Y=np.meshgrid((z+1)*b/2,(z+1)*h/2,indexing="xy")
    A=np.outer(w,w)/4
    T,_=temperature_rectangle(ex,co,t,X,Y)
    invalid=np.zeros(T.shape,dtype=bool)
    for lo,hi in intervals:invalid|=(T>lo)&(T<=hi)&(T<=800.)
    inactive=T>800
    return {"t":t,"basis":basis,"min_C":minT,"max_C":maxT,"invalid_intervals_C":intervals,
            "intersections_C":overlaps,"invalid_gross_area_fraction":float(A[invalid].sum()),
            "inactive_gross_area_fraction":float(A[inactive].sum()),
            "state":"BLOCKED_FULL_CURVE_DOMAIN" if overlaps else "CONDITIONAL_FULL_CURVE_DOMAIN_AVAILABLE",
            "source_defined_damage_history":False,"actual_t_R_minutes":None,"normative_claim":False}

class RationalSection:
    """Net-area section with strict full-curve strain domain, no post-limit stress.

    q in permille and normalized section coordinates. Axial root is an
    observed ascending equilibrium, not an exhaustive branch certificate.
    """
    def __init__(self,column,t,grid,basis,convention):
        audit=field_audit(column,t,basis=basis,convention=convention)
        if audit["intersections_C"]:raise ValueError("continuous full curve domain invalid")
        self.sec,self.g=prod.prepare(column,t,grid,convention)
        s=self.sec;g=self.g
        f=build_annex_k_snapshot(column,t,bar_distance_convention=convention)
        ex=RectangularExposure(g["b"]*1000,g["h"]*1000,tuple(f["exposed_faces"]))
        T,_=temperature_rectangle(ex,f["annex_k_coefficients"],t,(s.C[:,2]+1)*g["b"]*500,(s.C[:,1]+1)*g["h"]*500)
        mat=resolve_materials(column);p=[parameters(mat["concrete"],mat["fire_family"],v,basis) for v in T]
        if any(v["state"]=="FULL_DOMAIN_INVALID" for v in p):raise ValueError("cell material outside full domain")
        self.fc=np.array([v["f_MPa"] for v in p]);self.k=np.array([v["k"] or 2. for v in p])
        self.e1=p[0]["peak_strain"]*1000;self.eu=p[0]["ultimate_strain"]*1000
        self.active=self.fc>0
        # Concrete nodes and cells remain checked; steel horizontal branch
        # has no supplied hot rupture strain. Never declare nonlinear ULS.
        idx=[i for i,v in enumerate(s.constraint_metadata) if v["kind"]!="steel_tension"]
        self.D=s.D[idx];self.d=np.array([self.eu-s.constraint_metadata[i]["free_strain_permille"] for i in idx])
        self.scale=np.array([g["h"]/2,g["b"]/2])
    def response(self,q):
        s=self.sec;e=s.C@q+s.th;ss=s.B@q+s.ths
        if np.max(self.D@q-self.d)>1e-8:raise ValueError("outside strict concrete strain domain")
        z=np.maximum(e,0)/self.e1;den=1+(self.k-2)*z
        if np.any(den[self.active]<=0):raise ValueError("nonpositive rational denominator")
        c=np.where(self.active,self.fc*(self.k*z-z*z)/den,0.)
        dc=np.where(self.active&(e>0),self.fc/self.e1*(self.k-2*z-(self.k-2)*z*z)/den**2,0.)
        fs=np.clip(s.E*ss/1000,-s.fy,s.fy)
        ds=np.where(abs(s.E*ss/1000)<s.fy,s.E/1000,0.)
        F=s.C.T@(1000*s.A*c)+s.B.T@(1000*s.As*fs)
        J=(s.C.T*(1000*s.A*dc))@s.C+(s.B.T*(1000*s.As*ds))@s.B
        return F,J,e,ss,c,fs
    def evaluate(self,kappa,N_kN):
        g=np.asarray(kappa)*self.scale*1000
        upper=float(np.min(self.d-self.D[:,1:]@g))
        lower=min(upper-1.,-float(max(np.max(self.sec.th),np.max(self.sec.ths)))-float(np.sum(abs(g)))-10.)
        def fun(e0):return self.response(np.r_[e0,g])[0][0]-N_kN
        prev=lower;old=fun(prev);root=None
        for e0 in np.linspace(lower,upper,65)[1:]:
            val=fun(e0)
            if old<=0<=val:
                root=brentq(fun,prev,e0,xtol=1e-11);break
            old=val;prev=e0
        if root is None:raise ValueError("no ascending axial root found within strict domain")
        F,J,e,ss,c,fs=self.response(np.r_[root,g])
        if J[0,0]<=0:raise ValueError("nonpositive axial tangent")
        S=J[1:,1:]-np.outer(J[1:,0],J[0,1:])/J[0,0]
        D=1000*np.diag(self.scale)@S@np.diag(self.scale)
        if np.linalg.eigvalsh(D)[0]<=0:raise ValueError("nonpositive sectional tangent")
        ratio=float(np.max((self.D@np.r_[root,g]-self.d+self.eu)/self.eu))
        return F[1:]*self.scale,D,{"strain_limits_satisfied":None,"critical_mechanical_strain_ratio":ratio,
            "axial_strain":root/1000,"axial_residual_kN":float(F[0]-N_kN),
            "constitutive_domain_qualified":False,"normative_claim":False}

def member_witness(column,t,*,basis,N,Mx,My=0.,grid=16,nodes=5,convention="clear"):
    audit=field_audit(column,t,basis=basis,convention=convention)
    out={"t":t,"basis":basis,"N_kN":N,"M_mid_first_order_kNm":[Mx,My],"audit":audit,
         "status":"UNRESOLVED","actual_U_t":None,"actual_t_R_minutes":None,"normative_claim":False,
         "boundary":"SYNTHETIC_PIN_PIN_UNIFORM_TRANSVERSE_LOAD_ACTUAL_LENGTH_NOT_K18"}
    if audit["intersections_C"]:return {**out,"status":"BLOCKED_FULL_CURVE_DOMAIN"}
    try:
        law=RationalSection(column,t,grid,basis,convention)
        L=float(column["length_m"]);z=np.linspace(0,L,nodes)
        # Uniform q produces the stated FIRST-ORDER midspan moments.
        q=np.tile(np.array([Mx,My])*8/L**2,(nodes,1))
        support=EndSupport("pinned");nodal=np.zeros(4*nodes);imper=np.zeros(4*nodes)
        r=solve_coupled_beam(z,N,law_at_gauss=lambda i,j:law,left=support,right=support,
            distributed_load_kNpm=q,nodal_forces=nodal,initial_imperfection=imper)
        stability=inspect_solved_member_global_stability(r,z,N,lambda i,j:law,left=support,right=support,
            distributed_load_kNpm=q,nodal_forces=nodal,initial_imperfection=imper)
        return {**out,"status":r["status"],"stability":stability,
            "midspan_w_x_mm":1000*r["w_x_m"][nodes//2] if "w_x_m" in r else None,
            "midspan_w_y_mm":1000*r["w_y_m"][nodes//2] if "w_y_m" in r else None,
            "equilibrium_residual":r.get("relative_equilibrium_residual"),
            "reason":r.get("reason"),"material_history_qualified":False}
    except (ValueError,ArithmeticError,np.linalg.LinAlgError) as exc:
        return {**out,"reason":str(exc)}
