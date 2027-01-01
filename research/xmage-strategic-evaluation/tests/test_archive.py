"""Numerical reproduction of private-archive results from disclosable totals."""

import json
from itertools import product
import numpy as np
from archives import discrete_ci, iid_sum
from common import OUT, losses
from historical import NAMES, MODELS, PRICES, load
from openings import sample_law

ARCHIVE = json.loads((OUT / "archives.json").read_text())


def test_mirror_sampling_matches_explicit_seed_draws():
    cells = [0, 0.125, 0.5, 0.5, 1]
    scores, mass = sample_law(cells, 3)
    actual = [sum(x) / 3 for x in product(cells, repeat=3)]
    expected = [(np.asarray(actual) == s).mean() for s in scores]
    np.testing.assert_allclose(mass, expected)
    report = json.loads((OUT / "mirror_sampling.json").read_text())
    # New panel counts from the four script-mirror tables.
    support, probs = sample_law([0] * 87 + [0.5] * 84 + [1] * 149, 25)
    assert np.isclose(probs @ support, report["fresh"])
    assert np.isclose(probs[support <= 0.42].sum(), report["at_or_below_old"])


def test_exact_resampling_from_block_counts():
    x, pmf = iid_sum([1, 0, 1])
    np.testing.assert_array_equal(x, np.arange(5))
    np.testing.assert_array_equal(pmf, [0.25, 0, 0.5, 0, 0.25])
    np.testing.assert_array_equal(discrete_ci(x, pmf), [0, 4])
    pairs = list(ARCHIVE["baselines"].values())
    for n, r in zip((200, 800), pairs, strict=True):
        freq = r["block_win_histogram"]
        w = np.arange(9) @ freq
        assert (
            sum(freq) * 8 == r["games"] == n
            and r["draws"] == 0
            and w == r["script_wins"]
        )
        for dimension in ("script_as_a_b", "script_white_red", "script_play_draw"):
            assert np.isclose(sum(r[dimension]) / 2, w / n)
        score, mass = iid_sum(freq)
        np.testing.assert_allclose(discrete_ci(score / n, mass), r["interval"])
        if n == 200:
            pred = (score + 0.5) / 201
            weights = mass
            forecast = (w + 0.5) / 201
        else:
            assert forecast == r["forecasts"][1]["p"]
            np.testing.assert_allclose(
                discrete_ci(score[:, None] / 800 - pred, np.outer(mass, weights)),
                r["gap95"],
            )
            for d in r["forecasts"]:
                np.testing.assert_allclose(
                    losses(w / n, d["p"]), [d["brier"], d["log"]]
                )


def test_receipt_accounting_and_pilot_totals():
    _, _, y = load()
    public = json.loads((OUT / "historical.json").read_text())["archive"]
    for name, u in ARCHIVE["historical_proxy"].items():
        i = MODELS.index(name)
        p, q = PRICES[i]
        paid = (p * u["recorded_input"] + q * u["recorded_output"]) / 2e6
        assert np.isclose(paid, u["recorded_usd"])
        assert np.isclose(paid - public[NAMES[i]]["paid_derived"], u["extra_usd"])
        m = ARCHIVE["medium"][name]
        assert m["old_wins"] == y[:4, i].sum()
        assert m["reaudited_wins"] == m["old_wins"] + m["gained"] - m["lost"]
        assert m["planned_bounds"] == [
            m["wins"] / 16,
            (m["wins"] + 16 - m["valid"]) / 16,
        ]
        assert np.isclose(m["reaudit_forecasts"][1]["p"], (y[4:, i].sum() + 0.5) / 85)
        for row in m["reaudit_forecasts"]:
            np.testing.assert_allclose(
                losses(m["reaudited_wins"] / m["reaudited"], row["p"]),
                [row["brier"], row["log"]],
            )


def test_anchor_effect_is_a_penalty_change_not_a_change_of_reference_level():
    from common import csv_rows
    from scipy.optimize import minimize
    from scipy.special import expit

    rows = csv_rows(OUT / "historical_anchors.csv")
    omitted = csv_rows(OUT / "historical_anchor_loo.csv")
    assert len(rows) == 90 and len(omitted) == 375
    wins = load()[2].sum((0, 2))
    names = (*NAMES, "scripted")
    for weight, anchor in product((1, 4, 10), names):
        # In this independent implementation the script is ALWAYS fixed at zero.
        # Only the identity of the player in the penalty term changes.
        def nll(s):
            theta = np.append(s, 0.0)
            d = theta - theta[names.index(anchor)]
            return (100 * np.logaddexp(0, s) - wins * s).sum() + weight * np.log(
                np.cosh(d / 2)
            ).sum()

        sol = minimize(nll, np.zeros(4), method="BFGS")
        assert sol.success or np.linalg.norm(sol.jac) < 1e-4

        def select(row):
            return int(row["prior"]) == weight and row["anchor"] == anchor

        for r in filter(select, rows):
            a, b = r["first"], r["second"]
            p = expit(sol.x[NAMES.index(a)] - sol.x[NAMES.index(b)])
            np.testing.assert_allclose(float(r["p"]), p, atol=3e-6)
            z = [float(e[a + "_vs_" + b]) for e in filter(select, omitted)]
            assert (
                len(z) == 25
                and min(z) == float(r["loo_min"])
                and max(z) == float(r["loo_max"])
            )
