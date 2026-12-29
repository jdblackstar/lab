"""Paired opening-hand interventions from KEEP.md. No actions enter a game."""

import argparse
from itertools import product
import json
import random

from common import DATA, OUT, csv_rows, write_csv
from local_models import MARKER, Q1, Q4, PRIVATE, grammar
from probe import dispatch, sample_reply

MULL = "\nQuery ASK: Mulligan down to 6 cards?"
KEEP = "\nQuery ASK: Keep this 7-card hand?"
BASE = MULL + MARKER + "  0: no | No / keep\n  1: yes | Yes"
# (question, affirmative index). The displayed order changes with the index.
CONDITIONS = tuple(product(("verbatim", "mulligan", "keep"), range(2)))
SEEDS = range(5001, 5065)
ACTORS = {"Q1": Q1, "Q4": Q4}


def render(messages, question, yes):
    system, user = messages
    text = user["content"]
    assert system["role"] == "system" and user["role"] == "user"
    assert text.endswith(BASE) and (question, yes) in CONDITIONS
    suffix, labels = {
        "verbatim": (MULL, ["no | No / keep", "yes | Yes"]),
        "mulligan": (MULL, ["no | No / keep", "yes | Yes / mulligan"]),
        "keep": (KEEP, ["no | No / mulligan", "yes | Yes / keep"]),
    }[question]
    if not yes:
        labels.reverse()
    menu = "\n".join(f"  {i}: {label}" for i, label in enumerate(labels))
    new = text.removesuffix(BASE) + suffix + MARKER + menu
    rule, count = grammar(new, "commit")
    assert count == 2 and all(f" {label}. " in rule for label in labels)
    return [system, {**user, "content": new}]


def schedule():
    from trace_data import manifest_role

    verified = {
        (int(r["seed"]), int(r["role"]))
        for r in csv_rows(DATA / "prefix_audits.csv")
        if r["phase"] == "cal4" and r["kind"] == "cap"
    }
    cases = {}
    for path in (PRIVATE / "cal4/games").iterdir():
        info = json.loads((path / "internal/manifest.json").read_text())
        seed, role = info["seed"], manifest_role(info)
        if role != (seed - SEEDS.start) % 4:
            continue
        assert seed not in cases
        assert (path / "internal/result.json").is_file() or (seed, role) in verified
        with (path / "model-prompts.jsonl").open() as f:
            record = json.loads(next(f))
        assert record["player"] == "player_a" and record["decision"] in (1, 2)
        cases[seed] = record["messages"]
    assert set(cases) == set(SEEDS)
    tasks = []
    rng = random.Random(610293)
    for seed in SEEDS:
        sample = rng.randrange(2**31)
        for q, yes in CONDITIONS:
            tasks.append((seed, q, yes, sample, render(cases[seed], q, yes)))
    rng.shuffle(tasks)
    return tasks


def respond(client, url, name, task):
    seed, question, yes, sample, messages = task
    reply = sample_reply(client, url, name, messages, "commit", sample)
    assert reply["finish"] == "stop" and reply["index"] in (0, 1), (seed, question, yes)
    return dict(seed=seed, question=question, yes=yes, **reply)


def summarize(rows):
    import numpy as np

    from common import block_weights, ci
    from payoffs import bounded

    answers, samples = {}, {}
    for actor in ACTORS:
        for r in rows[actor]:
            seed, q, yes = int(r["seed"]), r["question"], int(r["yes"])
            key = actor, seed, q, yes
            choice = int(r["index"])
            assert key not in answers and choice in (0, 1) and r["finish"] == "stop"
            assert samples.setdefault(seed, r["rng"]) == r["rng"]
            answers[key] = int((choice == yes) != (q == "keep"))
    assert set(answers) == set(
        product(ACTORS, SEEDS, ("verbatim", "mulligan", "keep"), range(2))
    )
    counts, effects = [], []
    weights = block_weights(len(SEEDS))
    for actor in ACTORS:
        x = {}
        for q, yes in CONDITIONS:
            scores = np.array([answers[actor, s, q, yes] for s in SEEDS])
            idx = 1 - yes if q == "keep" else yes
            counts.append(
                dict(
                    model=actor,
                    question=q,
                    yes=yes,
                    mulligan_index=idx,
                    hands=len(scores),
                    mulligans=scores.sum(),
                )
            )
            x[q, idx] = scores
        # Use the *semantic* index of mulligan when pairing the two orderings.
        m0, m1 = (x["mulligan", i] for i in range(2))
        k0, k1 = (x["keep", i] for i in range(2))
        for term, values in (
            ("question", (m0 + m1 - k0 - k1) / 2),
            ("position", (m1 + k1 - m0 - k0) / 2),
        ):
            low, high = bounded((values + 1) / 2, 0.05 / 4)
            interval = ci(weights @ values) if np.ptp(values) else ("", "")
            effects.append(
                dict(
                    model=actor,
                    term=term,
                    change=values.mean(),
                    joint_low=2 * low - 1,
                    joint_high=2 * high - 1,
                    boot_low=interval[0],
                    boot_high=interval[1],
                )
            )
    return counts, effects


def main(mode):
    paths = {k: DATA / f"keep{k[1]}.csv" for k in ACTORS}
    if mode == "run":
        tasks = schedule()
        for k, name in ACTORS.items():
            dispatch(name, paths[k], tasks, respond)
    else:
        counts, effects = summarize({k: csv_rows(p) for k, p in paths.items()})
        write_csv(OUT / "keep_counts.csv", counts)
        write_csv(OUT / "keep_effects.csv", effects)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["run", "results"])
    main(parser.parse_args().mode)
