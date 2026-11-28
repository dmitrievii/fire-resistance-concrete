from rc_fire.integration.r07_inputs import make_column
from test_r07_public_workflow import user_inputs

def fixture():
    c=make_column(user_inputs());c["fire_minutes"]=10.
    c["thermal_spec"].update(a_red_mode="formula_K1_450C",moisture_mass_pct=1.5)
    return c

CONTRACT={k:True for k in ("first_order_fire_actions","imperfections_and_minimum_eccentricity_reconciled",
    "effective_lengths_and_critical_sections_confirmed","uniform_longitudinal_heating_confirmed")}
def case(b=600,h=600,d=20):
    c=fixture();c.update(b_mm=b,h_mm=h,fire_minutes=10.,length_m=3.,mu_x=.8,mu_y=1.2)
    c["bars"]=[{"id":str(i),"x_mm":x*b,"y_mm":y*h,"diameter_mm":d} for i,(x,y) in enumerate(
      [(1/12,1/12),(.5,1/12),(11/12,1/12),(1/12,.5),(11/12,.5),(1/12,11/12),(.5,11/12),(11/12,11/12)])]
    c["sections"]=[{"id":"bottom","z_m":0.,"N_kN":50.,"Mx_kNm":2.,"My_kNm":-2.},
                   {"id":"top","z_m":3.,"N_kN":100.,"Mx_kNm":5.,"My_kNm":-4.}]
    return c
