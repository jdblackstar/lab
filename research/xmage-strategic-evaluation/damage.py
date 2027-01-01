"""Check actual life loss after Q1K chose a player. No inference or game replay."""

import argparse
from collections import Counter
import json

from common import DATA, OUT, csv_rows, write_csv
from local_models import PRIVATE
from trace_data import SEATS, manifest_role, retained_folders

# Q1K seat, first draw followed by the repeat. Role below is always Q1K's.
PHASES = {"seatBK": 0, "targetBaseK": 1, "seatB2K": 0, "seatA2K": 1}
FILE = DATA / "damage.csv"
DAMAGE = {"Viashino Pyromancer": 2, "Shock": 2, "Lightning Strike": 3}


def transition(turn, spell, i, actions, states):
    """Action i is chosen in state i+1. Keep only public numeric facts."""
    j = i + 1
    while actions.get(j) == (True, "mana"):
        j += 1
    passes = [actions.get(t) for t in (j, j + 1)]
    passed = passes in (
        [(True, "pass"), (False, "pass")],
        [(False, "pass"), (True, "pass")],
    )
    start = states[i + 1]
    track = [states[k] for k in range(i + 1, j + 3)] if passed else [start]
    after = states.get(j + 3) if passed else None
    stack = start[1]
    alone = len(stack) == 1 and spell in DAMAGE
    if alone:
        label = stack[0][1]
        alone = (
            "deals 2 damage to target player or planeswalker" in label
            if spell == "Viashino Pyromancer"
            else label == spell
        )
    stable = all(s == start for s in track) and start[0] == turn
    return dict(
        mana=j - i - 1,
        passes=int(passed),
        single=int(alone),
        stable=int(stable),
        cleared=int(after is not None and not after[1]),
        before_self=start[2][0],
        before_other=start[2][1],
        after_self=after[2][0] if after else "",
        after_other=after[2][1] if after else "",
    )


def targets(path, actor):
    """Inspect only matched games. Failed attempts never provide extra cases."""
    with (path / "model-prompts.jsonl").open() as f:
        sent = {r["decision"] for r in map(json.loads, f) if r["player"] == actor}
    actions, chosen = {}, {}
    last = None
    with (path / "internal/decisions.jsonl").open() as f:
        for a in map(json.loads, f):
            i, s, o = a["decision"], a["selected"], a["observation"]
            own = o["player"] == actor
            actions[i] = (own, s["kind"])
            if not own:
                continue
            v = o["view"]
            if s["kind"] == "cast":
                last = v["turn"], v["myHand"][s["value"]]["name"]
            if i in sent and s["kind"] == "target" and s["label"] in SEATS:
                assert i + 1 == a["state_sequence"]
                assert (s["value"] == o["player_id"]) == (s["label"] == actor)
                both = set(SEATS) <= {a["label"] for a in o["actions"]}
                chosen[i] = dict(
                    turn=v["turn"],
                    decision=i,
                    spell=last[1] if last and last[0] == v["turn"] else "unknown",
                    own=int(s["label"] == actor),
                    both=int(both),
                )
    if not chosen:
        return []
    states = {}
    with (path / "internal/states.jsonl").open() as f:
        for r in map(json.loads, f):
            life = {p["name"]: p["life"] for p in r["players"]}
            stack = tuple((q["id"], q["name"]) for q in r["stack"])
            hp = tuple(life[p] for p in sorted(life, key=lambda p: p != actor))
            assert len(hp) == 2
            states[r["sequence"]] = r["turn"], stack, hp
    return [
        t | transition(t["turn"], t["spell"], i, actions, states)
        for i, t in chosen.items()
    ]


def extract():
    rows = []
    for phase, side in PHASES.items():
        for path in retained_folders(PRIVATE / phase):
            m = json.loads((path / "internal/manifest.json").read_text())
            role = manifest_role(m)
            if side:
                role = 3 - role
            if role >= 2:
                rows.extend(
                    dict(phase=phase, seed=m["seed"], role=role, **x)
                    for x in targets(path, SEATS[side])
                )
        print(phase, len(rows), flush=True)
    rows.sort(key=lambda r: (r["phase"], r["seed"], r["role"], r["decision"]))
    summarize(rows)
    write_csv(FILE, rows)


def confirmed(r):
    """Allow a claim only for the exact named amount and unchanging other life."""
    if not all(int(r[k]) for k in ("passes", "single", "stable", "cleared")):
        return False
    losses = [int(r[f"before_{q}"]) - int(r[f"after_{q}"]) for q in ("self", "other")]
    if not int(r["own"]):
        losses.reverse()
    return r["spell"] in DAMAGE and losses == [DAMAGE[r["spell"]], 0]


def summarize(rows):
    expected, observed = Counter(), Counter()
    for phase, side in PHASES.items():
        for g in csv_rows(DATA / (phase + ".csv")):
            role = int(g["role"])
            if side:
                role = 3 - role
            if role >= 2:
                for own, who in enumerate(["other", "self"]):
                    expected[phase, int(g["seed"]), role, own] = int(
                        g["ab"[side] + "_" + who]
                    )
    assert len(expected) == 640
    seen = set()
    for r in rows:
        cell = r["phase"], int(r["seed"]), int(r["role"])
        key = cell + (int(r["decision"]),)
        assert key not in seen
        seen.add(key)
        observed[cell + (int(r["own"]),)] += 1
    assert expected == observed
    result = []
    for phase in PHASES:
        for who in (0, 1):
            chosen = [r for r in rows if r["phase"] == phase and int(r["own"]) == who]
            known = [r for r in chosen if confirmed(r)]
            result.append(
                dict(
                    phase=phase,
                    own=who,
                    choices=len(chosen),
                    both_legal=sum(int(r["both"]) for r in chosen),
                    confirmed=len(known),
                    damage=sum(DAMAGE[r["spell"]] for r in known),
                    games=len({(r["seed"], r["role"]) for r in known}),
                    lethal=sum(
                        int(r["after_self" if who else "after_other"]) <= 0
                        for r in known
                    ),
                    pyromancer=sum(r["spell"] == "Viashino Pyromancer" for r in known),
                )
            )
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--extract", action="store_true")
    if cli.parse_args().extract:
        extract()
    write_csv(OUT / "damage.csv", summarize(csv_rows(FILE)))
