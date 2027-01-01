"""Synthetic counterexamples and invariants, never reported as gameplay."""

from itertools import combinations

import numpy as np

from botfit import POOL, PAIRS
from closure import design, diagnostics, projection
from payoffs import bounded, cycles, matrix, rectangle_cycles
from population import difference, minimax, select, support_bounds


def test_complements_flip_deck_and_starter():
    names = ("A", "B", "C")
    pairs = [("B", "A"), ("A", "C"), ("C", "B")]
    y = np.array([[[1, 1, 0, 0.5], [0, 0, 0.5, 0], [1, 1, 1, 1]]])
    m = matrix(y, pairs, names)[0]
    np.testing.assert_allclose(m[0, 1], [0.5, 1, 0, 0])
    np.testing.assert_allclose(m[0, 2], [0, 0, 0.5, 0])
    np.testing.assert_allclose(m + m.transpose(1, 0, 2)[:, :, ::-1], 1)


def test_cycle_and_unique_restricted_optimum():
    m = np.array([[0.5, 0.75, 0.25], [0.25, 0.5, 0.75], [0.75, 0.25, 0.5]])
    assert cycles(m) == [(0, 1, 2)]
    assert cycles(m.T) == [(0, 2, 1)]
    np.testing.assert_allclose(minimax(m), np.ones(3) / 3)
    np.testing.assert_allclose(support_bounds(m), np.ones((3, 2)) / 3, atol=1e-6)
    np.testing.assert_allclose(
        support_bounds(np.full((4, 4), 0.5)), [[0, 1]] * 4, atol=1e-7
    )


def test_logit_failure_without_majority_cycle():
    names = ("A", "B", "C")
    pairs = list(combinations(names, 2))
    X, H, labels = design(pairs, names, False)
    assert len(labels) == 1
    fitted = X @ np.array([2, 1, 0])
    assert H @ fitted == 0
    fitted[1] = 0.4
    assert H @ fitted > 1
    assert cycles(np.array([[0.5, 0.7, 0.6], [0.3, 0.5, 0.7], [0.4, 0.3, 0.5]])) == []


def test_role_basis_and_nontrivial_contrast():
    X, H, labels = design(PAIRS, POOL, True)
    assert np.linalg.matrix_rank(X) == 26
    assert np.linalg.matrix_rank(H) == 58
    assert H.shape == (420, 84)
    assert np.all((H @ X) == 0)
    assert len(labels) == 420
    eta = np.random.default_rng(261).normal(size=84)
    beta, resid = projection(eta, X)
    np.testing.assert_allclose(X.T @ resid, 0, atol=1e-10)
    np.testing.assert_allclose(X @ beta + resid, eta)
    assert np.isclose(eta @ eta, (X @ beta) @ (X @ beta) + resid @ resid)


def test_rectangle_reverses_the_actual_role():
    names = ["A", "B", "C", "D"]
    m = np.full((4, 4, 4), 0.5)
    for i, j, r in [(0, 2, 0), (2, 1, 3), (1, 3, 0), (3, 0, 3)]:
        m[i, j, r] = 0.7
        m[j, i, 3 - r] = 0.3
    found = rectangle_cycles(m, m - 0.25, names)
    assert len(found) == 1 and not found[0]["simultaneous"]
    assert found[0]["white1"] == "A" and found[0]["red1"] == "C"


def test_selection_and_signs():
    m = np.full((5, 5), 0.5)
    m[0, -1], m[1, -1] = 0.9, 0.4
    m[0, 2], m[1, 2] = 0.2, 0.8
    m[0, 3], m[1, 3] = 0.4, 0.9
    for i, j in combinations(range(5), 2):
        m[j, i] = 1 - m[i, j]
    r = select(m, ["A", "B", "C", "D", "script"])
    assert (r["population"]["a"], r["population"]["b"]) == ("A", "B")
    np.testing.assert_allclose(difference(m, 0, 1, [2, 3]), [0.5, 0.55])
    np.testing.assert_allclose(r["specific"]["training"], [0.5, 0.6])


def test_boundary_bounds_and_constant_rejection_rule():
    lo, hi = bounded(np.ones((100, 2)), 0.05)
    np.testing.assert_allclose(lo, 0.025**0.01)
    np.testing.assert_allclose(hi, 1)
    lo0, hi0 = bounded(np.zeros(100))
    assert lo0 == 0 and np.isclose(hi0, 1 - lo[0])
    effects, se, ok, p, adjusted = diagnostics(np.eye(2), np.ones(2), np.zeros((10, 2)))
    assert not ok.any() and (p == 1).all() and (adjusted == 1).all()
