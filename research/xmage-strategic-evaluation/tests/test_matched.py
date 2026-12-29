"""Conditional scalar checks independent of the real test matches."""

from itertools import product

import numpy as np
from scipy.optimize import minimize
from scipy.special import logsumexp

from matched import compare, strengths, sufficient


def test_newton_agrees_with_enumerating_each_observed_subset():
    y = np.random.default_rng(88).binomial(1, [0.1, 0.4, 0.7, 0.9], (15, 4, 4))
    cells = y.reshape(-1, 4)
    groups = np.array(list(product([0, 1], repeat=4)))

    def criterion(s):
        val = 0.5 * s @ s
        for row in cells:
            others = groups[groups.sum(1) == row.sum()]
            val += logsumexp(others @ s) - row @ s
        return val

    solution = minimize(criterion, np.zeros(4), tol=1e-6)
    wins, counts = sufficient(y.transpose(0, 2, 1))
    s = strengths(wins.sum(0, keepdims=True), counts.sum(0, keepdims=True))[0]
    np.testing.assert_allclose(s, solution.x, atol=2e-5)
    assert abs(s.sum()) < 1e-10


def test_unanimous_cells_carry_no_information_and_draws_split():
    y = np.array([[[0, 1, 0.5, 0.5], [0, 1, 0.5, 1]]])
    wins, counts = sufficient(y)
    np.testing.assert_allclose(wins, [[2, 2.5]])
    np.testing.assert_allclose(counts, [[1.25, 1, 1.75]])
    np.testing.assert_allclose(
        strengths(wins, counts),
        strengths(*sufficient(y[:, :, 2:])),
    )
    assert np.all(strengths(*sufficient(y[:, :, :2])) == 0)


def test_gain_uses_same_games_and_reduces_to_fixed_case():
    y = np.arange(40).reshape(5, 2, 4) % 2
    p = np.full((20001, 2), 0.5)
    base = p.copy()
    base[:, 0] = 0.1
    r = compare(y, p, base)
    np.testing.assert_allclose(r["brier"]["gain"], 0.08)
    np.testing.assert_allclose(r["brier"]["fixed95"], r["brier"]["joint95"])


def test_history_uses_controller_totals_and_all_original_pair_forecasts():
    import json
    from common import OUT, csv_rows

    m = json.loads((OUT / "matched_history_forecasts.json").read_text())
    table = csv_rows(OUT / "historical_predictions.csv")
    reference = {(r["first"], r["second"]): float(r["p"]) for r in table}
    assert m["size_counts"] == [1, 3, 13, 22, 61]
    assert len(m["pairs"]) == 6
    np.testing.assert_allclose([reference[tuple(p)] for p in m["pairs"]], m["star"])
