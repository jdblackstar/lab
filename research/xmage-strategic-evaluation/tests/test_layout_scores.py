"""Check the effect of an identity convention without reading any game outcomes."""

from itertools import product
import numpy as np
import pytest
from scipy.stats import t

import layout_scores as study
from common import block_weights


def compare(y, earlier, later):
    def value(rule):
        indices = {
            "absoluteA": (0, 0),
            "absoluteB": (1, 1),
            "own": (0, 1),
            "opponent": (1, 0),
        }
        a, b = indices[rule]
        terms = y[:, :, 0, :, a] + y[:, :, 1, :, b]
        return terms.mean((1, 2)) / 2

    return value(later) - value(earlier)


def test_order_probabilities_are_paired_in_both_seats():
    y = np.random.default_rng(123).random((16, 4, 2, 4, 2))

    def exact(name, seat="balanced"):
        x, h, k = study.differences(y, study.WEIGHTS[name, seat])
        assert k.all() and np.array_equal(x, h)
        return x

    for name, a, b in [
        ("absolute", "absoluteA", "absoluteB"),
        ("relative", "own", "opponent"),
        ("opponent_minus_A", "absoluteA", "opponent"),
        ("opponent_minus_B", "absoluteB", "opponent"),
    ]:
        np.testing.assert_allclose(exact(name), compare(y, a, b), atol=1e-14)
    np.testing.assert_array_equal(
        exact("opponent_minus_B", "B"), -exact("absolute", "B")
    )
    np.testing.assert_array_equal(
        exact("opponent_minus_B", "B"), 2 * exact("opponent_minus_B")
    )


def test_all_missing_value_completions_fit_within_envelope():
    rng = np.random.default_rng(77)
    y = rng.integers(2, size=(7, 2, 2, 4, 2)).astype(float)
    ids = [
        (0, 0, 0, 1, 0),
        (0, 0, 1, 1, 1),
        (1, 1, 0, 2, 0),
        (2, 1, 1, 0, 0),
        (4, 1, 1, 3, 1),
    ]
    for ix in ids:
        y[ix] = np.nan
    for coef in study.WEIGHTS.values():
        low, high, valid = study.differences(y, coef)
        assert np.array_equal(valid, low == high)
        l0, u0 = study.intervals(low, high)
        extrema = []
        for signs in product((0.0, 1.0), repeat=len(ids)):
            x = y.copy()
            for ix, v in zip(ids, signs, strict=True):
                x[ix] = v
            a = x[:, :, :, :, 1] - x[:, :, :, :, 0]
            obs = np.average(a, axis=(1, 3)) @ np.asarray(coef)
            extrema.append(obs)
            mean = obs.mean()
            half = t.ppf(0.975, 6) * obs.std(ddof=1) / np.sqrt(7)
            assert l0 <= mean - half + 1e-13 and u0 >= mean + half - 1e-13
            assert study.intervals(obs, obs) == pytest.approx(
                (mean - half, mean + half)
            )
        np.testing.assert_array_equal(low, np.min(extrema, axis=0))
        np.testing.assert_array_equal(high, np.max(extrema, axis=0))
    assert study.intervals(np.ones(10), np.ones(10)) == (None, None)


def test_positive_unchanged_seat_and_negative_opposite_seat(monkeypatch):
    monkeypatch.setattr(
        study, "block_weights", lambda n, draws, seed: block_weights(n, 500, seed)
    )
    y = np.zeros((128, 5, 2, 4, 2))
    y[::2, :, 0, :, 1] = 1
    y[::2, :, 1, :, 0] = 1
    limit = np.zeros_like(y, dtype=bool)
    limit[0, 1, 1, 0, 1] = True
    rows, loo = study.estimates(y, limit)
    assert len(rows) == 62 and len(loo) == 62 * 128
    assert study.summary(rows, "b") == dict(
        selected="b",
        primary="opponent_first_advantage",
        same_seat_reversal=False,
        seat_and_rival_reversal=True,
    )
    assert not study.summary(rows, "a")["seat_and_rival_reversal"]
    (p,) = [
        r
        for r in rows
        if r["group"] == "mixture"
        and r["contrast"] == "opponent_minus_B"
        and r["seat"] == "B"
    ]
    assert p["low"] == p["high"] == 0.5 and p["stop_low"] == 0.5 - 1 / 2048
    assert p["omit_low"] == 63 / 127 and p["omit_high"] == 64 / 127
    # Nine missing reference shuffles censor the formal result, even for a huge effect.
    y[:9, 1, 1, 3, 1] = np.nan
    rows, _ = study.estimates(y, limit)
    assert study.summary(rows, "b")["primary"] == "inconclusive"
    for r in rows:
        if r["seat"] == "A":
            assert r["complete"] == 128


def test_synthetic_ledger_converts_physical_scores_and_matches_roles():
    from layout import plan, ACTOR, validate

    rows = []
    for a, b, s, k, j in plan("test"):
        seat = int(b == ACTOR)
        role = 3 - k if seat else k
        win = s % 2 == 0 and role == 3 and seat != j
        # Deliberately probe a physical score of one for the other side as well.
        record = dict(
            left=a,
            right=b,
            seed=s,
            role=k,
            draw=j,
            stop="",
            seat="player_a",
            score=int(win != seat),
            terminal_score=int(win != seat),
            turn=role + 1,
            decisions=100 + role,
            snapshots=102 + role,
            audit=1,
            choices='{"offered":1,"b_earlier":0,"earlier":0,"later":0,"own":0,"opponent":0}',
            a_calls=0 if seat else 1,
            b_calls=1 if seat else 0,
            a_fallback=0,
            b_fallback=0,
        )
        validate(record)
        rows.append(record)
    y, cap, swaps = study.matching(rows)
    assert (
        cap.sum() == 0
        and y[:, 1:, 1, :, 0].mean() == 0.125
        and y[:, 1:, 1, :, 1].mean() == 0
    )
    assert len(swaps) == 10 and sum(z["pairs"] for z in swaps) == 5120
    assert all(sum(v for k, v in z.items() if k.endswith("_diff")) == 0 for z in swaps)
    counts = study.tallies(rows)
    assert len(counts) == 72
    for z in counts:
        if z["deck"] == "both":
            assert z["games"] == (2048 if z["group"] == "mixture" else 512)
            assert (
                z["rate_low"]
                == z["rate_high"]
                == (0.125 if z["first"] != z["seat"] else 0.0)
            )
    moves = study.changes(y)
    assert sum(q["gained"] for q in moves if q["group"] == "mixture") == 256
    assert sum(q["lost"] for q in moves if q["group"] == "script") == 64
