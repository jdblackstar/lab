"""The control may observe the verbs, order and mulligan bit alone."""

from collections import Counter

import pytest

import menu_matches as games
import menu_policy as policy


def obs(*kinds, opening=False, who="player_a", prefix=""):
    return dict(
        player=who,
        message="Mulligan to 6 cards" if opening else "A question",
        actions=[
            dict(index=i, label=prefix + str(i), value=str(99 - i), kind=k)
            for i, k in enumerate(kinds)
        ],
    )


def test_observation_projection_and_fixed_order():
    a = obs("target", "target", "cancel")
    b = obs("target", "target", "cancel", prefix="opposite", who="player_b")
    b["view"] = "unavailable"
    b["actions"][0]["value"] = "player_a"
    assert policy.signature(a) == policy.signature(b)
    assert policy.first(("remove_blocker", "block", "pass")) == 1
    assert policy.first(("pass", "cast", "land", "cast")) == 2
    assert policy.first(("target", "target", "cancel")) == 0
    assert policy.first(("pass", "remove_attacker")) == 0
    assert policy.first(("remove_attacker", "complex")) == 1
    b["actions"][0]["index"] = 13
    with pytest.raises(AssertionError):
        policy.signature(b)


def test_table_sampling_and_automatic_singletons(monkeypatch):
    kinds = ("yes", "no")
    monkeypatch.setattr(
        policy,
        "tables",
        lambda: {"fake": {(1, kinds): {0: 1, 1: 3}, (0, kinds): {0: 1}}},
    )
    a = policy.Policy("fake", 1001)
    b = policy.Policy("fake", 1001)
    assert a.choose(0, ("pass",)) == 0 and a.calls == 0
    x = [a.choose(1, kinds) for _ in range(10000)]
    assert x == [b.choose(1, kinds) for _ in range(10000)]
    assert 0.23 < sum(i == 0 for i in x) / len(x) < 0.27
    assert a.choose(0, kinds) == 0
    assert a.choose(0, ("cast", "land", "pass")) == 1
    assert (a.calls, a.fallbacks) == (10002, 1)


def test_meter_records_first_stop_and_then_only_verifies(monkeypatch):
    monkeypatch.setattr(
        policy,
        "tables",
        lambda: {
            "Q4": {(1, ("yes", "no")): {0: 1}},
            "Q1": {(1, ("yes", "no")): {0: 1}},
        },
    )
    m = games.Match(("Q4", "Q1", 6001, 0, 0))
    q = obs("yes", "no", opening=True, who="player_b")
    assert [m.choose(q) for _ in range(256)] == [0] * 256
    assert m.choose(obs("pass", who="player_b")) == 0
    assert not m.stop
    assert m.choose(q) == 1 and m.stop == "b"
    assert m.choose(obs("yes", "no", opening=True)) == 1
    assert m.players["a"].calls == 0 and m.players["b"].calls == 256


def test_protected_seed_ranges_and_duplicate_check():
    from localfit import PAIRS

    assert tuple(PAIRS) == games.PAIRS
    rows = games.plan()
    assert rows == games.plan() and len(rows) == 7168
    assert Counter(b for a, b, s, r, d in rows if s >= 8101) == {"scripted_v1": 2560}
    assert {s for a, b, s, r, d in rows if b != games.SCRIPT} == set(range(6001, 6049))
    assert len(games.plan(True)) == 32
    assert {s for a, b, s, r, d in games.plan(True)} == {99081, 99082}
    with pytest.raises(AssertionError):
        games.validate([])
    rec = dict(
        left="Q4",
        right="Q1",
        seed=6001,
        role=1,
        draw=3,
        seat="player_a",
        score=1,
        terminal_score=0,
        audit=1,
        decisions=257,
        snapshots=259,
        a_calls=1,
        b_calls=256,
        a_fallback=1,
        b_fallback=1,
        stop="b",
    )
    assert games.validate([rec], complete=False)
    with pytest.raises(AssertionError):
        games.validate([rec, rec], complete=False)
    with pytest.raises(AssertionError):
        games.validate([dict(rec, score=0)], complete=False)


def test_training_reconciles_with_script_only():
    t = policy.tables()
    assert {a: len(k) for a, k in t.items()} == {
        "Q4": 88,
        "Q1": 50,
        "Phi": 142,
        "Q1K": 91,
    }
    assert (
        sum(sum(counts.values()) for table in t.values() for counts in table.values())
        == 57080
    )
    keep = (1, ("no", "yes"))
    assert t["Q4"][keep] == {0: 256} and t["Q1K"][keep] == {0: 256}
    assert t["Q1"][keep] == {1: 1792}
    assert t["Phi"][keep] == {0: 254, 1: 306}


def test_paired_comparison_unit_and_censoring_bounds():
    import numpy as np
    import menu_scores as s
    from scipy.stats import t
    from common import block_weights

    a = np.zeros((9, 4, 1))
    a[:4] = 1
    b = np.zeros((9, 4, 4))
    b[:, 2:, 0] = 1
    ca, cb = np.zeros_like(a), np.zeros_like(b, dtype=bool)
    ca[0, 0] = 1
    cb[0, 0, 0] = True
    r, drop = s.compare(a, b, ca, cb, 0.05 / 6, block_weights(9, 200))
    expected = np.r_[np.ones(4), np.zeros(5)] - 0.125
    assert r["gap_red"] == pytest.approx(4 / 9 - 0.25)
    assert r["difference"] == pytest.approx(expected.mean())
    assert r["t_high"] == pytest.approx(
        expected.mean() + t.ppf(1 - 0.025 / 6, 8) * expected.std(ddof=1) / 3
    )
    for j in range(9):
        assert drop[j] == pytest.approx(np.delete(expected, j).mean())
    assert r["worst"] == pytest.approx((16 - 1) / 36 - 19 / 144)
    assert r["best"] == pytest.approx(expected.mean())
    assert r["both_finished"] == 140
    assert s.classify(-0.01, 0.07, 0.03) == "agreement"
    assert s.classify(-0.26, -0.03, -0.14) == "gap"
    assert s.classify(-0.09, 0.101, 0.01) == "inconclusive"
    assert s.classify(np.nan, np.nan, 0.3) == "inconclusive"


def test_leave_out_all_roles_and_draws_on_the_same_engine_seed():
    import numpy as np
    import menu_scores as s

    table = np.zeros((6, 6, 4, 4))
    table[0, :] = 1
    table[1, 1, :, 2:] = 1
    p = s.cross_fitted(table)
    assert p[0, 0] == 0.5 / 81 and p[0, 1] == 8.5 / 81
    assert p[1, 1] == 16.5 / 81 and p[4, 1] == 24.5 / 81
    y = np.ones((6, 6, 4, 1))
    stat = s.paired_gain(y, table, np.ones(6) / 2)
    assert stat["real_over_half"] == stat["real_over_star"]
    assert stat["real_over_half"]["gain"] == pytest.approx(0.25 - np.mean((1 - p) ** 2))


def test_full_synthetic_control_without_loading_game_outcomes(monkeypatch, tmp_path):
    import json
    import menu_scores as s
    from common import csv_rows
    from shutil import copyfile

    copyfile(s.OUT / "local_forecasts.json", tmp_path / "local_forecasts.json")
    rows = [
        dict(
            left=a,
            right=b,
            seed=seed,
            role=r,
            draw=d,
            score=int(d % 2 == 0),
            stop="",
            decisions=10,
            a_calls=5,
            b_calls=4,
            a_fallback=1,
            b_fallback=0,
        )
        for a, b, seed, r, d in games.plan()
    ]
    monkeypatch.setattr(s, "ledger", lambda: rows)
    monkeypatch.setattr(s, "OUT", tmp_path)
    monkeypatch.setattr(s, "FAILURES", tmp_path / "stalls.csv")
    s.main()
    assert len(csv_rows(tmp_path / "menu_loo.csv")) == 2 * 128 + 6 * 48
    assert len(csv_rows(tmp_path / "menu_brier.csv")) == 42
    table = csv_rows(tmp_path / "menu_comparisons.csv")
    assert len(table) == 8
    assert all(
        float(r["control"]) == (0.5 if r["group"] != "priority" else 1) for r in table
    )
    assert json.loads((tmp_path / "menu_controls.json").read_text())["actions"] == 71680

    # Reuse the synthetic sample only. One stall in a script game, one in
    # cross-play. Verify endpoint labels, common-seed restriction and bounds.
    absent = {("Q4", "scripted_v1", 8132, 0, 0), ("Q4", "Phi", 6040, 1, 3)}
    incomplete = [r for r in rows if games.key(r) not in absent]
    monkeypatch.setattr(s, "ledger", lambda: incomplete)
    s.main()
    bounds = csv_rows(tmp_path / "menu_comparisons.csv")
    assert len(bounds) == 10
    for left, right, n in [("Q4", "scripted_v1", 2048), ("Q4", "Phi", 768)]:
        low, high = [r for r in bounds if (r["left"], r["right"]) == (left, right)]
        assert (low["scenario"], high["scenario"]) == ("control_loss", "control_win")
        assert {r["decision"] for r in (low, high)} == {"descriptive"}
        assert float(high["control"]) - float(low["control"]) == pytest.approx(1 / n)
        assert float(low["difference"]) - float(high["difference"]) == pytest.approx(
            1 / n
        )
        for k in ("both_finished", "difference_both_finished", "worst", "best"):
            assert low[k] == high[k]
        assert int(low["control_games"]) == n - 1 and int(low["unresolved"]) == 1
        assert low["p"] == high["p"] == ""
    clean = csv_rows(tmp_path / "menu_complete_deals.csv")
    assert [(r["omitted"], r["deals"]) for r in clean] == [
        ("8132", "127"),
        ("6040", "47"),
    ]
    summary = json.loads((tmp_path / "menu_controls.json").read_text())
    assert summary["unresolved"] == 2 and summary["games"] == 7166
    assert summary["direct"]["omitted_seeds"] == [6040]
    assert len(incomplete) == 7166

    # A budget stop followed by an audit stall has a separate sensitivity.
    assert "operational_sensitivity" not in summary["direct"]
    s.FAILURES.write_text("left,right,seed,role,draw,stop\nQ4,Phi,6040,1,3,b\n")
    s.main()
    report = json.loads((tmp_path / "menu_controls.json").read_text())
    after = report["direct"].pop("operational_sensitivity")
    assert report == summary
    assert after["omitted_seeds"] == [] and after["complete_seeds"] == 48
    assert len(csv_rows(tmp_path / "menu_operational.csv")) == 42


def test_operational_cap_is_separate_from_missing_outcome():
    import numpy as np
    import menu_scores as s

    table = np.ones((4, 6, 4, 4))
    table[:3, 0, 1, 2] = np.nan
    a, b = s.PAIRS[0]
    failures = [
        dict(left=a, right=b, seed=j + 6001, role=1, draw=2, stop=stop)
        for j, stop in enumerate(("a", "b", ""))
    ]
    z = s.with_cap_scores(table, failures, 6001)
    assert np.isnan(table).sum() == 3 and np.isnan(z).sum() == 1
    assert z[0, 0, 1, 2] == 0 and z[1, 0, 1, 2] == 1 and np.isnan(z[2, 0, 1, 2])


def test_count_only_complete_trailing_script_pairs():
    import menu_stalls

    b, c = ("block", "id"), ("cancel", "id")
    seq = [("block", "other"), c] + [b, c] * 75
    assert menu_stalls.repeats(seq) == (3, 75)
    assert menu_stalls.repeats(seq + [b]) == (3, 75)
    with pytest.raises(AssertionError):
        menu_stalls.repeats(seq + [("block", "different")])
