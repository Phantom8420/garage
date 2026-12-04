<!-- DRAFT - engineering analysis, not validated for safety-critical use. -->
# Candidate: best_bayes_opt

**DRAFT - engineering analysis, not validated for safety-critical use.** Simulation only. No part has been printed or measured.

Found by `bayes_opt`, seed 20261205, evaluation 77 (`results/phase3/search_log.csv`). Re-run here by `experiments/phase3_candidates.py`.

## Parameters

| Parameter | Value | Unit |
|---|---|---|
| plate_thickness | 2.04385 | mm |
| root_width | 28.242 | mm |
| tip_width_ratio | 0.787304 | - |
| rib_count | 3 | - |
| rib_height | 7.67525 | mm |
| rib_tip_ratio | 0.279435 | - |
| rib_thickness | 3.60798 | mm |
| fillet_radius | 1.62661 | mm |
| hole_diameter | 6.69589 | mm |
| hole_count | 0 | per bay |

## Results at 14.71 N (1.5 kg)

| Quantity | Production mesh | Finer mesh |
|---|---|---|
| mass_g | 31.9 | 31.9 |
| max_von_mises_MPa | 14.54 | 14.86 |
| safety_factor | 3.507 | 3.431 |
| governed_by | regular | regular |
| load_point_displacement_mm | 4.103 | 4.109 |
| displacement_over_arm_length | 0.04732 | 0.04738 |
| max_interlayer_tension_MPa | 1.697 | 1.459 |
| dofs | 64581 | 197025 |

On the finer mesh (2.5 mm, scale 0.5) the design meets the required safety factor of 3.30 (3.0 times a 1.1 margin) against the datasheet yield of 51.0 MPa. The finer mesh itself read about 0.3 % low on the reference design (docs/verification.md).

## Limits

- Isotropic, solid, linear model; printed PLA is anisotropic and has voids. Material values are ASSUMPTIONS until the filament is identified (TODO.md).
- Mass is the solid CAD volume times datasheet density; printed mass depends on slicer settings.
- Never load beyond 1.5 kg, whatever the safety factor. Wear eye protection, keep the load low over a padded tray, and never use the part where failure could hurt someone.

Files: `best_bayes_opt.step`, `best_bayes_opt.stl`, `best_bayes_opt.png`.
