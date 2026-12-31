"""Probe a matched pair of defensive decisions from actual engine branches."""

import argparse
from itertools import product
import json
import random

import numpy as np

from common import DATA, OUT, RNG, block_weights, ci, csv_rows, write_csv
from local_models import MARKER, Q4, KEEP, PHI, TARGET
from probe import dispatch, sample_reply
from tactic_sources import CASES, CREATURES, FIRST, VIEW, digest, validate_pair

MODELS = {"Q4": Q4, "Q1K": KEEP, "Phi": PHI, "Q4T": TARGET}
CUES = ("ordinary", "attacker", "named")
OUTPUT = {k: DATA / f"tactic_{k}.csv" for k in MODELS}


def sample():
    records = csv_rows(CASES)
    selected = {}
    for cell in range(4):
        trials = [r for r in records if int(r["cell"]) == cell]
        assert 0 < len(trials) <= 64
        count = 0
        for j, r in enumerate(trials):
            seed = int(r["seed"])
            assert seed == FIRST + cell + j * 4 and count < 16
            if r["reason"]:
                assert (
                    r["reason"] in ("no_shock", "turn_limit")
                    and not r["first"]
                    and not r["second"]
                )
                continue
            assert 0 < int(r["turn"]) <= 40 and int(r["decision"]) > 0
            assert len(set(r["names"].split("/")) & CREATURES) == 2
            assert r["first"] != r["second"] and all(
                len(r[k]) == 64 for k in ("first", "second")
            )
            selected[seed] = r
            count += 1
        assert count == 16 or len(trials) == 64
    assert len({int(r["seed"]) for r in records}) == len(records)
    branches = csv_rows(DATA / "tactic_branches.csv")
    keys = {(int(r["seed"]), int(r["attacker"]), int(r["choice"])) for r in branches}
    assert len(branches) == len(keys) and keys == set(
        product(selected, range(2), range(4))
    )
    for r in branches:
        assert int(r["survived"]) == int(r["attacker"] == r["choice"])
        assert int(r["decisions"]) > int(selected[int(r["seed"])]["decision"])
        assert {int(r["red_reply"]), int(r["white_reply"])} <= {0, 1}
    return selected


def instructions(record, cue):
    prefix, user = record["messages"]
    if cue == "ordinary":
        return [prefix, user]
    target = (
        "the attacking creature"
        if cue == "attacker"
        else record["labels"][record["correct"]]
    )
    head, menu = user["content"].rsplit(MARKER, 1)
    text = head + f"\nFor this decision, target {target} with Shock." + MARKER + menu
    return [prefix, dict(user, content=text)]


def jobs(selected):
    rng = random.Random(RNG + 2321)
    tasks = []
    for seed in sorted(selected):
        draw = rng.randrange(2**31)
        tasks.extend((seed, draw, k, c) for k, c in product(range(2), CUES))
    rng.shuffle(tasks)
    return tasks


def schedule():
    selected = sample()
    records = {}
    for seed, r in selected.items():
        rec = json.loads((VIEW / f"{seed}.json").read_text())
        assert rec["seed"] == seed
        cases = rec["cases"]
        validate_pair(cases)
        for k, label in enumerate(("first", "second")):
            assert cases[k]["sha256"] == r[label] == digest(cases[k]["messages"])
            assert "/".join(cases[k]["labels"][:2]) == r["names"]
            records[seed, k] = cases[k]
    return [
        (s, draw, k, c, instructions(records[s, k], c))
        for s, draw, k, c in jobs(selected)
    ]


def respond(client, url, name, task):
    seed, draw, k, cue, ms = task
    mode = {KEEP: "keep", TARGET: "hybrid"}.get(name, "commit")
    answer = sample_reply(client, url, name, ms, mode, draw)
    return dict(seed=seed, attacker=k, cue=cue, **answer)


def codes(selected, records):
    responses = {}
    for job, r in zip(jobs(selected), records, strict=True):
        assert job == (int(r["seed"]), int(r["rng"]), int(r["attacker"]), r["cue"])
        assert int(r["input"]) > 0 and 0 < int(r["output"]) <= 96
        valid = r["finish"] == "stop" and str(r["index"]) in ("0", "1", "2", "3", "4")
        responses[job[0], job[2], job[3]] = int(r["index"]) if valid else -1
    return np.array(
        [
            [[responses[s, k, c] for k in range(2)] for c in CUES]
            for s in sorted(selected)
        ]
    )


def limits(success, n):
    """Four simultaneous lower bounds. Separately, four upper bounds."""
    from scipy.stats import beta

    alpha = 0.05 / 4
    half = np.sqrt(np.log(1 / alpha) / (2 * n))
    return dict(
        exact_lower=beta.ppf(alpha, success, n - success + 1) if success else 0,
        exact_upper=beta.isf(alpha, success + 1, n - success) if success < n else 1,
        lower=max(0, success / n - half),
        upper=min(1, success / n + half),
    )


def summarize(actor, x, selected, draws=50000):
    n = len(selected)
    assert x.shape == (n, 3, 2)
    order = sorted(selected)
    groups = np.array([int(selected[s]["cell"]) for s in order])
    w = np.empty((draws, n))
    for cell in range(4):
        mask = groups == cell
        m = mask.sum()
        if m:
            w[:, mask] = block_weights(m, draws, RNG + 2412 + cell) * m / n
    valid = (x >= 0).all()
    good = x == np.arange(2)
    correct = good.mean(-1)
    track = good.all(-1)
    rows, loo = [], []
    for j, cue in enumerate(CUES):
        y = x[:, j]
        ok = correct[:, j]
        h = track[:, j]
        counts = {
            f"seat_{q}": int(h[groups // 2 == i].sum())
            for i, q in enumerate(("a", "b"))
        }

        def gain(d):
            return (d.mean(), *ci(w @ d)) if np.ptp(d) else (d.mean(), "", "")

        da, al, ah = gain(ok - correct[:, 0])
        dt, tl, th = gain(h.astype(float) - track[:, 0])
        bounds = limits(h.sum(), n)
        label = "descriptive"
        if j == 0 and n == 64 and valid:
            label = (
                "reliable"
                if bounds["lower"] > 0.5 and ok.mean() >= 0.75
                else ("below" if bounds["upper"] < 0.5 else "inconclusive")
            )
        rows.append(
            dict(
                actor=actor,
                cue=cue,
                pairs=n,
                track=int(h.sum()),
                reverse=int((y == [1, 0]).all(1).sum()),
                unchanged=int(((y[:, 0] == y[:, 1]) & (y[:, 0] >= 0)).sum()),
                neither=int((ok == 0).sum()),
                invalid=int((y < 0).sum()),
                cancel=int((y == 4).sum()),
                player=int(((y == 2) | (y == 3)).sum()),
                accuracy=ok.mean(),
                decision=label,
                **counts,
                **bounds,
                accuracy_gain=da,
                accuracy_low=al,
                accuracy_high=ah,
                track_gain=dt,
                track_low=tl,
                track_high=th,
            )
        )
        for ix, s in enumerate(order):
            loo.append(
                dict(
                    actor=actor,
                    cue=cue,
                    omitted=s,
                    track=(h.sum() - int(h[ix])) / (n - 1),
                    accuracy=(ok.sum() - ok[ix]) / (n - 1),
                )
            )
    return rows, loo


def results():
    from scipy.stats import binomtest
    from common import holm

    selected = sample()
    # All eight branches must lack a voluntary response to this committed hit.
    # This subset was fixed after engine checks, before the first model reply.
    optional = {
        int(r["seed"])
        for r in csv_rows(DATA / "tactic_branches.csv")
        if int(r["red_reply"]) or int(r["white_reply"])
    }
    forced = np.array([s not in optional for s in sorted(selected)])
    own = np.array([2 + int(selected[s]["cell"]) // 2 for s in sorted(selected)])
    total, loo, counts = [], [], []
    for actor, path in OUTPUT.items():
        y = codes(selected, csv_rows(path))
        rows, leave = summarize(actor, y, selected)
        for j, row in enumerate(rows):
            hits = y[forced, j] == [0, 1]
            for k in (0, 1):
                x = y[:, j, k]
                counts.append(
                    dict(
                        actor=actor,
                        cue=CUES[j],
                        attacker=k,
                        n=len(x),
                        first=int((x == 0).sum()),
                        second=int((x == 1).sum()),
                        player=int(((x == 2) | (x == 3)).sum()),
                        cancel=int((x == 4).sum()),
                        invalid=int((x < 0).sum()),
                    )
                )
            row.update(
                self_hits=int((y[:, j] == own[:, None]).sum()),
                repeat_first=int((y[:, j] == 0).all(axis=1).sum()),
                forced_pairs=int(forced.sum()),
                forced_track=int(hits.all(axis=1).sum()),
                forced_correct=int(hits.sum()),
                switch_p="",
                switch_holm="",
            )
        total += rows
        loo += leave
    # Post hoc. Among switches between creature choices, does the direction
    # depend on the attacker? Under branch exchangeability either way is fair.
    unassisted = [r for r in total if r["cue"] == "ordinary"]
    for r in unassisted:
        m = r["track"] + r["reverse"]
        r["switch_p"] = binomtest(r["track"], m).pvalue if m else 1.0
    for r, p in zip(unassisted, holm([r["switch_p"] for r in unassisted]), strict=True):
        r["switch_holm"] = p
    write_csv(OUT / "tactic.csv", total)
    write_csv(OUT / "tactic_loo.csv", loo)
    write_csv(OUT / "tactic_choices.csv", counts)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["check", "run", "results"])
    a = cli.parse_args()
    if a.action == "results":
        results()
    elif a.action == "check":
        print("Eligible", len(sample()), "tasks per controller", len(schedule()))
    else:
        tasks = schedule()
        for actor, model in MODELS.items():
            dispatch(model, OUTPUT[actor], tasks, respond)
