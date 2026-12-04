<!-- DRAFT - engineering analysis, not validated for safety-critical use. -->
# Design search (Phase 3)

Every number here is a simulation on the production mesh, run through `garage.gate.evaluate`. No part has
been printed. Source: `results/phase3/search_summary.json` and `search_log.csv`, written by
`experiments/phase3_search.py`.

## Score

Minimise `mass_g + 100 * max(0, 1 - SF / 3.3)`, where SF is the safety factor at 1.5 kg and 3.3 is the
spec's 3.0 times its 1.1 margin (`garage/search.py`). A feasible design scores its mass. The 100 g weight
is a project choice: large enough that a 3 % shortfall (3 g) outweighs most mass differences found,
not derived from any requirement. A design the generator rejects, or whose solve fails, scores 150 g.

## Methods

All three search the unit cube; integers (`rib_count`, `hole_count`) are equal-width bins
(`garage.search.decode`). Budget 100 evaluations per run, seeds 20261204 to 20261213, the same seeds
for every method.

- Random: uniform draws.
- CMA-ES: `cma` 4.6.0, start uniform in [0.25, 0.75], step 0.3, default population (10), box bounds.
- Bayesian optimisation: 12 Latin-hypercube points, then a Gaussian process (Matern 5/2, one length scale
  per parameter, noise term) with expected improvement maximised over 4000 random candidates.
  Rejected designs are given the worst valid score when fitting.

## Results

![Search convergence](../results/phase3/search_convergence.png)

| Method | Final best score, median (95 % bootstrap) | Seeds that found a feasible design | Lightest feasible |
|---|---|---|---|
| Random | 42.0 g (40.0 to 45.9) | 2 of 10 | 40.0 g |
| CMA-ES | 38.0 g (37.0 to 40.8) | 6 of 10 | 33.3 g |
| Bayesian optimisation | 33.2 g (32.5 to 40.2) | 7 of 10 | 31.9 g |

- No run found a feasible design at or under the 30 g target. The lightest, 31.9 g, is 0.2 g lighter than
  the best hand-picked design of Phase 2 (32.1 g).
- Ten seeds is small: the intervals for CMA-ES and Bayesian optimisation overlap, and the ranking
  between those two is not established. Both beat random search on this budget.
- Rejected designs: 521 (random), 421 (CMA-ES), 343 (Bayesian optimisation) of 1000 each.
- One design failed its solve (random, seed 20261213, evaluation 35). The sparse direct solve returned a
  relative residual of 7e-8, above the 1e-8 guard in `garage/fea.py`, and the design scored 150 g. It was
  not investigated further; changing the guard would invalidate verification.
- These are production-mesh results, which Phase 2 found 2 to 4 % low on stress. Candidates are re-run
  on the finer mesh before any claim about them.

## Cost

Runs were spread over 4 processes with 4 MKL threads each. Under that load a valid evaluation took a
median of 7.2 s (maximum 30 s), against 3.6 s for one process alone (`results/phase2/timing.json`).
A rejected design costs well under 0.1 s. The whole search took about an hour of wall time.

## Candidates on the finer mesh

`experiments/phase3_candidates.py` re-runs each method's lightest feasible design on the finer mesh
(2.5 mm, scale 0.5) and writes STEP, STL, a render and a one-page summary to `results/phase3/candidates/`
(numbers in `results/phase3/candidates.json`).

| Candidate | Mass | Safety factor, production | Safety factor, finer mesh |
|---|---|---|---|
| best_bayes_opt | 31.9 g | 3.51 | 3.43 |
| best_cma_es | 33.3 g | 3.61 | 3.46 |
| best_random | 40.0 g | 3.35 | 3.33 |

All three still meet 3.3 on the finer mesh, the random-search design by under 1 %. The production mesh
read the stress 0.7 to 4.4 % low, in line with Phase 2. None of this has been checked against a printed part.
