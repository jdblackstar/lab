"""Supplemental replay of every initial resolution stop. See EXPERIMENTS.md."""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from multiprocessing import get_context

from common import DATA, OUT, csv_rows, write_csv
from finish import CASES, REPLAYS, WINS, DAMAGE, counts, key, lone, validate

FILE = DATA / "finish_triggers.csv"


def outstanding(o, spell):
    """Count only non-targeting triggers above exactly one damage spell."""
    if lone(o, spell):
        return 0
    stack = list(o["view"].get("stack", {}).values())
    if spell not in ("Lightning Strike", "Shock") or not 2 <= len(stack) <= 5:
        return None
    if stack[-1]["name"] != spell:
        return None
    for a in stack[:-1]:
        if not (
            a["name"] == "Ability"
            and a.get("sourceCard", {}).get("name") == "Monastery Swiftspear"
            and a.get("abilityType") == "TRIGGERED_NONMANA"
            and not a.get("targets")
            and len(a["rules"]) == 1
            and a["rules"][0].startswith("Prowess ")
        ):
            return None
    return len(stack) - 1


def candidates():
    needed = {}
    rows = csv_rows(CASES)
    for wins, ledger in [(False, REPLAYS), (True, WINS)]:
        saved = csv_rows(ledger)
        counts(rows, saved, wins=wins)
        sample = validate(rows, wins=wins)
        for x in saved:
            if x["status"] == "resolution":
                k = key(x)
                assert k not in needed
                needed[k] = sample[k]
    return needed


def analyze(results):
    cohort = candidates()
    summary = [Counter(), Counter()]
    for r in results:
        orig, length, _ = cohort.pop(key(r))
        won = int(orig["red_score"])
        c = summary[won]
        c["attempts"] += 1
        status = r["status"]
        assert status in (
            "control",
            "prefix",
            "resolution",
            "forced",
            "voluntary",
            "other_result",
        )
        assert int(r["decision"]) == int(orig["decision"])
        if status != "control":
            assert r["control"] == "terminal" and int(r["control_audit"]) == 1
            assert (
                int(r["control_actions"]) == length and float(r["control_score"]) == won
            )
        c[status] += 1
        if status in ("forced", "voluntary"):
            triggers = int(r["triggers"])
            assert 0 <= triggers <= 4
            assert int(r["forced"]) == int(status == "forced") and int(r["audit"]) == 1
            assert int(r["actions"]) == int(orig["decision"]) + int(r["mana"]) + 2 * (
                1 + triggers
            )
            assert int(r["after"]) == int(orig["life"]) - DAMAGE[orig["spell"]]
            if status == "forced":
                c["prowess"] += int(triggers > 0)
                c[orig["choice"]] += 1
                if won:
                    saved = length - int(r["actions"])
                    c["earlier"] += int(saved > 0)
                    c["decisions_saved"] += saved
    assert not cohort
    fields = (
        "attempts forced voluntary control prefix resolution other_result prowess "
        "cancel red red_field white_field earlier decisions_saved"
    ).split()
    return [
        dict(original=label, **{k: c[k] for k in fields})
        for label, c in zip(("loss", "win"), summary, strict=True)
    ]


def run(workers):
    from finish_replay import play, find

    if FILE.exists():
        raise FileExistsError(FILE)
    todo = find(candidates())
    results = []
    with ProcessPoolExecutor(workers, mp_context=get_context("spawn")) as pool:
        for i, r in enumerate(pool.map(partial(play, prowess=True), todo), 1):
            results.append(r)
            print("checked", i, "of", len(todo), flush=True)
    analyze(results)
    write_csv(FILE, results)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--workers", type=int, default=3)
    cli.add_argument("--replay", action="store_true")
    args = cli.parse_args()
    if args.replay:
        run(args.workers)
    write_csv(OUT / "finish_triggers.csv", analyze(csv_rows(FILE)))
