"""Construct paired decision examples using audited, unmodified scripted mirrors."""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
import multiprocessing

from arena import play, SCRIPT, HERE
from xmage_poc.render import system_message, public_card_rules, render_observation
from xmage_poc.transport import automatic_answer


def examples(game, starter):
    glossary = {seat: {} for seat in ("player_a", "player_b")}
    contexts = {
        seat: json.loads((game / f"players/{seat}.context.json").read_text())
        for seat in glossary
    }
    found = {}
    with (game / "internal/decisions.jsonl").open() as stream:
        for r in map(json.loads, stream):
            obs = r["observation"]
            if automatic_answer(obs, auto_pass_priority=True, auto_forced=True):
                continue
            seat = obs["player"]
            glossary[seat].update(public_card_rules(obs))
            kinds = [a["kind"] for a in obs["actions"]]
            if len(kinds) != 2 or kinds[1] != "pass":
                continue
            if kinds[0] in {"remove_attacker", "remove_blocker"}:
                category = "undo"
            elif kinds[0] in {"cast", "land"}:
                category = "develop"
            else:
                continue
            if category not in found:
                order = "play" if starter == seat else "draw"
                system = system_message(contexts[seat], glossary[seat])
                text = render_observation(
                    obs, pilot_play_order=order, starting_player=starter
                )
                found[category] = dict(
                    actor=seat,
                    kind=kinds[0],
                    decision=obs["decision"],
                    system=system,
                    text=text,
                    digest=sha256((system + "\n" + text).encode()).hexdigest(),
                )
            if len(found) == 2:
                break
    return found


def collect(seed):
    role = (seed - 7001) % 4
    key = (SCRIPT, SCRIPT, seed, role, "player_a")
    game = HERE / "private/examples" / ("-".join(map(str, key)))
    dst = HERE / "private/probe-sources" / f"{seed}.json"
    if dst.exists():
        return json.loads(dst.read_text())
    if not game.exists():
        row, error = play((key, {SCRIPT: None}, True))
        if error or not row[9]:
            raise RuntimeError(str(error))
    result = examples(game, "player_b" if role % 2 else "player_a")
    dst.write_text(json.dumps(result) + "\n")
    return result


if __name__ == "__main__":
    import csv

    (HERE / "private/probe-sources").mkdir(exist_ok=True)
    with (
        ProcessPoolExecutor(2, mp_context=multiprocessing.get_context("spawn")) as pool,
        (HERE / "data/probe_sources.csv").open("w") as f,
    ):
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["seed", "category", "actor", "kind", "decision", "sha256"])
        seeds = range(7001, 7065)
        for seed, records in zip(seeds, pool.map(collect, seeds), strict=True):
            for category in ("develop", "undo"):
                r = records.get(category, {})
                writer.writerow(
                    [
                        seed,
                        category,
                        *(
                            r.get(k, "")
                            for k in ("actor", "kind", "decision", "digest")
                        ),
                    ]
                )
            f.flush()
            if seed % 8 == 0:
                print("Sources through", seed, flush=True)
