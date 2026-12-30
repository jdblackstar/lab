"""Check deck orientation, calibration totals, fixed losses and cap sensitivity."""

from itertools import product
import json

import numpy as np
import pytest
from scipy.special import expit, logit

import opening_shift as study


def test_matching_anchors_and_frozen_forecast():
    a, m = study.calibration()
    n = len(a)
    f = study.forecast(a.mean(0), m.mean(0), n)
    np.testing.assert_array_equal(f, json.loads(study.LOCK.read_text())["predictions"])
    # Direct odds arithmetic from the observed four role sums.
    original = np.array([5.5, 9.5]) / 129
    changed = np.array([65.5, 37.5]) / 129
    opposing = np.array([13.5, 28.5]) / 129
    white = (m[:, :2].sum() + 128 - m[:, 2:].sum() + 0.5) / 257
    implied = logit(f) + logit(opposing) + logit([white, 1 - white])
    np.testing.assert_allclose(expit(implied[1]), changed)
    np.testing.assert_allclose(expit(implied).mean(1), changed.mean())
    changes = implied[0] - logit(original)
    assert changes[0] == pytest.approx(changes[1])
    # A controller with identical rates implies the same forecast either way.
    equal = a.mean(0)
    equal[study.NAMES.index("Q1K")] = equal[study.NAMES.index("Q1")]
    common, two = study.forecast(equal, m.mean(0), n)
    np.testing.assert_allclose(common, two)


def test_actual_shared_q4_games_and_cap_bounds():
    raw = study.raw(["direct41", "direct4k"])
    x, stops = study.views(["direct41", "direct4k"])
    assert raw[0].shape == (48, 2, 4)
    np.testing.assert_array_equal(x.sum((0, 2)), [21, 97])
    np.testing.assert_array_equal(stops.sum((0, 2)), [7, 8])
    np.testing.assert_array_equal((x * stops).sum((0, 2)), [7, 8])
    games = study.by_deck(x).mean(0)
    np.testing.assert_allclose(games * 96, [[10, 11], [65, 32]])
    lo = x * (1 - stops)
    hi = lo + stops
    assert (lo[:, 1] - hi[:, 0]).mean() == pytest.approx(68 / 192)
    assert (hi[:, 1] - lo[:, 0]).mean() == pytest.approx(83 / 192)


def test_seat_b_and_adverse_bounds_by_enumerating_every_stop(monkeypatch):
    rng = np.random.default_rng(543)
    y = rng.binomial(1, 0.5, (7, 2, 4))
    caps = np.zeros_like(y)
    caps[1, :, ::2] = 1
    caps[3, 1, 1:3] = 1
    monkeypatch.setattr(study, "raw", lambda _: (y, caps))
    x, stops = study.views(["alpha", "beta"])
    np.testing.assert_array_equal(x, 1 - y[:, :, [3, 2, 1, 0]])
    np.testing.assert_array_equal(stops, caps[:, :, [3, 2, 1, 0]])
    q = np.array([[0.73, 0.83], [0.85, 0.69]])
    expected = []
    for outcomes in product(range(2), repeat=stops.sum()):
        z = x.copy()
        z[stops.astype(bool)] = outcomes
        d = z[:, 1] - z[:, 0]
        brier = ((z[:, 1, None, :] - np.repeat(q, 2, axis=1)) ** 2).mean((0, 2))
        expected.append([d[:, :2].mean() - d[:, 2:].mean(), brier[0] - brier[1]])
    all_scores = np.array(expected)
    np.testing.assert_allclose(
        study.adverse(x, stops, q), [all_scores.min(0), all_scores.max(0)]
    )


def test_batch_omissions_and_lock_without_direct_data(tmp_path, monkeypatch):
    rng = np.random.default_rng(345)
    a = rng.binomial(1, 0.5, (22, 4, 4))
    m = rng.binomial(1, 0.5, (22, 4))
    monkeypatch.setattr(study, "LOCK", tmp_path / "lock.json")
    monkeypatch.setattr(study, "calibration", lambda: (a, m))
    monkeypatch.setattr(study, "raw", lambda *_: pytest.fail("Looked at direct games"))
    study.main("freeze")
    with pytest.raises(FileExistsError):
        study.main("freeze")
    q = np.array(json.loads(study.LOCK.read_text())["predictions"])
    x = rng.binomial(1, 0.5, (34, 2, 4))
    report = study.test_heldout(a, m, q, x, np.zeros_like(x))
    np.testing.assert_allclose(report["mean"][1], -np.diff(report["brier"])[0])
    values = [
        study.endpoints(study.by_deck(np.delete(x, i, axis=0)).mean(0), q)
        for i in range(len(x))
    ]
    np.testing.assert_allclose(report["leave_one"], np.quantile(values, [0, 1], axis=0))
