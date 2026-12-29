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
