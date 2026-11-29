# DRAFT - engineering analysis, not validated for safety-critical use.
"""Load and check the part specification; sample design vectors."""
from pathlib import Path

import numpy as np
import yaml

SPEC_PATH = Path(__file__).resolve().parents[1] / "spec" / "bracket_arm.yaml"

_REQUIRED = {
    "name", "fixed_geometry", "fixed_surfaces", "load_cases", "test_load", "material",
    "targets", "build_volume_mm", "print_constraints", "parameters",
}


def load_spec(path=SPEC_PATH):
    spec = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    missing = _REQUIRED - spec.keys()
    if missing:
        raise ValueError(f"spec is missing fields: {sorted(missing)}")
    if not 6 <= len(spec["parameters"]) <= 12:
        raise ValueError("spec must define 6 to 12 parameters")
    for name, b in spec["parameters"].items():
        if not b["min"] < b["max"]:
            raise ValueError(f"parameter {name}: min must be below max")
    for case in spec["load_cases"]:
        if case["magnitude_N"] > spec["test_load"]["maximum_N"]:
            raise ValueError(f"load case {case['name']} exceeds the maximum test load")
        if not np.isclose(np.linalg.norm(case["direction"]), 1.0):
            raise ValueError(f"load case {case['name']}: direction must be a unit vector")
    return spec


def sample_params(spec, rng):
    """Draw one design vector uniformly within bounds."""
    return {
        name: int(rng.integers(b["min"], b["max"] + 1)) if b.get("integer")
        else float(rng.uniform(b["min"], b["max"]))
        for name, b in spec["parameters"].items()
    }
