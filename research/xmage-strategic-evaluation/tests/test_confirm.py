"""Exercise the locked choices and the conjunction across actual seats."""

import numpy as np

from botfit import PAIRS, HELD, POOL, SCRIPT
from confirm import oriented, choose, audit


def scenario():
    a, b, c, d = POOL[:4]
    x = np.full((2, len(PAIRS), 4), 0.5)
    for pair, score in {
        (a, b): 0.125,
        (a, c): 0.875,
        (b, c): 0.125,
        (a, d): 0.125,
        (b, d): 0.875,
    }.items():
        x[:, PAIRS.index(pair)] = score
    spec = choose(x, {p: 0.9 if p == (a, b) else 0.5 for p in HELD})
    return spec, x


def test_choose_known_extrema():
    spec, _ = scenario()
    a, b, c, d = POOL[:4]
    assert spec["star"]["pair"] == [a, b] and spec["star"]["sign"] == -1
    assert spec["reversal"] == dict(
        players=[a, b], references=[c, d], gaps=[0.75, 0.75]
    )
    assert spec["cycle"] == dict(players=[a, c, b], margins=[0.375] * 3)
    assert len(spec["fixtures"]) == 7
    assert [a, SCRIPT] in spec["fixtures"]
    assert [b, SCRIPT] in spec["fixtures"]


def test_seats_and_roles_both_reverse():
    a, b = POOL[:2]
    x = np.array([[[0, 0, 1, 0]]])
    y = np.array([[[0, 1, 1, 1]]])
    games = oriented(x, y, [(a, b)])
    np.testing.assert_array_equal(games[b, a], [[[0, 0, 0, 1], [1, 0, 1, 1]]])


def test_strong_synthetic_reversal_but_one_bad_seat_vetoes():
    spec, x = scenario()
    rng = np.random.default_rng(21321)
    data = rng.binomial(1, x[0], size=(2, 100, len(PAIRS), 4))
    good = audit(spec, oriented(*data, PAIRS))
    assert all(good["supported"])
    data[1, :, 0] = 1 - data[1, :, 0]
    mixed = audit(spec, oriented(*data, PAIRS))
    assert list(mixed["supported"]) == [False, True, False]
    assert mixed["p"][0] > 0.95 and mixed["p"][2] > 0.95


def test_matched_spokes_cancel_in_delta_method():
    spec, x = scenario()
    rng = np.random.default_rng(8312)
    data = rng.binomial(1, x[0], size=(2, 64, len(PAIRS), 4))
    a, b = POOL[:2]
    data[:, :, PAIRS.index((a, SCRIPT))] = data[:, :, PAIRS.index((b, SCRIPT))]
    report = audit(spec, oriented(*data, PAIRS))
    from transfer import log_estimate

    direct = data[:, :, 0, :].mean(-1).T
    influence = log_estimate(direct)[1]
    np.testing.assert_allclose(report["closure"]["se"], influence.std(0, ddof=1) / 8)
    np.testing.assert_allclose(report["closure"]["refitted"], 0.5)


def test_constant_samples_cannot_resolve():
    spec, x = scenario()
    outcome = audit(spec, oriented(x, x, PAIRS))
    np.testing.assert_array_equal(outcome["p"], [1.0, 1.0, 1.0])


def test_confirmation_matches_observed_rows_and_mirrored_seats():
    import json
    from common import DATA, OUT, csv_rows

    def observed(s):
        rows = csv_rows(DATA / f"confirm_{s}.csv")
        assert all(row.pop("seat") == "player_" + s for row in rows)
        return {tuple(r[k] for k in ("left", "right", "role", "seed")): r for r in rows}

    records = observed("a")
    assert len(records) == 8192 and records == observed("b")

    def wins(i, j):
        z = [
            float(v["score"]) for (a, b, _, _), v in records.items() if (a, b) == (i, j)
        ]
        assert len(z) == 1024
        return sum(z)

    assert wins("Trade", SCRIPT) == 820 and wins("Swarm", SCRIPT) == 621
    inferred = (820.5 * 403.5) / (820.5 * 403.5 + 204.5 * 621.5)
    assert wins("Trade", "Swarm") == 571
    out = json.loads((OUT / "confirm.json").read_text())
    np.testing.assert_allclose(out["closure"]["refitted"], inferred)
    race = wins("Race", "Swarm")
    guard = wins("Guard", "Swarm")
    assert (race, guard) == (549, 512)
    raw = [
        1024 * inferred - 571,
        race - guard,
        1024 - wins("Raid", "Guard") - wins("Race", "Raid"),
        race - 512,
        512 - guard,
        512 - wins("Race", "Guard"),
    ]
    np.testing.assert_allclose(
        [r["average"] for r in out["components"]], np.array(raw) / 1024
    )
    assert out["holm"][1] < 0.05 and (race - guard) / 1024 < 0.05
    assert out["supported"] == [True, False, False]
    bound = out["betting"]
    assert bound["seat"] == "A"
    assert bound["frozen"][1] < -0.10 < bound["refit"][1] < 0
    # Check the roots of the inverted tests against an independent product.
    for i, (a, b) in enumerate(bound["order"]):
        z = np.zeros(256)
        for (left, right, _, seed), r in records.items():
            if (a, b) == (left, right):
                z[int(seed) - 9001] += float(r["score"]) / 4
        for x, mu in [(z, bound["low"][i]), (1 - z, 1 - bound["high"][i])]:
            e = np.mean(
                [np.prod(1 - eta + eta * x / mu) for eta in [0.25, 0.5, 0.75, 0.9]]
            )
            assert np.isclose(e, 6 / 0.05)


def test_opponent_mix_uses_same_seeds_for_both_references():
    from common import OUT, csv_rows
    from scipy.stats import f

    rows = csv_rows(OUT / "opponent_mix.csv")
    assert len(rows) == 101
    for i, r in enumerate(rows):
        w = i / 100
        assert np.isclose(float(r["weight"]), w)
        assert np.isclose(float(r["gap"]), (37 * w - 117 * (1 - w)) / 1024)
    assert [
        i for i, r in enumerate(rows) if float(r["low"]) <= 0 <= float(r["high"])
    ] == list(range(57, 100))
    # Compare against projection using the explicit covariance matrix.
    from common import DATA

    games = csv_rows(DATA / "confirm_a.csv")
    wins = {
        (r["left"], r["right"], int(r["seed"]), int(r["role"])): float(r["score"])
        for r in games
    }
    errors = np.array(
        [
            [
                np.mean(
                    [
                        wins["Race", "Swarm", s, r] - wins["Guard", "Swarm", s, r]
                        for r in range(4)
                    ]
                ),
                np.mean(
                    [
                        wins["Race", "Raid", s, r] + wins["Raid", "Guard", s, r] - 1
                        for r in range(4)
                    ]
                ),
            ]
            for s in range(9001, 9257)
        ]
    )
    v = np.cov(errors.T) / 256
    for row in rows:
        x = float(row["weight"])
        u = np.array([x, 1 - x])
        radius = np.sqrt((2 * 255 / 254) * f.ppf(0.95, 2, 254) * (u @ v @ u))
        assert np.isclose(radius, float(row["high"]) - float(row["gap"]))
