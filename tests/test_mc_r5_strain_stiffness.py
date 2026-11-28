import json
import math
import unittest
from rc_fire.integration import mc_r5_strain_stiffness as m
from rc_fire.integration import mc_r4a_cross_verification as mc4a
from rc_fire.integration import sp_prod1_engineering as prod
from rc_fire.mechanics.sp_prod1_bounded_section import PASS,FAIL,UNKNOWN
from test_mc_r3_reconciliation import inputs

CREEP={"x":.2,"y":.4}
TIMES=(0,5,6,15,16,30,42,43,60,90)

def compact(r):
    s=r.get("section") or {}
    d=s.get("unrestricted_equilibrium_diagnostic") or {}
    return {"status":r["status"],"Ncr_y":r["nominal"]["y"]["Ncrit_kN"],
            "Ncr_x":r["nominal"]["x"]["Ncrit_kN"],
            "q_permille":s.get("q_permille"),
            "residual_kN":s.get("residual_kN"),
            "certificate":s.get("certificate"),
            "certificate_margin":s.get("certificate_margin"),
            "governing":s.get("governing_constraint"),
            "unrestricted_governing":d.get("governing_constraint"),
            "unrestricted_residual":d.get("residual_kN")}

class TestMC5(unittest.TestCase):
    def setUp(self):
        self.c=mc4a.matched_column(inputs(),527.16,6.5)
        self.actions=(527.16,6.5,0.)

    def test_active_front_temperature_and_steel_exclusion(self):
        for t in (0,5,6,15):
            self.assertEqual(m.active_front(self.c,t),[])
        for t in (16,30,60,90):
            pts=m.active_front(self.c,t)
            self.assertGreater(len(pts),0)
            for p in pts:
                self.assertLessEqual(abs(p["temperature_residual_C"]),1e-6)
                self.assertEqual(p["temperature_C"],800.)
                for bar in self.c["bars"]:
                    self.assertGreaterEqual(math.hypot(p["x_mm"]-bar["x_mm"],p["y_mm"]-bar["y_mm"])+1e-8,bar["diameter_mm"]/2)
        print("MC_R5_FRONT",json.dumps([{"t":t,"points":len(m.active_front(self.c,t))} for t in TIMES]))

    def test_mesh_eigenstrain_and_front_campaign(self):
        rows=[];ledger_rows=[]
        for t in TIMES:
            for n in (8,16,32,64):
                r=m.audit(self.c,t,self.actions,grid=n,creep=CREEP,counterfactual=n==32)
                self.assertIsNone(r["actual_t_R_minutes"])
                self.assertFalse(r["normative_claim"])
                g=r["geometry"]
                self.assertAlmostEqual(g["Ac"]+sum(math.pi*(b["diameter_mm"]/2000)**2 for b in self.c["bars"]),.36,places=10)
                row={"t":t,"grid":n,"front_count":r["front_count"],"EIc":g["EIc"],
                     "hot_axial_concrete_kN":g["hot_axial_concrete_kN"],
                     "base":compact(r["base"]),"front":compact(r["front"])}
                if n==32:
                    row["zero_eigenstrain_counterfactual"]=compact(r["zero_eigenstrain_counterfactual"])
                    ledger_rows.append(r)
                if r["front"]["status"]==PASS:
                    self.assertLessEqual(r["front"]["section"]["residual_kN"],1e-4)
                if r["front"]["status"]==FAIL:
                    self.assertGreater(r["front"]["section"]["certificate_margin"],r["front"]["section"]["numerical_allowance"])
                rows.append(row)
        self.assertEqual(len(rows),40)
        self.assertEqual(rows[0]["front"]["status"],PASS)
        l=m.event_ledger(ledger_rows)
        self.assertFalse(l["physical_recovery_established"])
        self.assertIsNone(l["actual_t_R_minutes"])
        print("MC_R5_MESH",json.dumps(rows,allow_nan=False))
        print("MC_R5_LEDGER",json.dumps(l,allow_nan=False))

    def test_independent_stiffness_quadrature(self):
        rows=[]
        for t in (0,6,16,30,60,90):
            refs=[]
            for n in (96,192,384):
                r=m.stiffness_reference(self.c,t,order=n)
                self.assertAlmostEqual(r["Ac"]+sum(math.pi*(b["diameter_mm"]/2000)**2 for b in self.c["bars"]),.36,places=10)
                if t==0:
                    self.assertAlmostEqual(r["EIc"]["x"],1000*41000/1.2*r["Ic"]["x"],places=5)
                    self.assertAlmostEqual(r["EIc"]["y"],1000*41000/1.2*r["Ic"]["y"],places=5)
                Ncrit={a:prod.nominal(r,self.actions[0],13.7,self.c["mu_"+a],(a,CREEP[a]))["Ncrit_kN"] for a in ("x","y")}
                refs.append({"order":n,"EIc":r["EIc"],"EIs":r["EIs"],"Ncrit":Ncrit,"hot_axial_concrete_kN":r["hot_axial_concrete_kN"]})
            rows.append({"t":t,"refs":refs})
        print("MC_R5_QUADRATURE",json.dumps(rows,allow_nan=False))

    def test_governing_axial_and_biaxial_cases(self):
        rows=[]
        for actions in ((1134.,16.,0.),(1134.,16.,-38.9)):
            for t in (0,6,24,25,30,90):
                r=m.audit(self.c,t,actions,grid=32,creep=CREEP,counterfactual=True)
                self.assertIsNone(r["actual_t_R_minutes"])
                self.assertFalse(r["normative_claim"])
                rows.append({"actions":actions,"t":t,"front":compact(r["front"]),
                             "zero_eigenstrain_counterfactual":compact(r["zero_eigenstrain_counterfactual"])})
        print("MC_R5_GOVERNING",json.dumps(rows,allow_nan=False))

    def test_load_path_recomputes_nominal_amplification(self):
        rows=[]
        for t in (0,6,90):
            for actions in ((527.16,6.5,0.),(1134.,16.,-38.9)):
                r=m.load_path(self.c,t,actions,grid=32,creep=CREEP,factors=(.25,.5,.75,1.,1.25,1.5,2.))
                self.assertTrue(r["eta_recomputed_for_each_load"])
                self.assertIsNone(r["actual_global_capacity"])
                self.assertIsNone(r["actual_t_R_minutes"])
                self.assertNotEqual(r["rows"][0]["nominal"]["y"]["Ncrit_kN"],r["rows"][1]["nominal"]["y"]["Ncrit_kN"])
                for q in r["rows"]:
                    if "M2_kNm" in q:
                        for i,a in enumerate(("x","y")):
                            self.assertAlmostEqual(q["M2_kNm"][i],q["M0_kNm"][i]*q["nominal"][a]["eta"])
                rows.append({"t":t,"actions":actions,"rows":[{"factor":q["factor"],**compact(q)} for q in r["rows"]]})
        print("MC_R5_PATH",json.dumps(rows,allow_nan=False))
