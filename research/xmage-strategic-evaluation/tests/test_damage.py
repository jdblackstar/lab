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
