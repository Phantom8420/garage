# DRAFT - engineering analysis, not validated for safety-critical use.
"""Phase 3: random search, CMA-ES and Bayesian optimisation, 10 seeds each (about 1 h on 4 processes)."""
import csv
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

# Four runs share the CPU; set before numpy and MKL load.
os.environ.setdefault("MKL_NUM_THREADS", "4")
os.environ.setdefault("OMP_NUM_THREADS", "4")

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from experiments.phase2_mesh_sensitivity import AQUA  # noqa: E402
from experiments.phase2_verification import BLUE, INK, MUTED, SURFACE  # noqa: E402
from garage import HEADER  # noqa: E402
from garage.gate import UnverifiedSolver, evaluate, require_verified  # noqa: E402
from garage.generator import InvalidDesign  # noqa: E402
from garage.search import INVALID_SCORE_G, METHODS, PENALTY_G, decode, required_safety_factor, score  # noqa: E402
from garage.spec import load_spec  # noqa: E402

OUT = ROOT / "results" / "phase3"
SEEDS = tuple(20261204 + k for k in range(10))
BUDGET = 100
WORKERS = 4
BOOTSTRAP_SEED, RESAMPLES = 20261205, 2000
COLOURS = {"random": MUTED, "cma_es": BLUE, "bayes_opt": AQUA}
KEYS = ("mass_g", "max_von_mises_MPa", "safety_factor", "governed_by", "displacement_over_arm_length")


def run(method, seed, budget=BUDGET):
    spec, rows = load_spec(), []

    def f(u):
        p, t0 = decode(u, spec), time.perf_counter()
        row = {"method": method, "seed": seed, "evaluation": len(rows) + 1, **p, "status": "ok"}
        try:
            r = evaluate(p, spec)
            row |= {k: r[k] for k in KEYS} | {"score": score(r, spec)}
        except InvalidDesign as exc:
            row |= {"status": exc.code, "score": INVALID_SCORE_G}
        except UnverifiedSolver:
            raise
        except Exception as exc:  # a mesher or solver failure costs this design, not the run
            row |= {"status": f"error_{type(exc).__name__}", "score": INVALID_SCORE_G}
        row["best_score"] = min(row["score"], rows[-1]["best_score"] if rows else np.inf)
        row["seconds"] = round(time.perf_counter() - t0, 3)
        rows.append(row)
        return row["score"]

    METHODS[method](f, len(spec["parameters"]), budget, seed)
    print(method, seed, f"{rows[-1]['best_score']:.2f}", flush=True)
    return rows


def pick(rows, need):
    """Lightest design that meets the safety factor; failing that, the lowest score."""
    return min((r for r in rows if r["status"] == "ok"),
               key=lambda r: (float(r["safety_factor"]) < need, float(r["score"])))


def median_ci(values, rng):
    """Median over seeds (axis 0) and a 95 % percentile-bootstrap interval for it."""
    values = np.asarray(values)
    boot = np.median(values[rng.integers(0, len(values), (RESAMPLES, len(values)))], axis=1)
    return np.median(values, axis=0), np.percentile(boot, 2.5, axis=0), np.percentile(boot, 97.5, axis=0)


def plot(curves, rng):
    fig, ax = plt.subplots(figsize=(8, 4.6), facecolor=SURFACE)
    x = np.arange(1, BUDGET + 1)
    for method, best in curves.items():
        mid, lo, hi = median_ci(best, rng)
        ax.fill_between(x, lo, hi, color=COLOURS[method], alpha=0.18, lw=0)
        ax.plot(x, mid, color=COLOURS[method], lw=2, label=method.replace("_", " "))
    ax.set_ylim(top=min(INVALID_SCORE_G, ax.get_ylim()[1]))
    ax.set_title("Best score so far: median of 10 seeds, 95 % bootstrap interval", color=INK, loc="left")
    ax.set_xlabel("Evaluations", color=MUTED)
    ax.set_ylabel("Score (g): mass plus safety-factor penalty", color=MUTED)
    ax.legend(frameon=False, labelcolor=INK)
    ax.set_facecolor(SURFACE)
    ax.grid(True, color="#e4e3df", linewidth=0.6)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(colors=MUTED)
    fig.text(0.01, 0.01, HEADER, color=MUTED, fontsize=8)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(OUT / "search_convergence.png", dpi=150)


def main():
    stamp = require_verified()
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [(m, s) for m in METHODS for s in SEEDS]
    with ProcessPoolExecutor(WORKERS) as pool:
        runs = list(pool.map(run, *zip(*jobs)))
    rows = [r for rs in runs for r in rs]
    with open(OUT / "search_log.csv", "w", newline="", encoding="utf-8") as fh:
        fh.write(f"# {HEADER}\n# Production mesh. Scores in grams; {INVALID_SCORE_G:g} marks a rejected design.\n")
        w = csv.DictWriter(fh, list(dict.fromkeys(k for r in rows for k in r)))
        w.writeheader()
        w.writerows(rows)
    summarise(stamp)


def summarise(stamp):
    """Summary and plot, read back from the log so they always match the file."""
    rows = list(csv.DictReader(line for line in open(OUT / "search_log.csv", encoding="utf-8") if line[0] != "#"))
    for r in rows:
        r |= {k: float(r[k]) for k in ("score", "best_score", "seconds", "mass_g", "safety_factor") if r[k]}
        r |= {k: int(r[k]) for k in ("seed", "evaluation")}
    runs = {(m, s): [r for r in rows if r["method"] == m and r["seed"] == s] for m in METHODS for s in SEEDS}
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    curves = {m: np.array([[r["best_score"] for r in runs[m, s]] for s in SEEDS]) for m in METHODS}
    plot(curves, rng)
    need, target = required_safety_factor(load_spec()), load_spec()["targets"]["mass_target_g"]
    summary = {}
    for m in METHODS:
        mine = [runs[m, s] for s in SEEDS]
        ok = [r for rs in mine for r in rs if r["status"] == "ok"]
        best = [min(rs, key=lambda r: r["score"]) for rs in mine]
        feasible = [[r for r in rs if r["status"] == "ok" and r["safety_factor"] >= need] for rs in mine]
        mid, lo, hi = median_ci(curves[m][:, -1], rng)
        summary[m] = {
            "final_best_score_g": {"median": float(mid), "ci95": [float(lo), float(hi)],
                                   "min": float(curves[m][:, -1].min()), "max": float(curves[m][:, -1].max())},
            "seeds_that_found_a_feasible_design": sum(bool(f) for f in feasible),
            "seeds_that_found_a_feasible_design_under_mass_target": sum(any(r["mass_g"] <= target for r in f)
                                                                        for f in feasible),
            "lightest_feasible_mass_g_per_seed": [min((r["mass_g"] for r in f), default=None) for f in feasible],
            "best_scoring_design_is_feasible": sum(b["status"] == "ok" and b["safety_factor"] >= need for b in best),
            "rejected_designs": sum(r["status"] != "ok" for rs in mine for r in rs),
            "errors": sorted({r["status"] for rs in mine for r in rs if r["status"].startswith("error")}),
            "seconds_per_valid_evaluation": {"median": float(np.median([r["seconds"] for r in ok])),
                                             "max": float(max(r["seconds"] for r in ok))},
            "best_per_seed": [{k: b.get(k) for k in ("seed", "evaluation", "score", "status", *KEYS)} for b in best],
        }
    out = {"_header": HEADER, "verification_fingerprint": stamp, "seeds": SEEDS, "budget": BUDGET,
           "workers": WORKERS, "threads_per_worker": os.environ["MKL_NUM_THREADS"],
           "required_safety_factor": need, "penalty_g": PENALTY_G, "invalid_score_g": INVALID_SCORE_G,
           "bootstrap": {"seed": BOOTSTRAP_SEED, "resamples": RESAMPLES}, "methods": summary}
    (OUT / "search_summary.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps({m: {k: v for k, v in s.items() if k != "best_per_seed"} for m, s in summary.items()}, indent=2))


if __name__ == "__main__":
    main()
