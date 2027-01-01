"""Measure correspondence of the menu tables with real held-out replies."""

import argparse
from collections import Counter, defaultdict
import json

from common import DATA, OUT, csv_rows, write_csv
from finish import folders
from localfit import DIRECT, SCRIPT
from menu_policy import UNDO, first, signature, tables
from trace_data import SEATS

TEST = DATA / "action_counts_test.csv"


def cells():
    for phase in ["formatB", *DIRECT]:
        group = "script" if phase == "formatB" else "pairs"
        rows = csv_rows(DATA / f"{phase}.csv")
        games = {
            (phase, int(r["seed"]), int(r["role"])): r
            for r in rows
            if group == "script" or int(r["seed"]) <= 6048
        }
        assert len(games) == (512 if group == "script" else 192)
        yield phase, group, games


def extract():
    counts = Counter()
    for phase, group, expected in cells():
        for k, path in folders(phase):
            if group == "pairs" and k[1] > 6048:
                continue
            game = expected.pop(k)
            actors = dict(zip(SEATS, (game["left"], game["right"]), strict=True))
            checks = Counter()
            with (path / "model-prompts.jsonl").open() as f:
                requested = {x["decision"]: x["player"] for x in map(json.loads, f)}
            with (path / "internal/decisions.jsonl").open() as f:
                for r in map(json.loads, f):
                    o, a = r["observation"], r["selected"]
                    seat = o["player"]
                    actor = actors[seat]
                    if actor == SCRIPT or len(o["actions"]) == 1:
                        continue
                    assert requested.pop(r["decision"]) == seat
                    flag, kinds = signature(o)
                    i = a["index"]
                    assert kinds[i] == a["kind"]
                    counts[group, actor, flag, kinds, i] += 1
                    checks[seat, "attempts"] += 1
                    checks[seat, "zero"] += i == 0
                    checks[seat, "mulligans"] += flag and kinds[i] == "yes"
            for seat, actor in actors.items():
                if actor != SCRIPT:
                    checks[seat, "unsent"] = list(requested.values()).count(seat)
                    for field in ("attempts", "zero", "mulligans", "unsent"):
                        assert checks[seat, field] == int(game[seat[-1] + "_" + field])
        assert not expected
        print("checked", phase, sum(counts.values()), flush=True)
    return [
        dict(group=g, actor=a, opening=m, kinds=" ".join(k), index=i, count=n)
        for (g, a, m, k, i), n in sorted(counts.items())
    ]


def scores(test, trained, actor, skip_forced):
    s = Counter()
    for (opening, kinds), choices in test.items():
        valid = [
            i
            for i, k in enumerate(kinds)
            if k not in UNDO and not (opening and actor == "Q1K" and k == "yes")
        ]
        assert len(kinds) >= 2 and set(choices) <= set(valid)
        if skip_forced and len(valid) == 1:
            continue
        rule = first(kinds)
        freq = trained.get((opening, kinds))
        n = sum(choices.values())
        s["calls"] += n
        s["seen"] += n * bool(freq)
        if not freq:
            freq = {rule: 1}
        assert set(freq) <= set(valid)
        mode = min(freq, key=lambda i: (-freq[i], i))
        s["mode"] += choices.get(mode, 0)
        s["priority"] += choices.get(rule, 0)
        s["uniform"] += n / len(valid)
        s["hindsight"] += max(choices.values())
        for i, v in choices.items():
            s["draw"] += v * freq.get(i, 0) / sum(freq.values())
            s["unsupported"] += v * (i not in freq)
    total = s.pop("calls")
    return dict(calls=total, **{k: v / total for k, v in s.items()})


def analyze(rows, *, multiple_targets=False):
    training = tables()
    groups = defaultdict(lambda: defaultdict(dict))
    totals, zero = Counter(), Counter()
    for _, group, games in cells():
        for g in games.values():
            for label, seat in (("left", "a"), ("right", "b")):
                if g[label] != SCRIPT:
                    totals[group, g[label]] += int(g[seat + "_attempts"])
                    zero[group, g[label]] += int(g[seat + "_zero"])
    for r in rows:
        key = r["group"], r["actor"]
        flag, i, n = (int(r[k]) for k in ("opening", "index", "count"))
        table = groups[key][flag, tuple(r["kinds"].split())]
        assert flag in (0, 1) and n > 0 and i not in table
        table[i] = n
        totals[key] -= n
        zero[key] -= n * (i == 0)
    assert (
        groups.keys() == totals.keys()
        and not any(totals.values())
        and not any(zero.values())
    )
    if multiple_targets:
        # A separate, exploratory slice. This can include cards returned
        # after a mulligan and offers with a cancel action.
        groups = {
            key: {m: counts for m, counts in t.items() if m[1].count("target") >= 2}
            for key, t in groups.items()
        }
    return [
        dict(
            group=g,
            actor=a,
            skip_forced=int(skip),
            **scores(choices, training[a], a, skip),
        )
        for (g, a), choices in sorted(groups.items())
        for skip in ((False,) if multiple_targets else (False, True))
    ]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--extract", action="store_true")
    if cli.parse_args().extract:
        if TEST.exists():
            raise FileExistsError(TEST)
        rows = extract()
        analyze(rows)
        write_csv(TEST, rows)
    held_out = csv_rows(TEST)
    write_csv(OUT / "menu_agreement.csv", analyze(held_out))
    write_csv(
        OUT / "menu_multiple_targets.csv", analyze(held_out, multiple_targets=True)
    )
