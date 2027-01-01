"""Same public transitions and high bars for claiming a realized hit."""

import pytest

from damage import confirmed, transition


@pytest.mark.parametrize(
    "spell,amount,cost,name",
    [
        ("Lightning Strike", 3, 2, "Lightning Strike"),
        ("Shock", 2, 1, "Shock"),
        (
            "Viashino Pyromancer",
            2,
            0,
            "It deals 2 damage to target player or planeswalker.",
        ),
    ],
)
def test_single_resolved_effect(spell, amount, cost, name):
    # Decision 20 is the target. Only paying mana and passing may intervene.
    i = 20
    j = i + 1 + cost
    acts = {n: (True, "mana") for n in range(i + 1, j)}
    acts.update({j: (True, "pass"), j + 1: (False, "pass")})
    pending = (3, (("card", name),), (2, 7))
    states = {k: pending for k in range(i + 1, j + 3)}
    states[j + 3] = (3, (), (2 - amount, 7))

    def check(a=acts, s=states):
        return dict(spell=spell, own=1, **transition(3, spell, i, a, s))

    row = check()
    assert confirmed(row) and row["mana"] == cost
    assert confirmed(dict(row, own=0, after_self=2, after_other=7 - amount))
    assert not confirmed(dict(row, own=0))
    assert not confirmed(dict(row, after_other=8))
    assert not confirmed(dict(row, after_self=3 - amount))
    # A changed life total with one of the following ambiguities is
    # insufficient to attribute the loss to the chosen target.
    for ambiguous in (
        check(a={**acts, j: (True, "cast")}),
        check(a={**acts, j: (False, "pass")}),
        check(s={k: v for k, v in states.items() if k != j + 3}),
        check(s={**states, j + 3: (3, pending[1], (2 - amount, 7))}),
        check(s={**states, j + 2: (3, pending[1], (2, 8))}),
        check(s={**states, j + 2: (3, (("other", name),), (2, 7))}),
        check(s={**states, i + 1: (3, (), (2, 7))}),
    ):
        assert not confirmed(ambiguous)


def test_aggregate_life_losses_against_recorded_terminals():
    from collections import Counter
    from common import csv_rows, DATA, OUT
    from damage import FILE, PHASES, summarize

    rows = csv_rows(FILE)
    assert len(rows) == 499 and all(r["both"] == "1" for r in rows)
    assert summarize(rows) == [
        {k: v if k == "phase" else int(v) for k, v in r.items()}
        for r in csv_rows(OUT / "damage.csv")
    ]
    own = [r for r in rows if r["own"] == "1"]
    assert len(own) == 202
    definite = [
        r
        for r in own
        if all(int(r[k]) for k in ("single", "stable", "passes", "cleared"))
        and r["before_other"] == r["after_other"]
        and int(r["before_self"]) - int(r["after_self"])
        == 2 + (r["spell"] == "Lightning Strike")
    ]
    assert Counter(r["spell"] for r in definite) == {
        "Viashino Pyromancer": 111,
        "Shock": 61,
        "Lightning Strike": 18,
    }
    assert len({(r["phase"], r["seed"], r["role"]) for r in definite}) == 117
    assert sum(int(r["before_self"]) - int(r["after_self"]) for r in definite) == 398
    (example,) = [
        r
        for r in definite
        if r["phase"] == "seatBK"
        and r["role"] == "3"
        and r["seed"] == "12040"
        and r["decision"] == "72"
    ]
    assert [
        int(example[k])
        for k in ("turn", "before_self", "after_self", "before_other", "after_other")
    ] == [4, 20, 18, 19, 19]
    lethal = [r for r in definite if int(r["after_self"]) <= 0]
    assert sorted(int(r["seed"]) for r in lethal) == [12007, 12030, 12036]
    for r in lethal:
        assert PHASES[r["phase"]] == 0
        (game,) = [
            a
            for a in csv_rows(DATA / (r["phase"] + ".csv"))
            if a["seed"] == r["seed"] and a["role"] == r["role"]
        ]
        assert game["left"] == "Q1K" and game["score"] == "0" and game["audit"] == "1"
        assert int(game["decisions"]) == int(r["decision"]) + int(r["mana"]) + 2
