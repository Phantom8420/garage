# DRAFT - engineering analysis, not validated for safety-critical use.
"""Phase 2: how much the reported bracket stress depends on the mesh (about 15 min)."""
import csv
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from experiments.phase1_geometry import REFERENCE  # noqa: E402
from experiments.phase2_verification import BLUE, INK, MUTED, OUT, SURFACE  # noqa: E402
from garage import HEADER, fea  # noqa: E402
from garage.gate import evaluate  # noqa: E402
from garage.generator import InvalidDesign, generate  # noqa: E402
from garage.spec import load_spec, sample_params  # noqa: E402

AQUA = "#1baf7a"
LEVELS = ((5.0, 1.4), (4.0, 1.0), (3.0, 0.7), (2.5, 0.5), (2.0, 0.35))  # (bulk size, refinement scale)
PRODUCTION, FINE = (fea.MESH_H_MM, fea.MESH_SCALE), (2.5, 0.5)
SEED, DESIGNS = 20261129, 20
KEYS = ("max_von_mises_MPa", "max_regular_MPa", "max_sharp_zone_averaged_MPa", "max_raw_sharp_zone_MPa",
        "max_raw_clamp_edge_MPa", "load_point_displacement_mm", "displacement_over_arm_length",
        "max_interlayer_tension_MPa", "governed_by", "volume_error", "dofs", "straightened_nodes")


def write(name, rows):
    with open(OUT / name, "w", newline="", encoding="utf-8") as fh:
        fh.write(f"# {HEADER}\n")
        w = csv.DictWriter(fh, rows[0].keys())
        w.writeheader()
        w.writerows(rows)


def row(label, part, p, spec, level):
    r = evaluate(p, spec, h=level[0], scale=level[1], part=part)
    return {"design": label, "h_mm": level[0], "scale": level[1], **{k: r[k] for k in KEYS},
            **{f"{k}_s": round(v, 3) for k, v in r["seconds"].items()}}


def plot(rows):
    n = [r["dofs"] for r in rows]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), facecolor=SURFACE)
    for ax, title, lines in (
            (axes[0], "Root fillet: reported maximum (MPa)", (("max_regular_MPa", "nodal maximum", BLUE),)),
            (axes[1], "Sharp rib run-out (MPa)", (("max_raw_sharp_zone_MPa", "raw nodal maximum", BLUE),
                                                  ("max_sharp_zone_averaged_MPa", "1 mm ball average", AQUA)))):
        for key, label, colour in lines:
            y = [r[key] for r in rows]
            ax.semilogx(n, y, "o-", color=colour, lw=2, ms=8, label=label)
            ax.annotate(f"{y[-1]:.1f}", (n[-1], y[-1]), xytext=(0, 10), textcoords="offset points",
                        ha="center", color=INK)
        if len(lines) > 1:
            ax.legend(frameon=False, labelcolor=INK, loc="upper left")
        ax.axvline(next(r["dofs"] for r in rows if (r["h_mm"], r["scale"]) == PRODUCTION), color=MUTED, lw=1, ls=":")
        ax.set_ylim(0, 1.25 * max(r[k] for r in rows for k, _, _ in lines))
        ax.set_title(title, color=INK, loc="left")
        ax.set_xlabel("Degrees of freedom, half model (dotted: production mesh)", color=MUTED)
        ax.set_facecolor(SURFACE)
        ax.grid(True, which="major", color="#e4e3df", linewidth=0.6)
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(colors=MUTED)
        ax.xaxis.set_minor_formatter(plt.NullFormatter())
    fig.text(0.01, 0.01, HEADER, color=MUTED, fontsize=8)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(OUT / "mesh_sensitivity.png", dpi=150)


def main():
    spec, rng = load_spec(), np.random.default_rng(SEED)
    part = generate(REFERENCE, spec)
    levels = [row("reference", part, REFERENCE, spec, lv) for lv in LEVELS]
    write("mesh_sensitivity_reference.csv", levels)
    plot(levels)

    pairs, failures = [], []
    while len(pairs) + 2 * len(failures) < 2 * DESIGNS:
        p = sample_params(spec, rng)
        try:
            part = generate(p, spec)
        except InvalidDesign:
            continue
        try:
            new = [row(f"random_{len(pairs) // 2 + len(failures)}", part, p, spec, lv) | p for lv in (PRODUCTION, FINE)]
        except Exception as exc:  # recorded, not hidden: a failure here is a result of the study
            failures.append({"error": f"{type(exc).__name__}: {exc}", "params": p})
            continue
        pairs += new
        print(len(pairs) // 2, new[0]["max_von_mises_MPa"], new[1]["max_von_mises_MPa"], new[0]["governed_by"], flush=True)
    write("mesh_sensitivity_random.csv", pairs)
    coarse, fine = pairs[::2], pairs[1::2]

    def error(key):
        e = np.array([c[key] / f[key] - 1 for c, f in zip(coarse, fine)])
        return {"mean": float(e.mean()), "worst": float(e[np.abs(e).argmax()]), "max_abs": float(np.abs(e).max())}

    seconds = np.array([sum(r[f"{k}_s"] for k in ("mesh", "solve", "post")) for r in coarse])
    out = {"_header": HEADER, "seed": SEED, "designs": len(coarse), "failures": failures,
           "production_mesh": PRODUCTION, "fine_mesh": FINE,
           "production_vs_fine_relative_error": {k: error(k) for k in KEYS[:3] + KEYS[5:6]},
           "max_abs_volume_error": max(abs(r["volume_error"]) for r in pairs),
           "governed_by_sharp_zone": sum(r["governed_by"] == "sharp_zone" for r in fine),
           "max_displacement_over_arm_length": max(r["displacement_over_arm_length"] for r in fine),
           "production_fea_seconds_excluding_cad": {"median": float(np.median(seconds)), "max": float(seconds.max())},
           "median_dofs": float(np.median([r["dofs"] for r in coarse]))}
    (OUT / "mesh_sensitivity.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
