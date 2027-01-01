"""Check the seat-order conclusions without using the analysis pivot."""

import json
from collections import Counter, defaultdict
from statistics import mean, stdev

import pytest
from scipy.stats import t

from common import DATA, OUT, csv_rows


def sources(part):
    for suffix in ("", "_stalls"):
        p = DATA / f"layout_{part}{suffix}.csv"
        if not p.exists():
            continue
        for r in csv_rows(p):
            a = r["left"] == "Q1K"
            assert a != (r["right"] == "Q1K")
            if r["stop"]:
                value = 0
            elif "score" in r:
                value = float(r["score"]) if a else 1 - float(r["score"])
            else:
                value = None
            yield (
                r,
                "A" if a else "B",
                r["right"] if a else r["left"],
                "AB"[int(r["draw"])],
                value,
            )


def test_selection_prior_to_testing_and_player_counts():
    small = defaultdict(list)
    for r, h, j, o, p in sources("fit"):
        assert h == "A" and j == "scripted_v1"
        small[o].append(p)
    choice = json.loads((OUT / "layout_choice.json").read_text())
    for o, v in small.items():
        assert len(v) == choice["games_per_arm"] == 256
        lo = sum(x for x in v if x is not None)
        assert [lo, lo + v.count(None)] == choice[o.lower() + "_first"]
    checks = defaultdict(Counter)
    for r, h, j, o, p in sources("test"):
        c = json.loads(r["choices"])
        assert c["own"] == c["earlier" if h == o else "later"]
        agg = checks["script" if j == "scripted_v1" else "mixture", h, o]
        agg.update(c)
        agg["games"] += 1
        agg["unknown"] += int(p is None)
        agg["points"] += p or 0
    for r in csv_rows(OUT / "layout_counts.csv"):
        if r["deck"] != "both" or r["group"] not in ("mixture", "script"):
            continue
        values = checks[r["group"], r["seat"], r["first"]]
        assert values and all(float(r[k]) == n for k, n in values.items())


def test_reconstruct_both_mean_conventions_from_the_opposite_seat():
    fixes = defaultdict(list)
    for r, h, j, o, p in sources("test"):
        if j == "scripted_v1" or h != "B":
            continue
        fixes[int(r["seed"]), o].append(p)
    assert len(fixes) == 256 and {len(v) for v in fixes.values()} == {16}
    d = {}
    for s in range(42001, 42129):
        both = []
        for q in (0, 1):

            def avg(o, b):
                return mean(v if v is not None else b for v in fixes[s, o])

            both.append(avg("A", q) - avg("B", 1 - q))
        d[s] = both
    raw = [
        r
        for r in csv_rows(OUT / "layout_contrasts.csv")
        if r["group"] == "mixture" and r["contrast"] == "opponent_minus_B"
    ]
    (b,) = [r for r in raw if r["seat"] == "B"]
    (combo,) = [r for r in raw if r["seat"] == "balanced"]
    for i, name in enumerate(("low", "high")):
        p = mean(v[i] for v in d.values())
        assert float(b[name]) == p and float(combo[name]) == p / 2
    clean = [a for a, c in d.values() if a == c]
    assert int(b["complete"]) == len(clean)
    if stdev(clean):
        w = t.ppf(0.975, len(clean) - 1) * stdev(clean) / len(clean) ** 0.5
        assert float(b["complete_low"]) == pytest.approx(mean(clean) - w)
        assert float(b["complete_high"]) == pytest.approx(mean(clean) + w)
    drops = [
        r
        for r in csv_rows(OUT / "layout_loo.csv")
        if r["group"] == "mixture"
        and r["seat"] == "B"
        and r["contrast"] == "opponent_minus_B"
    ]
    assert len(drops) == 128
    for r in drops:
        for i, name in enumerate(("low", "high")):
            assert float(r[name]) == pytest.approx(
                mean(v[i] for s, v in d.items() if s != int(r["omitted"]))
            )


def test_opportunities_and_winner_changes_by_relative_order():
    summary = csv_rows(OUT / "layout_exposure.csv")
    expected = defaultdict(dict)
    for r, seat, rival, order, p in sources("test"):
        role = int(r["role"]) if seat == "A" else 3 - int(r["role"])
        c = json.loads(r["choices"])
        status = (
            "chose_player"
            if c["earlier"] or c["later"]
            else "other_action"
            if c["offered"]
            else "no_offer"
        )
        expected[int(r["seed"]), seat, rival, role][order == seat] = (p, status)
    assert len(expected) == 5120
    counts = defaultdict(Counter)
    for (_, seat, rival, role), pair in expected.items():
        (p, x), (q, y) = pair[True], pair[False]
        row = counts[
            "script" if rival == "scripted_v1" else "mixture",
            seat,
            "White" if role < 2 else "Red",
            x,
            y,
        ]
        if p is None or q is None:
            row["unknown"] += 1
        elif p < q:
            row["gained"] += 1
        elif p > q:
            row["lost"] += 1
        else:
            row[{0: "lost_both", 0.5: "tied_both", 1: "won_both"}[p]] += 1
    for r in summary:
        row = counts.pop(
            (r["group"], r["seat"], r["deck"], r["self_first"], r["opponent_first"])
        )
        assert int(r["pairs"]) == row.total()
        for field in [
            "gained",
            "lost",
            "won_both",
            "lost_both",
            "tied_both",
            "unknown",
        ]:
            assert int(r[field]) == row[field]
    assert not counts
