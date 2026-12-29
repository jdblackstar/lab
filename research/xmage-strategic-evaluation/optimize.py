"""Predeclared coordinate search on the fixed opponent, then frozen validation."""

from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, replace
import json

from arena import run, HERE
from policies import SCRIPT, STYLES, REFERENCES

SEARCH = [
    ("keep", ("loose", "normal", "strict")),
    ("attack", ("trade", "all", "safe", "wide", "lead")),
    ("burn", ("face", "kill", "hold")),
    ("block", ("all", "trade", "safe", "lethal")),
    ("timing", ("early", "combat")),
    ("curve", ("large", "small")),
]
FROZEN = HERE / "results/checkpoints.json"


def winners(scores, options):
    """First maximum, with the incumbent first."""
    return max(options, key=scores.__getitem__)


def read_scores(stage, names):
    scores = {player: 0.0 for player in names}
    with (HERE / f"data/search{stage}.csv").open() as f:
        keys = set()
        for r in csv.DictReader(f):
            assert (
                r["right"] == SCRIPT and r["seat"] == "player_a" and r["audit"] == "1"
            )
            k = (r["left"], int(r["seed"]), int(r["role"]))
            assert k not in keys and float(r["score"]) in (0, 0.5, 1)
            keys.add(k)
            scores[r["left"]] += float(r["score"])
        assert keys == {
            (p, s, r) for p in names for s in range(3001, 3033) for r in range(4)
        }
    return {p: v / 128 for p, v in scores.items()}


def optimize(workers=None):
    """workers=None replays the original search from compact scores alone."""
    policies, scores = {}, {}
    timeline = []
    incumbent = STYLES["Start"]
    for i, (field, values) in enumerate(SEARCH, 1):
        candidates = list(
            dict.fromkeys(
                [incumbent, *(replace(incumbent, **{field: v}) for v in values)]
            )
        )
        options, new = [], []
        for policy in candidates:
            if policy not in policies:
                name = f"P{len(policies):02}"
                policies[policy] = name
                new.append(name)
            options.append(policies[policy])
        if workers:
            run(
                f"search{i}",
                3001,
                32,
                [(k, SCRIPT) for k in new],
                "player_a",
                {SCRIPT: None, **{v: k for k, v in policies.items()}},
                workers,
            )
        scores.update(read_scores(i, new))
        if i == 1:
            timeline.append(
                dict(field="start", options={"P00": scores["P00"]}, selected="P00")
            )
        winner = winners(scores, options)
        incumbent = candidates[options.index(winner)]
        timeline.append(
            dict(field=field, options={k: scores[k] for k in options}, selected=winner)
        )
        if workers:
            print(timeline[-1], flush=True)
    return dict(
        seeds=[3001, 3032],
        styles={v: asdict(k) for k, v in policies.items()},
        timeline=timeline,
    )


def validation(checkpoints):
    from policies import Style

    names = list(dict.fromkeys(x["selected"] for x in checkpoints["timeline"]))
    styles = {SCRIPT: None, **{k: STYLES[k] for k in REFERENCES}}
    aliases = {}
    for name in names:
        style = Style(**checkpoints["styles"][name])
        aliases[name] = next((p for p in REFERENCES if styles[p] == style), name)
        styles[aliases[name]] = style
    pairs = list(
        dict.fromkeys(
            (aliases[p], q)
            for i, p in enumerate(names)
            for q in [SCRIPT, *REFERENCES, *(aliases[k] for k in names[:i])]
        )
    )
    return pairs, styles, aliases


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["train", "test", "check"])
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    result = optimize(args.workers if args.stage == "train" else None)
    if args.stage == "train" and not FROZEN.exists():
        FROZEN.write_text(json.dumps(result, indent=2) + "\n")
    assert json.loads(FROZEN.read_text()) == result
    pairs, styles, aliases = validation(result)
    print(aliases, len(pairs), "validation edges")
    if args.stage == "test":
        run("optimization", 4001, 128, pairs, "player_a", styles, args.workers)
