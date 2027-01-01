import numpy as np
from allocation import estimates, acquisition, odds
from common import star
from localfit import INDEX, PAIRS, NAMES


def test_one_anchor_exact_and_pooled_coherent():
    a = np.array([0.67, 0.35, 0.6, 0.99])
    b = a / (1.8 * (1 - a) + a)
    assert np.isclose(odds(a, b), 1.8 / 2.8)
    data = np.tile(a, (5, 1))
    direct = np.tile(np.arange(6) * 0.125, (5, 1))
    out = estimates(data, direct, 6)
    np.testing.assert_allclose(out["script"][1], star(a, 120)[tuple(INDEX)])
    np.testing.assert_allclose(out["direct_seen"][2], (direct[0] * 120 + 0.5) / 121)


def test_held_target_never_enters_pooled_prediction():
    rng = np.random.default_rng(18)
    a = rng.random((10, 5, 4))
    d = rng.random((10, 5, 6))
    base = estimates(a, d, 6)
    for k in range(6):
        alt = d.copy()
        alt[..., k] = 1.0 - alt[..., k]
        p = estimates(a, alt, 6)
        for name in base:
            if name != "direct_seen":
                np.testing.assert_array_equal(p[name][..., k], base[name][..., k])
            else:
                assert not np.allclose(p[name][..., k], base[name][..., k])


def test_cost_schedule_and_manual_forecasts():
    a = np.full((5, 4), 4.0)
    d = np.full((5, 6), 8.0)
    budget = estimates(a, d, 6, cost=True)
    for k, v in budget.items():
        np.testing.assert_allclose(v, {"pooled_5x": 1200, "coin": 0}.get(k, 240))
    a = np.linspace(0.2, 0.9, 20).reshape((5, 4))
    d = np.linspace(0.3, 0.8, 30).reshape((5, 6))
    p = estimates(a, d, 6)
    for i, pair in enumerate(PAIRS):
        for k in range(5):
            ref = [z for z in NAMES if z not in pair]
            values = []
            for target in pair:
                scores = [a[k, NAMES.index(target)]]
                for j, z in enumerate(ref):
                    s = (k + j + 1) % 5
                    if (target, z) in PAIRS:
                        scores.append(d[s, PAIRS.index((target, z))])
                    else:
                        scores.append(1 - d[s, PAIRS.index((z, target))])
                values.append((24 * np.array(scores) + 0.5) / 25)
            assert np.isclose(p["pooled"][k, i], odds(*values))


def test_train_test_disjoint_and_joint_intervals():
    rng = np.random.default_rng(97)
    a = rng.binomial(4, 0.4, (64, 4)) / 4
    d = rng.binomial(4, 0.5, (64, 6)) / 4
    for n, f in [(32, 15), (48, 20), (64, 30)]:
        rows, by_edge = acquisition(a, d[:n], 100)
        assert rows[0]["fit_blocks"] == f
        assert rows[0]["test_blocks"] == n - f
        assert rows[0]["brier_joint_hi"] == 0
        assert rows[4]["brier"] == 0.25
        other = d[:n].copy()
        other[f:] = 0.25
        _, new = acquisition(a, other, 100)
        assert [r["prediction"] for r in by_edge] == [r["prediction"] for r in new]
