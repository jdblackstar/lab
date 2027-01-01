"""Synthetic seat swaps and replication controls without any model calls."""

from datetime import timedelta
import json
import sys

import numpy as np
import pytest
from scipy.special import expit, logit

import orientation as study
from common import csv_rows


def test_previous_forecasts_and_symmetric_competitors():
    frozen = json.loads(study.LOCK.read_text())
    assert frozen == json.loads(
        json.dumps(study.forecast(), default=lambda x: x.tolist())
    )
    logits = logit(frozen["star"])
    y = np.array(frozen["first_seat_observed"])
    assert np.all(y < np.array(frozen["star"]))
    assert abs((expit(logits + frozen["intercept"]) - y).sum()) < 1e-9
    assert abs(logits @ (expit(frozen["slope"] * logits) - y)) < 1e-9
    for name, (a, b) in frozen["predictions"].items():
        if name == "seat":
            np.testing.assert_allclose(logit(a) - logit(b), 2 * frozen["intercept"])
        else:
            assert a == b


def test_time_and_storage_caps_and_minimum_full_repeat():
    unit = 160 * 8 * 2**20
    reserve = 20 * 2**30

    # 330 seconds per two-opponent block.
    def blocks(b, free=500):
        return study.capacity(32, b * 330, reserve + free * unit, [4400, 5200])

    assert blocks(7) == (0, 0) and blocks(8) == (8, 0)
    assert blocks(31) == (28, 0) and blocks(47) == (32, 0)
    assert blocks(48) == (32, 8) and blocks(96) == (32, 32)
    assert blocks(128, free=52) == (32, 8) and blocks(128, free=24) == (24, 0)
    assert (
        study.seconds(study.DEADLINE, study.DEADLINE + timedelta(days=1))
        == 12 * 3600 - 2700
    )


def test_paired_gap_and_cap_extremes():
    rng = np.random.default_rng(724)
    a, b = rng.binomial(1, 0.5, (2, 24, 2, 4))
    fit = json.loads(study.LOCK.read_text())
    u, v = np.zeros_like(a), np.zeros_like(b)
    u[0, 0, 1] = 1
    v[0, 1, 2] = 1
    result = study.evaluate(a, b, u, v, fit)
    assert result["A_minus_B"]["mean"] == pytest.approx((a - b).mean())
    assert result["minus_seat_prediction"]["mean"] == pytest.approx(
        (a - b).mean() - fit["seat_difference"]
    )
    assert abs(np.diff(result["adverse"])[0] - 2 / a.size) < 1e-12
    for key, q in fit["predictions"].items():
        brier = np.mean((np.stack([a, b], 1) - np.asarray(q)[..., None]) ** 2)
        assert result["forecasts"][key]["brier_log"][0] == pytest.approx(brier)
    assert study.evaluate(a, a, u, v, fit)["decision"] == "inconclusive"
    assert study.evaluate(a * 0, b, u, v, fit)["decision"] == "major"
    # Identical shuffles yield no disagreement on paired observations.
    rows, report = study.repeated(a, a, a, a)
    assert all(row["estimate"] == 0 for row in rows)
    assert report["cross"] == 0 and report["cross_distinct_shuffles"] > 0.3


def test_signed_repeat_differences_use_both_endpoints_even_if_positive():
    from payoffs import bounded

    a, b, c, d = np.random.default_rng(441).binomial(1, 0.5, (4, 40, 2, 4))
    for arms in [(a, b, c, d), (a, a * 0, np.ones_like(c), d)]:
        rows, _ = study.repeated(*arms)
        record = {r["statistic"]: r for r in rows}
        x, y, z, q = arms
        for key, difference in [
            ("first_gap", x - y),
            ("repeat_gap", z - q),
            ("repeat_change", (z + q - x - y) / 2),
        ]:
            r = record[key]
            assert r["estimate"] == pytest.approx(difference.mean())
            values = difference.mean((1, 2))
            np.testing.assert_allclose(
                [r["bounded_lo"], r["bounded_hi"]],
                2 * np.array(bounded((values + 1) / 2)) - 1,
            )


def test_reversed_orientation_repeats_and_omissions(monkeypatch, tmp_path):
    import model_choice
    import integrity

    frozen = study.LOCK
    monkeypatch.setattr(study, "CLOCK", tmp_path / "clock.json")
    monkeypatch.setattr(study.change, "CLOCK", tmp_path / "change.json")
    monkeypatch.setattr(study.change, "register", lambda: True)
    monkeypatch.setattr(study, "PLANS", study.PLANS.copy())
    monkeypatch.setattr(study, "DATA", tmp_path)
    monkeypatch.setattr(study, "OUT", tmp_path)
    monkeypatch.setattr(integrity, "totals", lambda _: None)
    study.change.CLOCK.write_text(json.dumps(dict(blocks=16, times=[4400, 5200])))
    study.CLOCK.write_text(
        json.dumps(
            dict(
                at=(study.DEADLINE - timedelta(seconds=2700 + 330 * 32)).isoformat(),
                deadline=study.DEADLINE.isoformat(),
                usable=330 * 32,
                free=10**12,
                blocks=16,
                repeats=8,
            )
        )
    )
    assert study.register() == [
        "seatBK",
        "seatBP",
        "seatB2P",
        "seatB2K",
        "seatA2P",
        "seatA2K",
    ]
    assert study.PLANS["seatBP"] == (study.PHI, study.Q4, 12001, 16, 4)
    assert study.PLANS["seatA2K"] == (study.Q4, study.KEEP, 12001, 8, 4)
    z = np.random.default_rng(903).binomial(1, 0.4, (16, 2, 4))

    def sample(group):
        y = z[: 16 if group in (study.change.BASE, study.GROUPS[0]) else 8]
        if group in study.GROUPS[:2]:
            y = 1 - y[..., ::-1]
        return y, np.zeros_like(y)

    monkeypatch.setattr(model_choice, "raw", sample)
    (tmp_path / "seatBK_interrupted.csv").write_text("seed\n12012\n")
    study.results()
    report = json.loads((tmp_path / "seat_results.json").read_text())
    assert report["decision"] == "inconclusive" and report["A_minus_B"]["mean"] == 0
    assert report["repeats"]["cross"] == 0 and report["omit_retries"]["blocks"] == 15
    assert len(csv_rows(tmp_path / "seat_loo.csv")) == 16
    # Refuse to re-fit seat hypotheses after a single baseline file appears.
    monkeypatch.setattr(study, "LOCK", tmp_path / frozen.name)
    (tmp_path / "targetBaseP.csv").touch()
    monkeypatch.setattr(sys, "argv", ["orientation.py", "freeze"])
    with pytest.raises(FileExistsError):
        study.main()
