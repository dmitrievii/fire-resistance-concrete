"""Streamlit presentation of the restricted engineering calculation."""
import json
import pandas as pd
from rc_fire.integration.mc_prod2_release import VERSION,INTERPRETATIONS

def render(st,report,*,cid='c1'):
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
    render_thermal(st,report,cid)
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

def render_thermal(st,report,cid):
    import numpy as np
    import plotly.graph_objects as go
    from rc_fire.integration.mc_prod_thermal_output import field,history,chart_series
    c=report["column"];o=report["options"]
    st.subheader("Температура бетона и арматуры")
    st.caption("СП 2.02.05-2026, приложение К. Тепловой расчёт независим от остановки механической проверки.")
    # Cache only the small independent temperature series for this report.
    key="mc_thermal_history_"+cid
    cached=st.session_state.get(key)
    if cached is None or cached[0]!=report["input_sha256"]:
        cached=(report["input_sha256"],history(c,o["end_minute"]))
        st.session_state[key]=cached
    rows=cached[1]
    fig=go.Figure()
    for label,values in chart_series(rows).items():
        fig.add_scatter(x=[r["t"] for r in rows],y=values,name=label,mode="lines",connectgaps=False)
    fig.add_vline(x=o["required_minutes"],line_dash="dash")
    fig.update_layout(xaxis_title="Время пожара, мин",yaxis_title="Температура, °C",height=420,legend=dict(orientation="h"))
    st.plotly_chart(fig,use_container_width=True,key="mc_temp_history_"+cid)
    st.subheader("Температурное поле сечения")
    t=st.slider("Время температурного поля, мин",0,int(o["end_minute"]),int(o["required_minutes"]),key="mc_temp_time_"+cid+"_"+report["input_sha256"][:12])
    try:
        f=field(c,t);z=f["z"];crit=f["critical_C"]
        fig=go.Figure(go.Heatmap(x=f["x"],y=f["y"],z=z,colorscale="Inferno",zmin=20,zmax=1220,colorbar=dict(title="°C"),hovertemplate="y=%{x:.1f} мм; z=%{y:.1f} мм; θ=%{z:.1f} °C<extra></extra>"))
        if crit is not None and np.isfinite(z).any() and np.nanmin(z)<crit<np.nanmax(z):
            fig.add_contour(x=f["x"],y=f["y"],z=z,contours=dict(start=crit,end=crit,size=1,coloring="none"),
                line=dict(color="cyan",width=2),showscale=False,name=f"Изотерма {crit:g} °C",showlegend=True,hoverinfo="skip")
        for b in f["bars"]:
            x,y,d=b["x_mm"],b["y_mm"],b["diameter_mm"]/2
            fig.add_shape(type="circle",x0=x-d,x1=x+d,y0=y-d,y1=y+d,fillcolor="white",line=dict(color="black",width=1))
            fig.add_annotation(x=x,y=y,text=b["id"]+" · "+(f"{b['T_C']:.0f} °C" if b["T_C"] is not None else "—"),showarrow=False,yshift=12,font=dict(color="white",size=11),bgcolor="rgba(0,0,0,.65)")
        fig.update_layout(height=520,xaxis_title="y, мм",yaxis_title="z, мм",yaxis=dict(scaleanchor="x",scaleratio=1),margin=dict(l=20,r=20,t=20,b=20))
        st.plotly_chart(fig,use_container_width=True,key="mc_temp_field_"+cid)
        st.caption(f"Критическая изотерма: {crit:g} °C (голубая линия при пересечении поля)." if crit is not None else "Критическая температура не определена.")
        if f["valid_fraction"]<1:st.warning("Некоторые узлы вне области формул приложения К; не показаны.")
    except (ValueError,TypeError,KeyError,ArithmeticError) as exc:st.info("Температурное поле не определено: "+str(exc))

def render_report_downloads(st,report,reports,missing,cid,create_report):
    st.subheader("Расчётный отчёт")
    st.caption("Утверждённый шаблон Word с исходной рамкой и штампом. Отчёт содержит инженерные результаты; не нормативное заключение.")
    scope=st.radio("Состав отчёта",("Текущая колонна","Все конструкции"),horizontal=True,key="mc_report_scope_"+cid)
    selected=[report] if scope=="Текущая колонна" else reports
    absent=[] if scope=="Текущая колонна" else missing
    if absent:st.info("В сводном отчёте будут отмечены как не рассчитанные: "+", ".join(absent))
    identity=(tuple(r["input_sha256"] for r in selected),tuple(absent),scope)
    kind=st.radio("Формат",("Word (DOCX)","PDF"),horizontal=True,key="mc_report_format_"+cid)
    cache_key="mc_report_bytes_"+cid
    cached=st.session_state.get(cache_key)
    if st.button("Сформировать отчёт",key="mc_build_report_"+cid):
        st.session_state.pop(cache_key,None)
        try:
            with st.spinner("Формирование отчёта по исходному шаблону"):
                data=create_report(selected,missing=absent,pdf=kind=="PDF")
            cached=(identity,kind,data);st.session_state[cache_key]=cached
        except Exception as exc:
            cached=None;st.error("Не удалось сформировать отчёт: "+str(exc))
    if cached and cached[0]==identity and cached[1]==kind:
        pdf=kind=="PDF"
        st.download_button("Скачать отчёт",cached[2],file_name=("RC_Fire_combined" if scope=="Все конструкции" else "RC_Fire_"+cid)+(".pdf" if pdf else ".docx"),
            mime="application/pdf" if pdf else "application/vnd.openxmlformats-officedocument.wordprocessingml.document",key="mc_download_report_"+cid)
