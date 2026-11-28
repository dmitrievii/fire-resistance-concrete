"""SP 5.03.01-2020 6.1.4.3–5, Table 6.5, Annex B and Eq.8.64.
Normal-weight ordinary concrete, pre-fire long-term exposure. No fire
transient creep law. All default inputs and interpolation are engineering
assumptions, never a proof of regulatory compliance.
"""
import math
from rc_fire.materials.normative import C_CLASSES,FCK,FCM
from rc_fire.mechanics.mc_prod_nominal import effective_creep_coefficient_sp5

AGE={"L":(3,10,32,91,365),"N":(1,7,28,91,365),"R":(1,3,23,91,365)}
SIZE={50:(100,200,500,1000),80:(100,200,250,1000)}
VALUES=((4.2,3.8,3.4,3.1,3.0,2.8,2.6,2.5),
        (3.1,2.8,2.5,2.3,2.2,2.1,2.0,1.9),
        (2.4,2.2,1.9,1.8,1.7,1.6,1.6,1.5),
        (1.9,1.7,1.5,1.4,1.4,1.3,1.2,1.2),
        (1.4,1.3,1.1,1.0,1.0,.9,.9,.8))
ALPHA=(.82,.79,.75,.72,.71,.68,.66,.64)
CONSISTENCY={"V4":.70,"V3":.70,"V2":.70,"V1":.80,"S1":.80,"S2":.80,
             "S3":1.,"S4":1.20,"S5":1.20}
GROUPS={"V3_V4":("V3","V4"),"V1_V2":("V1","V2"),"S1_S2":("S1","S2"),
        "S3_S5":("S5","S3","S4")}
def finite(v,name):
    if isinstance(v,bool):raise ValueError(name)
    v=float(v)
    if not math.isfinite(v):raise ValueError(name)
    return v
def interp(x,xs,ys):
    if not xs[0]<=x<=xs[-1]:raise ValueError("outside interpolation domain")
    for a,b,y,z in zip(xs[:-1],xs[1:],ys[:-1],ys[1:]):
        if a<=x<=b:return y+(z-y)*(x-a)/(b-a)
    return float(ys[-1])
def table65(age,cement,h0,rh,fck,consistency):
    """Literal table nodes, linear interpolation inside grid only.
    Strength correction (35/fck)^alpha_cs per note 2, then consistency
    factor per 6.1.4.5 (literal enumerated factors incl S2=.8).
    """
    if cement not in AGE or consistency not in CONSISTENCY:raise ValueError("cement/consistency")
    if not 12<=fck<=55:raise ValueError("ordinary concrete scope")
    vals=[];alphas=[]
    for j,r in enumerate((50,80)):
        xs=SIZE[r];offset=4*j
        vals.append(interp(age,AGE[cement],[interp(h0,xs,v[offset:offset+4]) for v in VALUES]))
        alphas.append(interp(h0,xs,ALPHA[offset:offset+4]))
    raw=interp(rh,(50,80),vals);a=interp(rh,(50,80),alphas)
    k=(35./fck)**a;kc=CONSISTENCY[consistency]
    return {"phi_infty":raw*k*kc,"table_value":raw,"alpha_cs":a,
            "strength_factor":k,"consistency_factor":kc,
            "method":"SP5_TABLE_6_5","interpolation":"linear age/size/RH inside table grid; engineering convention"}
def annex_b(age,cement,h0,rh,fcm):
    """B.1–B.15 at 50 years, constant 20 C pre-fire scenario.
    Cement L/N/R maps to alpha_sc=-1/0/+1 (engineering interpretation
    of inconsistent cement-class wording in B.2.4). Table 6.5
    strength/consistency corrections are not applied to Annex B.
    """
    a={"L":-1,"N":0,"R":1}[cement]
    adj=max(.5,age*(9./(2.+age**1.2)+1.)**a)
    dt=50.*365.25-age
    if dt<=0:raise ValueError("Возраст нагружения вне 50-летнего горизонта")
    bc=18./fcm**.7*math.log1p((30./adj+.035)**2*dt)
    alpha=(35./fcm)**.5
    beta_h=min(1.5*h0+250.*alpha,1500.*alpha)
    gamma=1./(2.3+3.5/math.sqrt(adj))
    dc=(412./fcm**1.4)*((1.-rh/100.)/((.1*h0/100.)**(1./3.)))*(1./(.1+adj**.2))*(dt/(beta_h+dt))**gamma
    return {"phi_infty":bc+dc,"phi_basic":bc,"phi_drying":dc,"t0_adj_days":adj,
            "beta_h":beta_h,"gamma":gamma,"method":"SP5_ANNEX_B_50_YEARS",
            "cement_alpha_sc":a,"temperature_assumption_C":20.,"table_corrections_applied":False}
def automatic(*,b_mm,h_mm,rh,concrete_class,consistency,age_days=28.,cement="N",
              ratio_y=1.,ratio_z=1.,open_perimeter_fraction=1.):
    b,h,rh,age,ry,rz,frac=[finite(v,n) for v,n in zip(
        (b_mm,h_mm,rh,age_days,ratio_y,ratio_z,open_perimeter_fraction),
        ("b","h","RH","t0","ratio_y","ratio_z","open perimeter"))]
    if min(b,h)<=0 or not 0<frac<=1 or not 40<=rh<=100 or not 1<=age<365.25*50 or min(ry,rz)<0:
        raise ValueError("Ползучесть: RH 40–100 %, возраст ≥ 1 сут и < 50 лет; открытый периметр > 0; отношения моментов ≥ 0.")
    if cement not in AGE or consistency not in CONSISTENCY or concrete_class not in C_CLASSES:
        raise ValueError("Ползучесть: класс бетона, цемента или консистенции вне области")
    j=C_CLASSES.index(concrete_class);fck=float(FCK[j]);fcm=float(FCM[j])
    if not 12<=fck<=50:raise ValueError("Ползучесть: обычный тяжёлый бетон до C50/60")
    u=2*(b+h)*frac;h0=2*b*h/u
    # Table 6.5 dry/wet reference conditions; 6.1.4.4 permits RH 40..100%.
    # Representative endpoints outside the grid are engineering choices,
    # not extrapolation or guaranteed conservative bounds.
    if 100<=h0<=1000 and AGE[cement][0]<=age<=AGE[cement][-1]:
        reference_rh=min(80.,max(50.,rh))
        detail=table65(age,cement,h0,reference_rh,fck,consistency)
        detail.update(table_reference_rh_pct=reference_rh,
            humidity_treatment=("dry_reference_50" if rh<50 else "wet_reference_80" if rh>80 else "within_table_grid"))
    else:
        raise ValueError("Размер h0 или возраст вне таблицы 6.5; приложение В.3 требует отдельного согласования (напечатанный числитель 18 даёт существенно более высокую ползучесть). Задайте обоснованный коэффициент вручную.")
    phi=detail["phi_infty"]
    # Ratio is supplied explicitly, not derived from fire actions. 1.0
    # is the user-editable engineering scenario, not a normative bound.
    by_axis={a:effective_creep_coefficient_sp5(phi_infty=phi,M0Eqp_kNm=r,M0Ed_kNm=1.)["phi_eff"]
             for a,r in (("x",ry),("y",rz))}
    return {**detail,"creep_by_axis":by_axis,"h0_mm":h0,"open_perimeter_mm":u,
        "open_perimeter_fraction":frac,"rh_pct":rh,"fck_MPa":fck,"fcm_MPa":fcm,
        "age_days":age,"cement":cement,"consistency":consistency,
        "ratio_y":ry,"ratio_z":rz,"source":"SP 5.03.01-2020 6.1.4.3–5, Table 6.5, Annex B, Eq8.64",
        "scope":"ordinary heavy concrete, linear pre-fire creep; Annex B assumes normal curing/storage >=14 days and stress <=0.4 fcm(t0); higher stress and thermal history not verified",
        "normative_claim":False}
