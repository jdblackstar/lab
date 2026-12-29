from itertools import permutations, combinations

import numpy as np
from scipy.special import expit, logit
from scipy.optimize import linprog
import pytest

from ordering import distances, additive, audit, shape_distances


def trio(ab, bc, ac):
    return np.array([[0.5, ab, ac], [1 - ab, 0.5, bc], [1 - ac, 1 - bc, 0.5]])


def test_nested_models_and_boundary_cases():
    tests = [
        (trio(0.8, 0.8, 0.8), 0, 0),
        (trio(0.8, 0.6, 0.7), 0, 0.05),
        (trio(0.7, 0.7, 0.3), 0.2, 0.2),
        (trio(1, 1, 1), 0, 0),
        (trio(1, 1, 0), 0.5, 0.5),
    ]
    for graph, majority, strong in tests:
        for cover in (False, True):
            d = distances(graph, graph, cover=cover)
            assert d["majority"] == pytest.approx(majority)
            assert d["strong"] == pytest.approx(strong)
    assert distances(tests[0][0], tests[0][0])["bradley_terry"] > 0.04
    s = np.array([2, 1.2, 0.1, -0.2, -0.3, -1.0, -1.5])
    q = expit(s[:, None] - s)
    assert max(distances(q, q).values()) == 0


def test_box_lower_and_upper_contain_samples():
    rng = np.random.default_rng(92)
    for n in (3, 4, 5):
        for _ in range(6):
            x = rng.random((n, n))
            q = (x + 1 - x.T) / 2
            lo = np.maximum(0, q - 0.08)
            np.fill_diagonal(lo, 0.5)
            hi = 1 - lo.T
            d = distances(lo, hi)
            h = distances(lo, hi, cover=True)
            for _ in range(5):
                y = rng.uniform(lo, hi)
                p = (y + 1 - y.T) / 2
                values = distances(p, p)
                for k, v in values.items():
                    assert d[k] - 1e-10 <= v <= h[k] + 1e-10


def test_additive_agrees_with_linear_program():
    rng = np.random.default_rng(5)
    for n in (3, 5, 7):
        raw = rng.uniform(0.05, 0.95, (n, n))
        q = (raw + 1 - raw.T) / 2
        d = additive(q)
        e = np.eye(n)
        for radius, feasible in [(d + 1e-5, True), (d - 1e-5, False)]:
            ab = [(i, j) for i, j in permutations(range(n), 2) if q[i, j] > radius]
            A = [e[j] - e[i] for i, j in ab]
            b = [-logit(q[i, j] - radius) for i, j in ab]
            out = linprog(np.zeros(n), A, b, bounds=(None, None))
            assert bool(out.success) == feasible


def test_sst_recurrence_matches_all_nested_constraints():
    rng = np.random.default_rng(897)
    x = rng.random((5, 5))
    low = (x + 1 - x.T) / 2 - 0.1
    high = 1 - low.T
    majority, strong = shape_distances(low, high)
    for k, seq in enumerate(permutations(range(5))):
        m, s = 0.0, 0.0
        for i, j in combinations(range(5), 2):
            u = high[seq[i], seq[j]]
            m = max(m, 0.5 - u)
            for a, b in combinations(range(i, j + 1), 2):
                s = max(s, (low[seq[a], seq[b]] - u) / 2)
        assert majority[k] == m and strong[k] == max(s, m)


def test_multi_panel_with_constant_edge():
    rng = np.random.default_rng(980)
    cases = rng.binomial(1, 0.6, (32, 3, 4))
    cases[:, 0] = 1
    out, meta = audit(
        "synthetic",
        list("ABC"),
        [([("A", "B"), ("C", "B")], cases[:24, :2]), ([("C", "A")], cases[:, 2:])],
    )
    assert len(out) == 3
    assert meta["simultaneous_lower"]["t"][0, 1] < 1
    assert meta["orders_examined"] == 6
