# DRAFT - engineering analysis, not validated for safety-critical use.
import numpy as np
import pytest

from garage.search import INVALID_SCORE_G, METHODS, decode, required_safety_factor, score
from garage.spec import load_spec

SPEC = load_spec()
DIM = len(SPEC["parameters"])


def test_decode_corners_and_integer_bins():
    lo, hi = decode(np.zeros(DIM), SPEC), decode(np.ones(DIM), SPEC)
    for name, b in SPEC["parameters"].items():
        assert lo[name] == b["min"] and hi[name] == b["max"]
    counts = np.bincount([decode(np.full(DIM, x), SPEC)["hole_count"] for x in np.linspace(0, 1, 600, endpoint=False)])
    assert len(counts) == 6 and counts.min() == counts.max()


def test_score_penalises_only_shortfall():
    need = required_safety_factor(SPEC)
    assert need == pytest.approx(3.3)
    assert score({"mass_g": 30.0, "safety_factor": need * 1.5}, SPEC) == 30.0
    assert score({"mass_g": 30.0, "safety_factor": need / 2}, SPEC) == pytest.approx(80.0)
    assert score({"mass_g": 30.0, "safety_factor": 1e-9}, SPEC) < INVALID_SCORE_G


def sphere(log):
    def f(u):
        assert u.shape == (DIM,) and np.all((u >= 0) & (u <= 1))
        log.append(np.array(u))
        return float(((u - 0.3) ** 2).sum()) if u[0] < 0.9 else INVALID_SCORE_G
    return f


@pytest.mark.parametrize("method", METHODS)
def test_method_respects_budget_bounds_and_seed(method):
    runs = []
    for _ in range(2):
        log = []
        METHODS[method](sphere(log), DIM, 30, seed=7)
        runs.append(np.array(log))
    assert len(runs[0]) == 30
    np.testing.assert_array_equal(runs[0], runs[1])


@pytest.mark.parametrize("method", ["cma_es", "bayes_opt"])
def test_guided_methods_beat_random_on_a_bowl(method):
    best = {}
    for m in ("random", method):
        log = []
        METHODS[m](sphere(log), DIM, 60, seed=3)
        best[m] = min(((u - 0.3) ** 2).sum() for u in log)
    assert best[method] < best["random"]
