# DRAFT - engineering analysis, not validated for safety-critical use.
"""Digital twin of the bench test: predict gauge strain and dial reading, and fit them to measurements.

Model, linear in the load F (N):
    strain = k_e * (E0 / E) * F                    stress under a dead load does not depend on E
    dial   = (k_d * E0 / E + c_rig) * F + offset   c_rig: give of the clamp and frame, mm/N
k_e and k_d are the FEA responses per newton at the prior modulus E0. Strain fixes E on its own,
because a rigid rotation of the clamp strains nothing; the dial then fixes c_rig.
"""
import numpy as np


def shunt_strain(gauge_ohm, gauge_factor, shunt_ohm):
    """Compressive strain (as a positive number) that a shunt across a quarter-bridge gauge imitates."""
    return gauge_ohm / (gauge_factor * (gauge_ohm + shunt_ohm))


def counts_to_strain(counts, zero, delta_shunt, eps_shunt):
    """Counts are linear in strain; closing the shunt moved them by delta_shunt for a strain of -eps_shunt."""
    return -(np.asarray(counts, float) - zero) * eps_shunt / delta_shunt


def predict(F, k_e, k_d, E0, E, c_rig=0.0):
    F = np.asarray(F, float)
    return k_e * E0 / E * F, (k_d * E0 / E + c_rig) * F


def fit_slope(F, y, group):
    """Least-squares slope shared by all groups, one intercept per group; returns (slope, standard error)."""
    F, y, group = map(np.asarray, (F, y, group))
    labels = np.unique(group)
    X = np.column_stack([F] + [(group == g).astype(float) for g in labels])
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    dof = len(y) - X.shape[1]
    if dof < 1:
        raise ValueError("not enough readings to estimate an uncertainty")
    sigma2 = np.sum((y - X @ beta) ** 2) / dof
    return float(beta[0]), float(np.sqrt(sigma2 * np.linalg.inv(X.T @ X)[0, 0]))


def calibrate(F, strain, dial, cycle, k_e, k_d, E0):
    """Fit E (MPa) and c_rig (mm/N) with 1-sigma errors from the strain and dial slopes."""
    s_e, se_e = fit_slope(F, strain, cycle)
    s_d, se_d = fit_slope(F, dial, cycle)
    E = E0 * k_e / s_e
    se_E = E * se_e / s_e
    c_rig = s_d - k_d * E0 / E
    se_c = float(np.hypot(se_d, k_d * E0 / E * se_e / s_e))  # treats the two slopes as independent
    return {"E_MPa": E, "E_se_MPa": se_E, "c_rig_mm_per_N": c_rig, "c_rig_se_mm_per_N": se_c,
            "strain_slope_per_N": s_e, "dial_slope_mm_per_N": s_d}


def hysteresis(nominal, direction, y):
    """Largest |down - up| at the same nominal load in one cycle."""
    nominal, direction, y = map(np.asarray, (nominal, direction, y))
    gaps = [abs(y[(nominal == g) & (direction == "down")].mean() - y[(nominal == g) & (direction == "up")].mean())
            for g in np.unique(nominal[direction == "down"]) if np.any((nominal == g) & (direction == "up"))]
    return float(max(gaps, default=0.0))
