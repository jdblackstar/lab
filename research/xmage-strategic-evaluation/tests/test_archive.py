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
