# DRAFT - engineering analysis, not validated for safety-critical use.
"""Phase 2: wall time of complete gated evaluations, CAD included (about 1 min; run on an idle machine)."""
import json
import platform
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from garage import HEADER  # noqa: E402
from garage.gate import evaluate  # noqa: E402
from garage.generator import InvalidDesign  # noqa: E402
from garage.spec import load_spec, sample_params  # noqa: E402

SEED, DESIGNS = 20261129, 15


def main():
    spec, rng, rows = load_spec(), np.random.default_rng(SEED), []
    while len(rows) < DESIGNS + 1:
        p = sample_params(spec, rng)
        start = time.perf_counter()
        try:
            r = evaluate(p, spec)
        except InvalidDesign:
            continue
        rows.append({"total": time.perf_counter() - start, **r["seconds"]})
    rows = rows[1:]  # the first call also loads libraries
    out = {"_header": HEADER, "seed": SEED, "designs": DESIGNS, "processor": platform.processor()}
    for k in rows[0]:
        v = np.array([r[k] for r in rows])
        out[f"{k}_seconds"] = {"median": float(np.median(v)), "min": float(v.min()), "max": float(v.max())}
    (ROOT / "results" / "phase2" / "timing.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
