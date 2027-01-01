"""Check full analysis wiring on independent synthetic games in a throwaway folder."""

import csv
import json

import numpy as np
import pytest
from scipy.special import expit

import bot_results
import botfit
import closure
import evaluate
import panels
import payoffs
import population
from power import cal_sample, log_stats, BLOCK
from transfer import triangle, boundary_sensitivity


def test_balanced_risk_uses_distinct_whole_seeds_and_retains_its_sign():
    rng = np.random.default_rng(12)
    # Shared shocks across pairs, mixed winners and draws within blocks.
    y = rng.choice([0.0, 0.5, 1.0], (9, 5, 4))
    y[::3] = 0
    p = rng.uniform(0.2, 0.8, (5, 4))
    base = np.full_like(p, 0.5)
    out = evaluate.decompose(y, base, p)
    diff = y.mean(-1) - p.mean(-1)
    products = [a * b for i, a in enumerate(diff) for b in diff[:i]]
    np.testing.assert_allclose(out["corrected_edge_mse"], np.mean(products))
    unchanged = evaluate.decompose(y, base, base)
    np.testing.assert_allclose(
        out["balanced_gain"],
        unchanged["corrected_edge_mse"] - out["corrected_edge_mse"],
    )
    np.testing.assert_allclose(
        out["balanced_gain"] + out["role_gain"],
        evaluate.comparison(y, base, p).mean(),
    )
    # A random sample can give a negative unbiased estimate. No clipping.
    x = np.array([[[0.0] * 4], [[1.0] * 4]])
    assert evaluate.decompose(x, base[:1], base[:1])["corrected_edge_mse"] == -0.25


def test_logit_delta_matches_simulation():
    n = 64
    rng = np.random.default_rng(123)
    v = rng.multinomial(n, np.full(5, 0.2))
    averaged = np.repeat(BLOCK, v)
    h, vh, _, _ = log_stats(v[None, :], BLOCK)
    a = np.column_stack([averaged, averaged])
    r = triangle(a, averaged[:, None], ([0], [1]))
    np.testing.assert_allclose(r["log_gap"], h)
    np.testing.assert_allclose(r["se"], np.sqrt(vh))
    assert r["train_se"][0] == 0
    # Independently compare a draw from the D simulator with explicit blocks.
    la, vv, _ = cal_sample(np.random.default_rng(2021), 1, n, 0.7, 0.6, 0.2)
    from power import joint, INDEX

    draw = np.random.default_rng(2021).multinomial(n, joint(0.7, 0.6, 0.2), size=1)
    data = np.repeat(INDEX, draw[0], axis=0)
    result = triangle(data, averaged[:, None], ([0], [1]))
    np.testing.assert_allclose(result["forecast"], expit(la))
    np.testing.assert_allclose(result["train_se"] ** 2, vv)


def test_zero_variation_blocks_do_not_give_discoveries():
    x = np.ones((16, 2))
    y = np.zeros((16, 1))
    res = triangle(x, y, ([0], [1]))
    assert not res["valid"][0] and res["p"][0] == 1
    lo, hi = boundary_sensitivity(x, y, ([0], [1]))
    assert lo[0] == -1 and hi[0] > 0


def simulate_panels(path):
    rng = np.random.default_rng(391)
    for name, start, n, pairs, seat in [
        ("train", 1001, 64, botfit.TRAIN, "player_a"),
        ("test", 2001, 128, botfit.PAIRS, "player_a"),
        ("seats", 2001, 16, botfit.PAIRS, "player_b"),
    ]:
        with (path / (name + ".csv")).open("w") as f:
            writer = csv.writer(f)
            writer.writerow(
                ["left", "right", "seed", "role", "seat", "score", "audit"]
                + [
                    side + "_" + kind
                    for side in ["left", "right"]
                    for kind in ["attacks", "blocks", "casts", "mull"]
                ]
            )
            for i in range(n):
                for a, b in pairs:
                    for r in range(4):
                        writer.writerow(
                            [
                                a,
                                b,
                                start + i,
                                r,
                                seat,
                                int(rng.random() < [0.7, 0.6, 0.4, 0.3][r]),
                                1,
                            ]
                            + [0] * 8
                        )


def test_entire_bot_pipeline_on_mock_games(monkeypatch, tmp_path):
    for mod in [botfit, bot_results, closure, population, evaluate, payoffs]:
        monkeypatch.setattr(mod, "OUT", tmp_path)
    monkeypatch.setattr(panels, "DATA", tmp_path)
    monkeypatch.setattr(population, "PLAN", tmp_path / "population_forecasts.json")
    simulate_panels(tmp_path)
    botfit.main()
    population.freeze()
    bot_results.main()
    check = json.loads((tmp_path / "bot.json").read_text())
    assert (
        check["graph"]["edge_count"] == 21 and check["graph"]["role_rectangles"] == 420
    )
    assert check["primary"]["mean"] > 0.005
    assert check["role"]["rank"] == 26
    assert len((tmp_path / "bot_loo.csv").read_text().splitlines()) == 193
    assert len((tmp_path / "bot_transfer.csv").read_text().splitlines()) == 16


@pytest.mark.parametrize("secondary", [32, 48, 64])
def test_entire_local_pipeline_on_mock_games(monkeypatch, tmp_path, secondary):
    import local_results as lr
    import localfit as lf
    from trace_data import COUNT
    from common import write_csv, csv_rows

    for mod in [lr, lf, evaluate, payoffs]:
        monkeypatch.setattr(mod, "OUT", tmp_path)
    monkeypatch.setattr(panels, "DATA", tmp_path)
    for k in lf.DIRECT[1:]:
        a, b, start, _, w = lr.PLANS[k]
        monkeypatch.setitem(lr.PLANS, k, (a, b, start, secondary, w))
    rng = np.random.default_rng(8020)
    for key, (a, b, start, n, _) in {
        **lr.PLANS,
        "mirror": (None, None, 5001, 64, 1),
    }.items():
        rows = []
        for seed in range(start, start + n):
            for role in range(4):
                forfeit = bool(a and rng.random() < 0.02)
                row = dict(
                    left=lf.SHORT[a],
                    right=lf.SHORT[b],
                    seed=seed,
                    role=role,
                    seat="player_a",
                    score=int(rng.random() < 0.4 and not forfeit),
                    audit=int(not forfeit),
                    forfeit=int(forfeit),
                    turn=1,
                )
                row.update({side + "_" + k: 0 for side in ["a", "b"] for k in COUNT})
                rows.append(row)
        write_csv(tmp_path / (key + ".csv"), rows)
    lf.main()
    lr.main()
    check = json.loads((tmp_path / "local.json").read_text())
    assert check["graph"]["edge_count"] == 10
    assert check["triangle"]["edge_count"] == 3
    assert check["common_blocks"] == secondary
    assert lf.games(lf.DIRECT).shape == (secondary, 6, 4)
    assert lf.games(["direct41"]).shape == (64, 1, 4)
    assert [int(r["n"]) for r in csv_rows(tmp_path / "local_payoffs.csv")] == [64] + [
        secondary
    ] * 5 + [64] * 4
    assert [
        int(r["test_blocks"]) for r in csv_rows(tmp_path / "local_transfer.csv")
    ] == [64] + [secondary] * 5
    assert all(
        int(r["n"]) == 64 for r in csv_rows(tmp_path / "local_triangle_payoffs.csv")
    )
    for row in csv_rows(tmp_path / "local_transfer.csv"):
        assert (
            float(row["adverse_low"]) - 1e-10
            <= float(row["error"])
            <= float(row["adverse_high"]) + 1e-10
        )
    loo = csv_rows(tmp_path / "local_loo.csv")
    assert len(loo) == 128
    assert sum(bool(r["direct4k"]) for r in loo) == 64 + secondary
    assert all(r["direct41"] for r in loo)


def test_position_information_is_calibrated_and_does_not_leak():
    from difficulty import difficulty, refine

    rng = np.random.default_rng(4812)
    m = rng.binomial(1, 0.5, (64, 4))
    z = difficulty(m)
    np.testing.assert_array_equal(z, 1 - z[:, ::-1])
    y = rng.binomial(1, expit(3 * (z[:, None, :] - 0.5)), (64, 5, 4))
    base = np.array([[0.33, 0.31, 0.75, 0.91], [0.45, 0.49, 0.55, 0.67]])
    pred, beta = refine(y, m, base, m)
    assert beta > 1
    np.testing.assert_allclose(pred.mean(0), base)
    reorder, _ = refine(y, m, base, m[::-1])
    np.testing.assert_allclose(reorder, pred[::-1])


def test_checkpoint_trajectory_handles_retained_incumbents(monkeypatch, tmp_path):
    import opt_results
    import optimize
    from policies import STYLES
    from dataclasses import asdict
    from common import csv_rows

    for mod in [opt_results, payoffs]:
        monkeypatch.setattr(mod, "OUT", tmp_path)
    # Include an exact match against a frozen reference, then carry it forward.
    result = dict(
        styles={"P00": asdict(STYLES["Start"]), "P01": asdict(STYLES["Guard"])},
        timeline=[
            dict(field=f, selected=s, options={"P00": 0.4, "P01": 0.7})
            for f, s in [("start", "P00"), ("keep", "P01"), ("attack", "P01")]
        ],
    )
    pairs, _, alias = optimize.validation(result)
    assert alias["P01"] == "Guard" and ("Guard", "Guard") in pairs
    rng = np.random.default_rng(301)
    probs = np.array(
        [
            0.5 if a == "P00" else 0.85 if b == opt_results.SCRIPT else 0.2
            for a, b in pairs
        ]
    )
    test = rng.binomial(1, probs[None, :, None], (128, len(pairs), 4))
    out = opt_results.analyze(result, test, pairs, alias)
    assert out["primary"]["intersection_union"] < 0.05 and out["primary"]["magnitude"]
    rows = csv_rows(tmp_path / "checkpoint_previous.csv")
    assert (
        len(rows) == 3 and rows[-1]["structural"] == "1" and rows[-1]["score"] == "0.5"
    )
    rows = csv_rows(tmp_path / "trajectory.csv")
    assert rows[-1]["reference"] == rows[1]["reference"]


def test_all_omissions_preserve_the_role_intercept():
    from openings import coefficient

    rng = np.random.default_rng(205)
    x = rng.uniform(size=(12, 4))
    y = np.array([0.12, 0.15, 0.20, 0.37]) + x * 0.4
    weights = (1 - np.eye(len(y))) / (len(y) - 1)
    np.testing.assert_allclose(coefficient(x, y, weights), 0.4)


def test_fixed_menu_uses_disjoint_positions(monkeypatch, tmp_path):
    import selection
    import common

    monkeypatch.setattr(common, "OUT", tmp_path)
    scores = np.zeros((64, 3, 5))
    scores[:32, 1, 0] = 1
    scores[:32, 2, 1:3] = 1
    scores[32:, 2, 3:] = 0.75
    scores[32:, 1, 3:] = 0.25
    selection.compare(scores, ["a", "b", "c"])
    observed = common.csv_rows(tmp_path / "menu_observed.csv")
    assert [r["chosen"] for r in observed] == ["a", "b", "c", "c"]
    assert float(observed[2]["raid_swarm_vs_script"]) == 0.5
    assert len(common.csv_rows(tmp_path / "menu_resampling.csv")) == 12
