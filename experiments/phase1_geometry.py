# DRAFT - engineering analysis, not validated for safety-critical use.
"""Phase 1: sample the design space, log every vector, export and render the reference design."""
import csv
import json
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from garage import HEADER  # noqa: E402
from garage.generator import InvalidDesign, export, generate  # noqa: E402
from garage.render import render  # noqa: E402
from garage.spec import load_spec, sample_params  # noqa: E402

SEED, N = 20261129, 1000
OUT = ROOT / "results" / "phase1"
# Hand-picked, not optimised. Used as a fixed example for tests of later phases.
REFERENCE = dict(
    plate_thickness=3.0, root_width=30.0, tip_width_ratio=0.7, rib_count=2, rib_height=6.0,
    rib_tip_ratio=0.4, rib_thickness=2.4, fillet_radius=1.5, hole_diameter=6.0, hole_count=3,
)


def main():
    spec, rng = load_spec(), np.random.default_rng(SEED)
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for i in range(N):
        p, t = sample_params(spec, rng), time.perf_counter()
        try:
            part = generate(p, spec)
            out = {"status": "valid", "detail": "", "mass_g": part.mass_g, "volume_mm3": part.volume_mm3}
        except InvalidDesign as e:
            out = {"status": e.code, "detail": e.detail, "mass_g": "", "volume_mm3": ""}
        rows.append({"index": i, **p, **out, "seconds": time.perf_counter() - t})
    with (OUT / "samples.csv").open("w", newline="", encoding="utf-8") as f:
        f.write(f"# {HEADER}\n# seed={SEED}\n")
        w = csv.DictWriter(f, rows[0].keys())
        w.writeheader()
        w.writerows(rows)

    valid = [r for r in rows if r["status"] == "valid"]
    mass, sec = np.array([r["mass_g"] for r in valid]), np.array([r["seconds"] for r in valid])
    target = spec["targets"]["mass_target_g"]
    ref = generate(REFERENCE, spec)
    export(ref, OUT / "reference")
    render(ref.mesh, OUT / "reference.png", "reference design, rib side")
    summary = {
        "_header": HEADER, "seed": SEED, "samples": N,
        "status_counts": dict(Counter(r["status"] for r in rows).most_common()),
        "valid_mass_g": {"min": mass.min(), "median": np.median(mass), "max": mass.max()},
        "valid_at_or_below_mass_target": int((mass <= target).sum()),
        "cad_seconds_per_valid_part": {"mean": sec.mean(), "p95": np.percentile(sec, 95), "max": sec.max()},
        "reference": {"params": REFERENCE, "mass_g": ref.mass_g, "volume_mm3": ref.volume_mm3,
                      "bbox_mm": ref.bbox_mm, "stl_triangles": len(ref.mesh.faces)},
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
