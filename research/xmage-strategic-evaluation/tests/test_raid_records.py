"""Validate the control against per-game observed actions and outcome bounds."""

from collections import Counter, defaultdict
import json
from statistics import mean
import pytest

from common import DATA, OUT, csv_rows


def ledgers(stage):
    rows = csv_rows(DATA / (stage + ".csv"))
    f = DATA / (stage + "_stalls.csv")
    return rows + (csv_rows(f) if f.exists() else [])


def check_choices(rows, totals):
    gathered = Counter()
    for r in rows:
        values = json.loads(r["choices"])
        if r["left"] != "Raid":
            assert not values
            continue
        assert sum(t[-1] for t in values) == int(r["a_calls"])
        for m, k, i, n in values:
            gathered[m, k, i] += n
    assert gathered == {
        (int(r["opening"]), r["kinds"], int(r["index"])): int(r["count"])
        for r in csv_rows(totals)
    }
    return gathered


def test_raid_readback_and_endpoints():
    fit, observed = ledgers("raid_fit"), ledgers("raid_test")
    assert len(fit) == 256 and len(observed) == 2560
    earlier = check_choices(fit, DATA / "raid_counts.csv")
    later = check_choices(observed, OUT / "raid_choices.csv")
    totals = json.loads((OUT / "raid_summary.json").read_text())
    assert (
        sum(earlier.values()) == totals["fit_calls"]
        and sum(later.values()) == totals["agreement"]["calls"]
    )
    estim = csv_rows(OUT / "raid_comparisons.csv")
    drops = csv_rows(OUT / "raid_omissions.csv")
    for case in ("low", "high"):
        scores = defaultdict(list)
        for r in observed:
            is_raid = r["left"] == "Raid"
            if r["stop"]:
                assert r["stop"] == "a"
                score = 0
            elif "score" in r:
                score = float(r["terminal_score"])
            else:
                score = int((case == "high") == is_raid)
            scores[int(r["seed"]), is_raid].append(score)
        diff = {}
        for j in range(8101, 8229):
            assert len(scores[j, True]) == 4 and len(scores[j, False]) == 16
            diff[j] = mean(scores[j, True]) - mean(scores[j, False])

        def select(records):
            return [
                r
                for r in records
                if r["group"] == "Raid"
                and r["scenario"] == case
                and r["deck"] == "both"
            ]

        (r,) = select(estim)
        assert float(r["gap"]) == pytest.approx(mean(diff.values()), abs=1e-14)
        assert len(select(drops)) == 128
        for row in select(drops):
            assert float(row["gap"]) == pytest.approx(
                mean(v for k, v in diff.items() if k != int(row["omitted"])), abs=1e-14
            )


def test_comparison_on_the_same_question_frequencies():
    def load(path, who):
        out = defaultdict(Counter)
        for r in csv_rows(path):
            if r.get("actor", who) != who or r.get("group", "script") != "script":
                continue
            out[r["opening"], r["kinds"]][int(r["index"])] += int(r["count"])
        return out

    data = {
        "Q4": (
            load(DATA / "action_counts_test.csv", "Q4"),
            load(DATA / "action_counts.csv", "Q4"),
        ),
        "Raid": (
            load(OUT / "raid_choices.csv", "Raid"),
            load(DATA / "raid_counts.csv", "Raid"),
        ),
    }
    for r in csv_rows(OUT / "raid_agreement.csv"):
        common = data["Q4"][0].keys() & data["Raid"][0].keys()
        if r["group"] == "multiple_targets":
            common = {key for key in common if key[1].split().count("target") >= 2}
        assert len(common) == int(r["common"])
        sample, fit = data[r["actor"]]
        assert sum(sample[k].total() for k in common) == int(r["included"])
        mode, draw = 0, 0
        for k in common:
            count = sample[k].total()
            if k in fit:
                c = fit[k]
            else:
                from menu_policy import first

                c = Counter({first(k[1].split()): 1})
            most = min(i for i in c if c[i] == max(c.values()))
            weight = mean(
                t[k].total() / sum(t[j].total() for j in common)
                for t, _ in data.values()
            )
            mode += weight * sample[k][most] / count
            draw += weight * sum(sample[k][i] * c[i] for i in c) / count / c.total()
        assert mode == pytest.approx(float(r["common_mode"]), abs=1e-14)
        assert draw == pytest.approx(float(r["common_draw"]), abs=1e-14)
