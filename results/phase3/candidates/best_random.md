<!-- DRAFT - engineering analysis, not validated for safety-critical use. -->
# Candidate: best_random

**DRAFT - engineering analysis, not validated for safety-critical use.** Simulation only. No part has been printed or measured.

Found by `random`, seed 20261208, evaluation 92 (`results/phase3/search_log.csv`). Re-run here by `experiments/phase3_candidates.py`.

## Parameters

| Parameter | Value | Unit |
|---|---|---|
| plate_thickness | 2.85617 | mm |
| root_width | 35.155 | mm |
| tip_width_ratio | 0.975303 | - |
| rib_count | 3 | - |
| rib_height | 7.12467 | mm |
| rib_tip_ratio | 0.896227 | - |
| rib_thickness | 3.69754 | mm |
| fillet_radius | 1.20022 | mm |
| hole_diameter | 5.05099 | mm |
| hole_count | 3 | per bay |

## Results at 14.71 N (1.5 kg)

| Quantity | Production mesh | Finer mesh |
|---|---|---|
| mass_g | 39.98 | 39.98 |
| max_von_mises_MPa | 15.23 | 15.34 |
| safety_factor | 3.349 | 3.326 |
| governed_by | regular | regular |
| load_point_displacement_mm | 1.837 | 1.84 |
| displacement_over_arm_length | 0.0201 | 0.02014 |
| max_interlayer_tension_MPa | 0.9926 | 1.02 |
| dofs | 93669 | 309522 |

On the finer mesh (2.5 mm, scale 0.5) the design meets the required safety factor of 3.30 (3.0 times a 1.1 margin) against the datasheet yield of 51.0 MPa. The finer mesh itself read about 0.3 % low on the reference design (docs/verification.md).

## Limits

- Isotropic, solid, linear model; printed PLA is anisotropic and has voids. Material values are ASSUMPTIONS until the filament is identified (TODO.md).
- Mass is the solid CAD volume times datasheet density; printed mass depends on slicer settings.
- Never load beyond 1.5 kg, whatever the safety factor. Wear eye protection, keep the load low over a padded tray, and never use the part where failure could hurt someone.

Files: `best_random.step`, `best_random.stl`, `best_random.png`.
