"""Test bounded claims and packing of the fresh, overlapping samples."""

import json
import math
import numpy as np
import pytest

import rematch


@pytest.mark.parametrize("name", ["script", "peers"])
def test_launch_contract_has_policy_for_each_player(monkeypatch, name):
    import sys
    import arena
    from policies import SCRIPT, STYLES

    captured = []
    monkeypatch.setattr(arena, "run", lambda *x: captured.append(x))
    monkeypatch.setattr(sys, "argv", ["rematch.py", name, "--workers", "4"])
    rematch.main()
    ((stage, start, blocks, pairs, seat, policies, workers),) = captured
    assert (stage, seat, workers) == ("rematch_" + name, "player_a", 4)
    assert (start, blocks) == ((9001, 256) if name == "script" else (9129, 128))
    assert all((b == SCRIPT) == (name == "script") for _, b in pairs)
    for policy in {p for pair in pairs for p in pair}:
        assert policies[policy] == (None if policy == SCRIPT else STYLES[policy])


def test_full_fit_forecasts_reproduce_and_schedules_disjoint():
    d = rematch.forecast()
    assert json.loads(rematch.LOCK.read_text()) == d
    expected = {(tuple(p), s) for p in d["pairs"] for s in range(9001, 9257)}
    for start, n, fixtures in d["panels"].values():
        for p in fixtures:
            for s in range(start, start + n):
                expected.remove((tuple(p), s))
    assert not expected
    assert len(d["predictions"]["dense"]) == 21
    assert d["ratings"]["dense"]["scripted_v1"] == 0
    for i, (a, b) in enumerate(d["pairs"]):
        if b == "scripted_v1":
            assert (
                abs(d["predictions"]["star"][i] - d["predictions"]["frequency"][i])
                < 1e-7
            )


def test_cell_assembly_once_per_fixture(monkeypatch):
    import panels

    plan = rematch.forecast()

    def generated(key, start, n, pairs):
        return np.stack(
            [
                np.broadcast_to(
                    (np.arange(start, start + n) - 9001)[:, None] / 256, (n, 4)
                )
                + plan["pairs"].index(list(pair))
                for pair in pairs
            ],
            axis=1,
        )

    monkeypatch.setattr(panels, "panel", generated)
    table = rematch.sample(plan)
    assert table.shape == (256, 21)
    np.testing.assert_array_equal(table, np.arange(256)[:, None] / 256 + np.arange(21))
    plan["panels"]["rematch_peers"][0] -= 1
    with pytest.raises(AssertionError):
        rematch.sample(plan)


def test_inversion_at_boundaries_and_exact_size_on_bernoulli_grid():
    t = np.array([0.0, 0.0, -0.5, 0.5])
    x = np.tile([0.0, 1.0, 0.0, 1.0], (32, 1))
    p = rematch.low_null(x, t)
    assert p[0] == 1 and p[1] == 0 and p[2] == 0
    assert p[3] == pytest.approx(
        1 / np.mean((1 + np.array([0.25, 0.50, 0.75, 0.9])) ** 32)
    )
    lo = rematch.lower(x)
    assert lo[0] == lo[2] == 0 and lo[1] == lo[3] > 0.5
    assert rematch.low_null(x, lo)[1] == pytest.approx(0.025)
    n = 36
    # Average over all possible counts, without Monte Carlo uncertainty.
    y = (np.arange(n)[:, None] < np.arange(n + 1)).astype(float)
    lower = rematch.lower(y)
    for mu in np.arange(1, 100) / 100:
        odds = rematch.low_null(y, mu)
        probability = np.array(
            [math.comb(n, k) * mu**k * (1 - mu) ** (n - k) for k in range(n + 1)]
        )
        assert probability[odds < 0.05].sum() <= 0.05
        np.testing.assert_array_equal(lower > mu, odds < 0.025)


def test_order_direction_omissions_and_intersection_union():
    x = np.full((256, 3), [0.75, 0.125, 0.75])
    pairs = [("a", "b"), ("c", "a"), ("b", "c")]
    forecasts = dict(dense=[0.75, 0.125, 0.75])

    def analyze():
        return rematch.check("artificial", x, 1, pairs, ["a", "b", "c"], forecasts)

    s, rows, omits = analyze()
    assert s["order_p"] < 0.001 and s["agreement_p"] < 0.001
    assert s["worst_backward"] == 0.25 and s["inside"] == 3
    assert len(omits) == len(x)
    x[:128, 2] = 0.25
    x[1, 0] = 0
    s, rows, omits = analyze()
    assert s["agreement_p"] == 1 and s["inside"] == 2
    assert s["worst_backward"] == 0.5
    for i, r in enumerate(omits):
        v = np.delete(x, i, axis=0).mean(0)
        assert r["worst_dense"] == pytest.approx(abs(v - forecasts["dense"]).max())
        assert r["worst_backward"] == pytest.approx(1 - v[2])
    x[:, 1] = 0.75
    assert analyze()[0]["order_p"] == 1


def test_worked_example_uses_actual_seed_distribution():
    from botfit import PAIRS, panel
    from common import HERE

    text = (HERE / "TEACH_ME.md").read_text()
    y = panel("test", 2001, 128, PAIRS)[:, PAIRS.index(("Guard", "Swarm"))]
    counts = np.bincount(y.sum(1).astype(int))
    assert "| Number of shuffles | " + " | ".join(map(str, counts)) + " |" in text
    assert f"{np.prod(0.5 + 0.5 * y.mean(1) / 0.45):,.1f}" in text


def test_loss_contrasts_and_order_from_every_game():
    from common import DATA, OUT, csv_rows

    forecasts = json.loads(rematch.LOCK.read_text())
    table = json.loads((OUT / "rematch.json").read_text())
    s = table["heuristic"]
    pairs = [tuple(p) for p in forecasts["pairs"]]
    y = np.full((256, 21, 4), np.nan)
    for key in ("confirm_a", "split", "rematch_script", "rematch_peers"):
        for r in csv_rows(DATA / (key + ".csv")):
            i = (
                int(r["seed"]) - 9001,
                pairs.index((r["left"], r["right"])),
                int(r["role"]),
            )
            assert np.isnan(y[i]) and int(r["audit"]) == 1
            y[i] = float(r["score"])
    assert np.isfinite(y).all() and y.size == 21504 and np.isin(y, [0, 1]).all()
    for tag, values in forecasts["predictions"].items():
        p = np.asarray(values)[:, None]
        fit = s["fits"][tag]
        assert np.mean((p - y) ** 2) == pytest.approx(fit["brier"])
        assert -np.log(np.where(y, p, 1 - p)).mean() == pytest.approx(fit["log_loss"])
        assert abs(p[:, 0] - y.mean((0, 2))).max() == pytest.approx(fit["worst"])
    order = forecasts["bots"]
    p = []
    for k, (a, b) in enumerate(pairs):
        z = y[:, k].mean(-1)
        if order.index(a) > order.index(b):
            z = 1 - z
        mix = (
            sum(
                math.prod(1 - w + w * t / 0.45 for t in z)
                for w in [0.25, 0.5, 0.75, 0.90]
            )
            / 4
        )
        p.append(min(1, 1 / mix))
    assert max(p) == pytest.approx(s["order_p"], rel=1e-10)
    assert table["holm"]["bot_order"] == pytest.approx(3 * max(p))
