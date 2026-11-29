# DRAFT - engineering analysis, not validated for safety-critical use.
"""Phase 2: run every verification case and write the record that the gate checks (about 2 min)."""
import json
import platform
import sys
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from experiments.phase1_geometry import REFERENCE  # noqa: E402
from garage import HEADER, gate, verify  # noqa: E402
from garage.spec import load_spec  # noqa: E402

OUT = ROOT / "results" / "phase2"
BLUE, INK, MUTED, SURFACE = "#2a78d6", "#0b0b0b", "#52514e", "#fcfcfb"


def style(ax, sizes):
    ax.set_facecolor(SURFACE)
    ax.set_xscale("log")
    ax.set_xticks(sizes, [f"{s:g}" for s in sizes])
    ax.minorticks_off()
    ax.set_xlabel("Nominal element size (mm)", color=MUTED)
    ax.grid(True, color="#e4e3df", linewidth=0.6)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(colors=MUTED)


def plot(beam, lame):
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2), facecolor=SURFACE)
    sizes, exact = [r["h_mm"] for r in beam], beam[0]["euler_bernoulli_mm"]
    ax = axes[0]
    ax.plot(sizes, [r["deflection_mm"] for r in beam], "o-", color=BLUE, lw=2, ms=8, label="FEA")
    ax.axhline(exact, color=MUTED, lw=1.2, ls="--", label=f"Euler-Bernoulli, {exact:.3f} mm")
    ax.set_title("Cantilever tip deflection (mm)", color=INK, loc="left")
    ax.set_ylim(6.75, 7.0)
    ax.legend(frameon=False, loc="lower left", labelcolor=INK)
    style(ax, sizes)
    ax = axes[1]
    ax.plot(sizes, [100 * abs(r["stress_ratio_worst"] - 1) for r in beam], "o-", color=BLUE, lw=2, ms=8)
    ax.axhline(3, color=MUTED, lw=1.2, ls="--")
    ax.text(sizes[0], 2.95, "acceptance 3 %", color=MUTED, ha="right", va="top")
    ax.set_title("Cantilever: worst error against Mc/I (%)", color=INK, loc="left")
    ax.set_ylim(0, 3.3)
    style(ax, sizes)
    ax = axes[2]
    sizes, err = [r["h_mm"] for r in lame], [r["stress_l2_error"] for r in lame]
    ax.loglog(sizes, err, "o-", color=BLUE, lw=2, ms=8, label="FEA")
    ax.loglog(sizes, [err[-1] * (s / sizes[-1]) ** 2 for s in sizes], color=MUTED, lw=1.2, ls="--", label="slope 2")
    ax.set_title("Thick cylinder: relative L2 stress error", color=INK, loc="left")
    ax.legend(frameon=False, labelcolor=INK)
    style(ax, sizes)
    fig.text(0.01, 0.01, HEADER, color=MUTED, fontsize=8)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(OUT / "convergence.png", dpi=150)


def main():
    t = time.perf_counter()
    cases, lame = verify.run_all(REFERENCE, load_spec())
    beam = [verify.cantilever(h) for h in (10.0, 5.0, 2.5, 1.25)]
    record = {"_header": HEADER, "fingerprint": gate.fingerprint(), "passed": all(c["passed"] for c in cases),
              "cases": cases, "cantilever_convergence": beam, "lame_convergence": lame,
              "seconds": time.perf_counter() - t, "python": platform.python_version(),
              "versions": {p: gate.installed(p) for p in gate.PACKAGES}}
    OUT.mkdir(parents=True, exist_ok=True)
    plot(beam, lame)
    gate.VERIFICATION.write_text(json.dumps(record, indent=2), encoding="utf-8")
    for c in cases:
        print("PASS" if c["passed"] else "FAIL", c["name"], f"error {c['error']:.3g} (tolerance {c['tolerance']:g})")
    sys.exit(not record["passed"])


if __name__ == "__main__":
    main()
