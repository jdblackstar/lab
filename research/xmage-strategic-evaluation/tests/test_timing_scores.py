"""Pre-collection checks of action prediction and paired timing effects."""

import json

import numpy as np
import pytest

import control_batch
from common import block_weights, csv_rows
from timing_games import plan
import timing_scores as study


def test_previous_games_are_reused_verbatim():
    baseline = study.existing()
    for name, n, k in [("Raid", 632, 3), ("Q4", 859, 5)]:
        actual, totals = study.panel(baseline[name], 4)
        assert totals["games"] == 2048 and totals["points"] == n
        assert totals["stalls"] == totals["unknown"] == k
        assert not totals["caps"]
        assert (
            actual[:, :, 0].mean() == n / 2048
            and actual[:, :, 1].mean() == (n + k) / 2048
        )


def test_held_actions_stay_constant_with_a_different_answer_rule(monkeypatch):
    cast = ("cast", "pass")
    other = ("attack", "pass")
    prior = {(0, cast): {0: 2, 1: 8}, (0, other): {0: 4}}
    held = {(0, cast): {0: 3, 1: 7}, (0, other): {0: 3}}
    data = {
        "fit": {(0, cast): {1: 8}, (1, cast): {0: 2}},
        "test": {(0, cast): {1: 7}, (1, cast): {0: 3}},
    }
    monkeypatch.setattr(study, "original", lambda a, p: prior if p == "fit" else held)
    monkeypatch.setattr(study, "csv_rows", lambda _: [])
    monkeypatch.setattr(study, "verify", lambda a, r: data)
    logs, stats = study.decisions("Q4")
    assert [r["rate"] for r in logs] == [0, 1, 0, 1]
    assert [r["calls"] for r in stats] == [10, 10, 13, 13]
    assert [r["mode"] for r in stats] == pytest.approx([0.7, 1, 10 / 13, 1])
    assert [r["draw"] for r in stats] == pytest.approx([0.62, 1, 9.2 / 13, 1])


def test_complete_and_partial_coverage_of_all_timing_arms(monkeypatch):
    monkeypatch.setattr(
        study, "block_weights", lambda n, draws, seed: block_weights(n, 500, seed)
    )
    now, baseline = [], {"Raid": [], "Q4": []}
    for name, rival, s, k, d in plan():
        a, arm = name.split(".")
        r = dict(
            left=name,
            right=rival,
            seed=s,
            role=k,
            draw=d,
            stop="",
            audit=1,
            score=int(arm == "timed" and s % 2 == 0),
            left_casts=k,
        )
        now.append(r)
        if arm != "timed":
            continue
        base = dict(r, left=a, score=0)
        if s == 8101 and d == 0 and k == 1:
            del base["score"]
        if s == 8102 and d == 1 and k == 3:
            base["stop"] = "a"
        baseline[a].append(base)
    totals, results, omissions, test = study.results(now, baseline)
    assert len(totals) == 8 and len(results) == 24 and len(omissions) == 24 * 128
    assert test["decision"] == "increase"
    assert (
        test["complete"] == 127
        and test["low"] == 0.5 - 1 / 2048
        and test["high"] == 0.5
    )
    assert test["complete_mean"] == 64 / 127
    assert test["stop_low"] == 0.5 - 2 / 2048 and test["stop_high"] == 0.5
    assert test["omit_min"] == (63 - 1 / 16) / 127 and test["omit_max"] == 64 / 127
    assert study.decision(dict(test, complete=119)) == "inconclusive"
    assert (
        study.decision(dict(test, high=-0.05, t_high=-0.02, low=-0.08, t_low=-0.10))
        == "decrease"
    )
    assert (
        study.decision(dict(test, t_low=-0.01, t_high=0.01, low=0, high=0)) == "small"
    )
    c = np.zeros((128, 4, 3))
    flat = study.contrast(c, c, block_weights(128, 20))[0]
    assert study.decision(flat) == "inconclusive"


def test_failed_batch_keeps_later_results_and_resumes_only_the_failed_job(
    tmp_path, monkeypatch
):
    from contextlib import nullcontext

    class Inline:
        def map(self, func, jobs):
            return map(func, jobs)

    monkeypatch.setattr(control_batch, "PRIVATE", tmp_path)
    monkeypatch.setattr(
        control_batch, "ProcessPoolExecutor", lambda *a, **kw: nullcontext(Inline())
    )
    path = tmp_path / "trial.csv"

    def fixture(job):
        if job == (2,):
            return job, ("folder", "RuntimeError: startup failed\n")
        return {"id": job[0]}, None

    with pytest.raises(RuntimeError, match="1 technical"):
        control_batch.run(path, [(1,), (2,), (3,)], 1, fixture, None)
    assert [r["id"] for r in csv_rows(path)] == ["1", "3"]
    log = json.loads((tmp_path / "trial_failures.jsonl").read_text())
    assert log["job"] == [2]
    assert not control_batch.run(path, [(2,)], 1, lambda j: ({"id": j[0]}, None), None)
    assert [r["id"] for r in csv_rows(path)] == ["1", "3", "2"]
