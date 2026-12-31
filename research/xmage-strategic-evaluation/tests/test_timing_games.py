"""Test the training boundary, semantics, pairing and fallbacks before extraction."""

from collections import Counter
from itertools import product
import pytest

import casting
import timing_games as timing
from imitation import RaidMatch, COPY
from menu_matches import Match


def sample(*kinds, own=True, main="PRECOMBAT_MAIN", stack=False):
    return {
        "player": "player_a",
        "player_id": "one",
        "view": dict(
            activePlayerId="one" if own else "two",
            step=main,
            stack={"a": "spell"} if stack else {},
        ),
        "actions": [dict(kind=k, index=i) for i, k in enumerate(kinds)],
    }


def test_flag_only_uses_the_public_main_window():
    c = Counter()
    for own, stack, step in product(
        (True, False),
        (True, False),
        ("PRECOMBAT_MAIN", "POSTCOMBAT_MAIN", "DRAW", "DECLARE_BLOCKERS"),
    ):
        o = sample("cast", "pass", own=own, stack=stack, main=step)
        bit = casting.timing(o)
        assert bit == int(own and not stack and step.endswith("MAIN"))
        casting.add(c, o, bit)
    casting.add(c, sample("cast"), 0)
    casting.add(c, sample("target", "pass"), 0)
    assert c == Counter({(0, ("cast", "pass"), 0): 14, (1, ("cast", "pass"), 1): 2})


def test_merging_the_flag_reconstructs_unsplit_rows_and_rejects_extra_counts(
    monkeypatch,
):
    k = ("cast", "pass")
    data = [
        dict(part="fit", main=b, kinds=" ".join(k), index=i, count=n)
        for b, i, n in [(0, 0, 2), (0, 1, 6), (1, 0, 3)]
    ]
    monkeypatch.setattr(casting, "original", lambda a, p: {(0, k): {0: 5, 1: 6}})
    assert casting.verify("Q4", data, ("fit",)) == {
        "fit": {(0, k): {0: 2, 1: 6}, (1, k): {0: 3}}
    }
    for bad in [data[:-1], data + data, [*data[:-1], dict(data[-1], count=2)]]:
        with pytest.raises(AssertionError):
            casting.verify("Q4", bad, ("fit",))
    with pytest.raises(KeyError):
        casting.verify("Q4", [dict(data[0], part="test")], ("fit",))


def test_both_modes_and_backoff(monkeypatch):
    k = ("cast", "pass")
    monkeypatch.setattr(
        timing, "frequencies", lambda _: {(0, k): {1: 9, 0: 5}, (3, k): {1: 1, 0: 2}}
    )

    def player(arm):
        return timing.Trial(("Raid." + arm, timing.SCRIPT, 8104, 1, 0))

    a = player("mode")
    assert a.choose(sample(*k)) == 1
    b = player("timed_mode")
    assert b.choose(sample(*k)) == 0
    assert b.choose(sample(*k, stack=True)) == 1
    assert b.choose(sample("target", "cancel")) == 0
    assert b.policy.fallbacks == 1 and b.policy.calls == 3
    assert b.tally["split_missing"] == 1 and a.tally["split_missing"] == 0
    assert timing.mode({3: 2, 1: 2, 0: 1}) == 1
    assert b.choose(sample("cast")) == 0 and b.policy.calls == 3
    for _ in range(253):
        assert b.choose(sample(*k)) == 0
    assert not b.stop and b.policy.calls == 256
    assert b.choose(sample(*k, own=False)) == 0 and b.stop == "a"


def test_untouched_decisions_share_the_original_random_stream(monkeypatch):
    expected = {}
    for who, legacy in [("Raid", COPY), ("Q4", "Q4")]:
        job = (legacy, timing.SCRIPT, 8101, 0, 1)
        ref = RaidMatch(job) if who == "Raid" else Match(job)
        seq = [
            sample("cast", "pass"),
            sample("target", "target", "cancel"),
            sample("yes", "no"),
        ]
        monkeypatch.setattr(timing, "frequencies", lambda a: casting.original(a, "fit"))
        t = timing.Trial((who + ".timed", *job[1:]))
        expected[who] = t.policy.rng.getstate()
        for _ in range(50):
            for o in seq:
                assert t.choose(o) == ref.choose(o)
        assert t.tally["split_missing"] == 50
        assert t.policy.calls == 150
    assert expected["Raid"] != expected["Q4"]


def test_new_schedule_is_a_complete_cross():
    tasks = timing.plan()
    assert len(tasks) == 6144 and len(timing.plan(True)) == 24
    assert {(name, seed, k, d) for name, _, seed, k, d in tasks} == {
        (actor + "." + arm, s, k, d)
        for actor in ("Raid", "Q4")
        for s in range(8101, 8229)
        for k in range(4)
        for arm, num in [("mode", 1), ("timed", 4), ("timed_mode", 1)]
        for d in range(num)
    }
    assert all(r == timing.SCRIPT for a, r, s, k, d in tasks)
    assert not set(tasks) & set(timing.plan(True))
