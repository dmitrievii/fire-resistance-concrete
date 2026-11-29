"""Streamlit presentation of the restricted engineering calculation."""
import json
import pandas as pd
from rc_fire.integration.mc_prod2_release import VERSION,INTERPRETATIONS
from multicolumn_r05.mc_prod_messages import label,reason,stop_text,INTERPRETATIONS_RU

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
        st.warning(stop_text(h))
    else:
        st.write(stop_text(h))
    df=pd.DataFrame(h["rows"])
    vals=pd.to_numeric(df["U_engineering"],errors="coerce")
    if vals.notna().any():
        df["U, %"]=100*vals;df["Предел, %"]=100.
        st.line_chart(df.set_index("t")[["U, %","Предел, %"]],x_label="Время пожара, мин",y_label="Использование, %")
    else:st.info("Нет вычисленных значений U(t). График не строится.")
    render_thermal(st,report,cid)
    st.subheader("Расчётные сечения при Rтреб")
    if q.get("pure_axial_independent_planes") and q.get("sections"):
        st.caption("Центральное сжатие: независимые проверки по двум осям с минимальным эксцентриситетом; показано определяющее направление каждого сечения.")
    if q.get("sections"):
        st.dataframe(pd.DataFrame([{"Сечение":s["id"],"Ось изгиба":{"x":"y","y":"z"}.get(s.get("bending_axis",q.get("axis")),"—"),"N, кН":s["N_kN"],"M I, кН·м":s["M0_kNm"],
            "M II, кН·м":s["M2_kNm"],"Ncrit,x, кН":s["nominal"]["x"]["Ncrit_kN"],
            "Ncrit,y, кН":s["nominal"]["y"]["Ncrit_kN"],"MRd, кН·м":(s["capacity"] or {}).get("M_Rd_kNm"),
            "U, %":None if s["engineering_utilization"] is None else 100*s["engineering_utilization"],
            "Критерий":label(s["governing_check"])} for s in q["sections"]]),hide_index=True)
        st.write("Площадь бетона, м²:",round(q["net_area_m2"],6),"· Критическая температура, °C:",q["critical_C"])
        st.dataframe(pd.DataFrame([{"Стержень":v["id"],"Температура, °C":v["T_C"],"fy, МПа":v["fy"],"E, МПа":v["E"]} for v in q["bars"]]),hide_index=True)
    else:st.info(reason(q.get("reason")))
    st.subheader("Приложение Л — хрупкое разрушение")
    render_annex_l(st,report["annex_l"],cid)
    with st.expander("Исходные допущения и нормативные ограничения"):
        for k in INTERPRETATIONS:st.write(INTERPRETATIONS_RU.get(k,k))
        for code in report["blockers"]:st.write("• "+label(code))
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
    # Legend above plot, with its own reserved area; never over x-axis title.
    import math
    legend_extra=24*math.ceil(len(fig.data)/3)
    fig.update_layout(xaxis=dict(title=dict(text="Время пожара, мин",standoff=18),automargin=True),
        yaxis=dict(title=dict(text="Температура, °C",standoff=12),automargin=True),
        height=400+legend_extra,margin=dict(l=65,r=25,t=35+legend_extra,b=80),
        legend=dict(orientation="h",x=0,y=1.03,yanchor="bottom",entrywidth=165,entrywidthmode="pixels"))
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

def render_annex_l(st,ann,cid='c1'):
    """Separate numerical criterion and source/applicability status."""
    d=ann.get("details") or {};v=ann.get("F")
    st.caption("СП 2.02.05-2026 · приложение Л · формула (Л.1)")
    if v is None:
        st.info("Критерий F не определён. "+(d.get("reason") or label(ann.get("status"))))
    else:
        a,b,c=st.columns(3)
        a.metric("Критерий F",f"{v:.4f}")
        b.metric("Граница по Л.6","4,00")
        c.metric("Расчётная категория","F ≤ 4" if v<=4 else "4 < F ≤ 6" if v<=6 else "F > 6")
        import plotly.graph_objects as go
        upper=max(8.,float(v)*1.12)
        fig=go.Figure(go.Indicator(mode="gauge",value=v,gauge=dict(shape="bullet",
            axis=dict(range=[0,upper],tickvals=[0,2,4,6,upper] if upper>8 else [0,2,4,6,8]),
            steps=[dict(range=[0,4],color="#a4cbb2"),dict(range=[4,6],color="#e8c580"),dict(range=[6,upper],color="#dba0a0")],
            bar=dict(color="#34465b",thickness=.5),threshold=dict(line=dict(color="#34465b",width=2),thickness=.9,value=4))))
        fig.update_layout(height=100,margin=dict(l=25,r=25,t=12,b=30))
        st.plotly_chart(fig,use_container_width=True,key="mc_annex_l_gauge_"+cid)
        if v>4:
            st.error("По расчётному критерию требуются защитные мероприятия (Л.6). "+("Прогнозируется хрупкое разрушение." if v>6 else "Потенциально опасный диапазон."))
        elif ann.get("status")=="ANNEX_L_CRITERION_WITHIN":
            st.success("По критерию F хрупкое разрушение не прогнозируется в принятой расчётной модели.")
        else:
            st.info("F ≤ 4: по численному критерию хрупкое разрушение не прогнозируется. Это условная оценка.")
        if ann.get("status") not in ("ANNEX_L_CRITERION_WITHIN","PROTECTION_REQUIRED_NOT_MODELLED"):
            st.warning("Применимость: "+label(ann.get("status")))
        elif ann.get("status")=="PROTECTION_REQUIRED_NOT_MODELLED":
            st.caption("Защитные мероприятия не моделировались.")
        if d.get("critical_temperature_C") is not None:
            st.caption(f"Определяющая температура в проверке Л.1: {d['critical_temperature_C']:g} °C.")
    with st.expander("Расчёт и исходные данные приложения Л",expanded=False):
        co=d.get("coefficients") or {}
        names={"alpha_F":"Коэффициент αF","beta":"Коэффициент β","Ec_MPa":"Модуль бетона Ec, МПа",
          "rho0_kg_m3":"Сухая плотность ρ₀, кг/м³","rho_kg_m3":"Плотность влажного бетона, кг/м³",
          "Wc_kg_kg":"Массовая влажность Wc, кг/кг","Wz_m3_m3":"Объёмная влажность Wэ, м³/м³",
          "K1c_MN_m3_2":"Коэффициент K1c","np_percent_from_L2_L3":"Пористость np, %"}
        if co:st.dataframe(pd.DataFrame([{"Параметр":names.get(k,k),"Значение":float(x) if isinstance(x,(int,float)) else str(x)} for k,x in co.items()]),hide_index=True)
        profiles=d.get("temperature_profile") or []
        if profiles:st.dataframe(pd.DataFrame([{"Температура, °C":p["temperature_C"],"αbt, 1/°C":p["alpha_bt_1_C"],
          "λ, Вт/(м·К)":p["lambda_W_mC"],"F":p["F"]} for p in profiles]),hide_index=True)
        if d.get("reason"):st.write(d["reason"])
        if d.get("moisture_method_qualified") is False:st.caption("Интерпретация единиц влажности по Л.5 требует согласования.")
        if d.get("natural_sand_verified") is False:st.caption("Природный песок принят как исходное допущение.")
        st.caption("Проверка по приложению Л не заменяет механическую проверку предельного состояния R.")
