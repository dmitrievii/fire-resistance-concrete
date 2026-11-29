"""Independent Appendix K display evidence, same source and K.5 convention as MC-PROD.
No mechanics rerun; temperatures remain available beyond mechanical criterion.
Invalid thermal samples are null, never clipped or interpolated as valid.
"""
import math
import numpy as np
from rc_fire.thermal.sp2026_annex_k_field import _inputs
from rc_fire.thermal.normative import temperature_rectangle,critical_temperature_C

def field(column,t,grid=81):
    ex,coeff=_inputs(column)
    t=float(t)
    if not math.isfinite(t) or not 0<=t<=column["fire_minutes"]:raise ValueError("Время вне горизонта")
    x=np.linspace(0.,ex.b_mm,grid);y=np.linspace(0.,ex.h_mm,grid)
    X,Y=np.meshgrid(x,y)
    z,meta=temperature_rectangle(ex,coeff,t,X,Y,bar_distance_convention="clear")
    valid=meta["in_one_face_0_7h"] & ~meta["outside_approximation_C"] & np.isfinite(z)
    z=np.where(valid,z,np.nan)
    bars=[]
    for b in column["bars"]:
        try:
            v,m=temperature_rectangle(ex,coeff,t,b["x_mm"],b["y_mm"],b["diameter_mm"],bar_distance_convention="clear")
            T=float(v) if bool(m["in_one_face_0_7h"]) and not bool(m["outside_approximation_C"]) and np.isfinite(v) else None
        except (ValueError,TypeError,ArithmeticError):T=None
        bars.append({**b,"T_C":T})
    return {"t":t,"x":x,"y":y,"z":z,"bars":bars,"valid_fraction":float(valid.mean()),
            "critical_C":critical_temperature_C(column["concrete"],coeff["material_family"]),
            "coefficients":coeff,"equation":meta["K_equation"],"source":"СП 2.02.05-2026, приложение К (К.4–К.12)"}

def history(column,end_minute,grid=21):
    rows=[]
    for t in range(int(end_minute)+1):
        try:
            f=field(column,t,grid)
            z=f["z"]
            row={"t":t,"centre_C":float(z[grid//2,grid//2]) if np.isfinite(z[grid//2,grid//2]) else None,
                 "max_grid_C":float(np.max(z)) if np.isfinite(z).all() else None,
                 "valid_fraction":f["valid_fraction"],"bars_C":{b["id"]:b["T_C"] for b in f["bars"]}}
        except (ValueError,TypeError,KeyError,ArithmeticError) as exc:
            row={"t":t,"centre_C":None,"max_grid_C":None,"valid_fraction":0.,"bars_C":{b["id"]:None for b in column["bars"]},"reason":str(exc)}
        rows.append(row)
    return rows

def chart_series(rows):
    # Display grouping only: round-off below 1e-6 C must not create
    # visually identical duplicate traces. Raw thermal values stay intact.
    groups={}
    for bar in rows[0]["bars_C"]:
        values=tuple(row["bars_C"].get(bar) for row in rows)
        key=tuple(None if x is None else round(x,6) for x in values)
        if key not in groups:groups[key]=(values,[])
        groups[key][1].append(bar)
    return {"Бетон · центр":[r["centre_C"] for r in rows],
            "Бетон · максимум сетки":[r["max_grid_C"] for r in rows],
            **{"Арматура "+", ".join(ids):list(values) for values,ids in groups.values()}}
