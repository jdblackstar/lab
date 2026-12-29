import json

import numpy as np

from upgrades import FROZEN, edits, measure, screen, size


def test_clock_never_needs_scores():
    for n in (32, 64, 96, 128):
        assert size(165 * n - 1) == n - 32 and size(165 * n) == n
    assert size(10**6) == 128 and size(-1) == 0


def test_ties_and_policy_changes():
    contrasts = list(edits(json.loads(FROZEN.read_text())))
    assert len(contrasts) == 12
    assert all(r["training"] > 0 and r["alternative"] != "P01" for r in contrasts)
    assert [r["winner"] for r in contrasts if r["changed_incumbent"]] == [
        "P08",
        "P09",
        "P12",
    ]


def test_best_target_together_with_worst_decline():
    spec = json.loads(FROZEN.read_text())
    keys = list(spec["styles"])
    y = np.full((64, len(keys), 5), 0.5)
    y[:, keys.index("P08"), 0] = 0.75
    y[:16, keys.index("P08"), 0] = 1
    y[:, keys.index("P08"), 1:] = 0.25
    y[:16, keys.index("P08"), 1:] = 0.5
    lock, rows = screen(spec, keys, y, 128)
    selected = lock["choice"]
    assert selected["winner"] == "P08" and selected["alternative"] == "P00"
    assert selected["gain"] == 0.3125 and selected["decline"] == 0.1875
    assert selected["h"] == 0.1875 and selected["supported"]
    assert lock["pairs"][5] == ["P00", "scripted_v1"]
    assert len(rows) == 12 and len(lock["pairs"]) == 10
    # Other constant comparisons prevent a useful global t bound.
    assert lock["upper"] == 1 and selected["upper"] < 1


def test_one_failing_component_blocks_a_harm_conclusion():
    x = np.linspace(0.05, 0.2, 128)
    z = measure(np.column_stack([x] * 5))
    assert z["h"] < 0 and z["upper"] < 0 and z["p"] > 0.99
    constant = measure(np.zeros((64, 5)))
    assert constant["p"] == constant["upper"] == 1
    assert constant["gain_low"] == "" and 0 < constant["upper_kl"] < 1


def test_fresh_games_keep_winners_and_alternatives_paired(tmp_path, monkeypatch):
    import panels
    import upgrades
    from common import csv_rows

    rng = np.random.default_rng(80)
    p = np.array([0.8, 0.3, 0.3, 0.3, 0.3, 0.6, 0.5, 0.6, 0.5, 0.5])
    y = rng.binomial(1, p[None, :, None], (32, 10, 4))
    monkeypatch.setattr(upgrades, "OUT", tmp_path)
    monkeypatch.setattr(panels, "panel", lambda *args: y)
    upgrades.retest(dict(blocks=32, pairs=[["candidate", str(i)] for i in range(10)]))
    result = json.loads((tmp_path / "upgrade_retest.json").read_text())
    assert result["supported"]
    assert result["gain"] == y[:, 0].mean() - y[:, 5].mean()
    assert result["decline"] == y[:, 6:].mean() - y[:, 1:5].mean()
    deleted = csv_rows(tmp_path / "upgrade_loo.csv")
    assert len(deleted) == 32
    for i, row in enumerate(deleted):
        assert int(row["omitted"]) == 11001 + i
        z = np.delete(y, i, axis=0)
        assert abs(float(row["gain"]) - (z[:, 0].mean() - z[:, 5].mean())) < 1e-12
