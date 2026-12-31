"""Independent count and score readback for the completed timing controls."""

import json
from collections import Counter, defaultdict
from itertools import product
from statistics import mean, stdev

import pytest
from scipy.stats import t
from common import DATA, OUT, csv_rows
from menu_policy import first


def table(a, p):
    out = defaultdict(Counter)
    for r in csv_rows(DATA / f"casting_{a}_{p}.csv"):
        out[r["main"], r["kinds"]][int(r["index"])] += int(r["count"])
    return out


def test_timing_help_on_exactly_the_recorded_cast_menus():
    rows = [r for r in csv_rows(OUT / "timing_agreement.csv") if r["menus"] == "cast"]
    for r in rows:
        name = r["actor"]
        fit, test = table(name, "fit"), table(name, "test")
        pooled = defaultdict(Counter)
        for (_, k), c in fit.items():
            pooled[k].update(c)
        count = correct = expected = 0
        for (bit, k), c in test.items():
            weights = fit.get((bit, k)) if int(r["flag"]) else None
            weights = weights or pooled.get(k) or Counter({first(k.split()): 1})
            guess = min(i for i, v in weights.items() if v == max(weights.values()))
            count += c.total()
            correct += c[guess]
            expected += sum(c[i] * weights[i] for i in c) / weights.total()
        assert int(r["calls"]) == count
        assert float(r["mode"]) == pytest.approx(correct / count)
        assert float(r["draw"]) == pytest.approx(expected / count)


def source(fn):
    for suffix in ("", "_stalls"):
        stem = fn + suffix
        f = DATA / (stem + ".csv")
        if f.exists():
            yield from csv_rows(f)


def test_all_imitations_are_weighted_by_role_within_the_original_deal():
    levels = defaultdict(list)
    for fn in ("menu_games", "raid_test", "timing_games"):
        # The earlier menu control uses menu_stalls rather than menu_games_stalls.
        data = list(source(fn))
        if fn == "menu_games":
            data += csv_rows(DATA / "menu_stalls.csv")
        for r in data:
            if r["right"] != "scripted_v1":
                continue
            name = r["left"]
            if fn == "timing_games":
                a, arm = name.split(".")
            elif name in ("RaidTable", "Q4"):
                a, arm = ("Raid" if name == "RaidTable" else "Q4"), "sampled"
            else:
                continue
            y = 0 if r["stop"] else (float(r["score"]) if "score" in r else None)
            levels[a, arm, int(r["seed"]), int(r["role"])].append(y)
    expected = set(
        product(
            ("Raid", "Q4"),
            ("mode", "sampled", "timed", "timed_mode"),
            range(8101, 8229),
            range(4),
        )
    )
    assert set(levels) == expected
    for (_, arm, _, _), v in levels.items():
        assert len(v) == (1 if arm.endswith("mode") else 4)
    for record in csv_rows(OUT / "timing_scores.csv"):
        a, arm = record["actor"], record["arm"]
        v = [y for (b, k, _, _), ys in levels.items() if (a, arm) == (b, k) for y in ys]
        assert len(v) == int(record["games"]) and int(record["unknown"]) == v.count(
            None
        )
        assert sum(x for x in v if x is not None) == float(record["points"])
    result = json.loads((OUT / "timing_primary.json").read_text())

    def deltas(missing_timed):
        out = []
        for s in range(8101, 8229):

            def value(arm, unk):
                return mean(
                    (x if x is not None else unk)
                    for k in range(4)
                    for x in levels["Raid", arm, s, k]
                )

            out.append(
                value("timed", missing_timed) - value("sampled", 1 - missing_timed)
            )
        return out

    a, b = deltas(0), deltas(1)
    assert result["low"] == mean(a) and result["high"] == mean(b)
    complete = [x for x, y in zip(a, b, strict=True) if x == y]
    assert result["complete"] == len(complete)
    assert result["complete_mean"] == pytest.approx(mean(complete))
    if stdev(complete):
        h = t.ppf(0.975, len(complete) - 1) * stdev(complete) / len(complete) ** 0.5
        assert result["complete_low"] == pytest.approx(mean(complete) - h)
        assert result["complete_high"] == pytest.approx(mean(complete) + h)
    omitted = [
        r
        for r in csv_rows(OUT / "timing_loo.csv")
        if r["actor"] == "Raid"
        and r["deck"] == "both"
        and r["contrast"] == "timing_in_sampled"
    ]
    assert len(omitted) == 128
    for r in omitted:
        j = int(r["omitted"]) - 8101
        assert float(r["low"]) == pytest.approx(mean(a[:j] + a[j + 1 :]))
        assert float(r["high"]) == pytest.approx(mean(b[:j] + b[j + 1 :]))
