import json
import unittest
import numpy as np
from rc_fire.integration import mc_r7a_mesh_branch as m
from rc_fire.integration import mc_r7_dual_route as mc7
from rc_fire.integration import mc_r4a_cross_verification as mc4a
from test_mc_r3_reconciliation import inputs

B=(527.16,6.5,0.)
C=(1134.,16.,-38.9)
TIMES=sorted(set([0,5,10,15,20,25,30,35,55,60,80,85,90])|set(range(40,51))|set(range(65,76)))
class TestMC7A(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c=mc4a.matched_column(inputs(),527.16,6.5)
        cls.h=mc7.prepare_heat(cls.c,times=TIMES,grid=32,dt=.5,moisture=1.5)
    def test_isolated_thermal_refinement(self):
        rows=[]
        for grid,dt in ((16,.5),(24,.5),(32,.5),(48,.5),(32,1.),(32,.25)):
            h=self.h if (grid,dt)==(32,.5) else mc7.prepare_heat(self.c,times=TIMES,grid=grid,dt=dt,moisture=1.5)
            self.assertLess(h["energy_balance"]["relative_cumulative_residual"],3e-4)
            for t in (30,45,50,70,90):
                f=mc7.snapshot(h,t)
                bar=[mc7.sample_tkp_temperature(f,b["x_mm"],b["y_mm"]) for b in self.c["bars"]]
                self.assertLessEqual(max(bar),mc7.standard_fire_gas_temperature(t)+1e-5)
                rows.append({"grid":grid,"dt":dt,"t":t,"bars_C":bar,
                    "surface_C":f["snapshot"]["boundary_max_C"],
                    "center_C":mc7.sample_tkp_temperature(f,300.,300.)})
        print("MC_R7A_HEAT",json.dumps(rows,allow_nan=False))
    def test_independent_mechanical_meshes(self):
        rows=[]
        # Fixed identical thermal snapshots for all mechanical comparisons.
        for grid,nodes in ((16,9),(24,9),(32,9),(48,9),(32,5),(32,13)):
            for actions in (B,C):
                h=m.history(self.c,self.h,times=TIMES,grid=grid,nodes=nodes,actions=actions)
                self.assertEqual(h["rows"][0]["status"],mc7.WITHIN)
                for r in h["rows"]:
                    if r["status"]==mc7.WITHIN:
                        self.assertGreater(r["energy_tangent_margin"],0)
                        self.assertLess(r["residual"],1e-7)
                rows.append({"grid":grid,"nodes":nodes,"actions":actions,**h})
        print("MC_R7A_MESH",json.dumps(rows,allow_nan=False))
    def test_fixed_temperature_displacement_control(self):
        rows=[]
        for t,actions,start,step in ((45,C,.5,-20.),(50,C,.5,-20.),(70,B,.5,20.),(90,B,.5,20.)):
            model=m.Model(self.c,self.h,t,grid=32,nodes=9,actions=actions)
            r=m.branch(model,start_factor=start,step_mm=step,steps=16)
            for p in r["rows"]:
                if p.get("is_equilibrium"):
                    self.assertLess(p["residual"],1e-7)
                    self.assertEqual(p["energy_tangent_margin"]>0,p["stability"]=="EQUILIBRATED_STRICTLY_POSITIVE_GLOBAL_TANGENT")
                    if "control_target_mm" in p:self.assertAlmostEqual(p["control_target_mm"],p["wy_mm"],places=5)
            self.assertIsNone(r["actual_U_t"])
            rows.append({"t":t,"actions":actions,**r})
        print("MC_R7A_BRANCH",json.dumps(rows,allow_nan=False))
    def test_energy_margin_invariant_to_dof_scaling(self):
        from scipy.linalg import eigvalsh
        model=m.Model(self.c,self.h,0,grid=16,nodes=5,actions=B)
        r=model.solve()
        self.assertEqual(r["status"],mc7.WITHIN)
        _,T,K,_,_=model.state(np.array(r["d"]),1.)
        s=np.diag(np.linspace(.1,10.,len(T)))
        mu=eigvalsh(s@T@s,s@K@s)[0]
        self.assertAlmostEqual(mu,r["energy_tangent_margin"],places=9)
