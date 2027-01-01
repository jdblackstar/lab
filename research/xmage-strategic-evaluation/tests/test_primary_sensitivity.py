from itertools import product
import numpy as np
import pytest
from scipy.special import expit

from common import skill
from primary_sensitivity import estimates


def empirical(x):
    idx = list(product(range(len(x)), repeat=len(x)))
    return x[np.array(idx)].mean(1) / 4


@pytest.mark.parametrize("half", [0, 0.5])
def test_joint_distribution_and_all_omissions_by_exhaustive_resampling(half):
    anchor = np.array([[1 + half, 0], [2, 1], [3, 3], [2, 1]])
    direct = np.array([1 + half, 3, 3])
    rows = list(estimates(anchor, direct))
    assert len(rows) == 10
    for r in rows:
        a, d = anchor, direct
        if r["panel"] == "calibration":
            a = np.delete(a, r["omitted"] - 5001, axis=0)
        if r["panel"] == "test":
            d = np.delete(d, r["omitted"] - 6001)

        def predict(x):
            first, second = np.moveaxis(skill(x, 4 * len(a), r["prior"]), -1, 0)
            return expit(first - second)

        draws = empirical(d)[:, None] - predict(empirical(a))[None, :]
        low, high = np.quantile(draws, [0.025, 0.975], method="inverted_cdf")
        np.testing.assert_allclose(
            [r["low"], r["high"]], [low, high], atol=1e-12, rtol=0
        )
        assert r["observed"] == d.mean() / 4
        assert r["error"] == pytest.approx(d.mean() / 4 - predict(a.mean(0) / 4))


def test_constant_block_and_one_variable_arm():
    fit = list(estimates(np.zeros((3, 2)), np.full(3, 2)))[0]
    assert fit["forecast"] == fit["observed"] == 0.5
    assert fit["low"] == pytest.approx(0, abs=1e-12) and fit["high"] == pytest.approx(
        0, abs=1e-12
    )
    assert list(estimates(np.array([[1, 0], [0, 0]]), np.ones(2)))[0]["low"] < 0


def test_actual_sensitivity_and_primary_match_from_games():
    from common import DATA, OUT, csv_rows

    rows = csv_rows(DATA / "direct41.csv")
    assert len(rows) == 256
    assert sum(int(r["forfeit"]) for r in rows) == 8
    assert all(
        r["a_stop"] == "max_input_tokens" and int(r["a_longest_repeat"]) >= 6
        for r in rows
        if int(r["forfeit"])
    )
    assert {int(r["b_mulligans"]) for r in rows} == {7}
    by_role = np.array(
        [sum(float(r["score"]) for r in rows if int(r["role"]) == i) for i in range(4)]
    )
    np.testing.assert_array_equal(by_role, [58, 58, 57, 58])
    sample = csv_rows(OUT / "primary_sensitivity.csv")
    first = sample[0]
    assert len(sample) == 131
    assert [r["omitted"] for r in sample if r["inside"] == "0"] == ["5012", "5051"]
    assert float(first["low"]) == pytest.approx(-0.09411427)
    assert float(first["high"]) == pytest.approx(0.02579491)
    totals = [
        sum(float(r["score"]) for r in csv_rows(DATA / (name + ".csv")))
        for name in ("cal4", "cal1")
    ]
    assert totals == [120, 14]
    brier = float(csv_rows(OUT / "primary_metrics.csv")[0]["brier"])
    for r in sample:
        q = []
        for k, phase in enumerate(("cal4", "cal1")):
            obs = [
                float(c["score"])
                for c in csv_rows(DATA / (phase + ".csv"))
                if c["seed"] != r["omitted"]
            ]
            q.append(
                (sum(obs) + float(r["prior"]) / 2)
                / (len(obs) - sum(obs) + float(r["prior"]) / 2)
            )
        pred = q[0] / sum(q)
        y = np.array([float(c["score"]) for c in rows if c["seed"] != r["omitted"]])
        assert float(r["error"]) == pytest.approx(y.mean() - pred)
        if r is first:
            assert brier == pytest.approx(np.mean((y - pred) ** 2))
