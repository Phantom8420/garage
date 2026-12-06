# DRAFT - engineering analysis, not validated for safety-critical use.
import numpy as np
import pytest

from garage.sensitivity import bootstrap, saltelli_design, sobol_indices


def ishigami(u, a=7.0, b=0.1):
    x = np.pi * (2 * u - 1)
    return np.sin(x[..., 0]) + a * np.sin(x[..., 1]) ** 2 + b * x[..., 2] ** 4 * np.sin(x[..., 0])


@pytest.mark.parametrize("offset", [0.0, 1000.0])
def test_ishigami_indices_match_closed_form(offset):
    # Closed form for a = 7, b = 0.1 (Ishigami and Homma 1990; Sobol' and Levitan 1999).
    first_exact, total_exact = np.array([0.3139, 0.4424, 0.0]), np.array([0.5576, 0.4424, 0.2437])
    design = saltelli_design(3, 2**13, seed=1)
    first, total = sobol_indices(ishigami(design) + offset)
    np.testing.assert_allclose(first, first_exact, atol=0.02)
    np.testing.assert_allclose(total, total_exact, atol=0.02)
    (f_lo, f_hi), (t_lo, t_hi) = bootstrap(ishigami(design), np.random.default_rng(0), resamples=200)
    assert np.all((f_lo < first) & (first < f_hi) & (t_lo < total) & (total < t_hi))


def test_design_layout():
    d = saltelli_design(4, 8, seed=0)
    A, B, AB = d[:, 0], d[:, 1], d[:, 2:]
    for i in range(4):
        np.testing.assert_array_equal(AB[:, i, i], B[:, i])
        np.testing.assert_array_equal(np.delete(AB[:, i], i, axis=1), np.delete(A, i, axis=1))
