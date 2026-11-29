import unittest
import json
from pathlib import Path
from rc_fire.integration import mc_prod2_release as r
from test_mc_r3_reconciliation import inputs
from test_mc_r2_reduced import KW
from streamlit.testing.v1 import AppTest

ROOT=Path(__file__).resolve().parents[1]
OP=dict(required_minutes=45,end_minute=90,area_method="contour",creep_by_axis=KW["creep_by_axis"],action_contract=KW["action_contract"])
class ReleaseTests(unittest.TestCase):
    def test_limit_and_protection_separate(self):
        c=inputs();c["sections"][1]["Mx_kNm"]=200.
        q=r.calculate(c,**OP)
        self.assertEqual(q["engineering_limit_interval_min"],[71,72])
        self.assertEqual(q["engineering_status"],"ENGINEERING_CHECK_WITHIN_ONLY")
        self.assertTrue(q["annex_l"]["protection_required"])
        self.assertIn("PROTECTION_REQUIRED_NOT_MODELLED",q["blockers"])
        self.assertFalse(q["normative_claim"]);self.assertIsNone(q["actual_t_R_minutes"])
        self.assertEqual(q["input_sha256"],r.fingerprint(q["column"],q["options"]))
        self.assertEqual(c["fire_minutes"],90.)
        json.dumps(q,allow_nan=False)
        print("MC_PROD2_LIMIT",json.dumps({k:q[k] for k in ("engineering_status","engineering_limit_interval_min","endpoint_refinement","blockers")}))
    def test_scope_and_k27_no_fallback(self):
        c=inputs();c["sections"][1]["My_kNm"]=1.
        q=r.calculate(c,**OP)
        self.assertEqual(q["engineering_status"],"ENGINEERING_CHECK_UNRESOLVED")
        self.assertEqual(q["history"]["first_unknown_minute"],0)
        q=r.calculate(inputs(),**{**OP,"area_method":"k27_cross"})
        self.assertEqual(q["history"]["first_unknown_minute"],8)
        self.assertIsNone(q["engineering_limit_interval_min"])
        with self.assertRaises(ValueError):r.calculate(inputs(),**{**OP,"action_contract":{}})
    def test_all_sections_and_no_implicit_zero(self):
        c=inputs();q=r.extra_sections(c,"additional; 1,5; 100; 300; 0")
        self.assertEqual(len(q["sections"]),3);self.assertEqual(len(c["sections"]),2)
        for v in ("a; 1; 100; ; 0","a; 4; 100; 0; 0","a; 1; nan; 0; 0","top; 1; 100; 0; 0"):
            with self.assertRaises(ValueError):r.extra_sections(c,v)
        z=r.calculate(q,**OP)
        self.assertEqual(z["engineering_status"],"MECHANICAL_LIMIT_NOT_SATISFIED")
    def test_documented_inputs_do_not_override_method(self):
        c=inputs();c["thermal_spec"]["moisture_mass_pct"]=2.5
        q=r.calculate(c,**{**OP,"end_minute":45},project_source="synthetic test source",
            sand_documented=True,moisture_source="synthetic measurement")
        self.assertNotIn("NATURAL_SAND_ASSUMPTION",q["blockers"])
        self.assertEqual(q["column"]["annex_l_spec"]["measured_Wc_kg_kg"],.025)
        self.assertEqual(q["regulatory_status"],"NOT_ESTABLISHED")
        self.assertFalse(q["production_admitted"])
    def test_streamlit_default_and_real_result(self):
        a=AppTest.from_file(str(ROOT/"streamlit_app.py"),default_timeout=120).run()
        self.assertFalse(a.exception,repr(list(a.exception)))
        self.assertFalse(any(x.label=="Метод расчёта" for x in a.radio))
        self.assertFalse(any("архив" in x.value.lower() for x in a.get("caption")))
        a.session_state["mc_prod2_method"]="Исследовательские расчёты (архив)"
        a.run()
        self.assertFalse(a.exception)
        self.assertFalse(any(x.label=="Метод расчёта" for x in a.radio))
        self.assertFalse(any("SP-R.3" in x.label for x in a.expander))
        self.assertTrue(any(x.label=="Класс арматуры" and "S400" in x.options for x in a.selectbox))
        self.assertTrue(a.get("plotly_chart"))
        next(x for x in a.checkbox if x.label.startswith("Указать координаты отдельных")).set_value(True).run()
        self.assertFalse(a.exception,repr(list(a.exception)))
        self.assertFalse(a.error,repr(list(a.error)))
        # AppTest does not expose editable dataframes as ordinary dataframe
        # elements in every Streamlit version. Verify the actual widget state.
        editor_key="r07_custom_bar_positions_c1_600_600_20_10_20_3_2"
        self.assertIn(editor_key,a.session_state)
        self.assertTrue(a.get("plotly_chart"))
        next(x for x in a.checkbox if x.label.startswith("Указать координаты отдельных")).set_value(False).run()
        next(x for x in a.button if x.label.startswith("+ Добавить сечение")).click().run()
        self.assertEqual(len([x for x in a.number_input if x.label=="N, кН"]),2)
        next(x for x in a.button if x.label.startswith("− Удалить последнее")).click().run()
        self.assertEqual(len([x for x in a.number_input if x.label=="N, кН"]),1)
        next(x for x in a.number_input if x.label=="N, кН").set_value(50.)
        next(x for x in a.number_input if x.label=="My, кН·м").set_value(2.)
        self.assertEqual(next(x for x in a.number_input if x.label=="Mz, кН·м").value,0.)
        next(x for x in a.selectbox if x.label=="Класс арматуры").set_value("S400")
        next(x for x in a.number_input if x.label=="Стержней по левой/правой грани").set_value(2)
        next(x for x in a.number_input if x.label=="Горизонт определения предела, мин").set_value(30)
        next(x for x in a.selectbox if x.label=="Требуемая огнестойкость").set_value(30)
        next(x for x in a.button if x.label=="Рассчитать огнестойкость").click().run()
        self.assertFalse(a.exception,repr(list(a.exception)))
        self.assertFalse(a.error,repr(list(a.error)))
        q=a.session_state["mc_prod2_last_c1"]
        self.assertEqual(q["engineering_status"],"ENGINEERING_CHECK_WITHIN_ONLY",q["history"])
        self.assertTrue(any("Расчёт по СП" in x.value for x in a.subheader))
        self.assertTrue(any("Температурное поле сечения" in x.value for x in a.subheader))
        self.assertGreaterEqual(len(a.get("plotly_chart")),3)
        self.assertTrue(any(x.label=="Сформировать отчёт" for x in a.button))
        self.assertFalse(q["production_admitted"])
        self.assertEqual(q["column"]["steel_grade"],"S400")
        self.assertEqual(q["column"]["sections"][0]["My_kNm"],0.)
        self.assertEqual(q["column"]["source_assumptions"]["creep"]["mode"],"auto")
        self.assertGreater(q["options"]["creep_by_axis"]["x"],0.)
        self.assertEqual(q["options"]["creep_by_axis"],q["column"]["source_assumptions"]["creep"]["creep_by_axis"])
        next(x for x in a.number_input if x.label=="N, кН").set_value(None)
        next(x for x in a.button if x.label=="Рассчитать огнестойкость").click().run()
        self.assertTrue(a.error);self.assertNotIn("mc_prod2_last_c1",a.session_state)

class AutomaticCreepTests(unittest.TestCase):
    def test_table_nodes_and_corrections(self):
        from rc_fire.mechanics.mc_prod_creep import table65
        q=table65(28,"N",200,50,35,"S3")
        self.assertAlmostEqual(q["phi_infty"],2.2)
        q=table65(32,"L",500,50,30,"V3")
        self.assertAlmostEqual(q["phi_infty"],1.9*(35/30)**.75*.7)
        q=table65(23,"R",250,80,35,"S5")
        self.assertAlmostEqual(q["phi_infty"],1.6*1.2)
        q=table65(28,"N",200,65,35,"S2")
        self.assertAlmostEqual(q["phi_infty"],(2.2+1.6)/2*.8)
    def test_automatic_routes_and_ratios(self):
        from rc_fire.mechanics.mc_prod_creep import automatic
        k=dict(b_mm=600,h_mm=600,rh=50,concrete_class="C30/37",consistency="V3")
        a=automatic(**k)
        self.assertEqual(a["h0_mm"],300.)
        self.assertEqual(a["method"],"SP5_TABLE_6_5")
        self.assertAlmostEqual(a["phi_infty"],2.1*(35/30)**(0.79+(.75-.79)/3)*.7)
        b=automatic(**{**k,"rh":44},ratio_y=.5,ratio_z=1.5)
        self.assertEqual(b["method"],"SP5_TABLE_6_5")
        self.assertEqual(b["table_reference_rh_pct"],50.)
        self.assertAlmostEqual(b["phi_infty"],a["phi_infty"])
        self.assertAlmostEqual(b["creep_by_axis"]["x"],b["phi_infty"]*.5)
        self.assertAlmostEqual(b["creep_by_axis"]["y"],b["phi_infty"]*1.5)
        c=automatic(**{**k,"rh":100})
        self.assertEqual(c["table_reference_rh_pct"],80.)
        self.assertLess(c["phi_infty"],b["phi_infty"])
        # Independently calculated literal B.3/B.7 diagnostic only.
        from rc_fire.mechanics.mc_prod_creep import annex_b
        d=annex_b(28,"N",300,44,38)
        self.assertAlmostEqual(d["phi_basic"],14.125542118692218,places=9)
        self.assertAlmostEqual(d["phi_drying"],1.0210676552090363,places=9)
        self.assertEqual(automatic(**k,open_perimeter_fraction=.5)["h0_mm"],600.)
        for changes in ({"rh":39},{"age_days":0},{"ratio_y":-1},{"open_perimeter_fraction":0},{"age_days":366},{"open_perimeter_fraction":.1}):
            with self.assertRaises(ValueError):automatic(**{**k,**changes})

class OutputTests(unittest.TestCase):
    def test_temperature_and_original_report(self):
        import io
        from zipfile import ZipFile
        from docx import Document
        from rc_fire.integration.mc_prod_thermal_output import field,history
        from multicolumn_r05.mc_prod_report import create_report,MASTER
        q=r.calculate(inputs(),**{**OP,"required_minutes":30,"end_minute":30})
        c=q["column"];f=field(c,30)
        by={b["id"]:b["T_C"] for b in f["bars"]}
        for b in q["required_snapshot"]["bars"]:self.assertAlmostEqual(by[b["id"]],b["T_C"],places=9)
        rows=history(c,30)
        self.assertEqual(len(rows),31);self.assertEqual(rows[0]["centre_C"],20.)
        self.assertEqual(rows[-1]["bars_C"],by)
        data=create_report([q],missing=["К2"])
        with ZipFile(MASTER) as src,ZipFile(io.BytesIO(data)) as dst:
            for name in src.namelist():
                if name.startswith(("word/footer","word/header")) and name.endswith(".xml"):self.assertEqual(src.read(name),dst.read(name))
        d=Document(io.BytesIO(data))
        text=" ".join(p.text for p in d.paragraphs)
        self.assertIn("Теплотехнический расчёт",text)
        self.assertIn("Нормативное соответствие R не установлено",text)
        self.assertGreaterEqual(len(d.inline_shapes),3)
        self.assertTrue(any("К2" in cell.text for table in d.tables for row in table.rows for cell in row.cells))

class FailedOutputTests(unittest.TestCase):
    def test_initial_failure_report_no_empty_utilization_plot(self):
        import io
        from docx import Document
        from multicolumn_r05.mc_prod_report import create_report
        from multicolumn_r05.mc_prod_messages import stop_text,valid_u_rows
        for mode in ("biaxial","axial"):
            c=inputs()
            for s in c["sections"]:
                if mode=="biaxial":s["My_kNm"]=5.
                else:s["Mx_kNm"]=s["My_kNm"]=0.
            q=r.calculate(c,**{**OP,"required_minutes":30,"end_minute":30})
            self.assertEqual(q["history"]["first_unknown_minute"],0)
            self.assertEqual(valid_u_rows(q["history"]),[])
            self.assertIsNone(q["actual_t_R_minutes"])
            self.assertIn("Начальное состояние",stop_text(q["history"]))
            doc=Document(io.BytesIO(create_report([q])))
            text=" ".join(p.text for p in doc.paragraphs)
            self.assertIn("Нет вычисленных значений U(t). График не строится.",text)
            self.assertIn("Интервал расчётного предела: Не установлен",text)
            self.assertIn("Введены моменты в обеих плоскостях" if mode=="biaxial" else "Во всех сечениях My = Mz = 0",text)
            self.assertEqual(len(doc.inline_shapes),2)
            self.assertNotIn("METHOD_INTERPRETATIONS_NOT_EXTERNALLY_APPROVED",text)
            self.assertNotIn("Clear distance to bar surface",text)

class AxialAndPresentationTests(unittest.TestCase):
    def test_pure_axial_independent_planes(self):
        from rc_fire.integration import mc_prod1_direct_sp as m
        c=inputs()
        c["bars"]=[b for b in c["bars"] if b["x_mm"]!=c["b_mm"]/2]
        self.assertEqual(len(c["bars"]),4)
        for s in c["sections"]:s["Mx_kNm"]=s["My_kNm"]=0.
        c["mu_x"]=.8;c["mu_y"]=1.2
        q=r.calculate(c,**{**OP,"required_minutes":5,"end_minute":5})
        self.assertEqual(q["engineering_status"],"ENGINEERING_CHECK_WITHIN_ONLY",q["history"])
        v=q["required_snapshot"]
        self.assertTrue(v["pure_axial_independent_planes"])
        self.assertEqual(set(v["pure_axial_axis_checks"]),{"x","y"})
        self.assertTrue(all(s["Mx_kNm"]==s["My_kNm"]==0 for s in q["column"]["sections"]))
        for a,w in v["pure_axial_axis_checks"].items():
            for s in w["sections"]:
                self.assertAlmostEqual(s["M0_kNm"],s["N_kN"]*.02)
                self.assertEqual(s["bending_axis"],a)
        self.assertAlmostEqual(v["engineering_utilization"],max(w["engineering_utilization"] for w in v["pure_axial_axis_checks"].values()))
    def test_temperature_grouping_and_annex_panel(self):
        from rc_fire.integration.mc_prod_thermal_output import chart_series
        s=chart_series([{"t":0,"centre_C":20.,"max_grid_C":20.,"bars_C":{"S1":20.,"S2":20.}},
                       {"t":1,"centre_C":20.,"max_grid_C":21.,"bars_C":{"S1":20.12345600001,"S2":20.12345600002}}])
        self.assertIn("Арматура S1, S2",s)
        self.assertEqual(len(s),3)
        self.assertEqual(s["Арматура S1, S2"][1],20.12345600001)
