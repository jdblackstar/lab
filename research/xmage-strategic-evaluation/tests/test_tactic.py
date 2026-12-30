"""Tactical controls, paired inference and prompt checks, without inference."""

from copy import deepcopy

import numpy as np
import pytest
from scipy.stats import binom

from local_models import MARKER, grammar
from tactic_sources import combat_rule, condition, normalized, validate_pair
import tactic


def examples():
    names = [
        "Priest of Ancient Lore",
        "Savannah Lions",
        "player_a",
        "player_b",
        "Done / cancel",
    ]
    menu = MARKER + "\n".join(
        f"  {j}: {'target' if j != 4 else 'cancel'} | {name}"
        for j, name in enumerate(names)
    )
    cases = []
    for k in range(2):
        board = "\n".join(
            f"  {name} #{i}; 2/1; {'tapped' if i == k else 'untapped'}; damage=0"
            for i, name in enumerate(names[:2])
        )
        group = f"  attackers={names[k]} #{k} -> player_b blockers= blocked=False"
        text = board + "\n" + group + "\nQuery PICK_TARGET: Select" + menu
        cases.append(
            dict(
                labels=names,
                correct=k,
                messages=[
                    dict(role="system", content="Play Magic"),
                    dict(role="user", content=text),
                ],
            )
        )
    return cases


def test_two_real_differences_and_constant_menu():
    pair = examples()
    validate_pair(pair)
    wrong = deepcopy(pair)
    wrong[0]["messages"][1]["content"] += " "
    with pytest.raises(AssertionError):
        validate_pair(wrong)
    for case in pair:
        texts = [tactic.instructions(case, c)[1]["content"] for c in tactic.CUES]
        assert texts[0] == case["messages"][1]["content"]
        assert "target the attacking creature" in texts[1]
        assert f"target {case['labels'][case['correct']]}" in texts[2]
        for mode in ("commit", "keep", "hybrid"):
            assert len({grammar(t, mode) for t in texts}) == 1
        assert grammar(texts[0], "commit")[1] == 5
        assert grammar(texts[0], "hybrid") == grammar(texts[0], "index")
    assert len({condition(s) for s in range(30001, 30005)}) == 4


def test_aliases_and_rule_depend_on_the_actual_combat_group():
    assert normalized("a #01234567 b #0aaa0aaa #01234567", 1) == normalized(
        "a #bc567100 b #fed1aaa3 #bc567100", 1
    )
    assert normalized("x #01234567 #01234567", 1) != normalized(
        "x #01234567 #01234568", 1
    )
    for j in [0, 1]:
        o = dict(
            view=dict(
                combat=[dict(isBlocked=False, blockers={}, attackers={str(j): {}})]
            ),
            actions=[dict(index=i, value=str(i)) for i in range(4)],
        )
        assert combat_rule(o) == j


def test_paired_response_codes_and_incomplete_rejection():
    rows = {s: dict(cell=(s - 1) % 4) for s in range(1, 65)}
    raw = [
        dict(
            seed=s, rng=d, attacker=k, cue=c, index=k, finish="stop", input=25, output=9
        )
        for s, d, k, c in tactic.jobs(rows)
    ]
    assert len({r["rng"] for r in raw}) == 64
    x = tactic.codes(rows, raw)
    assert x.shape == (64, 3, 2) and (x == [0, 1]).all()
    with pytest.raises(ValueError):
        tactic.codes(rows, raw[:-1])
    raw[0]["index"] = ""
    assert (tactic.codes(rows, raw) == -1).sum() == 1


def test_simultaneous_bounds_constant_choice_and_true_switches():
    n = 64
    selected = {s: dict(cell=s % 4) for s in range(n)}
    x = np.zeros((n, 3, 2), dtype=int)
    x[:12, 1, :] = [1, 0]
    x[12:22, 1, :] = [0, 1]
    x[22:25, 1, :] = [4, 2]
    x[:, 2, :] = [0, 1]
    rows, loo = tactic.summarize("example", x, selected, draws=500)
    a, b, c = rows
    assert a["unchanged"] == n and a["track"] == 0 and a["accuracy"] == 0.5
    assert a["decision"] == "below"
    assert (b["track"], b["reverse"], b["neither"], b["cancel"]) == (10, 12, 15, 3)
    assert b["unchanged"] == 39 and b["player"] == 3
    assert binom.cdf(10, n, b["exact_upper"]) == pytest.approx(0.0125)
    assert binom.sf(9, n, b["exact_lower"]) == pytest.approx(0.0125)
    assert (a["lower"], c["upper"]) == (0, 1)
    assert c["track"] == n and c["track_gain"] == 1 and c["accuracy_gain"] == 0.5
    assert c["seat_a"] == c["seat_b"] == 32
    assert len(loo) == 3 * n
    assert {r["track"] for r in loo if r["cue"] == "attacker"} == {9 / 63, 10 / 63}
    x[:, 0] = [0, 1]
    assert (
        tactic.summarize("example", x, selected, draws=100)[0][0]["decision"]
        == "reliable"
    )
    x[0, 0, 0] = -1
    assert (
        tactic.summarize("example", x, selected, draws=100)[0][0]["decision"]
        == "descriptive"
    )
