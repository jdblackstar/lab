"""Independent checks of layout, action set and counts on actual decisions."""

from collections import Counter
from itertools import product

import pytest

from aim_index import alternatives
from common import DATA, OUT, csv_rows
from local_models import MARKER
import target_scope


@pytest.mark.parametrize("num", [1, 2, 3, 8, 10, 13, 25])
@pytest.mark.parametrize("integer", [False, True])
def test_unambiguous_answers_at_every_position(num, integer):
    text = MARKER + "\n".join(
        [f'  {j}: target | quoted "{j}" | extra spaces' for j in range(num)]
        + [f"  {num}: cancel | Cancel"]
    )
    answers = alternatives(text, integer)
    assert len(answers) == num + 1
    for i, a in enumerate(answers):
        assert a.endswith('<answer>{"action": ' + str(i) + "}</answer>")
        assert a.startswith("I choose") == (not integer)


def test_archive_is_separate_from_published_and_local():
    rows = csv_rows(DATA / "target_scope.csv")
    target_scope.check(rows)
    d = {(r["phase"], r["subset"], r["menu"]): r for r in rows}

    def total(phases, key, menu="all", subset="all"):
        return sum(int(d[p, subset, menu][key]) for p in phases)

    pair = ["H55", "S55"]
    assert [
        total(pair, k)
        for k in ("games", "reached", "decisions", "white", "white_field")
    ] == [16, 16, 50, 33, 17]
    assert total(pair, "white", "players_only") == 19
    assert total(pair, "white", "permanents_available", "first_in_range") == 3
    for p, expected in [
        ("formatT", (298, 358, 0, 523)),
        ("formatB", (331, 348, 128, 688)),
    ]:
        assert (
            tuple(
                total([p], k, s)
                for s, k in product(
                    ("players_only", "permanents_available"), ("white", "decisions")
                )
            )
            == expected
        )


def test_integer_alternative_counts_and_meanings():
    rows = csv_rows(DATA / "aim_indices.csv")
    assert len(rows) == 2342 and sum(int(r["answers"]) for r in rows) == 11067
    assert all(r["order"].split()[-3:] == ["self", "other", "cancel"] for r in rows)
    changed = []
    for phase, hit, n, other in [
        ("formatT", 79, 129, 532),
        ("targetNewK", 35, 54, 123),
        ("targetNewP", 27, 42, 183),
    ]:
        cases = [r for r in rows if r["phase"] == phase]
        player = [r for r in cases if int(r["answers"]) == 3]
        extra = [r for r in cases if int(r["answers"]) > 3]
        assert (sum(int(r["index"]) == 1 for r in player), len(player), len(extra)) == (
            hit,
            n,
            other,
        )
        assert all(int(r["index"]) != int(r["answers"]) - 2 for r in extra)
        changed += extra
    assert len({(r["phase"], r["seed"], r["role"]) for r in changed}) == 365
    assert sum(int(r["index"]) == 0 for r in changed) == 688
    empty = {int(r["answers"]) - 2 for r in changed}
    chosen = {int(r["index"]) for r in changed}
    assert empty & chosen == {2, 3, 4, 5, 6, 8}


def test_controller_order_contrasts_from_index_without_target_labels():
    cases = {(r["seed"], r["role"]): r for r in csv_rows(DATA / "aim_positions.csv")}
    assert len(cases) == 100
    selected = Counter()
    for key, r in cases.items():
        n = int(r["choices"])
        assert int(r["white"]) == int(r["white_new"]) == n - 2
        if n > 3:
            assert int(r["red"]) == int(r["red_new"]) == n - 3
    for r in csv_rows(DATA / "cancel_probe.csv"):
        k = (r["seed"], r["role"])
        if k not in cases:
            continue
        assert cases[k]["choices"] == r["choices"]
        if cases[k]["white"] == r["index"]:
            selected[int(r["choices"]) > 3, int(r["first"]), r["mode"]] += 1
    table = csv_rows(OUT / "aim_fixed.csv")
    assert len(table) == 8
    for r in table:
        assert (
            int(r["other"])
            == selected[int(r["permanents"]), int(r["swapped"]), r["response"]]
        )
    decisions = [k for k, v in cases.items() if int(v["choices"]) > 3]
    assert len(decisions) == 66 and len({s for s, _ in decisions}) == 46
    assert [
        selected[True, order, f] for order, f in product(range(2), ("label", "index"))
    ] == [15, 0, 51, 43]
