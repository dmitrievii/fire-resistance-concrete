"""Restricted engineering release of direct SP, no regulatory certificate."""
import copy
import math
import hashlib
import json
from rc_fire.integration import mc_prod1_direct_sp as eng
from rc_fire.integration import mc_r3_reconciliation as mc3
from rc_fire.integration.mc_r2_reduced import CONTRACT

VERSION="MC-PROD.2-restricted-engineering-v1"
INTERPRETATIONS={
 "K5":"Clear distance to bar surface plus phi2*d; Mathcad regions 4110–4113; SP K.5 wording does not explicitly name centre/surface.",
 "K11":"Upper cap at 1 consistent with the final sentence of K.2.2 and Mathcad region 4172; printed 'not less than 1' is contradictory.",
 "geometry":"Explicit critical-isotherm inner contour strips, or K.27 area-matched cross. K.27 prescribes area, not inertia. Early negative depth is unresolved in cross mode.",
 "material":"SP 8.2.18 Table 9/10 factors applied inside retained section; linear interpolation is an engineering convention.",
 "strain":"SP 8.2.20 + SP5 sectional parabola and plane sections; no differential local thermal stress in reduced model; symmetric free expansion assumed, not a proof of 8.2.19 equivalence.",
 "stiffness":"SP5 8.54–8.62 adapted by hot weighted EI and mean hot strength; not a unique codified hot-section formula.",
 "axis":"8.2.21 same plane of symmetry at every station, two extreme bar layers; orthogonal nominal stability alone is not a biaxial resistance check.",
 "creep":"Separate declared effective creep coefficients for both axes under SP5 8.64; no automatic fire-load recombination.",
 "spalling":"Appendix L F>4 requires protection. L.5 unit interpretation remains conditional; measured moisture or exact L.2 nodes avoid that ambiguity."
}
def fingerprint(column,options):
    payload=json.dumps({"column":column,"options":options,"release":VERSION},sort_keys=True,ensure_ascii=False,allow_nan=False)
    return hashlib.sha256(payload.encode()).hexdigest()

def extra_sections(column,lines):
    """Semicolon-separated id; z; N; Mx; My, no implicit zero."""
    c=copy.deepcopy(column);used={s["id"] for s in c["sections"]}
    for raw in lines.splitlines():
        if not raw.strip():continue
        row=[v.strip() for v in raw.split(";")]
        if len(row)!=5 or not all(row):raise ValueError("ID; z; N; Mx; My — заполните все пять полей")
        name=row[0]
        if name in used:raise ValueError("Повтор ID сечения: "+name)
        z,N,Mx,My=[float(v.replace(",",".")) for v in row[1:]]
        if not all(map(math.isfinite,(z,N,Mx,My))) or not 0<=z<=c["length_m"] or N<=0:
            raise ValueError("Недопустимые координаты или усилия: "+name)
        used.add(name);c["sections"].append({"id":name,"name":name,"z_m":z,"N_kN":N,"Mx_kNm":Mx,"My_kNm":My})
    if len(c["sections"])>30:raise ValueError("До 30 расчётных сечений")
    return c

def calculate(column,*,required_minutes,end_minute,area_method,creep_by_axis,action_contract,
              project_source="",sand_documented=False,moisture_source=""):
    if type(required_minutes) is not int or type(end_minute) is not int or not 1<=required_minutes<=end_minute<=240:
        raise ValueError("Целые минуты: 1 ≤ Rrequired ≤ горизонт ≤ 240")
    if area_method not in ("contour","k27_cross"):raise ValueError("Выберите способ редуцирования")
    if not isinstance(action_contract,dict) or not all(action_contract.get(k) is True for k in CONTRACT):
        raise ValueError("Подтвердите исходную схему, усилия, несовершенства и равномерный нагрев")
    if set(creep_by_axis)!={"x","y"} or any(not math.isfinite(float(v)) or float(v)<0 for v in creep_by_axis.values()):
        raise ValueError("Введите φef по обеим осям")
    c=copy.deepcopy(column);c["fire_minutes"]=end_minute
    c["annex_l_spec"]=dict(c.get("annex_l_spec") or {})
    if not sand_documented:
        # Keep the requested default assumption for calculation, but never
        # elevate it to documented project evidence.
        c.setdefault("source_assumptions",{})["natural_sand"]="default_assumption_not_verified"
    if moisture_source.strip():
        wc=float(c["thermal_spec"]["moisture_mass_pct"])/100
        if not 0<wc<1:raise ValueError("Измеренная массовая влажность должна быть положительной")
        c["annex_l_spec"].update(measured_Wc_kg_kg=wc,moisture_measurement_source=moisture_source.strip())
    opts={"required_minutes":required_minutes,"end_minute":end_minute,"area_method":area_method,
          "creep_by_axis":dict(creep_by_axis),"action_contract":dict(action_contract),
          "project_source":project_source,"sand_documented":sand_documented,"moisture_source":moisture_source}
    kw=dict(area_method=area_method,creep_by_axis=creep_by_axis,action_contract=action_contract,
            retained_basis="table9",bar_distance_convention="clear",strips=96,order=12)
    h=eng.history(c,end_minute=end_minute,required_minutes=required_minutes,**kw)
    required=eng.assess(c,required_minutes,**kw)
    # Verify both sides of any bracket at a finer resolution. A differing
    # classification withdraws the bracket; no extrapolation or false pass.
    check=[];bracket=h["engineering_limit_interval_min"];confirmed=False
    if bracket:
        for t in bracket:
            p=eng.assess(c,t,**{**kw,"strips":192,"order":16})
            check.append({"t":t,"state":p["state"],"U":p.get("engineering_utilization")})
        confirmed=[v["state"] for v in check]==[eng.WITHIN,eng.EXCEEDED]
    a=h["annex_l"]
    blockers=["METHOD_INTERPRETATIONS_NOT_EXTERNALLY_APPROVED","ORTHOGONAL_RESISTANCE_AND_BOND_REVIEW_REQUIRED"]
    if not project_source.strip():blockers.append("PROJECT_SOURCE_NOT_DOCUMENTED")
    if not sand_documented:blockers.append("NATURAL_SAND_ASSUMPTION")
    if a["status"]!="ANNEX_L_CRITERION_WITHIN":blockers.append(a["status"])
    if h["first_unknown_minute"] is not None:blockers.append("UNRESOLVED_HISTORY")
    if bracket and not confirmed:blockers.append("LIMIT_RESOLUTION_NOT_CONFIRMED")
    status=("MECHANICAL_LIMIT_NOT_SATISFIED" if h["required_engineering_check"]=="ENGINEERING_CRITERION_NOT_SATISFIED"
         else "ENGINEERING_CHECK_WITHIN_ONLY" if h["required_engineering_check"]=="WITHIN_SAMPLED_ENGINEERING_CHECKS"
         else "ENGINEERING_CHECK_UNRESOLVED")
    return {"release":VERSION,"method":eng.METHOD,"input_sha256":fingerprint(c,opts),
        "column":c,"options":opts,"history":h,"required_snapshot":required,
        "endpoint_refinement":check,"engineering_limit_interval_min":bracket if confirmed else None,
        "engineering_whole_minute_limit":bracket[0] if confirmed else None,
        "engineering_status":status,"annex_l":a,"regulatory_status":"NOT_ESTABLISHED",
        "production_admitted":False,"actual_t_R_minutes":None,"normative_claim":False,
        "blockers":blockers,"interpretations":dict(INTERPRETATIONS)}
