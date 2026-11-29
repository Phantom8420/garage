# DRAFT - engineering analysis, not validated for safety-critical use.
"""Phase 1: stress the generator at parameter bounds and at exact rule equalities (about 10 min)."""
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from garage import HEADER  # noqa: E402
from garage.generator import FILLET_LAND_MM, InvalidDesign, generate  # noqa: E402
from garage.spec import load_spec, sample_params  # noqa: E402

SEED, N = 5, 3000
KERNEL = {"cad_failure", "invalid_solid", "not_watertight", "not_single_solid"}


def main():
    spec, rng = load_spec(), np.random.default_rng(SEED)
    bounds, pad = spec["parameters"], spec["fixed_geometry"]["pad_thickness"]
    counts, failures = Counter(), []
    for i in range(N):
        p = sample_params(spec, rng)
        for n, b in bounds.items():
            k = rng.integers(4)
            if k < 2:
                p[n] = b["min"] if k == 0 else b["max"]
        r = p["fillet_radius"] + FILLET_LAND_MM
        if i % 3 == 0:  # rib end exactly at the fillet limit
            p["rib_tip_ratio"] = float(np.clip(r / p["rib_height"] + 1e-12, 0.2, 1.0))
        elif i % 3 == 1:  # rib top exactly at the pad limit
            p["rib_height"] = float(np.clip(pad - p["plate_thickness"] - r - 1e-12, 2.0, 8.0))
        try:
            generate(p, spec)
            counts["valid"] += 1
        except InvalidDesign as e:
            counts[e.code] += 1
            if e.code in KERNEL:
                failures.append({"error": str(e), "params": p})
    out = {"_header": HEADER, "seed": SEED, "samples": N, "status_counts": dict(counts.most_common()),
           "kernel_failures": failures}
    (ROOT / "results" / "phase1" / "boundary_stress.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
