# DRAFT - engineering analysis, not validated for safety-critical use.
import numpy as np
import pytest

from experiments.phase4_synthetic import TRUTH, generate
from garage.twin import calibrate, counts_to_strain, fit_slope, hysteresis, predict, shunt_strain

K_E, K_D, E0 = 1.4e-4, 0.21, 2300.0  # close to results/phase4/model_response.json; FEA not needed here


def test_shunt_strain_example_in_protocol():
    assert shunt_strain(350.0, 2.0, 175000.0) == pytest.approx(998.0e-6, rel=1e-3)


def test_counts_round_trip_with_either_bridge_polarity():
    eps_s = 1e-3
    for a in (9e8, -9e8):
        delta = -a * eps_s  # closing the shunt imitates a compressive strain
        assert counts_to_strain(500 + a * 2e-4, 500, delta, eps_s) == pytest.approx(2e-4)


def test_fit_slope_shared_slope_separate_intercepts():
    F = np.tile(np.arange(5.0), 2)
    group = np.repeat([1, 2], 5)
    y = 3.0 * F + np.where(group == 1, 0.5, -2.0) + np.tile([0, 1e-3, -1e-3, 0, 0], 2)
    slope, se = fit_slope(F, y, group)
    assert slope == pytest.approx(3.0, abs=1e-3) and 0 < se < 1e-2


def test_calibrate_is_exact_on_noise_free_data():
    F = np.tile(np.linspace(0, 14.7, 7), 2)
    cycle = np.repeat([1, 2], 7)
    strain, defl = predict(F, K_E, K_D, E0, 2700.0, 0.02)
    noise = np.random.default_rng(0).normal(0, 1e-12, F.size)  # keeps the residual variance non-zero
    fit = calibrate(F, strain + noise, defl + noise + cycle * 0.1, cycle, K_E, K_D, E0)
    assert fit["E_MPa"] == pytest.approx(2700.0, rel=1e-6)
    assert fit["c_rig_mm_per_N"] == pytest.approx(0.02, abs=1e-8)


def test_synthetic_session_recovers_its_truth():
    from experiments.phase4_calibrate import load  # noqa: F401  (import check only)
    rows, meta = generate(K_E, K_D, E0, np.random.default_rng(1))
    assert {r["data_kind"] for r in rows} == {"SYNTHETIC"} and max(r["mass_g"] for r in rows) <= 1500
    sh = meta["shunt"]
    F = np.array([r["load_N"] for r in rows])
    strain = counts_to_strain([r["counts_mean"] for r in rows], sh["open"]["counts_mean"], sh["delta_counts"],
                              sh["strain"])
    defl = meta["dial_sign"] * np.array([r["dial_mm"] for r in rows])
    fit = calibrate(F, strain, defl, np.array([r["cycle"] for r in rows]), K_E, K_D, E0)
    assert abs(fit["E_MPa"] / TRUTH["E_MPa"] - 1) < 0.01
    assert abs(fit["c_rig_mm_per_N"] / TRUTH["c_rig_mm_per_N"] - 1) < 0.05


def test_hysteresis_takes_the_largest_gap():
    nominal = np.array([0, 250, 500, 250, 0])
    direction = np.array(["up", "up", "up", "down", "down"])
    y = np.array([0.0, 1.0, 2.0, 1.1, 0.05])
    assert hysteresis(nominal, direction, y) == pytest.approx(0.1)
