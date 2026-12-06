# DRAFT - engineering analysis, not validated for safety-critical use.
"""Phase 3: re-run each method's best design on the finer mesh; write STEP, STL, a render and a one-page summary."""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from experiments.phase2_mesh_sensitivity import FINE  # noqa: E402
from experiments.phase3_search import pick  # noqa: E402
from garage import HEADER  # noqa: E402
from garage.gate import evaluate, require_verified  # noqa: E402
from garage.generator import export, generate  # noqa: E402
from garage.render import render  # noqa: E402
from garage.search import METHODS, required_safety_factor  # noqa: E402
from garage.spec import load_spec  # noqa: E402

OUT = ROOT / "results" / "phase3"
KEYS = ("mass_g", "max_von_mises_MPa", "safety_factor", "governed_by", "load_point_displacement_mm",
        "displacement_over_arm_length", "max_interlayer_tension_MPa", "dofs")


def page(name, src, p, prod, fine, spec, need):
    g = spec["test_load"]
    verdict = "meets" if fine["safety_factor"] >= need else "does NOT meet"
    lines = [
        f"<!-- {HEADER} -->", f"# Candidate: {name}", "",
        f"**{HEADER}** Simulation only. No part has been printed or measured.", "",
        f"Found by `{src['method']}`, seed {src['seed']}, evaluation {src['evaluation']} "
        "(`results/phase3/search_log.csv`). Re-run here by `experiments/phase3_candidates.py`.", "",
        "## Parameters", "", "| Parameter | Value | Unit |", "|---|---|---|",
        *[f"| {k} | {v:g} | {spec['parameters'][k]['unit']} |" for k, v in p.items()], "",
        f"## Results at {spec['load_cases'][0]['magnitude_N']:.2f} N ({g['maximum_mass_kg']} kg)", "",
        "| Quantity | Production mesh | Finer mesh |", "|---|---|---|",
        *[f"| {k} | {prod[k]:.4g} | {fine[k]:.4g} |" if isinstance(prod[k], float) else f"| {k} | {prod[k]} | {fine[k]} |"
          for k in KEYS], "",
        f"On the finer mesh ({FINE[0]} mm, scale {FINE[1]}) the design {verdict} the required safety factor of "
        f"{need:.2f} (3.0 times a 1.1 margin) against the datasheet yield of "
        f"{spec['material']['yield_strength_MPa']} MPa. The finer mesh itself read about 0.3 % low on the reference "
        "design (docs/verification.md).", "",
        "## Limits", "",
        "- Isotropic, solid, linear model; printed PLA is anisotropic and has voids. Material values are ASSUMPTIONS "
        "until the filament is identified (TODO.md).",
        "- Mass is the solid CAD volume times datasheet density; printed mass depends on slicer settings.",
        f"- Never load beyond {g['maximum_mass_kg']} kg, whatever the safety factor. Wear eye protection, keep the "
        "load low over a padded tray, and never use the part where failure could hurt someone.",
        "", f"Files: `{name}.step`, `{name}.stl`, `{name}.png`.", ""]
    return "\n".join(lines)


def main():
    stamp, spec = require_verified(), load_spec()
    need = required_safety_factor(spec)
    rows = list(csv.DictReader(line for line in open(OUT / "search_log.csv", encoding="utf-8") if line[0] != "#"))
    out_dir, report = OUT / "candidates", {"_header": HEADER, "verification_fingerprint": stamp,
                                          "fine_mesh": FINE, "required_safety_factor": need, "candidates": {}}
    for method in METHODS:
        src = pick([r for r in rows if r["method"] == method], need)
        p = {k: int(src[k]) if b.get("integer") else float(src[k]) for k, b in spec["parameters"].items()}
        part = generate(p, spec)
        prod = evaluate(p, spec, part=part)
        fine = evaluate(p, spec, h=FINE[0], scale=FINE[1], part=part)
        name = f"best_{method}"
        export(part, out_dir / name)
        render(part.mesh, out_dir / f"{name}.png", f"{name}, rib side")
        (out_dir / f"{name}.md").write_text(page(name, src, p, prod, fine, spec, need), encoding="utf-8")
        report["candidates"][name] = {"source": {k: src[k] for k in ("method", "seed", "evaluation", "score")},
                                      "params": p, "production": {k: prod[k] for k in KEYS},
                                      "fine": {k: fine[k] for k in KEYS},
                                      "meets_required_safety_factor_on_fine_mesh": fine["safety_factor"] >= need}
        print(name, prod["safety_factor"], fine["safety_factor"], prod["mass_g"], flush=True)
    (OUT / "candidates.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
