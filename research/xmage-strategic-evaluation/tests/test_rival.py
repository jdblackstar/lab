"""Fresh Phi comparison. Keep numerical checks independent of 12000-series outcomes."""

from datetime import timedelta
import json
from itertools import product

import numpy as np
import pytest
from scipy.stats import ttest_1samp

import rival
from common import write_csv


def test_old_decision_and_opposite_indirect_predictions():
    p = json.loads(rival.LOCK.read_text())
    np.testing.assert_allclose(
        p["script"],
        [0.570932, 0.820920, 0.775030],
        atol=0.0000005,
    )
    assert p["old_gap"] == pytest.approx(-11 / 192)
    np.testing.assert_allclose(p["rematch"], (np.array([95, 144, 155]) + 0.5) / 193)
    assert p["phi"] == pytest.approx(1 / (1 + (48.5 / 144.5) * (155.5 / 37.5)))
    assert p == json.loads(json.dumps(rival.forecast(), default=lambda x: x.tolist()))
    assert p["planning"][0]["power5_10"][1] > 0.8


def test_fixed_sample_and_deadline():
    end, free = rival.LATEST, 60 * 2**30
    assert rival.eligible(end, free, 32)
    assert not rival.eligible(end + timedelta(microseconds=1), free, 40)
    assert not rival.eligible(end, free - 1, 40)
    assert not rival.eligible(end, free, 28)


def test_role_rotation_and_truncated_retries(monkeypatch, tmp_path):
    import model_choice
    import integrity

    n = rival.N
    seat = rival.seat
    monkeypatch.setattr(rival, "PLANS", {})
    monkeypatch.setattr(rival, "DATA", tmp_path)
    monkeypatch.setattr(rival, "CLOCK", tmp_path / "rival_time.json")
    monkeypatch.setattr(seat, "CLOCK", tmp_path / "seat_time.json")
    monkeypatch.setattr(seat, "register", lambda: list(seat.GROUPS[0]))
    monkeypatch.setattr(
        rival.shutil, "disk_usage", lambda _: type("A", (), {"free": 2**40})
    )

    class Early(rival.datetime):
        @classmethod
        def now(cls, tz=None):
            return rival.LATEST

    monkeypatch.setattr(rival, "datetime", Early)
    seat.CLOCK.write_text(json.dumps(dict(blocks=40)))
    for k in seat.GROUPS[0]:
        (tmp_path / (k + ".csv")).touch()
    rival.check_time()
    with pytest.raises(FileExistsError):
        rival.check_time()
    assert rival.PLANS["rivalA"] == (rival.KEEP, rival.PHI, 12001, n, 4)
    assert rival.PLANS["rivalB"] == (rival.PHI, rival.KEEP, 12001, n, 4)
    records = {}
    original = np.random.default_rng(4).binomial(1, 0.5, (n + 8, 3, 4))
    flagged = np.zeros_like(original)
    flagged[0, 1, 2] = 1
    for s, group in enumerate([rival.FORWARD, rival.REVERSE]):
        for j, k in enumerate(group):
            m = n if j == 2 else n + 8
            rival.PLANS.setdefault(k, (None, None, 12001, m, 4))
            y, f = original[:m, j], flagged[:m, j]
            if s:
                y, f = 1 - y[:, ::-1], f[:, ::-1]
            records[k] = y[:, None, :], f[:, None, :]
    monkeypatch.setattr(model_choice, "raw", lambda keys: records[keys[0]])
    monkeypatch.setattr(integrity, "totals", lambda _: None)
    write_csv(tmp_path / "rivalB_interrupted.csv", [dict(seed=12031, role=2)])
    write_csv(tmp_path / "seatBP_interrupted.csv", [dict(seed=12039, role=1)])
    y, f, r = rival.sample()
    for i in (0, 1):
        np.testing.assert_array_equal(y[:, :, i], original[:n])
        np.testing.assert_array_equal(f[:, :, i], flagged[:n])
    assert r.sum() == 1 and r[30, 2, 1, 1]


def test_paired_score_losses_uncertain_outcomes_and_each_deletion():
    n = rival.N
    y = np.random.default_rng(5).binomial(1, 0.5, (n, 3, 2, 4))
    u = np.zeros_like(y, bool)
    r = np.zeros_like(y, bool)
    u[0, 1, 1, 2] = u[1, 2, 1, 3] = r[2, 2, 0, 1] = True
    p = json.loads(rival.LOCK.read_text())
    a, loo = rival.analyze(y, u, r, p)
    d = (y[:, 1] - y[:, 2]).mean((1, 2))
    np.testing.assert_allclose(
        a["primary"]["t95"], ttest_1samp(d, 0).confidence_interval()
    )
    assert a["omit_retries"] == pytest.approx(np.delete(d, 2).mean())
    for key, mask in [("adverse", u | r), ("caps_range", u)]:
        gaps = []
        for assignment in product([0, 1], repeat=int(mask.sum())):
            x = y.copy()
            x[mask] = assignment
            gaps.append((x[:, 1] - x[:, 2]).mean())
        np.testing.assert_allclose(a[key], [min(gaps), max(gaps)])
    for key in ("script", "rematch", "phi"):
        for j, q in enumerate(np.atleast_1d(p[key])):
            z = y[:, j]
            np.testing.assert_allclose(
                a["brier_log"][key][j],
                [
                    np.mean((z - q) ** 2),
                    -np.mean(z * np.log(q) + (1 - z) * np.log1p(-q)),
                ],
            )
    for i, row in enumerate(loo):
        z = np.delete(y, i, axis=0)
        x, b, c = z.sum((0, 2, 3))
        m = len(z) * 8
        odds = (b + 0.5) / (m - b + 0.5) / ((c + 0.5) / (m - c + 0.5))
        assert row["gap"] == pytest.approx((b - c) / m)
        assert row["closure"] == pytest.approx(x / m - odds / (1 + odds))
    for value, outcome in [(0, "cost"), (1, "benefit")]:
        y[:, 1] = value
        assert rival.analyze(y, u, r, p)[0]["decision"] == outcome
    y[:, 2] = y[:, 1]
    assert rival.analyze(y, u, r, p)[0]["decision"] == "inconclusive"
