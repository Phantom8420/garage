# DRAFT - engineering analysis, not validated for safety-critical use.
"""Phase 2: can stiff designs reach the required safety factor? A hand-picked probe, not a search (about 1 min)."""
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from experiments.phase1_geometry import REFERENCE  # noqa: E402
from garage import HEADER  # noqa: E402
from garage.gate import evaluate  # noqa: E402
from garage.generator import InvalidDesign  # noqa: E402
from garage.spec import load_spec  # noqa: E402

BASE = dict(REFERENCE, plate_thickness=4, root_width=36, tip_width_ratio=1, rib_count=3, rib_height=5.9,
            rib_tip_ratio=1, rib_thickness=4, fillet_radius=2, hole_diameter=3, hole_count=0)
DESIGNS = {
    "reference": REFERENCE,
    "thick_plate": BASE,
    "thick_plate_tapered_ribs": BASE | {"rib_tip_ratio": 0.4},
    "thick_plate_narrow_tip": BASE | {"rib_tip_ratio": 0.4, "tip_width_ratio": 0.6},
    "thick_plate_two_ribs": BASE | {"rib_count": 2},
    "tall_ribs": BASE | {"plate_thickness": 2, "rib_height": 7.9},
    "tall_ribs_tapered": BASE | {"plate_thickness": 2, "rib_height": 7.9, "rib_tip_ratio": 0.3, "tip_width_ratio": 0.6},
    "tall_thin_ribs_tapered": BASE | {"plate_thickness": 2, "rib_height": 7.9, "rib_tip_ratio": 0.3,
                                      "tip_width_ratio": 0.6, "rib_thickness": 3},
}


def main():
    spec, rows = load_spec(), []
    load = spec["load_cases"][0]["magnitude_N"]
    for name, p in DESIGNS.items():
        try:
            r = evaluate(p, spec)
        except InvalidDesign as exc:
            print(name, "invalid:", exc)
            continue
        row = {"design": name, "mass_g": r["mass_g"], "load_N": load, "max_von_mises_MPa": r["max_von_mises_MPa"],
               "safety_factor": r["safety_factor"],
               # Linear elasticity: safety factor is inversely proportional to load.
               "safety_factor_at_1.5kg": r["safety_factor"] * load / (1.5 * 9.80665),
               "displacement_over_arm_length": r["displacement_over_arm_length"]}
        rows.append(row)
        print(row, flush=True)
    with open(ROOT / "results" / "phase2" / "feasibility.csv", "w", newline="", encoding="utf-8") as fh:
        fh.write(f"# {HEADER}\n# Hand-picked designs. Not an optimisation and not a proof of infeasibility.\n")
        w = csv.DictWriter(fh, rows[0].keys())
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
