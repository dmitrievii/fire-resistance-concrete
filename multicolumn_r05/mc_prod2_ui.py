"""Streamlit presentation of the restricted engineering calculation."""
import json
import pandas as pd
from rc_fire.integration.mc_prod2_release import VERSION,INTERPRETATIONS

def render(st,report):
    h=report["history"];q=report["required_snapshot"]
    st.subheader("Расчёт по СП · метод критических изотерм")
    st.caption(VERSION+" · инженерный расчёт с ограниченной областью применимости")
    a,b,c=st.columns(3)
    a.metric("Требование",f"R{h['required_minutes']}")
    u=q.get("engineering_utilization")
    b.metric("Использование при Rтреб",f"{100*u:.2f}%" if u is not None else "Не определено")
    limit=report["engineering_whole_minute_limit"]
    c.metric("Последняя минута до расчётного предела",str(limit)+" мин" if limit is not None else "Не установлена")
    states={"ENGINEERING_CHECK_WITHIN_ONLY":"Расчётные механические проверки выполнены до требуемого времени.",
            "MECHANICAL_LIMIT_NOT_SATISFIED":"Расчётный механический критерий не выполнен.",
            "ENGINEERING_CHECK_UNRESOLVED":"Механическая проверка не завершена."}
    st.write(states[report["engineering_status"]])
    st.warning("Нормативное соответствие R не установлено. Численный инженерный предел не является выданным заключением.")
    if report["engineering_limit_interval_min"]:
        lo,hi=report["engineering_limit_interval_min"]
        st.write(f"Первый расчётный переход: {lo}–{hi} мин; проверен на 192 полосах.")
    elif h["first_unknown_minute"] is not None:
        st.write(f"Первое неразрешённое состояние: {h['first_unknown_minute']} мин. Это не время разрушения.")
        st.write(h["rows"][-1].get("reason") or "")
    else:
        st.write(f"Последнее проверенное время: {h['last_within_minute']} мин; предел не обнаружен в проверенном интервале.")
    df=pd.DataFrame(h["rows"])
    vals=pd.to_numeric(df["U_engineering"],errors="coerce")
    if vals.notna().any():
        df["U, %"]=100*vals;df["Предел, %"]=100.
        st.line_chart(df.set_index("t")[["U, %","Предел, %"]],x_label="Время пожара, мин",y_label="Использование, %")
    st.subheader("Расчётные сечения при Rтреб")
    if q.get("sections"):
        st.dataframe(pd.DataFrame([{"Сечение":s["id"],"N, кН":s["N_kN"],"M I, кН·м":s["M0_kNm"],
            "M II, кН·м":s["M2_kNm"],"Ncrit,x, кН":s["nominal"]["x"]["Ncrit_kN"],
            "Ncrit,y, кН":s["nominal"]["y"]["Ncrit_kN"],"MRd, кН·м":(s["capacity"] or {}).get("M_Rd_kNm"),
            "U, %":None if s["engineering_utilization"] is None else 100*s["engineering_utilization"],
            "Критерий":s["governing_check"]} for s in q["sections"]]),hide_index=True)
        st.write("Площадь бетона, м²:",round(q["net_area_m2"],6),"· Критическая температура, °C:",q["critical_C"])
        st.dataframe(pd.DataFrame([{"Стержень":v["id"],"Температура, °C":v["T_C"],"fy, МПа":v["fy"],"E, МПа":v["E"]} for v in q["bars"]]),hide_index=True)
    else:st.info(q.get("reason") or "Нет расчётных данных в выбранной точке.")
    st.subheader("Приложение Л — хрупкое разрушение")
    ann=report["annex_l"]
    if ann["F"] is not None:st.metric("F",f"{ann['F']:.4f}")
    if ann.get("protection_required"):st.error("F > 4: требуются защитные мероприятия по Л.6.")
    st.write(ann["status"])
    with st.expander("Исходные допущения и нормативные ограничения"):
        for k,v in INTERPRETATIONS.items():st.write(k+": "+v)
        st.write("Открытые условия:",report["blockers"])
        st.write("SHA-256 исходных данных:",report["input_sha256"])
    st.download_button("Скачать инженерный расчёт (JSON)",json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False),
        file_name="MC_PROD2_engineering.json",mime="application/json")
