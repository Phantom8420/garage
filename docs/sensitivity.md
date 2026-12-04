<!-- DRAFT - engineering analysis, not validated for safety-critical use. -->
# Sensitivity around the best design (Phase 3)

Simulation only, production mesh, 1.5 kg. Source: `results/phase3/sensitivity.json`, `oat.csv`, `sobol.csv`,
written by `experiments/phase3_sensitivity.py`.

The centre is the lightest design that meets the 3.3 safety factor in the whole search log: Bayesian
optimisation, seed 20261205, evaluation 77, 31.9 g, three ribs, no holes.

## One at a time

Each parameter is swept over its full range (7 levels, or every integer) with the others at the centre.
17 of 65 designs are rejected by the generator.

![One at a time](../results/phase3/oat.png)

The centre sits against the generator's own rules, not against the stress limit alone:

- a plate thicker than somewhere between 2.33 and 2.67 mm puts the ribs above the clamp pad (`ribs_above_pad`);
- ribs lower than somewhere between 6 and 7 mm fail the minimum rib-tip height (`rib_tip_too_low`);
- any lightening hole breaks the hole-ligament rule (`hole_ligament`), so hole diameter has no effect.

Inside the valid range the safety factor rises with rib count, rib thickness and fillet radius, and
crosses 3.3 near 3.3 mm rib thickness and 1.4 mm fillet radius. It is nearly flat in tip width and rib
taper.

## Sobol indices

Saltelli design over the 8 continuous parameters in a box of +/- 10 % of each range around the centre;
`rib_count` and `hole_count` are held at the centre. 64 base samples (seed 20261206), 640 evaluations.
A base sample is dropped if any of its 10 designs is rejected: 22 were, so the indices use 42 and are
conditional on the buildable part of the box. Intervals are 95 % percentile bootstrap over base samples
(seed 20261207).

![Sobol indices](../results/phase3/sobol.png)

| Output | Largest total-order indices (95 % interval) |
|---|---|
| Safety factor | rib height 0.53 (0.32 to 0.78), rib thickness 0.15 (0.09 to 0.21), fillet radius 0.06, plate thickness 0.05 |
| Mass | plate thickness 0.27 (0.18 to 0.40), rib thickness 0.23 (0.13 to 0.37), root width 0.19, rib taper 0.15, rib height 0.12 |

The first-order estimates are much noisier than the total-order ones at 42 samples, and several
intervals cross zero; read them as a ranking only. Hole diameter is exactly zero because the centre has
no holes.

The estimator subtracts the output mean first. Without that, the first-order estimates for mass (mean
about 32 g, small spread in the box) came out as large as -4.6 with intervals of +/- 17; the test
`tests/test_phase3_sensitivity.py` adds a 1000 offset to the Ishigami function to catch this.
