"""Recompute control contrasts and predictive losses without the study estimators."""

from collections import Counter, defaultdict
from itertools import product
import json
import math
from statistics import mean, stdev

import pytest
from scipy.stats import t

from common import DATA, OUT, csv_rows


def entries(label):
    return csv_rows(DATA / f"{label}.csv")


def edge(row):
    return row["left"], row["right"]


def cell(row):
    return int(row["seed"]), int(row["role"])


def actual():
    games = {}
    for phase in (
        "direct41",
        "direct4k",
        "direct4p",
        "directp1",
        "directpk",
        "directk1",
    ):
        rows = [r for r in entries(phase) if int(r["seed"]) <= 6048]
        games[edge(rows[0])] = {cell(r): float(r["score"]) for r in rows}
    return games


def arrays():
    table = {}
    for r in entries("menu_games"):
        key = (*edge(r), *cell(r), int(r["draw"]))
        assert key not in table
        table[key] = float(r["score"])
        if r["stop"]:
            assert table[key] == (r["stop"] == "b")
        else:
            assert table[key] == float(r["terminal_score"])
    missing = {(*edge(r), *cell(r), int(r["draw"])) for r in entries("menu_stalls")}
    assert missing.isdisjoint(table)
    assert len(missing) + len(table) == 7168
    return table, missing


def test_all_control_rows_and_omissions():
    real = actual()
    for actor in ("Q4", "Priority"):
        real[actor, "scripted_v1"] = {
            cell(r): float(r["score"]) for r in entries("formatB")
        }
    table, missing = arrays()
    expected = Counter()
    drops = {}
    for r in csv_rows(OUT / "menu_loo.csv"):
        drops[(*edge(r), r["scenario"], int(r["omitted"]))] = float(r["difference"])
    for row in csv_rows(OUT / "menu_comparisons.csv") + csv_rows(
        OUT / "menu_complete_deals.csv"
    ):
        pair = edge(row)
        is_direct = row["group"] == "pairs"
        seeds = set(range(6001, 6049) if is_direct else range(8101, 8229))
        absent = [x for x in missing if x[:2] == pair]
        scenario = row.get("scenario")
        if not scenario:
            omitted = set(map(int, row["omitted"].split()))
            assert omitted == {k[2] for k in absent}
            seeds -= omitted
        else:
            assert int(row["unresolved"]) == len(absent)
            expected[pair] += 1
            assert (scenario == "complete") == (not absent)
            if absent:
                assert row["decision"] == "descriptive" and row["p"] == ""
        draws = range(1 if row["group"] == "priority" else 4)
        delta = {}
        roles = defaultdict(list)
        for s in sorted(seeds):
            values = []
            for k, d in product(range(4), draws):
                j = (*pair, s, k, d)
                if j in missing:
                    assert scenario in ("control_loss", "control_win")
                    z = int(scenario == "control_win")
                else:
                    z = table[j]
                difference = real[pair][s, k] - z
                roles[k // 2].append(difference)
                values.append(difference)
            delta[s] = mean(values)
        error = mean(delta.values())
        assert len(delta) == int(row["deals"])
        assert float(row["difference"]) == pytest.approx(error)
        assert float(row["gap_white"]) == pytest.approx(mean(roles[0]))
        assert float(row["gap_red"]) == pytest.approx(mean(roles[1]))
        alpha = 0.05 / (6 if is_direct else 1)
        h = (
            stdev(delta.values())
            / math.sqrt(len(delta))
            * t.isf(alpha / 2, len(delta) - 1)
        )
        assert float(row["t_low"]) == pytest.approx(error - h)
        assert float(row["t_high"]) == pytest.approx(error + h)
        if scenario:
            for i in seeds:
                assert drops.pop((*pair, scenario, i)) == pytest.approx(
                    mean(x for j, x in delta.items() if j != i)
                )
    assert not drops
    assert expected == {p: 1 + any(k[:2] == p for k in missing) for p in real}


@pytest.mark.parametrize("include_cap", [False, True])
def test_predictive_loss_holds_out_entire_shuffle(include_cap):
    real = actual()
    table, missing = arrays()
    if include_cap:
        for r in entries("menu_stalls"):
            if r["stop"] and edge(r) in real:
                k = (*edge(r), *cell(r), int(r["draw"]))
                missing.remove(k)
                table[k] = int(r["stop"] == "b")
    held = {s for a, b, s, _, _ in missing if (a, b) in real}
    info = json.loads((OUT / "menu_controls.json").read_text())["direct"]
    if include_cap:
        info = info["operational_sensitivity"]
    assert sorted(held) == info["omitted_seeds"]
    assert info["complete_seeds"] == 48 - len(held)
    seeds = sorted(set(range(6001, 6049)) - held)
    frozen = json.loads((OUT / "local_forecasts.json").read_text())
    scores = defaultdict(list)
    logs = defaultdict(list)
    for edge_ix, pair in enumerate(map(tuple, frozen["direct_order"])):
        totals = {
            s: [table[(*pair, s, k, d)] for k, d in product(range(4), repeat=2)]
            for s in seeds
        }
        for s in seeds:
            train = [y for j, values in totals.items() if j != s for y in values]
            predicted = {
                "star": frozen["probabilities"]["star"][edge_ix][0],
                "coin": 0.5,
                "table": (sum(train) + 0.5) / (len(train) + 1),
            }
            for source, outcomes in [
                ("real", [real[pair][s, k] for k in range(4)]),
                ("table", totals[s]),
            ]:
                for method, p in predicted.items():
                    for label in ("-".join(pair), "all"):
                        q = (source, method, label)
                        scores[q].extend((o - p) ** 2 for o in outcomes)
                        logs[q].extend(-math.log(p if o else 1 - p) for o in outcomes)
    for r in csv_rows(
        OUT / ("menu_operational.csv" if include_cap else "menu_brier.csv")
    ):
        q = r["target"], r["forecast"], r["edge"]
        assert float(r["brier"]) == pytest.approx(mean(scores.pop(q)), abs=1e-14)
        assert float(r["log_loss"]) == pytest.approx(mean(logs.pop(q)), abs=1e-14)
    assert not scores and not logs
