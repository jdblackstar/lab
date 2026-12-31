"""Independent tallies of one-digit changes, using displayed response indices."""

from collections import Counter, defaultdict
from itertools import product
import math
from statistics import mean
import pytest

from common import DATA, OUT, csv_rows


def load(name):
    return csv_rows(DATA / f"life_{name}.csv")


def pairs():
    return {int(r["seed"]): r for r in load("cases") if not r["reason"]}


def test_one_digit_trials_all_eight_paths():
    sample = pairs()
    assert len(sample) == 64
    assert Counter(int(r["cell"]) for r in sample.values()) == {i: 16 for i in range(4)}
    rows = load("branches")
    assert len(rows) == 512
    missing = set(product(sample, [2, 3], range(4)))
    wins = Counter()
    for r in rows:
        i, h, k = [int(r[t]) for t in ("seed", "life", "choice")]
        a = sample[i]
        missing.remove((i, h, k))
        happened = int(r["white_life"]) <= 0
        assert happened == (r["red_win"] == "1" and int(r["red_life"]) == 2)
        assert r["white_options"] == "0" and r["audit"] == "1"
        delta = int(r["decisions"]) - int(a["decision"])
        assert (happened and delta == 3) == (h == 2 and k == int(a["white"]))
        assert (happened and delta > 3) == (k == int(a["attacker"]))
        wins[i, h] += happened
    assert not missing
    assert all(wins[i, 2] == 2 and wins[i, 3] == 1 for i in sample)


def response_table(actor):
    answers = {}
    draws = defaultdict(set)
    for r in load(actor):
        k, t, m, h = [int(r["seed"]), r["cue"], int(r["swap"]), int(r["life"])]
        j = int(r["index"])
        assert r["finish"] == "stop" and 0 <= j <= 4
        assert (k, t, m, h) not in answers
        answers[k, t, m, h] = [4, 1, 2, 3, 0][j] if m else j
        draws[k].add(r["rng"])
    assert len(answers) == 896 and all(len(g) == 1 for g in draws.values())
    return answers


def test_tracking_retest_and_every_deletion():
    sample = pairs()
    tests = csv_rows(OUT / "life_primary.csv")
    omissions = csv_rows(OUT / "life_loo.csv")
    rates = csv_rows(OUT / "life_effects.csv")
    all_counts = csv_rows(OUT / "life_counts.csv")
    assert len(tests) == 4 and len(omissions) == 64 * 7 * 4
    assert len(rates) == 28 and len(all_counts) == 4 * 7 * 6
    for actor in ("Q4", "Q4T", "Q1K", "Phi"):
        answers = response_table(actor)
        (row,) = [t for t in tests if t["actor"] == actor]
        for variant in [
            r for r in all_counts if r["actor"] == actor and r["subset"] == "all"
        ]:
            condition = variant["cue"], int(variant["swap"])
            tracked = set()
            tally = Counter()
            for i, r in sample.items():
                opp, attacker = int(r["white"]), int(r["attacker"])
                low, high = [answers[(i, *condition, h)] for h in (2, 3)]
                if low == opp and high == attacker:
                    tracked.add(i)
                tally["reverse"] += low == attacker and high == opp
                tally["track"] += i in tracked
                tally["correct"] += int(low == opp) + int(high == attacker)
                tally["same"] += low == high
                tally["cancellations"] += int(low == 4) + int(high == 4)
                tally["win_both"] += low in (attacker, opp) and high == attacker
            for field, val in tally.items():
                assert int(variant[field]) == val
                if condition == ("ordinary", 0):
                    assert int(row[field]) == val
            selected = [
                x
                for x in omissions
                if (x["actor"], x["cue"], int(x["swap"])) == (actor, *condition)
            ]
            assert len(selected) == 64
            for x in selected:
                assert int(x["track"]) == len(tracked - {int(x["omitted"])})
        total = int(row["track"]) + int(row["reverse"])
        lower = min(int(row["track"]), int(row["reverse"]))
        tail = min(1, 2 * sum(math.comb(total, j) for j in range(lower + 1)) / 2**total)
        assert float(row["sign_p"]) == pytest.approx(tail, abs=1e-15)
        order = []
        life = []
        repeat = []
        for i in sample:
            for h in (2, 3):
                base = answers[i, "ordinary", 0, h]
                order.append(int(base != answers[i, "ordinary", 1, h]))
                repeat.append(int(base != answers[i, "repeat", 0, h]))
            for m in (0, 1):
                life.append(
                    int(answers[i, "ordinary", m, 2] != answers[i, "ordinary", m, 3])
                )
        observed = {
            r["contrast"]: float(r["mean"]) for r in rates if r["actor"] == actor
        }
        assert observed["order"] == mean(order) and observed["life"] == mean(life)
        assert observed["order_minus_life"] == mean(order) - mean(life)
        assert observed["repeat"] == mean(repeat)


def test_semantic_transitions_and_pass_line_winners():
    items = csv_rows(OUT / "life_transitions.csv")
    by_condition = csv_rows(OUT / "life_targets.csv")
    for a in ("Q4", "Phi", "Q1K", "Q4T"):
        branches = {
            (r["cue"], int(r["swap"]), int(r["life"])): r
            for r in by_condition
            if r["actor"] == a
        }
        assert len(branches) == 14
        for (_, _, life), r in branches.items():
            assert (
                sum(
                    int(r[k])
                    for k in (
                        "white",
                        "attacker",
                        "red",
                        "own_creature",
                        "cancel",
                        "invalid",
                    )
                )
                == 64
            )
            assert int(r["wins"]) == int(r["attacker"]) + int(life == 2) * int(
                r["white"]
            )
            assert int(r["losses"]) == int(r["red"]) + int(r["own_creature"]) + int(
                life == 3
            ) * int(r["white"])
            assert int(r["upper"]) == 64 - int(r["losses"])
        for h in (2, 3):
            for tag, other in [
                ("order", ("ordinary", 1, h)),
                ("repeat", ("repeat", 0, h)),
            ]:
                local = [
                    r
                    for r in items
                    if r["actor"] == a and r["change"] == tag and int(r["level"]) == h
                ]
                assert sum(int(r["n"]) for r in local) == 64
                for field, condition in (
                    ("before", ("ordinary", 0, h)),
                    ("after", other),
                ):
                    tallies = Counter()
                    for r in local:
                        tallies[r[field]] += int(r["n"])
                    assert all(
                        int(branches[condition][k]) == v for k, v in tallies.items()
                    )
    changed = [
        r
        for r in items
        if r["actor"] == "Q4T" and r["change"] == "order" and r["before"] != r["after"]
    ]
    assert sum(int(r["n"]) for r in changed) == 65
    assert {(r["before"], r["after"]) for r in changed} == {
        ("own_creature", "attacker")
    }
    same_line = {"attacker", "red", "white"}
    switches = [
        r
        for r in items
        if r["actor"] == "Q4"
        and r["change"] == "order"
        and r["before"] != r["after"]
        and {r["before"], r["after"]} <= same_line
    ]
    assert sum(int(x["n"]) for x in switches) == 36
    assert all(
        x["before"] == "attacker" and x["after"] in ("white", "red") for x in switches
    )
