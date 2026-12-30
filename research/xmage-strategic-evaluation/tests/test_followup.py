"""Synthetic checks only. No new games or credentials required."""

from itertools import product
import json

import numpy as np
import pytest
from scipy.stats import t

import common
import followup as f
from next_power import pilot_precision, scenario


def test_replication_variance_for_three_seed_schedules(monkeypatch):
    # Unequal columns and a repeated peer to expose omitted cross-covariances.
    rng = np.random.default_rng(821)
    a = rng.binomial(4, [0.42, 0.6], (27, 2)) / 4
    b = np.tile(rng.binomial(4, 0.61, (13, 1)) / 4, (1, 2))
    y = np.tile(rng.binomial(4, 0.69, (13, 1)) / 4, (1, 2))
    plan = pilot_precision(a, b, y)
    assert plan["estimable"]
    assert not pilot_precision(a, b, 0 * y)["estimable"]
    assert (plan["script_blocks"], plan["peer_blocks"]) == (384, 192)
    assert np.isclose(
        plan["shared"]["peer_variance"],
        2 * plan["within_opponent"]["peer_variance"],
    )
    # Estimate each individual input derivative numerically at the future N, M.
    x = np.concatenate([v.mean(0) for v in (a, b, y)])

    def effect(p):
        return np.mean(p[4:] - f.project(p[:2], p[2:4], f.N, f.M))

    d = np.array([(effect(x + h) - effect(x - h)) / 2e-5 for h in np.eye(6) * 1e-5])
    v = np.column_stack((b, y))
    for key, left, right in [
        ("separate", [[0], [1]], [[0], [1], [2], [3]]),
        ("within_opponent", [[0, 1]], [[0, 2], [1, 3]]),
        ("shared", [[0, 1]], [[0, 1, 2, 3]]),
    ]:

        def component(sample, groups, gradient):
            return sum(np.var(sample[:, idx] @ gradient[idx], ddof=1) for idx in groups)

        u, w = component(a, left, d[:2]), component(v, right, d[2:])
        np.testing.assert_allclose(plan[key]["se"] ** 2, u / f.N + w / f.M)
    # At pilot sizes the paired result must equal the actual test standard error.
    monkeypatch.setattr(f, "N", len(a))
    monkeypatch.setattr(f, "M", len(y))
    observed = f.analyze(a, b, y, f.forecast(a, b))
    np.testing.assert_allclose(
        pilot_precision(a, b, y)["shared"]["se"], observed["standard_error"]
    )


def test_design_counts_and_power():
    rng = np.random.default_rng(212)
    null = scenario(rng, f.N, f.M, 0.2, True, 0, reps=3000)
    miss = scenario(rng, f.N, f.M, 0.2, False, -0.1, reps=3000)
    assert (null["games"], null["seat_games"]) == (6144, 9216)
    assert 0.025 < null["rejection"] < 0.08 and null["supported_agreement"] > 0.80
    assert miss["rejection"] > 0.78


def test_power_check_matches_actual_delta_analysis_for_each_synthetic_trial(
    monkeypatch,
):
    from next_power import covariance_check
    from power import joint, INDEX

    n, m, reps = 40, 16, 64
    rng = np.random.default_rng(125)
    observed = covariance_check(rng, n, m, 0.2, -0.1, reps)
    rng = np.random.default_rng(125)
    hist = rng.multinomial(n, joint(0.60, 0.50, 0.2), size=reps)
    index = rng.choice(len(INDEX), (reps, m, 2), p=joint(0.50, 0.50, 0.2))
    # The comparison is the delta decision. Bootstrap intervals play no role.
    monkeypatch.setattr(common, "block_weights", lambda k, *_: np.full((1, k), 1 / k))
    outcomes = []
    for counts, peer in zip(hist, index, strict=True):
        a = np.repeat(INDEX[:, ::-1], counts, axis=0)
        b, y = (v[peer] for v in INDEX.T)
        result = f.analyze(a, b, y, f.forecast(a, b))
        outcomes.append([result["p"] < 0.05, max(map(abs, result["t95"])) < 0.10])
    np.testing.assert_allclose(
        np.mean(outcomes, 0),
        [observed["estimated_reject"], observed["estimated_agree"]],
    )


def test_freeze_and_paired_influence_against_finite_differences():
    rng = np.random.default_rng(342)
    a = rng.binomial(4, [0.5, 0.6], (17, 2)) / 4
    b = rng.binomial(4, [0.4, 0.7], (12, 2)) / 4
    y = np.column_stack((b[:, 0], rng.binomial(4, 0.7, 12) / 4))
    fit = f.forecast(a, b)
    res = f.analyze(a, b, y, fit)
    assert abs(res["peer_changes"][0]) < 1e-12
    with pytest.raises(AssertionError):
        f.analyze(a, b, y, dict(fit, predicted=[0, 0]))

    def plug(a0, b0, y0):
        return np.mean(y0 - f.project(a0, b0, len(a), len(b)))

    a0, b0, y0 = [x.mean(0) for x in [a, b, y]]
    h = 1e-6
    change_a = [(plug(a0 + h * (v - a0), b0, y0) - plug(a0, b0, y0)) / h for v in a]
    change_b = [
        (plug(a0, b0 + h * (x - b0), y0 + h * (z - y0)) - plug(a0, b0, y0)) / h
        for x, z in zip(b, y, strict=True)
    ]
    variance = np.var(change_a, ddof=1) / len(a) + np.var(change_b, ddof=1) / len(b)
    radius = t.ppf(0.975, len(b) - 1) * np.sqrt(variance)
    np.testing.assert_allclose(
        res["t95"], plug(a0, b0, y0) + np.array([-1, 1]) * radius, rtol=1e-5
    )
    flat = np.zeros_like(y)
    assert f.analyze(a, b, flat, fit)["t95"] is None


def test_holdout_gate_and_cap_extremes(monkeypatch, tmp_path):
    monkeypatch.setattr(f, "LOCK", tmp_path / "frozen.json")
    monkeypatch.setattr(common, "OUT", tmp_path)
    monkeypatch.setattr(f, "PRIVATE", tmp_path)
    monkeypatch.setattr(f, "STUDY", tmp_path)
    monkeypatch.setattr(f, "N", 8)
    monkeypatch.setattr(f, "M", 8)
    rng = np.random.default_rng(4)
    data = {}
    for group in (f.ANCHOR, f.BASE, f.TEST):
        y = rng.binomial(1, 0.5, (8, 2, 4))
        ok = np.ones_like(y)
        ok[1, :, 0] = 0
        data[group] = (y.mean(-1), ok, y)
    monkeypatch.setattr(f, "measure", data.__getitem__)
    (tmp_path / f.TEST[0]).mkdir()
    with pytest.raises(FileExistsError):
        f.run_analysis("freeze")
    (tmp_path / f.TEST[0]).rmdir()
    f.run_analysis("freeze")
    with pytest.raises(FileExistsError):
        f.run_analysis("freeze")
    f.run_analysis("score")
    expected = []
    for state in product([0, 1], repeat=6):
        samples = []
        for i, (_, ok, y) in enumerate(data.values()):
            a = y.copy()
            a[ok == 0] = state[2 * i : 2 * i + 2]
            samples.append(a.mean((0, 2)))
        x, b, z = samples
        expected.append((z - f.project(x, b, 8, 8)).mean())
    bounds = json.loads((tmp_path / "change_results.json").read_text())[
        "uncapped_range"
    ]
    np.testing.assert_allclose(bounds, [min(expected), max(expected)])
    result = json.loads((tmp_path / "change_results.json").read_text())
    diff = (data[f.TEST][2] - data[f.BASE][2]).mean((0, 1))
    assert result["deck"]["interaction"]["mean"] == pytest.approx(
        diff[:2].mean() - diff[2:].mean()
    )
    assert [
        int(r["omitted"]) for r in common.csv_rows(tmp_path / "change_deck_loo.csv")
    ] == [*range(15001, 15009), *range(20001, 20009)]
    altered = json.loads(f.LOCK.read_text())
    altered["deck"]["predictions"][0][0][0] += 0.01
    f.LOCK.write_text(json.dumps(altered))
    with pytest.raises(AssertionError):
        f.run_analysis("score")


def test_future_panels_require_their_own_complete_prefix_audit(tmp_path, monkeypatch):
    import integrity
    import localfit
    import prefix_audit

    phase = f.ANCHOR[0]
    monkeypatch.setattr(f, "STUDY", tmp_path)
    root = tmp_path / "data"
    root.mkdir()
    monkeypatch.setattr(prefix_audit, "DATA", root)
    monkeypatch.setattr(integrity, "totals", lambda k: None)
    audit = root / f"{phase}_prefixes.json"
    (root / f"{phase}.csv").write_text(
        "seed,role,forfeit,a_attempts,b_attempts,a_unsent,b_unsent,decisions\n"
        "15001,1,1,5,,1,,90\n"
    )
    with pytest.raises(FileNotFoundError):
        f.measure([phase])
    audit.write_text("[]")
    with pytest.raises(AssertionError, match="Prefix audit"):
        f.measure([phase])
    prefix = dict(
        phase=phase,
        kind="cap",
        seed=15001,
        role=1,
        states=92,
        actions=90,
        prompts=6,
        unanswered=1,
    )
    audit.write_text(json.dumps([prefix]))
    records = np.array([[[dict(score=0, audit=0)]]])
    monkeypatch.setattr(localfit, "games", lambda keys, keep: records)
    assert f.measure([phase])[0].item() == 0
