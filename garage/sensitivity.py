# DRAFT - engineering analysis, not validated for safety-critical use.
"""Sobol indices by the Saltelli design with Saltelli (2010) first-order and Jansen total-order estimators."""
import numpy as np
from scipy.stats import qmc


def saltelli_design(dim, n, seed):
    """Rows A, B and the d matrices AB_i (A with column i from B): shape (n, dim + 2, dim), unit cube."""
    base = qmc.Sobol(2 * dim, seed=seed).random(n)
    A, B = base[:, :dim], base[:, dim:]
    AB = np.repeat(A[:, None], dim, axis=1)
    AB[:, np.arange(dim), np.arange(dim)] = B
    return np.concatenate([A[:, None], B[:, None], AB], axis=1)


def sobol_indices(Y):
    """Y has shape (n, dim + 2) in the order of saltelli_design. Returns first- and total-order indices."""
    # Centring matters: with a large mean and a small spread the first-order estimator is pure noise.
    Y = Y - Y[:, :2].mean()
    fA, fB, fAB = Y[:, 0], Y[:, 1], Y[:, 2:]
    var = np.var(np.concatenate([fA, fB]))
    first = np.mean(fB[:, None] * (fAB - fA[:, None]), axis=0) / var
    total = 0.5 * np.mean((fA[:, None] - fAB) ** 2, axis=0) / var
    return first, total


def bootstrap(Y, rng, resamples=1000):
    """95 % percentile intervals for both index sets, resampling base rows."""
    draws = [sobol_indices(Y[rng.integers(0, len(Y), len(Y))]) for _ in range(resamples)]
    first, total = (np.percentile([d[k] for d in draws], [2.5, 97.5], axis=0) for k in (0, 1))
    return first, total
