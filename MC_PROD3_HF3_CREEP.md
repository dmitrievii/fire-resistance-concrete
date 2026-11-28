# MC-PROD.3 HF3 — Automatic effective creep

## Default route
The public engineering calculator now defaults to automatic SP5 creep. It uses 6.1.4.3–5, Table 6.5 (printed pp.51–52), and 8.1.6.5 Eq.8.64. The effective coefficients are passed unchanged to the existing nominal-stiffness solver. No new load combination is generated.

Defaults: age at loading 28 d, cement N, both moment ratios 1.0, all perimeter open to ambient before fire. The ambient RH is taken from the existing material input, not the fire-exposed faces. The grouped Ecm consistency classes are resolved to an editable exact consistency class for Table 6.5. V1 and S5 are the larger-factor defaults in ambiguous groups. These defaults are engineering assumptions, not universally conservative bounds.

Table lookup uses cement-specific age nodes, distinct size grids for RH50 and RH80 (including the printed 500 vs 250 mm difference), correction (35/fck)^alpha_cs per note 2, and the explicit consistency factors in 6.1.4.5, including S2=.8. Linear age/size/humidity interpolation is an engineering choice, not prescribed by the source. Note 1 directs other sizes to Annex B. For RH40–50 or RH80–100 the dry/wet representative endpoint is used, explicitly recorded as an engineering classification consistent with the environmental scope of 6.1.4.4; no guaranteed bound or exact interpolation outside the grid is claimed. For size or age outside the table range automatic calculation stops and requires an independently justified manual coefficient. No silent zero or extrapolation.

## Source discrepancy
Printed Annex B.3 uses 18/(fcm)^0.7. Literal evaluation of B.1–B.14 for fcm=38 MPa, t0=28 d, N cement, h0=300 mm, RH44% at 50 years gives basic creep 14.1255421187, drying creep 1.0210676552, total 15.1466097739. This differs substantially from Table 6.5. Visual inspection confirms the printed numerator 18 and that B.7 cube root covers the full product 0.1*h0/100. Do not silently substitute 1.8 or introduce empirical matching. B.2.4 also duplicates cement labels across alpha_sc groups; the diagnostic uses the explicitly documented L/N/R exponent mapping -1/0/+1. Annex B is retained only as a diagnostic, not used automatically by the public path pending reconciliation.

Example: C30/37, V3, 600x600, full perimeter, 28 d, N, RH44% -> representative RH50%, h0=300 mm, table interpolated phi=2.1, alpha=.7766667, strength factor (35/30)^alpha, consistency factor .7, final phi=1.65696248, both effective coefficients equal with default ratios.

Project-specific applicability remains: long-term stress/curing history and actual moment ratios cannot be inferred solely from fire forces. No normative acceptance or physical t_R is claimed. Manual and explicit no-creep scenarios retained in advanced settings. All inputs and resolved coefficients included in calculation JSON fingerprint.
