<!-- DRAFT - engineering analysis, not validated for safety-critical use. -->
# Digital twin and its calibration (Phase 4)

**No part has been tested.** The calibration below ran on a SYNTHETIC session: invented data in the
logger's format, made to check that the code recovers known values. It says nothing about real PLA.
The bench procedure is `twin/protocol.md`.

## What the twin predicts

`experiments/phase4_model_response.py` runs `best_bayes_opt` through `garage.gate.evaluate` at the
spec's modulus E0 = 2300 MPa (an ASSUMPTION from the datasheet) and writes `results/phase4/model_response.json`.

| Response per newton | Production mesh | Finer mesh |
|---|---|---|
| Gauge strain, top face, x = 15 mm (5 x 3 mm grid) | 142.09 microstrain | 142.13 microstrain |
| Dial, top face, x = 90 mm | 0.2101 mm | 0.2094 mm |

At 1.5 kg (14.71 N) that is about 2090 microstrain and 3.1 mm. The grid is smaller than a production-mesh
element, so the strain is a least-squares fit of a + b(x - 15) + c y^2 to the face nodes within 6 mm,
averaged over the grid. The finer mesh is used.

## Model and fit

`garage/twin.py`. Both responses are linear in the load F:

    strain = k_e (E0 / E) F
    dial   = (k_d E0 / E + c_rig) F + offset

Under a dead load the stress does not depend on E, so the strain fixes E alone; a rigid rotation of the
clamp strains nothing. The dial then fixes c_rig, the give of the clamp and frame. Each slope is a least
squares fit shared by all cycles, with one intercept per cycle to absorb zero shifts. Uncertainties are
1-sigma from the fit residuals and treat the two slopes as independent. They assume uncorrelated
residuals and ignore any error in k_e and k_d (gauge position, mesh, Poisson's ratio), so read them as
a lower bound; drift and creep make real residuals correlated. Counts become strain through
the shunt calibration, `strain = -(counts - zero) * strain_shunt / delta_shunt`.

`experiments/phase4_calibrate.py` fits on all cycles, refits without the last cycle, and predicts the
last cycle with the prior (E0, c_rig = 0) and with the refit. It also reports the largest up/down gap per
cycle (hysteresis).

## The SYNTHETIC check

`experiments/phase4_synthetic.py` (seed 20261208) writes `results/phase4/SYNTHETIC_measurements.csv` and
`.json` from the FEA responses and invented truth values in `SYNTHETIC_truth.json`: E = 2700 MPa,
c_rig = 0.020 mm/N, 1 % more response on unloading than on loading, a gauge zero that random-walks
1 microstrain per step, dial noise 0.003 mm read to 0.01 mm, and masses a few grams under nominal.

![Calibration on synthetic data](../results/phase4/calibration_synthetic.png)

Source: `results/phase4/calibration_synthetic.json`.

| | Truth (invented) | Fitted, all 3 cycles |
|---|---|---|
| E | 2700 MPa | 2694 +/- 4 MPa (0.2 % low; 1.5 standard errors, see the lower-bound note above) |
| c_rig | 0.0200 mm/N | 0.0202 +/- 0.0004 mm/N (0.4 standard errors) |

| Held-out cycle 3 | Prior | Calibrated on cycles 1 and 2 |
|---|---|---|
| Strain, RMS error | 169 microstrain | 6 microstrain |
| Strain error at the top load | 17.6 % | 0.5 % |
| Dial, RMS error | 0.082 mm | 0.010 mm |
| Dial error at the top load | 5.6 % | 0.4 % |

Hysteresis came out at 0.02 mm on the dial (two graduations) and about 15 microstrain, consistent with the 1 % put in.

What this shows: the code recovers parameters it was given, through the shunt conversion, the dial
sign and per-cycle zeros. What it does not show: that the real rig behaves like this model. The
synthetic data was made by the same linear model that fits it, so a good fit is expected. Real data
can differ through creep that depends on time and load, a clamp that is not linear, the gauge stiffening
the plate, temperature, and print anisotropy.

## Limits

- The 1 % creep in the synthetic data biases E low by a fraction of a percent; real creep could be larger
  and should be judged from the hysteresis and the final zero.
- Two parameters only. Poisson's ratio (an ASSUMPTION, 0.35) is not fitted, and its effect on
  the fit was not checked.
- One gauge position and one dial position. A mismatch in the shape of the response along the arm would
  not be seen.
