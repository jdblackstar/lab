"""Check targeting mechanics and reconstruct the key post-intervention numbers."""

import json
from collections import Counter

import numpy as np
import pytest
from scipy.stats import ttest_1samp

import aim
from common import DATA, OUT, RNG, block_weights, csv_rows


def test_target_mapping_and_only_same_turn_dispatched_cast(tmp_path):
    (tmp_path / "internal").mkdir()
    actors = [
        dict(name="player_b", playerId="b", battlefield={"x": {}}),
        dict(name="player_a", playerId="a", battlefield={"y": {}}),
    ]
    opts = [
        dict(index=i, kind="target", label=k, value=v)
        for i, (k, v) in enumerate(
            [("player_b", "b"), ("creature", "y"), ("creature", "x"), ("player_a", "a")]
        )
    ] + [dict(index=4, kind="cancel", label="cancel")]
    cast = dict(index=0, kind="cast", value="spell", label="Shock")
    view = dict(myHand={"spell": {"name": "Shock"}}, turn=4, players=actors)
    obs = dict(view=view, actions=opts, player="player_a", player_id="a")
    assert [aim.destination(obs, a) for a in opts] == [
        "other",
        "own_field",
        "other_field",
        "self",
        "cancel",
    ]
    with pytest.raises(ValueError, match="Unclassified"):
        aim.destination(obs, dict(opts[2], value="unknown"))
    (tmp_path / "model-prompts.jsonl").write_text(
        "".join(json.dumps(dict(player="player_a", decision=i)) + "\n" for i in (3, 5))
    )
    for turn in (4, 5):
        decisions = [
            dict(decision=3, observation=dict(obs, actions=[cast]), selected=cast),
            dict(decision=4, observation={}, selected={}),
            dict(
                decision=5,
                observation=dict(obs, view=dict(view, turn=turn)),
                selected=opts[3],
            ),
        ]
        (tmp_path / "internal/decisions.jsonl").write_text(
            "".join(json.dumps(d) + "\n" for d in decisions)
        )
        counts, case = aim.count_game(tmp_path, 5)
        assert counts["self"] == 1 and counts["attempts"] == 2
        assert counts["damage_self"] == (turn == 4)
        assert (case is None) == (turn == 5)


def test_probe_counts_and_controlled_transitions():
    rows = csv_rows(DATA / "aim_probe.csv")
    assert len(rows) == 960
    records = {
        (r["seed"], r["role"], r["mode"]): r["target"]
        for r in rows
        if r["first"] == "0" and r["category"] == "damage"
    }
    x = Counter(
        (v, records[s, i, "index"]) for (s, i, k), v in records.items() if k == "label"
    )
    assert sum(x.values()) == 100 and len({p[0] for p in records}) == 54
    own = {"self", "own_field"}
    assert sum(k for (a, b), k in x.items() if a in own) == 3
    assert sum(k for (a, b), k in x.items() if b in own) == 20
    assert sum(x["cancel", k] for k in own) == sum(x["other", k] for k in own) == 9
    assert sum(k for (a, b), k in x.items() if a in own and b not in own) == 1
    summary = aim.probe(rows)["damage"]
    assert summary["own_transitions"] == [[79, 18], [1, 2]]
    np.testing.assert_allclose(summary["ci95"], [0.0874, 0.2621], atol=0.00005)
    with pytest.raises(AssertionError):
        aim.probe([dict(rows[0], first=2), *rows[1:]])


def test_directions_in_actual_red_games():
    rows = csv_rows(DATA / "aim_games.csv")
    assert len(rows) == 1664
    summary = json.loads((OUT / "aim.json").read_text())
    for name, arms, counts in [
        ("script", [["formatB"], ["formatT"]], [108, 180]),
        (
            "peers",
            [["targetBaseK", "targetBaseP"], ["targetNewK", "targetNewP"]],
            [49, 106],
        ),
    ]:
        for i, phases in enumerate(arms):
            red = [r for r in rows if r["phase"] in phases and int(r["role"]) >= 2]
            assert (
                sum(int(r["damage_self"]) + int(r["damage_own_field"]) > 0 for r in red)
                == counts[i]
            )
            for dest in aim.DEST:
                key = "damage_" + dest
                assert (
                    sum(int(r[key]) for r in red)
                    == summary[name]["Red"]["totals"][key][i]
                )
        assert summary[name]["Red"]["any_damage_own_side"]["total"] == counts


def test_deck_mix_changes_decision_and_preserves_paired_uncertainty():
    from scipy.stats import f

    data = aim.ledger()
    for pairs, start, n, crossing, grid in [
        (aim.PAIRS[:1], 8101, 128, 18 / 30, [0.16, 1]),
        (aim.PAIRS[1:], 12001, 40, 13 / 44, [0, 0.60]),
    ]:
        result = aim.deck_mix(data, pairs, start, n)
        assert result["crossing"] == pytest.approx(crossing)
        np.testing.assert_allclose(result["compatible_grid"], grid)
        for example in result["examples"]:
            w = example["weight"]
            delta = [
                sum(
                    (w if role < 2 else 1 - w)
                    * (data[b, s, role]["score"] - data[a, s, role]["score"])
                    for a, b in pairs
                    for role in range(4)
                )
                / (2 * len(pairs))
                for s in range(start, start + n)
            ]
            radius = np.sqrt(2 * (n - 1) * f.ppf(0.95, 2, n - 2) / (n - 2))
            width = radius * np.std(delta, ddof=1) / np.sqrt(n)
            assert example["gap"] == pytest.approx(np.mean(delta))
            assert example["low"] == pytest.approx(np.mean(delta) - width)
            assert example["high"] == pytest.approx(np.mean(delta) + width)


def test_forecast_error_and_deck_difference_from_per_game_records():
    def scores(phase):
        rows = csv_rows(DATA / (phase + ".csv"))
        return np.asarray([int(r["score"]) for r in rows]).reshape(-1, 4)

    a = np.stack([scores(k) for k in ("formatB", "formatT")], axis=1)
    b, y = [
        np.stack([scores(f"target{variant}{key}") for key in ("K", "P")], axis=1)
        for variant in ("Base", "New")
    ]
    assert a.shape == (128, 2, 4) and b.shape == y.shape == (40, 2, 4)
    np.testing.assert_array_equal(b.sum((0, 2)), [73, 114])
    np.testing.assert_array_equal(y.sum((0, 2)), [83, 122])
    gains = (y - b).mean(1)
    contrast = gains[:, :2].mean(1) - gains[:, 2:].mean(1)
    student = ttest_1samp(contrast, 0)
    spec = json.loads((OUT / "menu_deck.json").read_text())
    d = spec["interaction"]
    np.testing.assert_allclose(
        [contrast.mean(), student.pvalue, *student.confidence_interval()],
        [d[k] for k in ("mean", "p", "lo", "hi")],
    )
    assert np.isclose(d["mean"], 0.275)
    q = np.asarray(
        json.loads((OUT / "menu_deck_forecasts.json").read_text())["predictions"]
    )
    bs = np.mean((y[None] - q[:, None].repeat(2, axis=3)) ** 2, axis=(1, 2, 3))
    np.testing.assert_allclose(bs, np.array(spec["losses"])[:, 0])
    assert np.isclose(bs[0] - bs[1], 0.012069261470700948)

    def odds(mean, n):
        return (4 * n * mean + 0.5) / (4 * n * (1 - mean) + 0.5)

    anchor, baseline, test = [v.mean(2) for v in (a, b, y)]
    u, v = block_weights(128, 20000, RNG + 904), block_weights(40, 20000, RNG + 905)
    first, second = odds(u @ anchor, 128).T
    ratio = odds(v @ baseline, 40) * (second / first)[:, None]
    z = (v @ test - ratio / (1 + ratio)).mean(1)
    assert sum(z <= 0) == 489
    target = json.loads((OUT / "target_transfer.json").read_text())
    np.testing.assert_allclose(np.quantile(z, [0.025, 0.975]), target["bootstrap95"])
    assert (
        spec["scalar_bootstrap_precision"]["interval"][0] < 0 < target["bootstrap95"][0]
    )
