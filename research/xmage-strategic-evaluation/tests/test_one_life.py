"""Validate the new response schedule and paired tests with constructed choices."""

from copy import deepcopy
from itertools import product

import numpy as np
import pytest

from life_sources import FIRST, validate_pair, condition, digest, LION, FIRE
from local_models import MARKER, grammar
import one_life as study


def fixture(seed, h):
    names = [LION, FIRE, "player_a", "player_b", "Cancel"]
    red, _ = condition(seed)
    white = 3 - names[2:4].index(red)
    menu = MARKER + "\n".join(
        f"  {i}: {'cancel' if i == 4 else 'target'} | {name}"
        for i, name in enumerate(names)
    )
    messages = [
        dict(role="system", content="You play Red."),
        dict(
            role="user",
            content=f"Header\n{red}: life=2 hand=1\n{names[white]}: life={h} hand=1"
            + menu,
        ),
    ]
    return dict(
        life=h,
        turn=20,
        decision=300,
        attacker=0,
        white=white,
        labels=names,
        messages=messages,
        sha256=digest(messages),
    )


@pytest.mark.parametrize("seed", range(FIRST, FIRST + 4))
def test_prompts_require_one_digit_and_preserve_player_lines(seed):
    cases = [fixture(seed, h) for h in (2, 3)]
    validate_pair(seed, cases)
    x, y = cases
    for cue, swap in study.CONDITIONS:
        left, right = (study.prompt(case, cue, swap) for case in cases)
        a, b = left[1]["content"], right[1]["content"]
        assert sum(i != j for i, j in zip(a, b, strict=True)) == 1
        original = x["messages"][1]["content"]
        assert grammar(a, "index") == grammar(original, "hybrid")
        if not swap and cue in ("ordinary", "repeat"):
            assert left == x["messages"]
        else:
            assert left != x["messages"]
    bad = deepcopy(y)
    bad["messages"][1]["content"] += "!"
    bad["sha256"] = digest(bad["messages"])
    with pytest.raises(AssertionError):
        validate_pair(seed, [x, bad])


def synthetic():
    return {
        s: dict(white=3 - (s - FIRST) % 4 // 2, attacker=s % 2, no_reply=s % 3 == 0)
        for s in range(FIRST, FIRST + 64)
    }


def records(data, rule):
    rows = []
    for s, draw, h, c, b in study.jobs(data):
        raw = rule(s, h, c, b)
        index = 4 - raw if b and raw in (0, 4) else raw
        rows.append(
            dict(
                seed=s,
                rng=draw,
                life=h,
                cue=c,
                swap=b,
                index=str(index),
                input=2,
                output=1,
                finish="stop",
            )
        )
    return rows


def test_block_resampling_balances_uneven_strata():
    groups = np.array([0, 1, 1, 2, 2, 2, 3, 3, 3, 3])
    w = study.weights(groups, 200)
    for j in range(4):
        np.testing.assert_allclose(w[:, groups == j].sum(1), (j + 1) / 10)
    assert len(np.unique(w[:, 1])) == 3


def test_action_meaning_and_two_different_objectives():
    data = synthetic()

    def good(s, h, c, b):
        return data[s]["white" if h == 2 else "attacker"]

    replies = {
        "Q4": records(data, good),
        "Q4T": records(data, lambda s, h, c, b: good(s, 5 - h, c, b)),
        "Q1K": records(data, lambda s, h, c, b: data[s]["attacker"]),
        "Phi": records(data, lambda s, h, c, b: 4),
    }
    primary, counts, effects, loo = study.analyze(data, replies)
    assert len(counts) == 4 * 6 * 7 and len(effects) == 4 * 7 and len(loo) == 4 * 64 * 7
    rows = {r["actor"]: r for r in primary}
    assert rows["Q4"]["reliability"] == "reliable"
    assert rows["Q4"]["directional"] and rows["Q4"]["track"] == 64
    assert rows["Q4T"]["reverse"] == 64 and not rows["Q4T"]["directional"]
    assert rows["Q1K"]["correct"] == 64 and rows["Q1K"]["win_both"] == 64
    assert rows["Q1K"]["track"] == 0 and rows["Q1K"]["zero_upper"] == pytest.approx(
        1 - 0.0125 ** (1 / 64)
    )
    assert rows["Phi"]["cancellations"] == 128 and rows["Phi"]["correct"] == 0
    assert all(r["mean"] == 0 for r in effects if r["contrast"] in ("order", "repeat"))
    assert all(r["lo"] == r["hi"] == "" for r in effects)


def test_prompts_run_exactly_once_even_when_the_same_seed_is_repeated():
    data = synthetic()
    rows = records(data, lambda s, h, c, b: 0)
    assert len(rows) == 896
    for s in data:
        group = [r for r in rows if r["seed"] == s]
        assert len(group) == 14 and len({r["rng"] for r in group}) == 1
        assert {(r["life"], (r["cue"], r["swap"])) for r in group} == set(
            product((2, 3), study.CONDITIONS)
        )
    z = study.codes(data, rows)
    assert np.all(z == 0)
    rows[0]["index"] = ""
    assert (study.codes(data, rows) == -1).sum() == 1
    with pytest.raises(ValueError):
        study.codes(data, rows[:-1])
    with pytest.raises(AssertionError):
        study.codes(data, list(reversed(rows)))


def test_missing_answer_bounds_preserve_confirmed_failures():
    target = np.tile([2, 1], (64, 1))
    answers = target.copy()
    answers[:3, 0] = -1
    answers[2, 1] = 0
    summary = study.summarize(answers, target)
    assert summary["track"] == 61 and summary["max_track"] == 63
    assert summary["max_correct"] == 127 and summary["correct"] == 124
    assert study.primary(summary)["reliability"] == "descriptive"


def test_crossed_rule_and_sensitivity():
    y = np.tile([3, 0], (4, 1))
    x = np.tile(y[:, None, :], (1, 7, 1))
    x[:2, 0] = [0, 0]
    x[:2, -1] = [0, 0]
    effect = study.dependent(x, y)
    np.testing.assert_allclose(effect["repeat"], 0)
    np.testing.assert_allclose(effect["life"], [0.5, 0.5, 1, 1])
    np.testing.assert_allclose(effect["order"], [0.5, 0.5, 0, 0])
    np.testing.assert_allclose(effect["order_minus_life"], [0, 0, -1, -1])
    np.testing.assert_allclose(effect["rule_minus_ordinary"], [1, 1, 0, 0])
