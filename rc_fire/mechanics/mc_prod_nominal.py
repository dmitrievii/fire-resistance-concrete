"""Exact engineering-only extracts from SP-R6; no research dependencies."""
import math
from dataclasses import dataclass
class SP5NominalMemberError(ValueError):
    pass


def _finite(value,name,*,positive=False):
    if isinstance(value,bool):
        raise SP5NominalMemberError(name+": finite number required")
    try: number=float(value)
    except (TypeError,ValueError) as exc:
        raise SP5NominalMemberError(name+": finite number required") from exc
    if not math.isfinite(number) or (positive and number<=0.):
        raise SP5NominalMemberError(name+": finite "+(
            "positive" if positive else "numeric")+" value required")
    return number


@dataclass(frozen=True)
class SP5FireDesignFactors:
    # Special/accidental design situation, not automatically a validation
    # of the user's chosen fire action combination.
    gamma_c:float=1.2
    gamma_s:float=1.
    k_tc:float=1.
    design_situation:str="SP5_TABLE_4_6_ACCIDENTAL"

    def checked(self):
        if self.design_situation!="SP5_TABLE_4_6_ACCIDENTAL":
            raise SP5NominalMemberError("SP5 Table4.6 fire/accidental factors only")
        if abs(_finite(self.gamma_c,"gamma_c",positive=True)-1.2)>1e-12:
            raise SP5NominalMemberError("SP5 Table4.6 accidental gamma_c=1.2")
        if abs(_finite(self.gamma_s,"gamma_s",positive=True)-1.)>1e-12:
            raise SP5NominalMemberError("SP5 Table4.6 accidental gamma_s=1.0")
        if abs(_finite(self.k_tc,"k_tc",positive=True)-1.)>1e-12:
            raise SP5NominalMemberError("SP5 §6.1.2.11 recommended k_tc=1")
        return self


def design_parameters(normal_concrete,normal_steel,factors=None):
    """SP5 §6.1.2.11 fcd, §6.2.2.12 fyd (not fck/fyk directly)."""
    factors=(factors or SP5FireDesignFactors()).checked()
    fck=_finite(normal_concrete["f_ck_MPa"],"fck",positive=True)
    fyk=_finite(normal_steel["f_yk_MPa"],"fyk",positive=True)
    ecm=_finite(normal_concrete["E_cm_GPa"],"Ecm",positive=True)*1000.
    es=_finite(normal_steel["E_s_GPa"],"Es",positive=True)*1000.
    alpha_cc=min(1.,(40./fck)**(1./3.))
    fcd=alpha_cc*factors.k_tc*fck/factors.gamma_c
    fyd=fyk/factors.gamma_s
    return {
        "source":"SP5 §6.1.2.11 Eq6.4/6.5; §6.2.2.12 Eq6.28; Table4.6",
        "f_ck_MPa":fck,"f_yk_MPa":fyk,
        "alpha_cc":alpha_cc,"k_tc":factors.k_tc,
        "gamma_c":factors.gamma_c,"gamma_s":factors.gamma_s,
        "fcd_20_MPa":fcd,"fyd_20_MPa":fyd,
        "Ecd_20_MPa":ecm/1.2,
        "Es_20_MPa":es,
        "design_combination_is_user_declared":True}


def effective_creep_coefficient_sp5(*,phi_infty,M0Eqp_kNm,M0Ed_kNm):
    """SP5 §8.1.6.5 Eq8.64, no invented quasi-permanent actions.

    Both moments are FIRST-order in the SAME bending direction and
    referred to the same critical section. A zero design moment cannot
    be used as divisor; signed reversal requires independent resolution.
    """
    phi=_finite(phi_infty,"phi infinity")
    mqp=_finite(M0Eqp_kNm,"M0Eqp")
    md=_finite(M0Ed_kNm,"M0Ed")
    if phi<0. or abs(md)<1e-12:
        raise SP5NominalMemberError("SP5 Eq8.64 requires phi_infty>=0 and M0Ed nonzero")
    r=mqp/md
    if r<0:
        raise SP5NominalMemberError(
            "SP5 Eq8.64 opposite-sign quasi-permanent/design moments need explicit sign analysis")
    eff=phi*r
    if not math.isfinite(eff):
        raise SP5NominalMemberError("SP5 phi_eff not finite")
    return {
        "source":"SP5 §8.1.6.5 Eq8.64",
        "phi_infty":phi,
        "M0Eqp_kNm":mqp,"M0Ed_kNm":md,
        "moment_ratio":r,"phi_eff":eff,
        "same_section_load_combination_provenance_required":True,
        "fire_temperature_creep_history_qualified":False,
        "normative_claim":False}


def exact_sp5_nominal_axis(*,N_kN, fck_MPa, fcd_MPa,
                           Ecd_MPa, Es_MPa, Ic_m4, Is_m4,
                           Ac_m2, length_m, mu=1.,
                           effective_creep_phi):
    """Literal SP5 §8.1.6.2-.6 Eq 8.54–8.64 one-axis values.

    Ecd, Es, Ic, Is must describe a UNIFORM property section.
    A hypothetical phi_eff must be explicitly supplied and sourced
    by the caller (SP5 §8.1.6.5); no silent fire creep assumption.
    """
    N=_finite(N_kN,"N",positive=True)
    fck=_finite(fck_MPa,"fck",positive=True)
    fcd=_finite(fcd_MPa,"fcd",positive=True)
    Ec=_finite(Ecd_MPa,"Ecd",positive=True)
    Es=_finite(Es_MPa,"Es",positive=True)
    Ic=_finite(Ic_m4,"Ic",positive=True)
    Is=_finite(Is_m4,"Is")
    Ac=_finite(Ac_m2,"Ac",positive=True)
    L=_finite(length_m,"length",positive=True)
    mu=_finite(mu,"effective length factor",positive=True)
    phi=_finite(effective_creep_phi,"effective creep coefficient")
    if phi<0. or Is<0.:
        raise SP5NominalMemberError("negative creep or reinforcement inertia")
    l0=mu*L
    radius=math.sqrt(Ic/Ac)
    lam=l0/radius
    n=N/(1000.*Ac*fcd)
    k1=math.sqrt(fck/20.)
    k2=min(.20,n*lam/170.)
    kc=k1*k2/(1.+phi)
    B_concrete=kc*1000.*Ec*Ic
    B_steel=1000.*Es*Is
    Bnom=B_concrete+B_steel
    if Bnom<=0.:
        raise SP5NominalMemberError("nonpositive SP5 nominal stiffness")
    Ncrit=math.pi**2*Bnom/l0**2
    admissible=N<Ncrit
    return {
        "source":"SP5 §8.1.6.2–8.1.6.6 Eq8.54–8.64",
        "scope":"ISOTHERMAL_LITERAL_UNIFORM_SECTION",
        "N_kN":N,"Ncr_kN":Ncrit,"Bnom_kNm2":Bnom,
        "B_concrete_kNm2":B_concrete,"B_steel_kNm2":B_steel,
        "l0_m":l0,"mu":mu,"lambda_a":lam,"n":n,
        "k1a":k1,"k2a":k2,"kc_nominal":kc,
        "phi_eff":phi,"eta_a":1./(1.-N/Ncrit) if admissible else None,
        "N_below_nominal_critical":admissible,
        "when_N_at_or_above_Ncr":"OUTSIDE_NOMINAL_AMPLIFICATION_DOMAIN",
        "scope_qualified_nonuniform_fire":False,
        "normative_claim":False}


