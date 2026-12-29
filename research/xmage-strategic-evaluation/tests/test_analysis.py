"""Check full analysis wiring on independent synthetic games in a throwaway folder."""

import csv
import json

import numpy as np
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
