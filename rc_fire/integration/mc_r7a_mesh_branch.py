"""MC-R7A separated discretization studies and fixed-time load-path witnesses.

No constitutive history, physical collapse, or normative fire rating asserted.
"""
import copy
import math
import numpy as np
from scipy.linalg import eigvalsh
from rc_fire.integration import mc_r7_dual_route as mc7
from rc_fire.integration.mc_r7_continuation import solve_seeded
from rc_fire.mechanics.tkp_thermomechanical_fibres import TKPBeamSectionLaw
from rc_fire.member.coupled import _beam_assembly,_boundary_matrix,_shape,EndSupport
from rc_fire.member.sp2026_global_stability import check_global_equilibrium_tangent,STABLE,UNSTABLE

class Model:
    def __init__(self,column,heat,t,*,grid,nodes,actions,imperfection_mm=10.):
        c=copy.deepcopy(column);c["fire_minutes"]=t
        self.section=mc7.NetTKP(c,mc7.snapshot(heat,t),grid,"hot_rolled","B")
        self.law=TKPBeamSectionLaw(self.section)
        self.L=float(c["length_m"]);self.n=nodes;self.z=np.linspace(0,self.L,nodes)
        self.N=float(actions[0]);self.q=np.tile(np.asarray(actions[1:])*8/self.L**2,(nodes,1))
        self.imp=np.zeros(4*nodes);self.imp[2*nodes::2]=imperfection_mm/1000*np.sin(np.pi*self.z/self.L)
        self.imp[2*nodes+1::2]=imperfection_mm/1000*np.pi/self.L*np.cos(np.pi*self.z/self.L)
        self.zero=np.zeros(4*nodes);self.support=EndSupport("pinned")
        fixed,self.springs=_boundary_matrix(self.support,self.support,nodes)
        self.free=np.array([i for i in range(4*nodes) if i not in fixed])
        self.ctrl=2*nodes+2*(nodes//2)
        self.idx=int(np.flatnonzero(self.free==self.ctrl)[0])
    def state(self,d,lam):
        if not math.isfinite(lam) or lam<=0:raise ValueError("positive load factor")
        N=self.N*lam
        fi,K,G,F,stations=_beam_assembly(self.z,N,lambda i,j:self.law,d,self.imp,self.q*lam,self.zero)
        fr=self.free;ix=np.ix_(fr,fr)
        Km=(K+np.diag(self.springs))[ix];Kg=G[ix]*N
        r=(fi-N*G@(d+self.imp)+self.springs*d-F)[fr]
        scale=max(1.,np.linalg.norm(F[fr]),np.linalg.norm(fi[fr]))
        return r,Km-Kg,Km,float(np.linalg.norm(r)/scale),stations
    def verify(self,d,lam):
        r,T,Km,error,stations=self.state(d,lam)
        g=check_global_equilibrium_tangent(self.z,self.N*lam,lambda i,j:self.law,
            left=self.support,right=self.support,distributed_load_kNpm=self.q*lam,
            nodal_forces=self.zero,initial_imperfection=self.imp,displacements=d)
        # Coordinate-invariant generalized tangent / elastic-material energy.
        mu=float(eigvalsh((T+T.T)/2,(Km+Km.T)/2,subset_by_index=[0,0])[0])
        total=d+self.imp;n=self.n
        slopes=[];curves=[]
        for i in range(n-1):
            h=self.z[i+1]-self.z[i]
            for f in np.linspace(0,1,9):
                _,hp,hpp=_shape(float(f),h)
                v=[total[2*i:2*i+4],total[2*n+2*i:2*n+2*i+4]]
                slopes.append(float(np.linalg.norm([hp@x for x in v])))
                curves.append(float(np.linalg.norm([hpp@x for x in v])))
        slope=max(slopes)
        return {"stability":g["status"],"is_equilibrium":g["is_equilibrium"],
                "residual":error,"energy_tangent_margin":mu,
                "max_sampled_slope_rad":slope,"max_sampled_curvature_1pm":max(curves),
                "max_sampled_slope_geometry_correction":1-1/(1+slope*slope)**1.5,
                "wx_mm":float(total[2*(n//2)]*1000),"wy_mm":float(total[self.ctrl]*1000),
                "strain_ratio_gauss":max(x["critical_mechanical_strain_ratio"] for x in stations)}
    def solve(self,lam=1.,seed=None):
        r=solve_seeded(self.z,self.N*lam,self.law,q=self.q*lam,imperfection=self.imp,seed=seed)
        if "d" in r:
            d=np.array(r["d"]);r.update(self.verify(d,lam))
        r["factor"]=lam
        return r
    def controlled(self,seed,lam,target_mm,*,max_iterations=30):
        """Displacement control: solve both free DOFs and load multiplier.

        Fixed temperature, selected y midpoint total displacement. No claim
        of exhaustive branch or physical history. Derivative wrt lambda
        recomputes axial condensation and geometric stiffness at trial load.
        """
        d=np.asarray(seed,dtype=float).copy();lam=float(lam)
        target=target_mm/1000-self.imp[self.ctrl];d[self.ctrl]=target
        def residual(x,a):
            r,T,K,error,_=self.state(x,a)
            return r,T,K,error
        keep=np.delete(np.arange(len(self.free)),self.idx)
        for it in range(max_iterations):
            try:r,T,K,error=residual(d,lam)
            except (ValueError,ArithmeticError,np.linalg.LinAlgError) as exc:return {"status":"UNRESOLVED_CONTROL_TRIAL","reason":str(exc)}
            if error<1e-8:
                # independently check endpoints using the existing seeded
                # equilibrium verifier, with zero iterations away from root.
                verified=self.solve(lam,d)
                if "d" not in verified:return {"status":"UNRESOLVED_CONTROL_VERIFICATION"}
                return {**verified,"control_target_mm":target_mm,"control_iterations":it}
            delta=min(1e-4,max(1e-7,lam*1e-4))
            try:
                rp,*_=residual(d,lam+delta);rm,*_=residual(d,lam-delta)
                A=np.column_stack((T[:,keep],(rp-rm)/(2*delta)))
                step=np.linalg.solve(A,-r)
            except (ValueError,ArithmeticError,np.linalg.LinAlgError) as exc:return {"status":"UNRESOLVED_CONTROL_JACOBIAN","reason":str(exc)}
            accepted=False
            for f in (1.,.5,.25,.125,.0625,.03125,.015625):
                trial=d.copy();trial[self.free[keep]]+=f*step[:-1];a=lam+f*step[-1]
                if a<=0:continue
                try:rr,_,_,e=residual(trial,a)
                except (ValueError,ArithmeticError,np.linalg.LinAlgError):continue
                if np.linalg.norm(rr)<np.linalg.norm(r)*(1-1e-6):d,lam=trial,a;accepted=True;break
            if not accepted:return {"status":"UNRESOLVED_CONTROL_LINE_SEARCH","residual":error}
        return {"status":"UNRESOLVED_CONTROL_ITERATION_LIMIT"}

def history(column,heat,*,times,grid,nodes,actions):
    rows=[];seed=None;first=None
    for t in times:
        m=Model(column,heat,t,grid=grid,nodes=nodes,actions=actions)
        r=m.solve(seed=seed)
        if r["status"]==mc7.WITHIN:seed=r["d"]
        elif first is None:first=t
        r.pop("d",None)
        rows.append({"t":t,**r})
    return {"rows":rows,"first_unresolved_or_adverse_sample":first,
        "last_stable_before_gap":max((r["t"] for r in rows if r["status"]==mc7.WITHIN and (first is None or r["t"]<first)),default=None),
        "actual_t_R_minutes":None,"normative_claim":False}

def branch(model,*,start_factor,step_mm,steps):
    first=model.solve(start_factor)
    rows=[]
    if first["status"]!=mc7.WITHIN:return {"rows":[first],"status":"NO_START","actual_U_t":None}
    d=first.pop("d");rows.append(first);lam=start_factor
    target=first["wy_mm"]
    for i in range(steps):
        target+=step_mm
        r=model.controlled(d,lam,target)
        if "d" not in r:rows.append(r);break
        d=r.pop("d");lam=r["factor"];rows.append(r)
    # A sampled rise and subsequent decrease on a traced sequence are
    # a turning-point candidate, not an exhaustive/global capacity bound.
    known=[r for r in rows if "factor" in r and r.get("is_equilibrium")]
    peaks=[i for i in range(1,len(known)-1) if known[i-1]["factor"]<known[i]["factor"]>known[i+1]["factor"]]
    return {"rows":rows,"status":"OBSERVED_PATH","turning_point_candidates":[known[i]["factor"] for i in peaks],
            "actual_U_t":None,"actual_t_R_minutes":None,"normative_claim":False}
