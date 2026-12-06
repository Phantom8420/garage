<!-- DRAFT - engineering analysis, not validated for safety-critical use. -->
# Results index

No physical-measurement result exists yet (Phases 1 to 4). Phase 4 rows marked SYNTHETIC come from invented data. Every stress below is
a simulation that has not been compared with a printed part.

| Number or figure | Value | Script | Output file |
|---|---|---|---|
| Random vectors that give a valid part | 502 of 1000 (seed 20261129) | `experiments/phase1_geometry.py` | `results/phase1/summary.json`, every vector in `samples.csv` |
| Rejections by reason | 216 hole_ligament, 181 rib_tip_too_low, 97 ribs_above_pad, 4 rib_gap | same | same |
| Mass of valid parts | 25.8 to 40.6 g, median 32.2 g | same | same |
| Valid parts at or under the 30 g target | 115 of 502 | same | same |
| CAD kernel failures at bounds and rule equalities | 0 of 3000 (seed 5) | `experiments/phase1_boundary_stress.py` | `results/phase1/boundary_stress.json` |
| CAD time per valid part, laptop | see `cad_seconds_per_valid_part`; varies per run | `experiments/phase1_geometry.py` | `results/phase1/summary.json` |
| Reference design mass (hand-picked, not optimised) | 31.26 g | same | same |
| Reference design figure and geometry | `reference.png`, `.step`, `.stl` | same | `results/phase1/` |
| Toolchain versions and smoke solve | see file; not a verification of the FEA | `experiments/check_toolchain.py` | `results/phase1/toolchain.json` |
| Verification cases passed | 18 of 18 | `experiments/phase2_verification.py` | `results/phase2/verification.json` |
| Convergence figure | `convergence.png` | same | `results/phase2/` |
| Reference design maximum von Mises, production and finest mesh | 30.1 and 30.7 MPa | `experiments/phase2_mesh_sensitivity.py` | `results/phase2/mesh_sensitivity_reference.csv`, `mesh_sensitivity.png` |
| Production against finer mesh, 20 random designs, maximum von Mises | mean -2.1 %, worst -4.1 % | same | `results/phase2/mesh_sensitivity.json`, designs in `mesh_sensitivity_random.csv` |
| Same, load point displacement | mean -0.08 %, worst -0.25 % | same | same |
| Time per evaluation, CAD included | median 3.6 s, maximum 5.0 s; varies per run | `experiments/phase2_timing.py` | `results/phase2/timing.json` |
| Safety factor at 1.5 kg of eight hand-picked designs | 1.69 to 4.29 (3.3 required) | `experiments/phase2_feasibility.py` | `results/phase2/feasibility.csv` |
| Design search, final best score, median of 10 seeds (95 % bootstrap) | random 42.0 g (40.0 to 45.9), CMA-ES 38.0 g (37.0 to 40.8), Bayesian optimisation 33.2 g (32.5 to 40.2) | `experiments/phase3_search.py` | `results/phase3/search_summary.json`, every evaluation in `search_log.csv` |
| Seeds that found a design meeting SF 3.3 | random 2, CMA-ES 6, Bayesian optimisation 7 (of 10); none at or under 30 g | same | same |
| Lightest feasible searched design, production mesh | 31.9 g | same | same |
| Search convergence figure | `search_convergence.png` | same | `results/phase3/` |
| Time per valid evaluation, 4 parallel processes | median 7.2 s, maximum 30 s | same | `results/phase3/search_summary.json` |
| Sobol total-order indices of safety factor, +/- 10 % box around the best design | rib height 0.53 (0.32 to 0.78), rib thickness 0.15 (0.09 to 0.21), others 0.06 or less | `experiments/phase3_sensitivity.py` | `results/phase3/sensitivity.json`, `sobol.png`, every design in `sobol.csv` |
| One-at-a-time sweeps around the best design | 17 of 65 rejected; centre is bounded by geometry rules | same | `results/phase3/oat.csv`, `oat.png` |
| Best design per method re-run on the finer mesh | 31.9 g SF 3.43 (Bayesian optimisation), 33.3 g SF 3.46 (CMA-ES), 40.0 g SF 3.33 (random) | `experiments/phase3_candidates.py` | `results/phase3/candidates.json`; STEP, STL, render and one-page summary each in `results/phase3/candidates/` |
| Predicted gauge strain and dial reading per newton, best_bayes_opt | 142.13 microstrain/N, 0.2094 mm/N (finer mesh) | `experiments/phase4_model_response.py` | `results/phase4/model_response.json` |
| SYNTHETIC: fitted modulus against the invented 2700 MPa | 2694 +/- 4 MPa | `experiments/phase4_synthetic.py`, `experiments/phase4_calibrate.py` | `results/phase4/calibration_synthetic.json` |
| SYNTHETIC: fitted rig compliance against the invented 0.020 mm/N | 0.0202 +/- 0.0004 mm/N | same | same |
| SYNTHETIC: held-out cycle, prior and calibrated RMS error | strain 169 and 6 microstrain; dial 0.082 and 0.010 mm | same | same, figure `calibration_synthetic.png` |
| Measured modulus, rig compliance, hysteresis | PENDING: no test run | `experiments/phase4_logger.py`, `experiments/phase4_calibrate.py` | `results/phase4/measured/` (none yet) |

CSV files start with `#` lines; read them with `comment="#"`.
