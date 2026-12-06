# DRAFT - engineering analysis, not validated for safety-critical use.
"""Phase 4: fit the twin's modulus and the rig compliance to one bench session, and test it on a held-out cycle.

    python experiments/phase4_calibrate.py [results/phase4/measured/<session>]   (default: the SYNTHETIC session)
"""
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
from experiments.phase2_verification import BLUE, INK, MUTED, SURFACE  # noqa: E402
from garage import HEADER  # noqa: E402
from garage.twin import calibrate, counts_to_strain, hysteresis, predict  # noqa: E402

OUT = ROOT / "results" / "phase4"


def load(stem):
    meta = json.loads(stem.with_suffix(".json").read_text(encoding="utf-8"))
    with open(stem.with_suffix(".csv"), encoding="utf-8") as fh:
        rows = list(csv.DictReader(line for line in fh if not line.startswith("#")))
    kinds = {r["data_kind"] for r in rows} | {meta["data_kind"]}
    if len(kinds) != 1 or not rows:
        raise ValueError(f"{stem}: mixed or missing data_kind {kinds}")
    sh = meta["shunt"]
    return {"kind": kinds.pop(), "meta": meta,
            "F": np.array([float(r["load_N"]) for r in rows]),
            "cycle": np.array([int(r["cycle"]) for r in rows]),
            "nominal": np.array([float(r["nominal_g"]) for r in rows]),
            "direction": np.array([r["direction"] for r in rows]),
            "strain": counts_to_strain([float(r["counts_mean"]) for r in rows], sh["open"]["counts_mean"],
                                       sh["delta_counts"], sh["strain"]),
            "deflection": meta["dial_sign"] * np.array([float(r["dial_mm"]) for r in rows])}


def held_out_errors(d, test, E, c_rig, k_e, k_d, E0):
    """RMS and top-load error on one cycle, zeroed on that cycle's first (unloaded) reading."""
    first = np.flatnonzero(test)[0]
    F = d["F"][test]
    out = {}
    for name, (strain, deflection) in {"prior": predict(F, k_e, k_d, E0, E0), "calibrated":
                                       predict(F, k_e, k_d, E0, E, c_rig)}.items():
        for key, pred, scale in (("strain_microstrain", strain, 1e6), ("deflection_mm", deflection, 1.0)):
            meas = (d[key.split("_")[0]][test] - d[key.split("_")[0]][first]) * scale
            err = pred * scale - meas
            top = np.argmax(F)
            out[f"{name}_{key}"] = {"rms_error": float(np.sqrt(np.mean(err ** 2))),
                                    "error_at_top_load_percent": float(100 * err[top] / meas[top])}
    return out


def plot(d, k_e, k_d, E0, fit, path):
    F = np.linspace(0, d["F"].max(), 50)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), facecolor=SURFACE)
    for ax, key, scale, unit, i in ((axes[0], "deflection", 1.0, "mm", 1), (axes[1], "strain", 1e6, "microstrain", 0)):
        for c in np.unique(d["cycle"]):
            sel = d["cycle"] == c
            y = (d[key][sel] - d[key][sel][0]) * scale  # each cycle zeroed on its first reading
            for direction, marker in (("up", "o"), ("down", "v")):
                s = d["direction"][sel] == direction
                ax.plot(d["F"][sel][s], y[s], marker, color=INK, ms=4, mfc="none" if direction == "down" else INK,
                        label=f"{direction}" if c == 1 else None)
        ax.plot(F, predict(F, k_e, k_d, E0, E0)[i] * scale, color=MUTED, ls="--", lw=1.5, label=f"prior, E = {E0:.0f} MPa")
        ax.plot(F, predict(F, k_e, k_d, E0, fit["E_MPa"], fit["c_rig_mm_per_N"])[i] * scale, color=BLUE, lw=2,
                label=f"fit to all cycles, E = {fit['E_MPa']:.0f} MPa")
        ax.set_xlabel("Load (N)", color=MUTED)
        ax.set_ylabel(f"{key.capitalize()} ({unit})", color=MUTED)
        ax.set_facecolor(SURFACE)
        ax.grid(True, color="#e4e3df", linewidth=0.6)
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(colors=MUTED, labelsize=8)
    axes[0].set_title("Dial at x = 90 mm", color=INK, loc="left", fontsize=10)
    axes[1].set_title("Gauge at x = 15 mm", color=INK, loc="left", fontsize=10)
    axes[0].legend(frameon=False, labelcolor=INK, fontsize=8)
    title = "SYNTHETIC DATA, NOT A MEASUREMENT. " if d["kind"] == "SYNTHETIC" else ""
    fig.suptitle(f"{title}Twin calibration, {d['meta']['session']}", color=INK, x=0.01, ha="left")
    fig.text(0.01, 0.01, HEADER, color=MUTED, fontsize=8)
    fig.tight_layout(rect=(0, 0.04, 1, 0.94))
    fig.savefig(path, dpi=150)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    stem = Path(argv[0]) if argv else OUT / "SYNTHETIC_measurements"
    resp = json.loads((OUT / "model_response.json").read_text())
    m, E0 = resp[resp["used"]], resp["E0_MPa"]
    k_e, k_d = m["strain_per_N"], m["dial_mm_per_N"]
    d = load(stem)
    last = d["cycle"].max()
    train, test = d["cycle"] < last, d["cycle"] == last
    if not train.any():
        raise ValueError("need at least two cycles: one to fit, one to test")
    pick = lambda sel: [d[k][sel] for k in ("F", "strain", "deflection", "cycle")]  # noqa: E731
    fit_train = calibrate(*pick(train), k_e, k_d, E0)
    out = {"_header": HEADER, "data_kind": d["kind"], "session": stem.resolve().relative_to(ROOT).as_posix() if stem.resolve().is_relative_to(ROOT) else str(stem),
           "model_response": "results/phase4/model_response.json", "mesh": resp["used"],
           "E0_MPa": E0, "k_e_strain_per_N": k_e, "k_d_mm_per_N": k_d,
           "fit_all_cycles": calibrate(*pick(np.ones_like(train)), k_e, k_d, E0),
           "fit_without_last_cycle": fit_train,
           "held_out_cycle": int(last),
           "held_out": held_out_errors(d, test, fit_train["E_MPa"], fit_train["c_rig_mm_per_N"], k_e, k_d, E0),
           "hysteresis_per_cycle": {int(c): {"deflection_mm": hysteresis(d["nominal"][s], d["direction"][s], d["deflection"][s]),
                                             "strain_microstrain": 1e6 * hysteresis(d["nominal"][s], d["direction"][s], d["strain"][s])}
                                    for c in np.unique(d["cycle"]) for s in [d["cycle"] == c]}}
    truth_path = stem.parent / "SYNTHETIC_truth.json"
    if d["kind"] == "SYNTHETIC" and truth_path.exists():
        truth, fit = json.loads(truth_path.read_text()), out["fit_all_cycles"]
        out["recovery"] = {
            "E_true_MPa": truth["E_MPa"], "E_error_in_standard_errors": (fit["E_MPa"] - truth["E_MPa"]) / fit["E_se_MPa"],
            "c_rig_true_mm_per_N": truth["c_rig_mm_per_N"],
            "c_rig_error_in_standard_errors": (fit["c_rig_mm_per_N"] - truth["c_rig_mm_per_N"]) / fit["c_rig_se_mm_per_N"]}
    tag = d["kind"].lower() if d["kind"] == "SYNTHETIC" else d["meta"]["session"]
    plot(d, k_e, k_d, E0, out["fit_all_cycles"], OUT / f"calibration_{tag}.png")
    (OUT / f"calibration_{tag}.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
