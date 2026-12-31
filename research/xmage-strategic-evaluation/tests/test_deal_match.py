"""Enumerate all 1,024 possible outcomes to check the two-sample estimator."""

from itertools import product

import numpy as np
import pytest

import deal_match as d


@pytest.mark.parametrize(
    "p,q", [(0, 1), (0.5, 0.5), (0.2, 0.6), (0.8, 0.45), (0.7, 0.7)]
)
def test_probability_target(p, q):
    cells = np.array(list(product((0.0, 1.0), repeat=10)))
    probs = np.array([p, p] + [q] * 8)
    mass = np.prod(np.where(cells == 1, probs, 1 - probs), axis=-1)
    terms = d.components(cells[:, :2], cells[:, 2:])
    assert sum(mass) == pytest.approx(1)
    assert mass @ terms["square"] == pytest.approx((p - q) ** 2, abs=1e-14)
    assert mass @ terms["naive_square"] == pytest.approx(
        (p - q) ** 2 + p * (1 - p) / 2 + q * (1 - q) / 8
    )
    assert mass @ terms["across"] == pytest.approx(p * (1 - q) + q * (1 - p))
    assert terms["square"].min() < 0
    assert terms["square"].max() == 1


def test_role_alignment_retains_both_real_passes():
    y, u, replays = d.original()
    assert y[:40, 0].sum((0, 2)).tolist() == [[73, 71], [114, 131]]
    assert y[:, 1].sum((0, 2)).tolist() == [[92, 86], [119, 125]]
    assert u.sum() == 145 and len(replays) == 6
    assert np.mean(y[..., 0] != y[..., 1]) == 0.2734375
    rows = [
        dict(left="Phi", right="Q4", seed=12021, role=0, draw=3, score=0, stop=""),
        dict(left="Q4", right="Q1K", seed=12040, role=2, draw=7, stop="a"),
        dict(left="Q1K", right="Q4", seed=12039, role=1, draw=0, stop="b"),
        dict(left="Q4", right="Phi", seed=12020, role=3, draw=7, stop=""),
    ]
    z, v = d.copies(rows)
    assert z[20, 1, 1, 3, 3] == 1 and np.nanmax(z) == 1
    assert z[-1, 0, 0, 2, 7] == 0 and z[-2, 1, 0, 2, 0] == 0
    assert np.isfinite(z).sum() == 3 and v.sum() == 2


def test_bounds_keep_every_known_score():
    y = np.array([[1.0, 0.0], [0.0, 0.0]])
    z = np.array([[1.0, 0.0, np.nan, 0.0], [0.0, 1.0, 0.0, 1.0]])
    u = np.array([[False, True], [True, True]])
    v = np.isnan(z)
    v[1, 0] = True
    lo, hi = d.extremes(y, z, u, v)
    values = []
    for a, b, c, f, g in product([0, 0.5, 1], repeat=5):
        values.append(
            d.distance(
                np.array([[1, a], [b, c]]), np.array([[1, 0, f, 0], [g, 1, 0, 1]])
            ).mean()
        )
    assert (lo, hi) == pytest.approx((min(values), max(values)))


def test_other_deals_exclude_every_simulation_of_a_shuffle():
    a = np.array([0.0, 0.0, 1.0, 1.0])
    y = np.broadcast_to(a[:, None, None, None, None], (4, 2, 2, 4, 2))
    z = np.repeat(y, 4, axis=-1)
    frozen = {"star": [[0.5, 0.5]] * 2, "rematch": [[0.4, 0.4]] * 2}
    f = d.forecast(y, z, frozen)
    assert f["star_square"] == f["star_brier"] == 0.25
    assert f["rematch_square"] == pytest.approx(0.26)
    assert f["matched_brier"] == pytest.approx((0.5 / 9) ** 2)
    assert f["other_shuffles_brier"] == pytest.approx((16.5 / 25) ** 2)
    assert f["pooled_rivals_brier"] == pytest.approx((0.5 / 17) ** 2)
    assert f["within_role_variance"] == pytest.approx(1 / 3)
    assert f["star_gain"] == pytest.approx(0.25 - (0.5 / 9) ** 2)
    rows, omitted = d.jackknife(y, z, frozen, range(4))
    assert len(rows) == 17 and len(omitted) == 4
    assert omitted[0]["other_shuffles_brier"] == pytest.approx(
        ((16.5 / 17) ** 2 + 2 * 0.5**2) / 3
    )
    derived, drops = d.summarize(y, z, y == 2, z == 2, np.arange(4))
    assert len(drops) == 4
    assert all(r["estimate"] == 0 for r in derived if r["metric"] == "square")
    assert {r["group"] for r in derived} >= {
        "A_Phi_White",
        "B_Q1K_Red",
        "all",
        "Red",
        "Q1K",
    }


def test_predeclared_intervals():
    x = {"t_low": 0.011, "t_high": 0.056}
    assert d.conclusion(x, 0, 40) == "mismatch"
    assert d.conclusion(x, 0, 30) == "inconclusive"
    assert d.conclusion(x, 1, 40) == "inconclusive"
    assert d.conclusion(dict(x, t_low=0.01), 0, 40) == "inconclusive"
    assert d.conclusion(dict(x, t_low=-0.01, t_high=0.009), 0, 40) == "agreement"


def test_nested_brier_estimands_on_deterministic_experiments():
    frozen = dict(star=[[0.2, 0.8]] * 2, rematch=[[0, 1]] * 2)
    i, _, j, k, _ = np.indices((4, 2, 2, 4, 2))
    by_rival = d.ideal_losses(j, frozen)
    assert by_rival["constant"] == 0.25 and by_rival["gain_rival"] == 0.25
    assert by_rival["gain_role_seat"] == by_rival["gain_shuffle"] == 0
    assert by_rival["star_excess"] == pytest.approx(0.04)
    assert by_rival["rematch_excess"] == 0
    by_role = d.ideal_losses(k % 2, frozen)
    assert by_role["gain_role_seat"] == 0.25
    assert by_role["rival"] == by_role["constant"] == 0.25
    assert by_role["fixture"] == by_role["group"] == 0
    by_shuffle = d.ideal_losses(i % 2, frozen)
    assert by_shuffle["gain_shuffle"] == pytest.approx(1 / 3)
    assert by_shuffle["fixture"] == 0
    assert by_shuffle["rematch_excess"] == pytest.approx(0.5 - 1 / 3)
    # Even a calibrated .5 can have negative estimated excess on a short sample.
    f = {"star": [[0.5, 0.5]] * 2, "rematch": frozen["rematch"]}
    assert d.ideal_losses(i % 2, f)["star_excess"] == pytest.approx(-1 / 12)
    with pytest.raises(AssertionError):
        d.ideal_losses(j, dict(frozen, star=[[0.2, 0.8], [0.4, 0.6]]))
