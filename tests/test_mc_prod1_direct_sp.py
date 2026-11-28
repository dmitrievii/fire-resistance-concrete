import copy
import math
import json
import unittest
from rc_fire.integration import mc_prod1_direct_sp as m
from rc_fire.integration import mc_r3_reconciliation as mc3
from rc_fire.mechanics.sp2026_nominal_member import exact_sp5_nominal_axis
from test_mc_r3_reconciliation import inputs
from test_mc_r2_reduced import KW

OP={"action_contract":KW["action_contract"],"creep_by_axis":KW["creep_by_axis"],"area_method":"contour"}

class TestProd1(unittest.TestCase):
    def test_ambient_manual(self):
        c=inputs();q=m.assess(c,0,**OP)
        self.assertEqual(q["state"],m.WITHIN,q)
        A=.36-6*math.pi*.01**2
        I=.6**4/12-6*(math.pi*.01**2*.25**2+math.pi*.01**4/4)
        self.assertAlmostEqual(q["net_area_m2"],A,delta=2e-7)
        self.assertAlmostEqual(q["I_bending_m4"],I,delta=2e-8)
        for row in q["sections"]:
            N=row["N_kN"];x=row["nominal"]["x"]
            self.assertAlmostEqual(row["M0_kNm"],max(abs(row["M_input_kNm"]),N*.02))
            s=exact_sp5_nominal_axis(N_kN=N,fck_MPa=30.,fcd_MPa=30.,
                Ecd_MPa=q["concrete"]["EI_bend"]/q["I_bending_m4"]/1000,
                Es_MPa=q["bars"][0]["E"],Ic_m4=q["I_bending_m4"],
                Is_m4=x["EIs_kNm2"]/1000/q["bars"][0]["E"],Ac_m2=q["net_area_m2"],
                length_m=c["length_m"],mu=c["mu_x"],effective_creep_phi=.2)
            self.assertAlmostEqual(x["Ncrit_kN"],s["Ncr_kN"],places=7)
            self.assertAlmostEqual(row["capacity"]["N_kN"],N,places=5)
        print("MC_PROD1_AMBIENT",json.dumps(q,allow_nan=False))
    def test_mathcad_reproduction_separate(self):
        q=mc3.historical_reference()
        self.assertAlmostEqual(q["axes"]["x"]["steel_reference_MRd_kNm"],421.350648996387)
        self.assertAlmostEqual(q["axes"]["x"]["legacy_ratio"],.3861,delta=.0001)
        self.assertAlmostEqual(q["axes"]["y"]["legacy_ratio"],.4154,delta=.0001)
    def test_material_basis_and_scope(self):
        c=inputs()
        a=m.assess(c,90,**OP);b=m.assess(c,90,**OP,retained_basis="mathcad_ambient")
        k=m.assess(c,90,**{**OP,"area_method":"k27_cross"})
        self.assertEqual(a["state"],m.WITHIN,a)
        self.assertEqual(b["state"],m.WITHIN,b)
        self.assertLess(a["concrete"]["fc_mean"],b["concrete"]["fc_mean"])
        self.assertLess(a["concrete"]["EI_bend"],b["concrete"]["EI_bend"])
        self.assertEqual(a["bars"],b["bars"])
        self.assertEqual(k["state"],m.WITHIN,k)
        self.assertAlmostEqual(k["gross_area_m2"],k["K27"]["remaining_area_m2"],places=10)
        c["sections"][1]["My_kNm"]=1.
        self.assertIn("BIAXIAL",m.assess(c,90,**OP)["reason"])
        print("MC_PROD1_BASIS",json.dumps([a,b,k],allow_nan=False))
    def test_engineering_history_and_stability(self):
        c=inputs();c["sections"][1]["Mx_kNm"]=200.
        a=m.history(c,end_minute=90,required_minutes=45,**OP)
        b=m.history(c,end_minute=90,required_minutes=45,**{**OP,"area_method":"k27_cross"})
        self.assertIsNotNone(a["engineering_limit_interval_min"],a)
        self.assertEqual(a["engineering_limit_interval_min"][1]-a["engineering_limit_interval_min"][0],1)
        self.assertIsNone(a["actual_t_R_minutes"])
        self.assertIsNotNone(b["first_unknown_minute"])
        self.assertFalse(a["production_admitted"])
        print("MC_PROD1_HISTORY",json.dumps([a,b],allow_nan=False))
        c=inputs();c["length_m"]=100.
        q=m.assess(c,0,**OP)
        self.assertEqual(q["state"],m.EXCEEDED,q)
        self.assertIsNone(q["engineering_utilization"])
        self.assertGreaterEqual(q["utilization_lower_bound"],1)
    def test_targeted_convergence(self):
        c=inputs();c["sections"][1]["Mx_kNm"]=200.
        rows=[]
        for t in (30,45,60,70,90):
            for strips,order in ((48,8),(96,12),(192,16)):
                q=m.assess(c,t,**OP,strips=strips,order=order)
                self.assertIn(q["state"],(m.WITHIN,m.EXCEEDED),q)
                rows.append({"t":t,"strips":strips,"order":order,"U":q["engineering_utilization"],
                    "area":q["net_area_m2"],"Ncrit":q["sections"][-1]["nominal"]["y"]["Ncrit_kN"],
                    "MR":q["sections"][-1]["capacity"]["M_Rd_kNm"]})
        print("MC_PROD1_CONVERGENCE",json.dumps(rows,allow_nan=False))

    def test_practical_limit_recheck_and_realistic_compression(self):
        c=inputs();c["sections"][1]["Mx_kNm"]=200.
        histories=[]
        for strips,order in ((96,12),(192,16)):
            h=m.history(c,end_minute=90,required_minutes=45,**OP,strips=strips,order=order)
            self.assertEqual(h["engineering_limit_interval_min"],[71,72],h)
            histories.append({"strips":strips,"order":order,"interval":h["engineering_limit_interval_min"],
                "U71":h["rows"][-2]["U_engineering"],"U72":h["rows"][-1]["U_engineering"]})
        # Same geometry and loads as the earlier synthetic B case, but
        # first-order section verification with actual min. eccentricity.
        c=inputs();c.update(length_m=13.7)
        c["sections"]=[{"id":"bottom","z_m":0.,"N_kN":527.16,"Mx_kNm":6.5,"My_kNm":0.}]
        rows=[]
        for t in (0,30,45,60,90):
            q=m.assess(c,t,**OP,strips=96,order=12)
            self.assertIn(q["state"],(m.WITHIN,m.EXCEEDED),q)
            s=q["sections"][0]
            rows.append({"t":t,"state":q["state"],"M0":s["M0_kNm"],"M2":s["M2_kNm"],
                 "U":q["engineering_utilization"],"U_lower":q["utilization_lower_bound"],
                 "Ncrit_x":s["nominal"]["x"]["Ncrit_kN"],"Ncrit_y":s["nominal"]["y"]["Ncrit_kN"],
                 "MR":s["capacity"]["M_Rd_kNm"] if s["capacity"] else None})
        print("MC_PROD1_LIMIT_RECHECK",json.dumps({"histories":histories,"slender":rows},allow_nan=False))
