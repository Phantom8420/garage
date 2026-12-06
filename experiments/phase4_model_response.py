# DRAFT - engineering analysis, not validated for safety-critical use.
"""Phase 4: FEA prediction of what the gauge and the dial should read on best_bayes_opt, per newton."""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from experiments.phase2_mesh_sensitivity import FINE  # noqa: E402
from garage import HEADER  # noqa: E402
from garage.fea import MESH_H_MM, MESH_SCALE, nodal_stress  # noqa: E402
from garage.gate import evaluate, require_verified  # noqa: E402
from garage.spec import load_spec  # noqa: E402

OUT = ROOT / "results" / "phase4"
CANDIDATE = "best_bayes_opt"
GAUGE = {"x": 15.0, "length": 5.0, "width": 3.0}  # grid area on the z = 0 face, centred on y = 0 (twin/protocol.md)
DIAL = {"x": 90.0, "radius": 1.5}  # plunger contact on the z = 0 face, y = 0
FIT_HALF = 6.0  # half-size of the square of face nodes fitted around the gauge, mm


def response(p, spec, h, scale):
    r = evaluate(p, spec, h=h, scale=scale, fields=True)
    mesh, u = r["_fields"]["mesh"], r["_fields"]["u"]
    m, F = spec["material"], spec["load_cases"][0]["magnitude_N"]
    E, nu = m["youngs_modulus_MPa"], m["poisson_ratio"]
    x, y, z = mesh.points.T
    face = np.abs(z) < 1e-6
    # The grid is smaller than a production-mesh element, so fit a + b (x - x_g) + c y^2 to the face nodes
    # around it (the field is symmetric in y) and average the fit over the grid area.
    near = face & (np.abs(x - GAUGE["x"]) <= FIT_HALF) & (np.abs(y) <= FIT_HALF)
    dial = face & (np.hypot(x - DIAL["x"], y) <= DIAL["radius"])
    if near.sum() < 6 or dial.sum() < 1:
        raise RuntimeError(f"too few nodes: gauge fit {near.sum()}, dial {dial.sum()}")
    s = nodal_stress(mesh, u, E, nu)[near]
    eps_xx = (s[:, 0, 0] - nu * (s[:, 1, 1] + s[:, 2, 2])) / E
    X = np.column_stack([np.ones(near.sum()), x[near] - GAUGE["x"], y[near] ** 2])
    coef, *_ = np.linalg.lstsq(X, eps_xx, rcond=None)
    a, _, c = coef
    gauge = a + c * (GAUGE["width"] / 2) ** 2 / 3
    return {"mesh_h_mm": h, "mesh_scale": scale, "dofs": r["dofs"], "gauge_fit_nodes": int(near.sum()),
            "dial_nodes": int(dial.sum()), "strain_per_N": float(gauge / F),
            "strain_fit_rms_residual_per_N": float(np.sqrt(np.mean((X @ coef - eps_xx) ** 2)) / F),
            "dial_mm_per_N": float(u[dial, 2].mean() / F),
            "load_point_displacement_mm_per_N": r["load_point_displacement_mm"] / F,
            "seconds": sum(r["seconds"].values())}


def main():
    stamp, spec = require_verified(), load_spec()
    p = json.loads((ROOT / "results" / "phase3" / "candidates.json").read_text())["candidates"][CANDIDATE]["params"]
    out = {"_header": HEADER, "verification_fingerprint": stamp, "candidate": CANDIDATE, "params": p,
           "E0_MPa": spec["material"]["youngs_modulus_MPa"], "nu": spec["material"]["poisson_ratio"],
           "gauge": GAUGE, "dial": DIAL,
           "production": response(p, spec, MESH_H_MM, MESH_SCALE), "fine": response(p, spec, *FINE)}
    out["used"] = "fine"
    (OUT / "model_response.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
