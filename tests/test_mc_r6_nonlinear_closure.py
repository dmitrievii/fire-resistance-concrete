import json
import unittest
import numpy as np
from rc_fire.integration import mc_r6_nonlinear_closure as m
from rc_fire.integration import mc_r4a_cross_verification as mc4a
from rc_fire.integration import mc_r5_strain_stiffness as mc5
from rc_fire.materials.normative import resolve_materials
from test_mc_r3_reconciliation import inputs

class TestMC6(unittest.TestCase):
    def setUp(self):
        self.c=mc4a.matched_column(inputs(),527.16,6.5)
        self.mat=resolve_materials(self.c)["concrete"]

    def test_exact_rational_domain_and_tangent(self):
        rows=[]
        for basis in m.BASES:
            for T in (20,100,200,300,400,500,600,700,800,801):
                p=m.parameters(self.mat,"siliceous",T,basis)
                if p["state"]=="SHAPE_ADMISSIBLE_CONDITIONAL":
                    e1=p["peak_strain"];eu=p["ultimate_strain"]
                    s,k=m.strict_stress(p,e1)
                    self.assertAlmostEqual(s,p["f_MPa"],places=10)
                    self.assertAlmostEqual(k,0.,places=7)
                    for e in (.3*e1,.8*e1,(e1+eu)/2):
                        v,d=m.strict_stress(p,e)
                        dd=(m.strict_stress(p,e+1e-8)[0]-m.strict_stress(p,e-1e-8)[0])/2e-8
                        self.assertAlmostEqual(d,dd,delta=max(.01,abs(d)*1e-7))
                        self.assertGreaterEqual(v,0.)
                    with self.assertRaises(ValueError):m.strict_stress(p,eu+1e-5)
                elif p["state"]=="FULL_DOMAIN_INVALID":
                    with self.assertRaises(ValueError):m.strict_stress(p,.001)
                else:self.assertEqual(m.strict_stress(p,.02),(0.,0.))
                rows.append(p)
        print("MC_R6_MATERIAL",json.dumps(rows,allow_nan=False))

    def test_invalid_temperature_interval(self):
        for basis in m.BASES:
            intervals=m.invalid_intervals(self.mat,"siliceous",basis)
            self.assertEqual(len(intervals),1)
            lo,hi=intervals[0]
            self.assertEqual(hi,800.)
            p=m.parameters(self.mat,"siliceous",lo,basis)
            self.assertAlmostEqual(p["k"],p["z_u"],places=9)
            self.assertEqual(m.parameters(self.mat,"siliceous",lo-1,basis)["state"],"SHAPE_ADMISSIBLE_CONDITIONAL")
            self.assertEqual(m.parameters(self.mat,"siliceous",lo+1,basis)["state"],"FULL_DOMAIN_INVALID")
        self.assertLess(m.invalid_intervals(self.mat,"siliceous",m.MEAN)[0][0],
                        m.invalid_intervals(self.mat,"siliceous",m.CHAR)[0][0])

    def test_field_domain_whole_minute_and_progressive_strength_inventory(self):
        rows=[]
        for t in (0,1,2,3,4,5,6,8,15,16,30,60,90):
            q={basis:m.field_audit(self.c,t,basis=basis,order=192) for basis in m.BASES}
            self.assertTrue(all(v["actual_t_R_minutes"] is None for v in q.values()))
            self.assertTrue(all(v["state"]=="BLOCKED_FULL_CURVE_DOMAIN" for v in q.values()) if t>=6 else True)
            g=mc5.stiffness_reference(self.c,t,order=192)
            rows.append({"t":t,"fields":q,"strength_relaxed_axial_upper_kN":g["hot_axial_total_kN"],
                         "concrete_compression_upper_kN":g["hot_axial_concrete_kN"],"EIc":g["EIc"]})
        self.assertTrue(all(b["strength_relaxed_axial_upper_kN"]<=a["strength_relaxed_axial_upper_kN"]+1e-6 for a,b in zip(rows,rows[1:])))
        self.assertEqual(rows[0]["fields"][m.MEAN]["invalid_gross_area_fraction"],0.)
        print("MC_R6_FIELD",json.dumps(rows,allow_nan=False))

    def test_net_section_consistent_tangent(self):
        law=m.RationalSection(self.c,0,16,m.MEAN,"clear")
        q=np.array([.5,.1,-.05])
        F,J,*_=law.response(q)
        self.assertTrue(np.allclose(J,J.T))
        for i in range(3):
            d=np.eye(3)[i]*1e-6
            fd=(law.response(q+d)[0]-law.response(q-d)[0])/2e-6
            self.assertTrue(np.allclose(fd,J[:,i],rtol=1e-6,atol=1e-5))
        with self.assertRaises(ValueError):law.response(np.array([4.,0.,0.]))

    def test_member_equilibrium_and_domain_guard(self):
        rows=[]
        for basis in m.BASES:
            for t in (0,3,4,5,6,90):
                r=m.member_witness(self.c,t,basis=basis,N=527.16,Mx=6.5,grid=16,nodes=5)
                self.assertIsNone(r["actual_U_t"])
                self.assertIsNone(r["actual_t_R_minutes"])
                if t==0:
                    self.assertEqual(r["status"],"evaluated_diagnostic",r)
                    self.assertTrue(r["stability"]["is_equilibrium"],r)
                    self.assertGreater(r["stability"]["smallest_global_tangent_eigenvalue"],0.)
                if t>=6:self.assertEqual(r["status"],"BLOCKED_FULL_CURVE_DOMAIN")
                rows.append(r)
        # One independent simultaneous biaxial example, real P-delta (not eta).
        r=m.member_witness(self.c,0,basis=m.MEAN,N=1134.,Mx=16.,My=-38.9,grid=16,nodes=5)
        self.assertIsNone(r["actual_U_t"])
        rows.append(r)
        print("MC_R6_MEMBER",json.dumps(rows,allow_nan=False))
