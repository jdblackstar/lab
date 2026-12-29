"""Check pooled role fits against an independent objective and symmetric cases."""

import numpy as np
from scipy.optimize import minimize

from common import OPPOSITE, block_weights, losses
from panels import blocks
from pooled import fit, loss


def test_pooled_fit_against_binomial_objective():
    rng = np.random.default_rng(608)
    a = rng.binomial(64, 0.7, (3, 4)) / 64
    m = np.array([0.56, 0.59, 0.41, 0.44])
    sides = np.array([[0, 1], [1, 0]])
    p, coeff = fit(a, m, 64, sides)
    np.testing.assert_allclose(p[0], 1 - p[1][OPPOSITE])

    def objective(x):
        b, c = x[-2:]
        delta = np.array([b, c, -c, -b])
        eta = x[:-2, None] + delta

        def nll(y, z):
            return (np.logaddexp(0, z) - y * z).sum()

        return (
            64 * (nll(a, eta) + nll(m, delta))
            + 0.25 * nll(0.5, eta)
            + 0.5 * (b * b + c * c)
        )

    res = minimize(objective, np.zeros(5), method="BFGS")
    np.testing.assert_allclose(res.x, coeff, atol=1e-5)


def test_pooled_batch_extremes_and_scores():
    cases = np.repeat(np.array([[0.0, 1.0], [0.5, 0.5], [1, 1]])[..., None], 4, -1)
    m = np.full((3, 4), 0.5)
    e = np.array([[0], [1]])
    p, beta = fit(cases, m, 64, e)
    assert np.all((0 < p) & (p < 1))
    np.testing.assert_allclose(p[1:], 0.5)
    np.testing.assert_allclose(beta[:, -2:], 0, atol=1e-12)
    for i in range(3):
        np.testing.assert_allclose(fit(cases[i], m[i], 64, e)[0], p[i])
    y = np.random.default_rng(2).binomial(1, 0.4, (8, 1, 4))
    w = block_weights(8, 3, 7)
    for i in (0, 1):
        out = loss(blocks(w, y), p, i)
        for j in range(3):
            np.testing.assert_allclose(out[j], w[j] @ losses(y, p[j])[i].mean((1, 2)))
