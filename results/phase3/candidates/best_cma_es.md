<!-- DRAFT - engineering analysis, not validated for safety-critical use. -->
# Candidate: best_cma_es

**DRAFT - engineering analysis, not validated for safety-critical use.** Simulation only. No part has been printed or measured.

Found by `cma_es`, seed 20261212, evaluation 87 (`results/phase3/search_log.csv`). Re-run here by `experiments/phase3_candidates.py`.

## Parameters

| Parameter | Value | Unit |
|---|---|---|
| plate_thickness | 2.27102 | mm |
| root_width | 33.8019 | mm |
| tip_width_ratio | 0.610393 | - |
| rib_count | 3 | - |
| rib_height | 7.93716 | mm |
| rib_tip_ratio | 0.35011 | - |
| rib_thickness | 3.4012 | mm |
| fillet_radius | 1.30547 | mm |
| hole_diameter | 4.09299 | mm |
| hole_count | 0 | per bay |

## Results at 14.71 N (1.5 kg)

| Quantity | Production mesh | Finer mesh |
|---|---|---|
| mass_g | 33.32 | 33.32 |
| max_von_mises_MPa | 14.14 | 14.76 |
| safety_factor | 3.607 | 3.456 |
| governed_by | regular | regular |
| load_point_displacement_mm | 3.168 | 3.171 |
| displacement_over_arm_length | 0.03632 | 0.03636 |
| max_interlayer_tension_MPa | 1.525 | 1.475 |
| dofs | 77445 | 252132 |

On the finer mesh (2.5 mm, scale 0.5) the design meets the required safety factor of 3.30 (3.0 times a 1.1 margin) against the datasheet yield of 51.0 MPa. The finer mesh itself read about 0.3 % low on the reference design (docs/verification.md).

## Limits

- Isotropic, solid, linear model; printed PLA is anisotropic and has voids. Material values are ASSUMPTIONS until the filament is identified (TODO.md).
- Mass is the solid CAD volume times datasheet density; printed mass depends on slicer settings.
- Never load beyond 1.5 kg, whatever the safety factor. Wear eye protection, keep the load low over a padded tray, and never use the part where failure could hurt someone.

Files: `best_cma_es.step`, `best_cma_es.stl`, `best_cma_es.png`.
