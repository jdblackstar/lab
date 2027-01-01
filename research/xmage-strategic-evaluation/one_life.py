"""One digit of opponent life versus the order of unrelated options."""

import argparse
from itertools import product
import json
import random

import numpy as np

from cancel_probe import render
from common import DATA, OUT, RNG, csv_rows, write_csv
from life_sources import CASES, CHECKS, VIEW, FIRST, validate_pair
from local_models import MARKER, KEEP, TARGET, grammar
from probe import dispatch, sample_reply
from tactic import MODELS

FILES = {name: DATA / f"life_{name}.csv" for name in MODELS}
CUES = {
    "ordinary": "",
    "goal": "Win with this Shock if possible. Otherwise survive the current combat. Assume both players will pass after payment.",
    "rule": "If the opponent has 2 life or less, target the opponent with Shock. Otherwise target the attacking creature.",
}
CONDITIONS = [*product(CUES, (0, 1)), ("repeat", 0)]


def sample():
    table, checks = csv_rows(CASES), csv_rows(CHECKS)
    selected = {}
    assert len(table) == len({x["seed"] for x in table})
    for cell in range(4):
        rows = [x for x in table if int(x["cell"]) == cell]
        assert 1 <= len(rows) <= 128
        successes = 0
        for j, r in enumerate(rows):
            seed = int(r["seed"])
            assert seed == FIRST + cell + 4 * j and successes < 16
            if r["reason"]:
                assert r["reason"] == "turn_limit" and not r["low"] and not r["high"]
                continue
            assert int(r["white"]) == 3 - cell // 2 and int(r["attacker"]) in (0, 1)
            assert int(r["decision"]) > 0 and 0 < int(r["turn"]) <= 72
            assert (
                all(len(bytes.fromhex(r[k])) == 32 for k in ("low", "high"))
                and r["low"] != r["high"]
            )
            selected[seed] = dict(r, no_reply=True)
            successes += 1
        assert successes == 16 or len(rows) == 128
    assert all(0 <= int(r["cell"]) < 4 for r in table)
    pending = set(product(selected, (2, 3), range(4)))
    for c in checks:
        s, h, j = [int(c[k]) for k in ("seed", "life", "choice")]
        pending.remove((s, h, j))
        r = selected[s]
        now = h == 2 and j == int(r["white"])
        defended = j == int(r["attacker"])
        assert int(c["survived"]) == defended and int(c["win_now"]) == now
        assert int(c["red_win"]) == (defended or now)
        assert int(c["red_life"]) == 2 * (defended or now)
        assert int(c["white_life"]) == h - 2 * (j == int(r["white"])) - 5 * defended
        assert c["white_options"] == "0" and c["audit"] == "1"
        assert c["red_options"] in ("0", "1")
        r["no_reply"] &= c["red_options"] == "0"
        after = int(c["decisions"]) - int(r["decision"])
        assert after >= 3 and (not now or after == 3)
    assert not pending
    return dict(sorted(selected.items()))


def jobs(selected):
    rng = random.Random(RNG + 4351)
    tasks = []
    for seed in sorted(selected):
        draw = rng.randrange(2**31)
        tasks.extend((seed, draw, h, c, b) for h, (c, b) in product((2, 3), CONDITIONS))
    rng.shuffle(tasks)
    return tasks


def prompt(case, cue, swap):
    system, user = render(case["messages"], swap)
    if cue in ("repeat", "ordinary"):
        return [system, user]
    head, menu = user["content"].rsplit(MARKER, 1)
    return [system, dict(user, content=head + "\n" + CUES[cue] + MARKER + menu)]


def schedule():
    selected = sample()
    prompts = {}
    for s, r in selected.items():
        d = json.loads((VIEW / f"{s}.json").read_text())
        assert d["seed"] == s
        pair = d["cases"]
        validate_pair(s, pair)
        for h, k in ((2, "low"), (3, "high")):
            c = pair[h - 2]
            assert r[k] == c["sha256"] and int(r["decision"]) == c["decision"]
            assert all(c[t] == int(r[t]) for t in ("white", "attacker", "turn"))
            for cue, swap in CONDITIONS:
                ms = prompt(c, cue, swap)
                u = ms[1]["content"]
                base = c["messages"][1]["content"]
                assert grammar(u, "index") == grammar(base, "hybrid")
                white = int(r["white"])
                menu = u.rsplit(MARKER, 1)[1].splitlines()
                assert menu[2:4] == base.rsplit(MARKER, 1)[1].splitlines()[2:4]
                assert c["labels"][white] in menu[white]
                prompts[s, h, cue, swap] = ms
                if h == 3:
                    other = prompts[s, 2, cue, swap]
                    low = "\n" + c["labels"][white] + ": life=2 "
                    high = low.replace("life=2", "life=3")
                    assert (
                        other[0] == ms[0]
                        and other[1]["content"].replace(low, high) == u
                    )
            assert prompts[s, h, "ordinary", 0] == prompts[s, h, "repeat", 0]
    return [
        (s, draw, h, c, b, prompts[s, h, c, b]) for s, draw, h, c, b in jobs(selected)
    ]


def respond(client, url, name, task):
    s, draw, h, cue, swap, ms = task
    # Force the answer format on both layouts, even where cancel comes first.
    mode = {KEEP: "keep", TARGET: "index"}.get(name, "commit")
    result = sample_reply(client, url, name, ms, mode, draw, reply_cap=96)
    return dict(seed=s, life=h, cue=cue, swap=swap, **result)


def semantic(j, swapped):
    return 4 - j if swapped and j in (0, 4) else j


def codes(selected, rows):
    moves = {}
    for job, r in zip(jobs(selected), rows, strict=True):
        s, draw, h, cue, swap = job
        assert (s, draw, h, cue, swap) == (
            int(r["seed"]),
            int(r["rng"]),
            int(r["life"]),
            r["cue"],
            int(r["swap"]),
        )
        assert int(r["input"]) > 0 and 0 < int(r["output"]) <= 96
        valid = r["finish"] == "stop" and r["index"] in ("0", "1", "2", "3", "4")
        moves[s, cue, swap, h] = semantic(int(r["index"]), swap) if valid else -1
    return np.array(
        [
            [[moves[s, c, b, h] for h in (2, 3)] for c, b in CONDITIONS]
            for s in sorted(selected)
        ]
    )


def summarize(x, y):
    """Column zero has life 2. Column one has life 3."""
    low, high = x.T
    white, attacker = y.T
    ok = x == y
    missing = x < 0
    assert x.shape == y.shape and x.shape[1:] == (2,)
    return dict(
        deals=len(y),
        invalid=missing.sum(),
        cancellations=(x == 4).sum(),
        correct=ok.sum(),
        max_correct=(ok | missing).sum(),
        track=ok.all(1).sum(),
        max_track=(ok | missing).all(1).sum(),
        reverse=(x == y[:, ::-1]).all(1).sum(),
        same=((low == high) & (low >= 0)).sum(),
        white_low=(low == white).sum(),
        white_high=(high == white).sum(),
        attacker_low=(low == attacker).sum(),
        attacker_high=(high == attacker).sum(),
        win_both=(((low == white) | (low == attacker)) & (high == attacker)).sum(),
    )


def primary(summary):
    from scipy.stats import binomtest

    n = int(summary["deals"])
    f = int(summary["track"])
    b = int(summary["reverse"])
    margin = np.sqrt(np.log(4 / 0.05) / (2 * n))
    low = max(f / n - margin, 0)
    high = min(summary["max_track"] / n + margin, 1)
    result = "inconclusive"
    valid = n == 64 and not summary["invalid"]
    if not valid:
        result = "descriptive"
    elif low > 0.5 and summary["correct"] >= 1.5 * n:
        result = "reliable"
    elif high < 0.5:
        result = "below"
    return dict(
        estimate=f / n,
        lower=low,
        upper=high,
        zero_upper=1 - (0.05 / 4) ** (1 / n) if not summary["max_track"] else "",
        reliability=result,
        sign_p=binomtest(f, f + b).pvalue if valid and f + b else 1.0,
    )


def dependent(x, y):
    """One row per shuffle. Every contrast is paired before resampling."""

    def ok(i):
        return (x[:, i] == y).all(1).astype(int)

    layouts = (x[:, 0] != x[:, 1]).mean(1)
    life = (x[:, :2, 0] != x[:, :2, 1]).mean(1)
    return dict(
        order=layouts,
        life=life,
        repeat=(x[:, 0] != x[:, -1]).mean(1),
        order_minus_life=layouts - life,
        goal_minus_ordinary=ok(2) - ok(0),
        rule_minus_ordinary=ok(4) - ok(0),
        swap_minus_ordinary=ok(1) - ok(0),
    )


def weights(cell, reps=50000):
    from common import block_weights

    w = np.zeros((reps, len(cell)))
    for j in range(4):
        group = np.flatnonzero(cell == j)
        if len(group):
            w[:, group] = (
                block_weights(len(group), reps, seed=RNG + 9362 + j)
                * len(group)
                / len(cell)
            )
    np.testing.assert_allclose(w.sum(1), 1)
    return w


def analyze(selected, replies):
    from common import ci, holm

    seed = np.array(sorted(selected))
    cell = (seed - FIRST) % 4
    y = np.array([[int(selected[s][k]) for k in ("white", "attacker")] for s in seed])
    assert (y[:, 0] == 3 - cell // 2).all() and np.isin(y[:, 1], (0, 1)).all()
    fixed = np.array([selected[s]["no_reply"] for s in seed])
    groups = {"all": np.ones(len(seed), bool), "no_response": fixed}
    groups.update({str(k): cell == k for k in range(4)})
    counts, tests, effects, drops = [], [], [], []
    w = weights(cell)
    for actor in MODELS:
        x = codes(selected, replies[actor])
        for j, (cue, swap) in enumerate(CONDITIONS):
            for label, keep in groups.items():
                stats = summarize(x[keep, j], y[keep])
                counts.append(
                    dict(actor=actor, cue=cue, swap=swap, subset=label, **stats)
                )
                if j == 0 and label == "all":
                    tests.append(dict(actor=actor, **stats, **primary(stats)))
            for i, s in enumerate(seed):
                stats = summarize(np.delete(x[:, j], i, 0), np.delete(y, i, 0))
                drops.append(dict(actor=actor, cue=cue, swap=swap, omitted=s, **stats))
        if not (x < 0).any():
            for label, values in dependent(x, y).items():
                lo, hi = ci(w @ values) if np.ptp(values) > 0 else ("", "")
                deleted = (values.sum() - values) / (len(values) - 1)
                effects.append(
                    dict(
                        actor=actor,
                        contrast=label,
                        mean=values.mean(),
                        lo=lo,
                        hi=hi,
                        omit_min=deleted.min(),
                        omit_max=deleted.max(),
                    )
                )
    for test, p in zip(tests, holm([r["sign_p"] for r in tests]), strict=True):
        test["holm"] = p
        test["directional"] = int(test["track"] > test["reverse"] and p < 0.05)
    return tests, counts, effects, drops


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "run", "results"))
    parser.add_argument("actor", choices=tuple(MODELS), nargs="?")
    options = parser.parse_args()
    if (options.command == "run") != (options.actor is not None):
        parser.error("Specify one controller only when sampling")
    if options.command == "check":
        print(
            "Validated",
            len(sample()),
            "paired deals,",
            len(schedule()),
            "requests per controller",
        )
    elif options.command == "run":
        dispatch(MODELS[options.actor], FILES[options.actor], schedule(), respond)
    else:
        outputs = analyze(sample(), {a: csv_rows(f) for a, f in FILES.items()})
        for label, rows in zip(
            ("primary", "counts", "effects", "loo"), outputs, strict=True
        ):
            if rows:
                write_csv(OUT / f"life_{label}.csv", rows)
