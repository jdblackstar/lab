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
