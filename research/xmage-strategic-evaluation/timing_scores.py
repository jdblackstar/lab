"""Test whether giving a table one timing flag improves imitation. TIMING.md."""

from collections import Counter
from itertools import product

import numpy as np

from common import OUT, RNG, csv_rows, write_csv, write_json, block_weights, ci
from casting import ACTORS, TEACHER, FILES, original, verify
from imitation import COPY, SCRIPT, read as earlier, key
from menu_agreement import scores
from menu_stalls import ledger, FILE
from timing_games import ARMS, tag, read
from layout_scores import intervals

DECKS = {"both": slice(None), "White": slice(0, 2), "Red": slice(2, 4)}
CONTRASTS = {
    "timing_in_sampled": ("timed", "sampled"),
    "timing_in_modal": ("timed_mode", "mode"),
    "mode_in_original": ("mode", "sampled"),
    "mode_in_timed": ("timed_mode", "timed"),
}


def decisions(a):
    held, train = original(a, "test"), original(a, "fit")
    parts = verify(a, csv_rows(FILES[a, "fit"]) + csv_rows(FILES[a, "test"]))
    exact, comparison = [], []
    for part, groups in parts.items():
        for bit in (0, 1):
            counts = groups.get((bit, ("cast", "pass")), {})
            n = sum(counts.values())
            exact.append(
                dict(
                    actor=a,
                    part=part,
                    main=bit,
                    cast=counts.get(0, 0),
                    passed=counts.get(1, 0),
                    total=n,
                    rate=counts.get(0, 0) / n if n else None,
                )
            )
    # The set of recorded teacher questions and answers never changes.
    cast = {(tag(m), k): d for (m, k), d in parts["test"].items()}
    other = {k: d for k, d in held.items() if "cast" not in k[1]}
    for g, evaluation in [("cast", cast), ("all", {**cast, **other})]:
        for state in (False, True):
            rules = dict(train)
            extra = 0
            for (b, k), d in cast.items():
                if state and (b - tag(0), k) in parts["fit"]:
                    rules[b, k] = parts["fit"][b - tag(0), k]
                    extra += sum(d.values())
                elif (0, k) in train:
                    rules[b, k] = train[0, k]
            result = scores(evaluation, rules, a, False)
            comparison.append(
                dict(
                    actor=a,
                    menus=g,
                    flag=int(state),
                    split_hits=extra,
                    calls=result["calls"],
                    mode=result["mode"],
                    draw=result["draw"],
                    seen=result["seen"],
                )
            )
    return exact, comparison


def existing():
    r, s = earlier("raid_test")
    bot = [x for x in r + s if x["left"] == COPY]
    llm = [
        x
        for x in ledger() + csv_rows(FILE)
        if x["left"] == "Q4" and x["right"] == SCRIPT
    ]
    assert len(llm) == len(bot) == 2048
    return {"Raid": bot, "Q4": llm}


def panel(rows, reps):
    y = np.full((128, 4, reps), np.nan)
    limit = np.zeros_like(y, bool)
    selections = Counter()
    seen = set()
    for r in rows:
        _, b, seed, role, d = key(r)
        pos = (seed - 8101, role, d)
        assert pos not in seen and b == SCRIPT
        seen.add(pos)
        if r["stop"]:
            assert r["stop"] == "a"
            y[pos] = 0
            limit[pos] = True
        elif "score" in r:
            assert int(r["audit"]) == 1
            y[pos] = float(r["score"])
            selections["finished"] += 1
            selections["casts"] += int(r["left_casts"])
            selections["zero"] += int(int(r["left_casts"]) == 0)
        selections["stalls"] += int("score" not in r)
    assert seen == set(np.ndindex(y.shape))
    lo, hi = np.nan_to_num(y), np.nan_to_num(y, nan=1)
    n = selections["finished"]
    sums = dict(
        games=y.size,
        audited=y.size - selections["stalls"],
        stalls=selections["stalls"],
        caps=int(limit.sum()),
        unknown=int(np.isnan(y).sum()),
        points=lo.sum(),
        low=lo.mean(),
        high=hi.mean(),
        not_stopped=n,
        cast_choices=selections["casts"],
        cast_choices_per_game=selections["casts"] / n if n else None,
        no_cast_choice=selections["zero"],
    )
    return np.stack(
        (lo.mean(-1), hi.mean(-1), np.maximum(hi, limit).mean(-1)), axis=2
    ), sums


def contrast(x, y, w):
    # Axis two gives low, high, and high if table losses to limits were also unknown.
    n = len(x)
    low = (x[:, :, 0] - y[:, :, 1]).mean(1)
    high = (x[:, :, 1] - y[:, :, 0]).mean(1)
    stop_low = (x[:, :, 0] - y[:, :, 2]).mean()
    stop_high = (x[:, :, 2] - y[:, :, 0]).mean()
    ok = low == high
    a, b = intervals(low, high)
    c, d = intervals(low[ok], high[ok]) if ok.sum() > 1 else (None, None)
    lo, hi = None, None
    if a is not None:
        boot = ci(w @ np.column_stack((low, high)))
        lo, hi = boot[0, 0], boot[1, 1]
    ldrop, rdrop = (low.sum() - low) / (n - 1), (high.sum() - high) / (n - 1)
    result = dict(
        low=low.mean(),
        high=high.mean(),
        t_low=a,
        t_high=b,
        boot_low=lo,
        boot_high=hi,
        complete=int(ok.sum()),
        complete_mean=low[ok].mean() if ok.any() else None,
        complete_low=c,
        complete_high=d,
        stop_low=stop_low,
        stop_high=stop_high,
        omit_min=ldrop.min(),
        omit_max=rdrop.max(),
    )
    return result, ldrop, rdrop


def decision(x):
    if x["complete"] < 120 or x["complete_low"] is None:
        return "inconclusive"
    if x["low"] >= 0.05 and x["t_low"] > 0:
        return "increase"
    if x["high"] <= -0.05 and x["t_high"] < 0:
        return "decrease"
    if x["t_low"] > -0.05 and x["t_high"] < 0.05:
        return "small"
    return "inconclusive"


def results(now, baseline):
    groups = {(a, "sampled"): r for a, r in baseline.items()}
    for r in now:
        a, arm = r["left"].split(".")
        assert a in ACTORS and arm in ARMS
        groups.setdefault((a, arm), []).append(r)
    totals, contrasts, drops = [], [], []
    w = block_weights(128, 50000, RNG + 3743)
    for a in ACTORS:
        data = {}
        for arm, reps in {"sampled": 4, **ARMS}.items():
            data[arm], total = panel(groups[a, arm], reps)
            totals.append(dict(actor=a, arm=arm, **total))
        for (label, (new, old)), (deck, index) in product(
            CONTRASTS.items(), DECKS.items()
        ):
            title = dict(actor=a, deck=deck, contrast=label)
            row, low, high = contrast(data[new][:, index], data[old][:, index], w)
            contrasts.append(dict(**title, **row))
            drops.extend(
                dict(**title, omitted=8101 + i, low=x, high=y)
                for i, (x, y) in enumerate(zip(low, high, strict=True))
            )
    (main,) = [
        r
        for r in contrasts
        if r["actor"] == TEACHER
        and r["deck"] == "both"
        and r["contrast"] == "timing_in_sampled"
    ]
    return totals, contrasts, drops, dict(decision=decision(main), **main)


def study():
    casts, agreement = [], []
    for a in ACTORS:
        x, y = decisions(a)
        casts.extend(x)
        agreement.extend(y)
    totals, effects, drops, out = results(read(), existing())
    write_csv(OUT / "timing_cast.csv", casts)
    write_csv(OUT / "timing_agreement.csv", agreement)
    write_csv(OUT / "timing_scores.csv", totals)
    write_csv(OUT / "timing_changes.csv", effects)
    write_csv(OUT / "timing_loo.csv", drops)
    write_json(OUT / "timing_primary.json", out)


if __name__ == "__main__":
    study()
