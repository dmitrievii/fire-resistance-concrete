"""Reports from the actual restricted direct-SP result; original approved DOCX
frame/stamp retained. Never invoke legacy Mathcad/parametric mechanics.
"""
from pathlib import Path
import tempfile
import io
import math
import numpy as np
from matplotlib.figure import Figure
from matplotlib.patches import Circle
from docx.shared import Cm
from multicolumn_r05.project_reports import MASTER,init_master,finish,pdf_from_docx
from multicolumn_r05.parametric_report import add_heading,add_text,add_table,add_equation,number
from rc_fire.integration.mc_prod_thermal_output import field,history,chart_series
from rc_fire.materials.normative import resolve_materials
from multicolumn_r05.mc_prod_messages import label as status_label,reason,interval_text,valid_u_rows,stop_text,INTERPRETATIONS_RU

STATUS={"ENGINEERING_CHECK_WITHIN_ONLY":"Механические критерии выполнены в проверенном интервале",
        "MECHANICAL_LIMIT_NOT_SATISFIED":"Механический критерий не выполнен",
        "ENGINEERING_CHECK_UNRESOLVED":"Расчёт не завершён в области применимости"}

def n(v,d=3):return "—" if v is None else number(v,d)
def picture(doc,fig,width=15.0):
    buf=io.BytesIO();fig.savefig(buf,format="png",dpi=150,bbox_inches="tight")
    buf.seek(0);doc.add_picture(buf,width=Cm(width))

def thermal_picture(doc,f):
    fig=Figure(figsize=(6,5));ax=fig.subplots()
    im=ax.pcolormesh(f["x"],f["y"],np.ma.masked_invalid(f["z"]),cmap="inferno",vmin=20,vmax=1220,shading="auto")
    fig.colorbar(im,ax=ax,label="Температура, °C")
    z=f["z"];crit=f["critical_C"]
    if crit is not None and np.isfinite(z).any() and np.nanmin(z)<crit<np.nanmax(z):
        ax.contour(f["x"],f["y"],z,levels=[crit],colors=["cyan"],linewidths=1.5)
    for b in f["bars"]:
        ax.add_patch(Circle((b["x_mm"],b["y_mm"]),b["diameter_mm"]/2,facecolor="white",edgecolor="black"))
        ax.annotate(b["id"]+" "+n(b["T_C"],0)+"°C",(b["x_mm"],b["y_mm"]),xytext=(0,8),textcoords="offset points",ha="center",fontsize=7,color="white",bbox={"facecolor":"black","alpha":.6,"pad":1,"edgecolor":"none"})
    ax.set_aspect("equal");ax.set_xlabel("y, мм");ax.set_ylabel("z, мм")
    ax.set_title(f"Прогрев при t = {f['t']:g} мин")
    picture(doc,fig)

def history_picture(doc,rows):
    fig=Figure(figsize=(7,3.8));ax=fig.subplots()
    for label,v in chart_series(rows).items():ax.plot([r["t"] for r in rows],[np.nan if x is None else x for x in v],label=label)
    ax.set_xlabel("Время, мин");ax.set_ylabel("Температура, °C");ax.grid(alpha=.25);ax.legend(fontsize=7)
    picture(doc,fig)

def add_result(doc,r):
    c=r["column"];h=r["history"];q=r["required_snapshot"];o=r["options"]
    t=o["required_minutes"];end=o["end_minute"]
    add_heading(doc,c["name"]+" — расчёт огнестойкости",1)
    add_text(doc,"СП 2.02.05-2026; СП 5.03.01-2020. Метод критической изотермы, п. 8.2.21. Инженерная проверка с ограниченной областью применимости.")
    add_heading(doc,"1. Исходные данные",2)
    add_table(doc,["Параметр","Значение"],[
        ("Сечение, мм",f"{c['b_mm']:g} × {c['h_mm']:g}"),("Длина, м",n(c["length_m"])),
        ("Бетон",c["concrete"]),("Арматура",c["steel_grade"]),
        ("Защитный слой до хомута, мм",n(c["cover_mm"])),("Диаметр хомута, мм",n(c["stirrup_mm"])),
        ("μy / μz",f"{c['mu_x']:g} / {c['mu_y']:g}"),("Требование",f"R{t}"),("Горизонт, мин",end),
        ("Стороны нагрева",", ".join(c["thermal_spec"]["exposed_faces"])),
        ("Влажность бетона, %",c["thermal_spec"]["moisture_mass_pct"]),
        ("Сухая плотность, кг/м³",c["thermal_spec"]["dry_density_kg_m3"]),
        ("RH среды, %",c["annex_l_spec"]["relative_humidity_pct"]),
        ("φef,y / φef,z",f"{o['creep_by_axis']['x']:.4f} / {o['creep_by_axis']['y']:.4f}")])
    add_table(doc,["Сечение","z, м","N, кН","My, кН·м","Mz, кН·м"],
        [(s.get("name",s["id"]),n(s["z_m"]),n(s["N_kN"]),n(s["Mx_kNm"]),n(s["My_kNm"])) for s in c["sections"]])
    add_table(doc,["Стержень","y, мм","z, мм","Ø, мм"],
        [(b["id"],n(b["x_mm"],1),n(b["y_mm"],1),n(b["diameter_mm"],1)) for b in c["bars"]])
    mat=resolve_materials(c)
    if mat.get("concrete"):
        m=mat["concrete"];add_text(doc,f"СП 5, табл. 6.1/6.3: fck = {n(m.get('f_ck_MPa'))} МПа; Ecm = {n(m.get('E_cm_GPa'))} ГПа.")
    creep=c.get("source_assumptions",{}).get("creep",{})
    if creep.get("mode")=="auto" and "phi_infty" in creep:
        add_text(doc,"СП 5, табл. 6.5 и (8.64):")
        add_equation(doc,"",[f"h₀ = 2Ac/u = {n(creep.get('h0_mm'))} мм; φ(50,t₀) = {n(creep['phi_infty'],5)}"])
        for axis,label,ratio in (("x","y","ratio_y"),("y","z","ratio_z")):
            add_equation(doc,"",[f"φef,{label} = φ(50,t₀)·M₀Eqp/M₀Ed = {n(creep['phi_infty'],5)}·{n(creep.get(ratio))} = {n(o['creep_by_axis'][axis],5)}"])
        add_text(doc,f"t₀ = {creep.get('age_days')} сут; цемент {creep.get('cement')}; RH таблицы {creep.get('table_reference_rh_pct')}%; принятое отношение моментов является исходным допущением.")
    add_heading(doc,"2. Теплотехнический расчёт",2)
    add_text(doc,"СП 2.02.05-2026, приложение К: К.1, К.4–К.12. Температуры арматуры определены с принятой интерпретацией К.5 (расстояние до поверхности стержня).")
    try:
        f=field(c,t)
        co=f["coefficients"]
        add_equation(doc,"",[f"a_red = {n(co.get('a_red_m2_h'),7)} м²/ч; l = √(12·a_red·t/60) = {n(math.sqrt(12*co['a_red_m2_h']*t/60),5)} м"])
        add_text(doc,f"Критическая температура бетона: {n(f['critical_C'],0)} °C; поле по {f['equation']}. Доля допустимых узлов поля: {100*f['valid_fraction']:.1f}%. Недопустимые точки не показаны.")
        thermal_picture(doc,f)
        add_table(doc,["Стержень","Температура, °C"],[(b["id"],n(b["T_C"],1)) for b in f["bars"]])
        history_picture(doc,history(c,end))
    except (ValueError,TypeError,KeyError,ArithmeticError) as exc:
        add_text(doc,"Тепловое поле не определено: "+str(exc))
    add_heading(doc,"3. Расчёт несущей способности при требуемом времени",2)
    if q.get("sections"):
        if q.get("pure_axial_independent_planes"):
            add_text(doc,"Центральное сжатие: независимые расчёты в двух плоскостях с минимальными эксцентриситетами. Приведено определяющее направление каждого сечения. Это инженерный конверт, не двухосный расчёт сопротивления.")
            add_table(doc,["Ось","Сечение","M₀, кН·м","MII, кН·м","MRd, кН·м","U"],[({"x":"y","y":"z"}[a],s["id"],n(s["M0_kNm"]),n(s["M2_kNm"]),n((s["capacity"] or {}).get("M_Rd_kNm")),n(s["engineering_utilization"],5)) for a,v in q["pure_axial_axis_checks"].items() for s in v["sections"]])
        add_text(doc,f"Редуцированная площадь бетона Ac,fi = {n(q.get('net_area_m2'),6)} м²; критическая температура {n(q.get('critical_C'),0)} °C.")
        add_table(doc,["Стержень","θs, °C","fy, МПа","Es, МПа"],
            [(b["id"],n(b["T_C"],1),n(b["fy"],1),n(b["E"],1)) for b in q["bars"]])
        for s in q["sections"]:
            add_heading(doc,"Сечение "+s["id"]+" · ось "+{"x":"y","y":"z"}.get(s.get("bending_axis",q.get("axis")),"—"),2)
            add_equation(doc,"",[f"e_min = max(h/30; 0,020) = {n(s['minimum_eccentricity_m'],5)} м"])
            add_equation(doc,"",[f"|M₀| = max(|M|; N·e_min) = max({n(abs(s['M_input_kNm']))}; {n(s['N_kN'])}·{n(s['minimum_eccentricity_m'],5)}) = {n(abs(s['M0_kNm']))} кН·м"])
            for ax,label in (("x","y"),("y","z")):
                v=s["nominal"][ax];add_text(doc,"Ось "+label+" — СП 5, 8.54–8.64, адаптация к нагретому сечению.")
                add_equation(doc,"",[f"k_c = k₁·k₂/(1+φef) = {n(v['k1'],5)}·{n(v['k2'],5)}/(1+{n(v['phi_eff'],5)}) = {n(v['kc'],5)}"])
                add_equation(doc,"",[f"B = k_c·EI_c + EI_s = {n(v['kc'],5)}·{n(v['EIc_kNm2'])} + {n(v['EIs_kNm2'])} = {n(v['B_kNm2'])} кН·м²"])
                add_equation(doc,"",[f"Ncr = π²·B/l₀² = π²·{n(v['B_kNm2'])}/{n(v['l0_m'])}² = {n(v['Ncrit_kN'])} кН"])
                add_equation(doc,"",[f"η = 1/(1−N/Ncr) = {n(v['eta'],5)}"])
            add_text(doc,"MII = "+n(s["M2_kNm"])+" кН·м; MRd(N,t) = "+n((s["capacity"] or {}).get("M_Rd_kNm"))+" кН·м.")
            add_table(doc,["Критерий","Коэффициент"],[(status_label(k),n(v,5)) for k,v in s["ratios"].items()])
            add_text(doc,"U = "+n(s["engineering_utilization"],5)+"; определяющий критерий: "+status_label(s["governing_check"]))
    else:add_text(doc,"Расчёт сечения не определён: "+reason(q.get("reason")))
    add_heading(doc,"4. Использование во времени",2)
    add_text(doc,stop_text(h),bold=h.get("first_unknown_minute") is not None)
    if valid_u_rows(h):
        fig=Figure(figsize=(7,3.5));ax=fig.subplots()
        ax.plot([a["t"] for a in h["rows"]],[100*a["U_engineering"] if a["U_engineering"] is not None else np.nan for a in h["rows"]],label="U(t)",marker="o" if len(valid_u_rows(h))==1 else None)
        ax.axhline(100,linestyle="--",color="black",label="Предел")
        ax.set_xlim(0,max(1,h["rows"][-1]["t"]));ax.set_ylim(bottom=0)
        ax.set_xlabel("Время, мин");ax.set_ylabel("Использование, %");ax.grid(alpha=.25);ax.legend()
        picture(doc,fig)
    else:
        add_text(doc,"Нет вычисленных значений U(t). График не строится.")
    add_table(doc,["t, мин","U","Статус","Причина / критерий"],[(a["t"],n(a["U_engineering"],5),status_label(a["state"]),
        reason(a["reason"]) if a.get("reason") else "; ".join(status_label(k) for k in a.get("governing_checks",[]))) for a in h["rows"]])
    add_heading(doc,"5. Хрупкое разрушение — приложение Л",2)
    ann=r["annex_l"];add_text(doc,"F = "+n(ann.get("F"),4)+"; "+status_label(ann["status"])+".")
    if ann.get("protection_required"):add_text(doc,"F > 4: требуются защитные мероприятия по Л.6.",bold=True)
    details=ann.get("details",{});add_table(doc,["Параметр","Значение"],[(k,str(v)) for k,v in details.get("coefficients",{}).items()])
    add_heading(doc,"6. Выводы и ограничения",2)
    add_text(doc,STATUS[r["engineering_status"]]+". Интервал расчётного предела: "+interval_text(r)+". Нормативное соответствие R не установлено.",bold=True)
    if h.get("first_unknown_minute") is not None:add_text(doc,stop_text(h),bold=True)
    add_heading(doc,"Условия применимости и допущения",2)
    for k in r["interpretations"]:add_text(doc,INTERPRETATIONS_RU.get(k,k))
    for code in r["blockers"]:add_text(doc,"• "+status_label(code))
    add_text(doc,"SHA-256: "+r["input_sha256"])

def create_report(reports,*,missing=(),pdf=False):
    """One or multiple computed reports, no silent substitution of missing cases."""
    if not reports:raise ValueError("Нет рассчитанных конструкций")
    doc=init_master(MASTER)
    add_heading(doc,"РАСЧЁТ ОГНЕСТОЙКОСТИ ЖЕЛЕЗОБЕТОННЫХ КОЛОНН",1)
    if len(reports)>1 or missing:
        add_heading(doc,"Обзор конструкций",2)
        add_table(doc,["Колонна","Сечение, мм","Rтреб","U при Rтреб","Интервал, мин","Статус"],
            [(r["column"]["name"],f"{r['column']['b_mm']:g}×{r['column']['h_mm']:g}",r["options"]["required_minutes"],
              n(r["required_snapshot"].get("engineering_utilization")),str(r["engineering_limit_interval_min"]),STATUS[r["engineering_status"]]) for r in reports]+
            [(m,"—","—","—","—","Не рассчитано") for m in missing])
    for i,r in enumerate(reports):
        if i:doc.add_page_break()
        add_result(doc,r)
    with tempfile.TemporaryDirectory() as td:
        target=Path(td)/"report.docx";finish(doc,target,MASTER)
        data=target.read_bytes()
        if pdf:return pdf_from_docx(target).read_bytes()
        return data
