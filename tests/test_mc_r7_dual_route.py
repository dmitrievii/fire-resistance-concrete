import copy
import json
import unittest
import numpy as np
from unittest.mock import patch
from rc_fire.integration import mc_r7_dual_route as m
from rc_fire.integration import mc_r4a_cross_verification as mc4a
from rc_fire.materials.tkp_en1992_fire import concrete_parameters,concrete_stress
from test_mc_r3_reconciliation import inputs

class TestMC7(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c=mc4a.matched_column(inputs(),527.16,6.5)
        cls.times=list(range(0,91,5))
        cls.h=m.prepare_heat(cls.c,times=cls.times,grid=16,dt=1.,moisture=1.5)
    def test_tkp_concrete_source_nodes(self):
        for T,k,ep,eu in zip(range(100,801,100),(1,.95,.85,.75,.6,.45,.3,.15),
             (.004,.0055,.007,.010,.015,.025,.025,.025),
             (.0225,.025,.0275,.030,.0325,.035,.0375,.040)):
            p=concrete_parameters(T,aggregate="siliceous")
            self.assertAlmostEqual(p.k_c,k);self.assertAlmostEqual(p.eps_c1,ep);self.assertAlmostEqual(p.eps_cu1,eu)
            self.assertAlmostEqual(concrete_stress(ep,T,fck_MPa=30,aggregate="siliceous")[0],30*k)
    def test_route_isolation_and_initial_net_area(self):
        c=copy.deepcopy(self.c);c["fire_minutes"]=0
        with self.assertRaises(ValueError):m.NetTKP(c,{"thermal_method":"SP2026_8.2.23_FVM"},16,"hot_rolled","B")
        with self.assertRaises(ValueError):m.select_route(c,route=m.SP,t=0,options={"heat":self.h})
        with self.assertRaises(ValueError):m.select_route(c,route="automatic",t=0,options={})
        with patch("rc_fire.mechanics.tkp_thermomechanical_fibres.temperature_rectangle",side_effect=AssertionError("SP heat prohibited")):
            s=m.NetTKP(c,m.snapshot(self.h,0),16,"hot_rolled","B")
        self.assertAlmostEqual(s.area.sum()+s.bar_area.sum(),.36,places=10)
        q=np.array([.0008,.0001,-.00015]);F,J,_=s.force_and_tangent(q)
        for i in range(3):
            d=np.eye(3)[i]*1e-8
            fd=(s.force_and_tangent(q+d)[0]-s.force_and_tangent(q-d)[0])/2e-8
            np.testing.assert_allclose(fd,J[:,i],rtol=2e-6,atol=.01)
    def test_exact_initial_and_real_subambient_rejected(self):
        field=m.snapshot(self.h,0)
        for x in np.linspace(0,600,17):
            for y in np.linspace(0,600,17):
                self.assertEqual(m.sample_tkp_temperature(field,float(x),float(y)),20.)
        bad=copy.deepcopy(field);bad["snapshot"]["grid_temperature_C"]=[[19.9]*16 for _ in range(16)]
        c=copy.deepcopy(self.c);c["fire_minutes"]=0
        with self.assertRaises(ValueError):m.NetTKP(c,bad,16,"hot_rolled","B")

    def test_practical_history_and_heat_conservation(self):
        rows=[]
        for t in self.times:
            for a in ((527.16,6.5,0.),(1134.,16.,-38.9)):
                r=m.evaluate(self.c,self.h,t,grid=16,route="hot_rolled",ductility="B",actions=a)
                self.assertIsNone(r["actual_t_R_minutes"])
                self.assertLessEqual(r["boundary_C"],r["gas_C"]+1e-5)
                if t==0:self.assertEqual(r["rows"][0]["status"],m.WITHIN,r)
                rows.append({"actions":a,**r})
        for a in ((527.16,6.5,0.),(1134.,16.,-38.9)):
            s=m.summarize([r for r in rows if r["actions"]==a],90)
            print("MC_R7_SUMMARY",json.dumps({"actions":a,**s},allow_nan=False))
        self.assertLess(self.h["energy_balance"]["relative_cumulative_residual"],3e-4)
        print("MC_R7_HISTORY",json.dumps(rows,allow_nan=False))
        print("MC_R7_ENERGY",json.dumps(self.h["energy_balance"],allow_nan=False))
    def test_thermal_and_member_mesh_comparison(self):
        rows=[]
        for grid,dt,nodes in ((8,2.,5),(16,1.,5),(24,.5,9)):
            h=self.h if grid==16 else m.prepare_heat(self.c,times=[0,30,60,90],grid=grid,dt=dt,moisture=1.5)
            for t in (0,30,60,90):
                r=m.evaluate(self.c,h,t,grid=grid,route="hot_rolled",ductility="B",
                    actions=(1134.,16.,-38.9),nodes=nodes)
                rows.append({"dt":dt,**r})
                self.assertIsNone(r["actual_U_t"])
        print("MC_R7_MESH",json.dumps(rows,allow_nan=False))
    def test_load_witnesses_and_overload_bound(self):
        rows=[]
        for t in (0,30,60,90):
            r=m.evaluate(self.c,self.h,t,grid=16,route="hot_rolled",ductility="B",
                         actions=(1134.,16.,-38.9),factors=(.5,1.,1.5,2.,4.,12.))
            self.assertEqual(r["rows"][-1]["status"],m.OVER)
            self.assertIsNone(r["actual_U_t"])
            for p in r["rows"]:
                if p["status"]==m.WITHIN:
                    self.assertLessEqual(p["factor"],r["axial_only_factor_upper"])
                    self.assertLessEqual(p["ratio"],1.)
            rows.append(r)
        print("MC_R7_LOAD",json.dumps(rows,allow_nan=False))
