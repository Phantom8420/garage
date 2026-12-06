# DRAFT - engineering analysis, not validated for safety-critical use.
"""Design score and three minimisers (random, CMA-ES, Bayesian optimisation) on the unit cube."""
import warnings

import cma
import numpy as np
from scipy.stats import norm, qmc
from sklearn.exceptions import ConvergenceWarning
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import ConstantKernel, Matern, WhiteKernel

# Score of a design the generator or mesher rejects, heavier than any valid part (about 19 to 50 g).
INVALID_SCORE_G = 150.0
# Added mass, in grams, per unit of relative safety-factor shortfall. A project choice, not a requirement.
PENALTY_G = 100.0


def decode(u, spec):
    """Unit-cube point -> design vector. Integers get equal-width bins."""
    p = {}
    for x, (name, b) in zip(np.clip(u, 0, 1), spec["parameters"].items()):
        if b.get("integer"):
            p[name] = int(min(b["min"] + np.floor(x * (b["max"] - b["min"] + 1)), b["max"]))
        else:
            p[name] = float(b["min"] + x * (b["max"] - b["min"]))
    return p


def required_safety_factor(spec):
    t = spec["targets"]
    return t["minimum_safety_factor"] * t["safety_factor_margin"]


def score(result, spec):
    """Mass in grams if the safety factor is met, otherwise mass plus a shortfall penalty. Lower is better."""
    shortfall = max(0.0, 1 - result["safety_factor"] / required_safety_factor(spec))
    return result["mass_g"] + PENALTY_G * shortfall


def random_search(f, dim, budget, seed):
    rng = np.random.default_rng(seed)
    for _ in range(budget):
        f(rng.uniform(size=dim))


def cma_es(f, dim, budget, seed):
    rng = np.random.default_rng(seed)
    es = cma.CMAEvolutionStrategy(rng.uniform(0.25, 0.75, dim), 0.3,
                                  {"bounds": [0, 1], "seed": seed + 1, "maxfevals": budget, "verbose": -9})
    used = 0
    while used < budget:
        xs = es.ask()[:budget - used]
        ys = [f(x) for x in xs]
        used += len(xs)
        if len(xs) == es.popsize:
            es.tell(xs, ys)


def bayes_opt(f, dim, budget, seed, initial=12, candidates=4000):
    """Gaussian process (Matern 5/2, one length scale per dimension) with expected improvement."""
    rng = np.random.default_rng(seed)
    X = list(qmc.LatinHypercube(d=dim, seed=rng).random(min(initial, budget)))
    y = [f(x) for x in X]
    kernel = ConstantKernel() * Matern(np.full(dim, 0.3), (1e-2, 1e1), nu=2.5) + WhiteKernel(1e-3, (1e-8, 1e-1))
    while len(y) < budget:
        Y = np.array(y)
        valid = Y < INVALID_SCORE_G
        # Rejected designs take the worst valid score, so they repel without flattening the model.
        Y = np.where(valid, Y, Y[valid].max() if valid.any() else 0.0)
        gp = GaussianProcessRegressor(kernel, normalize_y=True, n_restarts_optimizer=2, random_state=seed)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", ConvergenceWarning)
            gp.fit(np.array(X), Y)
        C = rng.uniform(size=(candidates, dim))
        mu, sd = gp.predict(C, return_std=True)
        z = (Y.min() - mu) / np.maximum(sd, 1e-12)
        ei = (Y.min() - mu) * norm.cdf(z) + sd * norm.pdf(z)
        X.append(C[np.argmax(ei)])
        y.append(f(X[-1]))


METHODS = {"random": random_search, "cma_es": cma_es, "bayes_opt": bayes_opt}
