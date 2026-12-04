# DRAFT - engineering analysis, not validated for safety-critical use.
"""Phase 3: one-at-a-time sweeps and Sobol indices around the best searched design (about 20 min, 4 processes)."""
import csv
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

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
from experiments.phase3_search import pick  # noqa: E402
from garage import HEADER  # noqa: E402
from garage.gate import evaluate, require_verified  # noqa: E402
from garage.generator import InvalidDesign  # noqa: E402
from garage.search import required_safety_factor  # noqa: E402
from garage.sensitivity import bootstrap, saltelli_design, sobol_indices  # noqa: E402
from garage.spec import load_spec  # noqa: E402

OUT = ROOT / "results" / "phase3"
SOBOL_SEED, SOBOL_N, BOX = 20261206, 64, 0.1  # box: +/- 10 % of each range around the centre
BOOTSTRAP_SEED, OAT_LEVELS, WORKERS = 20261207, 7, 4
OUTPUTS = ("mass_g", "safety_factor")


def centre_design():
    """Lightest feasible design over every search run, read back from the log."""
    rows = list(csv.DictReader(line for line in open(OUT / "search_log.csv", encoding="utf-8") if line[0] != "#"))
    spec = load_spec()
    best = pick(rows, required_safety_factor(spec))
    return {k: int(best[k]) if b.get("integer") else float(best[k]) for k, b in spec["parameters"].items()}, best


def outputs(p):
    try:
        r = evaluate(p, load_spec())
        return {k: r[k] for k in OUTPUTS} | {"status": "ok"}
    except InvalidDesign as exc:
        return {"status": exc.code}


def style(ax, title):
    ax.set_title(title, color=INK, loc="left", fontsize=10)
    ax.set_facecolor(SURFACE)
    ax.grid(True, color="#e4e3df", linewidth=0.6)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(colors=MUTED, labelsize=8)


def plot_sobol(indices, continuous):
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.2), facecolor=SURFACE, sharey=True)
    y = np.arange(len(continuous))
    for ax, key in zip(axes, OUTPUTS):
        for off, order, colour in ((-0.18, "first", BLUE), (0.18, "total", AQUA)):
            v = np.array([indices[key][k][order] for k in continuous])
            ax.barh(y + off, v[:, 0], 0.34, color=colour, label=f"{order} order")
            ax.errorbar(v[:, 0], y + off, xerr=[v[:, 0] - v[:, 1], v[:, 2] - v[:, 0]], fmt="none", ecolor=INK, lw=1)
        ax.set_yticks(y, continuous)
        ax.axvline(0, color=MUTED, lw=1)
        style(ax, f"Sobol indices of {key.replace('_', ' ')}, 95 % bootstrap")
    axes[0].legend(frameon=False, labelcolor=INK, loc="lower right")
    axes[0].invert_yaxis()
    fig.text(0.01, 0.01, HEADER, color=MUTED, fontsize=8)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(OUT / "sobol.png", dpi=150)


def main():
    stamp, spec = require_verified(), load_spec()
    centre, best = centre_design()
    bounds = spec["parameters"]
    need = required_safety_factor(spec)

    oat = []
    for name, b in bounds.items():
        levels = range(b["min"], b["max"] + 1) if b.get("integer") else np.linspace(b["min"], b["max"], OAT_LEVELS)
        oat += [{"parameter": name, "value": float(v), "design": centre | {name: type(centre[name])(v)}} for v in levels]
    continuous = [k for k, b in bounds.items() if not b.get("integer")]
    span = np.array([bounds[k]["max"] - bounds[k]["min"] for k in continuous])
    lo = np.maximum([centre[k] - BOX * s for k, s in zip(continuous, span)], [bounds[k]["min"] for k in continuous])
    hi = np.minimum([centre[k] + BOX * s for k, s in zip(continuous, span)], [bounds[k]["max"] for k in continuous])
    design = lo + saltelli_design(len(continuous), SOBOL_N, SOBOL_SEED) * (hi - lo)
    sobol = [centre | dict(zip(continuous, map(float, x))) for x in design.reshape(-1, len(continuous))]

    with ProcessPoolExecutor(WORKERS) as pool:
        results = list(pool.map(outputs, [o["design"] for o in oat] + sobol, chunksize=4))
    oat_rows = [{"parameter": o["parameter"], "value": o["value"], **r} for o, r in zip(oat, results)]
    sobol_res = results[len(oat):]
    with open(OUT / "oat.csv", "w", newline="", encoding="utf-8") as fh:
        fh.write(f"# {HEADER}\n# One parameter at a time over its full range; others at the centre design.\n")
        w = csv.DictWriter(fh, ["parameter", "value", "status", *OUTPUTS])
        w.writeheader()
        w.writerows(oat_rows)

    with open(OUT / "sobol.csv", "w", newline="", encoding="utf-8") as fh:
        fh.write(f"# {HEADER}\n# Saltelli design, rows in groups of {len(continuous) + 2}: A, B, then AB_i per parameter.\n")
        w = csv.DictWriter(fh, ["group", "row", *continuous, "status", *OUTPUTS])
        w.writeheader()
        k = len(continuous) + 2
        w.writerows({"group": i // k, "row": i % k, **{c: d[c] for c in continuous}, **r}
                    for i, (d, r) in enumerate(zip(sobol, sobol_res)))
    groups = np.array([r["status"] == "ok" for r in sobol_res]).reshape(SOBOL_N, -1).all(axis=1)
    rng, indices = np.random.default_rng(BOOTSTRAP_SEED), {}
    for key in OUTPUTS:
        Y = np.array([r.get(key, np.nan) for r in sobol_res]).reshape(SOBOL_N, -1)[groups]
        first, total = sobol_indices(Y)
        (f_lo, f_hi), (t_lo, t_hi) = bootstrap(Y, rng)
        indices[key] = {k: {"first": [first[i], f_lo[i], f_hi[i]], "total": [total[i], t_lo[i], t_hi[i]]}
                        for i, k in enumerate(continuous)}

    fig, axes = plt.subplots(2, 5, figsize=(14, 5.6), facecolor=SURFACE)
    for ax, name in zip(axes.ravel(), bounds):
        mine = [r for r in oat_rows if r["parameter"] == name]
        ok = [r for r in mine if r["status"] == "ok"]
        ax.plot([r["value"] for r in ok], [r["safety_factor"] for r in ok], "o-", color=BLUE, lw=2, ms=5)
        for r in mine:
            if r["status"] != "ok":
                ax.plot(r["value"], need, "x", color=MUTED, ms=6)
        ax.axhline(need, color=MUTED, lw=1, ls=":")
        ax.axvline(centre[name], color=AQUA, lw=1)
        style(ax, name)
    axes[0, 0].set_ylabel("Safety factor", color=MUTED)
    axes[1, 0].set_ylabel("Safety factor", color=MUTED)
    fig.suptitle("One at a time around the best design (aqua line). Dotted: required 3.3. x: rejected",
                 color=INK, x=0.01, ha="left")
    fig.text(0.01, 0.01, HEADER, color=MUTED, fontsize=8)
    fig.tight_layout(rect=(0, 0.04, 1, 0.95))
    fig.savefig(OUT / "oat.png", dpi=150)

    plot_sobol(indices, continuous)

    out = {"_header": HEADER, "verification_fingerprint": stamp, "centre": centre,
           "centre_source": {k: best[k] for k in ("method", "seed", "evaluation", "score")},
           "sobol": {"seed": SOBOL_SEED, "base_samples": SOBOL_N, "box_fraction_of_range": BOX,
                     "integers_held_at_centre": [k for k in bounds if k not in continuous],
                     "groups_used": int(groups.sum()), "groups_dropped_for_rejected_designs": int((~groups).sum()),
                     "bootstrap_seed": BOOTSTRAP_SEED, "indices": indices},
           "oat": {"levels_continuous": OAT_LEVELS, "rejected": sum(r["status"] != "ok" for r in oat_rows)}}
    (OUT / "sensitivity.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
