"""First Red damage prompt in range per game. See FINISH.md."""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from multiprocessing import get_context

from common import DATA, OUT, csv_rows, write_csv
from damage import DAMAGE
from local_models import PLANS, PRIVATE, segments
from trace_data import SEATS, manifest_role, retained_folders

CASES = DATA / "finish_cases.csv"
REPLAYS = DATA / "finish_replays.csv"
WINS = DATA / "finish_wins.csv"
SCRIPT = "scripted_v1"
PYRO = "Viashino Pyromancer"


def key(r):
    return r["phase"], int(r["seed"]), int(r["role"])


def phases():
    import rival

    rival.register()
    return [k for k, v in PLANS.items() if v[2] != 99031]


def red(r):
    side = int(int(r["role"]) < 2)
    return side, r["right" if side else "left"], int(r["score"]) ^ side


def lone(o, spell):
    stack = list(o["view"].get("stack", {}).values())
    if len(stack) != 1:
        return False
    item = stack[0]
    if spell == PYRO:
        return (
            item["name"] == "Ability"
            and item.get("sourceCard", {}).get("name") == PYRO
            and any(
                "deals 2 damage to target player or planeswalker" in s
                for s in item["rules"]
            )
        )
    return spell in DAMAGE and item["name"] == spell


def question(o, side, previous):
    v = o["view"]
    if previous is None or previous[0] != v["turn"] or previous[1] not in DAMAGE:
        return
    spell = previous[1]
    targets = {
        a["label"]: a
        for a in o["actions"]
        if a["kind"] == "target" and a["label"] in SEATS
    }
    if len(targets) != 2 or not lone(o, spell):
        return
    assert o["query_type"] == "PICK_TARGET" and o["player"] == SEATS[side]
    for p in v["players"]:
        assert targets[p["name"]]["value"] == p["playerId"]
    hp = next(p["life"] for p in v["players"] if p["name"] == SEATS[1 - side])
    return spell, hp, targets[SEATS[1 - side]]["index"]


def category(o, a, side):
    if a["kind"] == "cancel":
        return "cancel"
    assert a["kind"] == "target"
    if a["label"] in SEATS:
        return "red" if a["label"] == SEATS[side] else "white"
    (owner,) = [
        p["name"] for p in o["view"]["players"] if a["value"] in p["battlefield"]
    ]
    return "red_field" if owner == SEATS[side] else "white_field"


def scan(folder, side, model, *, choices=None):
    dispatched = set()
    if model:
        with (folder / "model-prompts.jsonl").open() as f:
            dispatched = {
                r["decision"] for r in map(json.loads, f) if r["player"] == SEATS[side]
            }
    prev = None
    offered = hits = 0
    first = dict(decision="", turn="", spell="", life="", choice="", white_index="")
    with (folder / "internal/decisions.jsonl").open() as f:
        for r in map(json.loads, f):
            o, a = r["observation"], r["selected"]
            if o["player"] != SEATS[side]:
                continue
            v = o["view"]
            if a["kind"] == "cast":
                prev = v["turn"], v["myHand"][a["value"]]["name"]
            if a["kind"] not in ("target", "cancel"):
                continue
            q = question(o, side, prev)
            if not q:
                continue
            assert not model or r["decision"] in dispatched
            offered += 1
            spell, hp, idx = q
            if choices is not None:
                targets = sum(a["kind"] == "target" for a in o["actions"])
                assert targets >= 2
                choices.append(
                    (targets > 2, category(o, a, side), 1 <= hp <= DAMAGE[spell])
                )
            if 1 <= hp <= DAMAGE[spell]:
                hits += 1
                if hits == 1:
                    first = dict(
                        decision=r["decision"],
                        turn=v["turn"],
                        spell=spell,
                        life=hp,
                        choice=category(o, a, side),
                        white_index=idx,
                    )
    return dict(offered=offered, in_range=hits, **first)


def folders(phase):
    # Spawned workers must also load the time-locked phase registry.
    if phase not in PLANS:
        phases()
    for tag, (_, _, start, n, _) in segments(phase):
        for path in retained_folders(PRIVATE / tag):
            m = json.loads((path / "internal/manifest.json").read_text())
            assert start <= m["seed"] < start + n
            yield (phase, m["seed"], manifest_role(m)), path


def extract_phase(phase):
    games = {
        (phase, int(r["seed"]), int(r["role"])): r
        for r in csv_rows(DATA / f"{phase}.csv")
    }
    out = []
    for k, path in folders(phase):
        r = games.pop(k)
        side, actor, score = red(r)
        out.append(
            dict(
                phase=phase,
                seed=k[1],
                role=k[2],
                actor=actor,
                red_score=score,
                audit=int(r["audit"]),
                **scan(path, side, actor != SCRIPT),
            )
        )
    assert not games, (phase, len(games))
    return out


def extract(workers):
    rows = []
    with ProcessPoolExecutor(workers, mp_context=get_context("spawn")) as pool:
        for name, batch in zip(
            phases(), pool.map(extract_phase, phases()), strict=True
        ):
            rows += batch
            print("examined", name, len(rows), flush=True)
    if CASES.exists():
        raise FileExistsError(CASES)
    validate(rows)
    write_csv(CASES, sorted(rows, key=key))


def validate(rows, *, wins=False):
    games = {
        (phase, int(g["seed"]), int(g["role"])): g
        for phase in phases()
        for g in csv_rows(DATA / f"{phase}.csv")
    }
    assert len(games) == len(rows) == 5120
    needed = {}
    for r in rows:
        k = key(r)
        g = games.pop(k)
        side, actor, score = red(g)
        assert (actor, score, int(g["audit"])) == (
            r["actor"],
            int(r["red_score"]),
            int(r["audit"]),
        )
        assert 0 <= int(r["in_range"]) <= int(r["offered"]) <= int(g["decisions"])
        if not int(r["in_range"]):
            assert all(
                r[z] == ""
                for z in ("decision", "turn", "spell", "life", "choice", "white_index")
            )
            continue
        assert 0 < int(r["decision"]) <= int(g["decisions"])
        assert 1 <= int(r["life"]) <= DAMAGE[r["spell"]]
        assert 0 < int(r["turn"]) <= int(g["turn"]) and int(r["white_index"]) >= 0
        assert r["choice"] in ("red", "red_field", "white", "white_field", "cancel")
        if score == int(wins) and int(r["audit"]) and r["choice"] != "white":
            needed[k] = (r, int(g["decisions"]), side)
    assert not games
    return needed


def counts(rows, replays=None, *, wins=False):
    needed = validate(rows, wins=wins)
    proofs = {} if replays is None else {key(r): r for r in replays}
    if replays is not None:
        assert set(needed) == proofs.keys() and len(proofs) == len(replays)
    totals = {}
    for r in rows:
        c = totals.setdefault(r["actor"], Counter())
        c["games"] += 1
        c["menus"] += int(r["offered"])
        c["in_range"] += int(r["in_range"])
        if not int(r["in_range"]):
            continue
        c["eligible"] += 1
        c[r["choice"]] += 1
        source = "pyro" if r["spell"] == PYRO else "burn"
        c[source] += 1
        c[source + "_white"] += int(r["choice"] == "white")
        if r["choice"] == "white":
            continue
        result = (
            "stop" if not int(r["audit"]) else "win" if int(r["red_score"]) else "loss"
        )
        c["miss_" + result] += 1
        if result != ("win" if wins else "loss") or replays is None:
            continue
        alt = proofs[key(r)]
        assert int(alt["decision"]) == int(r["decision"])
        kind = alt["status"]
        assert kind in (
            "forced",
            "voluntary",
            "control",
            "prefix",
            "resolution",
            "other_result",
        )
        if kind != "control":
            assert alt["control"] == "terminal" and int(alt["control_audit"])
            assert int(alt["control_actions"]) == needed[key(r)][1]
            assert float(alt["control_score"]) == int(wins)
        if kind in ("forced", "voluntary"):
            assert (
                int(alt["audit"])
                and int(alt["after"]) == int(r["life"]) - DAMAGE[r["spell"]]
            )
            assert int(alt["actions"]) == int(r["decision"]) + int(alt["mana"]) + 2
            assert int(alt["forced"]) == int(kind == "forced")
            if kind == "forced":
                c["forced_" + r["choice"]] += 1
                saved = int(alt["control_actions"]) - int(alt["actions"])
                c["forced_earlier"] += int(saved > 0)
                c["forced_decisions_saved"] += saved
        c[kind] += 1
    fields = (
        "games menus in_range eligible white white_field red red_field cancel "
        "pyro pyro_white burn burn_white miss_win miss_stop miss_loss "
        "forced voluntary control prefix resolution other_result "
        "forced_cancel forced_red_field forced_red forced_white_field"
    ).split()
    if wins:
        fields += ["forced_earlier", "forced_decisions_saved"]
    return [dict(actor=a, **{k: totals[a][k] for k in fields}) for a in sorted(totals)]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--extract", action="store_true")
    cli.add_argument("--workers", type=int, default=3)
    args = cli.parse_args()
    if args.extract:
        extract(args.workers)
        print("to check", len(validate(csv_rows(CASES))))
    else:
        write_csv(OUT / "finish.csv", counts(csv_rows(CASES), csv_rows(REPLAYS)))
        if WINS.exists():
            write_csv(
                OUT / "finish_wins.csv",
                counts(csv_rows(CASES), csv_rows(WINS), wins=True),
            )
