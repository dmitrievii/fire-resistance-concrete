# MC-R7A — Independent mesh convergence and global branch qualification

Branch from verified MC-R7 1a806af. Direct SP and Mathcad routes unchanged. Synthetic reference geometry and assumptions identical to MC-R7: 600x600 C30/37 siliceous, six D20 S500 hot rolled/B (hypothetical), four sides, 2400 kg/m³, 1.5% assumed mass moisture, standard fire, 13.7 m pin-pin, free axial expansion, uniform heating, UDL first-order Mmid, positive y 10 mm sinusoidal initial bow. B=(527.16,6.5,0), C=(1134,16,-38.9). Not physical K18.

## New procedures

- Thermal spatial study at fixed dt .5 min (16,24,32,48); temporal study at fixed 32² (.25,.5,1 min). Same temperature observations, no temporal interpolation.
- Mechanical section grid 16/24/32/48 at fixed 32² thermal, .5 min, nine member nodes. Longitudinal 5/9/13 nodes at fixed 32² thermal/mechanical. One-factor studies separate the prior conflated discretizations.
- Generalized stability eigenvalue min eigen(K_T,K_M), with K_M positive definite and free degrees of freedom. Dimensionless energy quotient invariant under nonsingular DOF coordinate rescaling, no use as utilization. Existing independent equilibrium reconstruction retained; raw tangent eigenvalue magnitude is not compared across meshes.
- Fixed-temperature midspan y displacement control solves free DOFs and proportional load factor simultaneously. Finite-difference lambda derivative reevaluates axial equilibrium and geometric stiffness. Reconstructed equilibrium, stability and strain evidence retained at each point. Sampled turning point is not an exhaustive branch maximum. Existing section law rejects nonpositive axial/condensed section tangent, so continuation cannot claim all possible postpeak branches.
- Actual Hermite slopes sampled at nine locations per element; geometric curvature factor 1-(1+slope²)^(-3/2) is a kinematic indicator, not an actual geometrically exact beam comparison. Structural deformation limits remain project-dependent per TKP §4.3.3; no invented deflection failure threshold.
- Whole-minute critical windows 40–50, 65–75, five-minute checkpoints elsewhere. No subminute fire rating. Material state still instantaneous, not irreversible constitutive history.

## Qualification limits

TKP §4.3.3 requires thermal effects, geometric nonlinearity as needed, compatibility with structural system deformation limits, and creep/transient strain treatment; §4.3.4 requires experimental validation. Figure 3.1 permits linear or nonlinear descending curve. Section 3.2.1 gives experimental heating rate range 2–50 K/min; applicability at other rates requires justification. No arbitrary damage law, no qualified unloading law or complete physical collapse criterion. No production merge or normative U/t_R.
