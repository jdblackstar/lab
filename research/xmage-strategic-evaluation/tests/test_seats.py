"""Exhaustive small tests for the seat and replication diagnostic."""

from itertools import product

import numpy as np

from repeats import contrasts, summarize


def test_binary_identity_and_draws():
    cases = np.array(list(product((0, 1), repeat=4)), dtype=float)
    c = contrasts(*cases.T)
    np.testing.assert_allclose(c["square"], c["excess"])
    for p, q in ((0.5, 0.5), (0.2, 0.45), (0.9, 0.1), (1, 0)):
        means = np.array([p, q] * 2)
        weights = np.where(cases, means, 1 - means).prod(1)
        assert np.isclose(weights @ c["gap"], p - q)
        assert np.isclose(weights @ c["square"], (p - q) ** 2)
    d = contrasts(1.0, 0.5, 1.0, 0.5)
    assert d["gap"] == 0.5 and d["square"] == 0.25 and d["cross"] == 1


def test_identical_scores_carry_uncertainty():
    import json
    from evaluate import summary

    x = np.zeros(16)
    snapshot = json.loads(json.dumps(summary(x), allow_nan=False))
    assert snapshot == dict(mean=0, lo=None, hi=None, p=1.0)
    result = {r["statistic"]: r for r in summarize(contrasts(x, x, x, x))}
    assert result["same"]["bounded_hi"] > 0
    assert result["gap"]["bounded_lo"] < 0
    assert all(r["lo"] == r["hi"] == "" for r in result.values())


def test_observed_seat_swap_matches_every_other_retained_field():
    from common import DATA, csv_rows

    def entries(stage, seat):
        rows = csv_rows(DATA / (stage + ".csv"))
        assert all(r["seat"] == seat for r in rows)
        return {
            tuple(r[k] for k in ("seed", "role", "left", "right")): {
                k: v for k, v in r.items() if k != "seat"
            }
            for r in rows
            if int(r["seed"]) <= 2016
        }

    first = entries("test", "player_a")
    assert len(first) == 16 * 21 * 4
    assert first == entries("seats", "player_b")
    assert first == entries("repeat_a", "player_a")
    assert first == entries("repeat_b", "player_b")
    result = {
        r["statistic"]: r
        for r in summarize(contrasts(*(np.zeros(16) for _ in range(4))))
    }
    assert round(float(result["cross"]["bounded_hi"]), 3) == 0.206
