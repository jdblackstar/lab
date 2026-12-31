"""Exercise collection plans and isolate the teacher from its imitation."""

from collections import Counter
from itertools import product
import json

import pytest

import imitation as game


def test_replication_matches_both_seats_without_reusing_an_existing_draw():
    old = game.plan("matched")
    assert old == game.plan("matched") and not set(old) & set(
        game.plan("matched", True)
    )
    assert len(old) == 5120 and all(0 <= d < 8 for *_, d in old)
    cells = Counter()
    for a, b, s, r, d in old:
        assert (a == "Q4") != (b == "Q4")
        cells[s, a == "Q4", b if a == "Q4" else a, r if a == "Q4" else 3 - r] += 1
    assert cells == Counter(
        {
            x: 8
            for x in product(
                range(12001, 12041), (True, False), ("Phi", "Q1K"), range(4)
            )
        }
    )
    assert all(
        len(game.plan(k, True)) == n
        for k, n in zip(game.STAGES, (16, 4, 8), strict=True)
    )
    for stage, n, name in (("raid_fit", 256, "cal4"), ("raid_test", 512, "formatB")):
        jobs = game.plan(stage)
        assert len(jobs) == (256 if n == 256 else 2560)
        keys = {
            (int(r["seed"]), int(r["role"]))
            for r in game.csv_rows(game.DATA / f"{name}.csv")
        }
        assert (
            len(keys) == n and {(s, r) for a, b, s, r, d in jobs if a == "Raid"} == keys
        )
        assert Counter((s, r) for a, b, s, r, d in jobs if a == "RaidTable") == Counter(
            {x: 4 for x in keys} if n == 512 else {}
        )
    with pytest.raises(ValueError):
        game.plan("other")


def question(*kinds):
    return {
        "player": "player_a",
        "actions": [{"index": i, "kind": k} for i, k in enumerate(kinds)],
    }


def test_frequencies_are_outcome_free_and_count_only_real_decisions(monkeypatch):
    m = game.RaidMatch(("Raid", game.SCRIPT, 5001, 1, 0))
    m.teacher = lambda o: 1
    assert m.choose(question("pass")) == 0
    for j in range(256):
        assert m.choose(question("target", "target", "cancel")) == 1
    assert not m.stop
    assert m.choose(question("pass")) == 0
    assert m.choose(question("target", "target", "cancel")) == 0 and m.stop == "a"
    r = dict(choices=m.decisions(), left="Raid", a_calls=256)
    assert (
        game.counts([dict(r, score=0)])
        == game.counts([dict(r, score=1)])
        == [dict(opening=0, kinds="target target cancel", index=1, count=256)]
    )
    table = game.frequencies(game.counts([r]))
    monkeypatch.setattr(game, "lookup", lambda smoke: table)
    copy = game.RaidMatch(("RaidTable", game.SCRIPT, 8101, 1, 0))
    assert copy.teacher is None and copy.policy.table == table
    assert copy.choose(question("target", "target", "cancel")) == 1
    assert copy.choose(question("target", "pass")) == 0
    assert copy.policy.fallbacks == 1
    assert json.loads(copy.decisions()) == [] and copy.policy.calls == 2
    with pytest.raises(AssertionError):
        game.counts([dict(r, a_calls=255)])


def test_policy_does_not_learn_deselections():
    m = game.RaidMatch(("Raid", game.SCRIPT, 5001, 0, 0))
    m.teacher = lambda o: 0
    with pytest.raises(AssertionError):
        m.choose(question("remove_blocker", "pass"))


def test_unresolved_is_unique_and_never_a_terminal_result():
    one = game.plan("matched")[0]
    obs = dict(zip(("left", "right", "seed", "role", "draw"), one, strict=True))
    row = dict(
        obs,
        stop="b",
        decisions=8000,
        snapshots=8002,
        digest="ff" * 32,
        block_cancel=3000,
        first_block=2001,
        a_calls=22,
        b_calls=256,
        a_fallback=0,
        b_fallback=0,
    )
    assert game.validate("matched", [], [row], partial=True) == {one}
    with pytest.raises(AssertionError):
        game.validate("matched", [], [row])
    with pytest.raises(AssertionError):
        game.validate("matched", [], [row, row], partial=True)
    with pytest.raises(AssertionError):
        game.validate("matched", [], [dict(row, score=1)], partial=True)
    with pytest.raises(AssertionError):
        game.validate("matched", [], [dict(row, b_calls=255)], partial=True)


def test_fingerprints_do_not_change_the_original_plan():
    meta = game.source(live=False)
    assert meta == json.loads((game.DATA / "menu_games.json").read_text())
    assert game.spec("matched")["jobs"] == 5120
    assert game.spec("raid_fit")["jobs"] == 256
    assert game.spec("matched")["control"].items() >= meta["control"].items()
