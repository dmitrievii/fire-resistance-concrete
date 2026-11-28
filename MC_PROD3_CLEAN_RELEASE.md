# MC-PROD.3 — Clean engineering release

## Qualification

Production baseline e549f3cb0e1d34e0f5a67e33032feaf5b3b8e68b. Clean engineering code eea4dd9f9a02616d6b5c3d86dcb2896b4e4f3e9f; expanded qualification 62d943ca6d71cad9ae245e02e142365d77d2c491. Actions 46178280642, job 141081843764: 111/111 PASS, 38.133 s summed test execution. 29 engineering, Mathcad and actual Streamlit tests plus 82 existing thermal, Annex L, isotherm and public-workflow tests. Before documentation, only 19 files changed from main; no accumulated 216-commit research merge. Existing main archive backend retained; engineering nominal-stiffness utilities extracted without FE or damage-law imports. UI preserves archive and defaults to direct SP. Required-input submission errors clear the previous engineering result.

The synthetic high-moment example independently confirms 71–72 min criterion interval, fine U71=.994107340856 and U72=1.007254897254. Appendix L requires protective measures; no unprotected rating. This is not K18 or an approved project conclusion.

## Acceptance and application

Engineering tool release only. No external acceptance of the documented interpretations is implied by deployment. User-supplied fire actions are already combined; no extra reduction. SP §8.2.21: ordinary heavy concrete, four sides, symmetric section, two mirrored extreme bar layers and one common bending plane. Biaxial, mixed-axis, pure axial without a selected bending plane, unsupported material/temperature inputs and unresolved geometry are not automatically admitted. Clear reinforcement distance and upper cap interpretation of K.11 follow Mathcad; K27 area does not define inertia. Hot nonuniform nominal stiffness, retained concrete material factors and reduced-model neglect of differential local thermal stress require engineering acceptance; orthogonal resistance, anchorage/bond, effective lengths and creep must be justified. Annex L remains independent. Regulatory status NOT_ESTABLISHED, no normative claim or actual t_R. No override checkbox.

Actual K18 audit: bottom 527.16/6.5/0 and top 1134/16/-38.9 (N kN, M kNm). Upper simultaneous biaxial actions preclude the restricted isotherm calculation; actual reinforcement and other input evidence still required. No reproduction of lower-only historical worksheet is equivalent to a full K18 check.

## User smoke test (synthetic, not project acceptance)

Open the existing Streamlit app. Select СП · инженерный метод; new 600x600, 3 m, C30/37, S500, 3 bars per top/bottom and 2 per left/right (6 bars), default cover/ties; four-sided fire; N=50 kN, Mx=2 kNm, My=0; phi_eff,x=.2, phi_eff,y=.4; R30 and horizon 30 min. Confirm the synthetic action assumptions; calculate. Expected engineering history within required 30 min, no normative certificate. Clear N and resubmit: error and prior result removed. Add nonzero My: out-of-scope unresolved. Download JSON for trace. For actual project replace all assumptions with project data.

Streamlit Cloud configuration uses main / streamlit_app.py. A successful repository update is distinct from confirmed Cloud rebuild and browser acceptance; actual user verification remains pending.
