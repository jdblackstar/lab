"""Build paired legal Shock decisions and check all committed targets in XMage."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from multiprocessing import get_context
from pathlib import Path
import re
import tempfile

from common import DATA, write_csv
from local_models import MARKER, PRIVATE
from trace_data import SEATS
from xmage_poc.render import public_card_rules, render_observation, system_message
from xmage_poc.transport import GameSession, ROOT, advance_action, automatic_answer
from xmage_poc.verify import verify

CREATURES = {"Savannah Lions", "Youthful Knight", "Priest of Ancient Lore"}
FIRST = 30001
CASES = DATA / "tactic_cases.csv"
VIEW = PRIVATE / "tactic_sources"
TARGETS = ["target"] * 4 + ["cancel"]


def digest(messages):
    return sha256(json.dumps(messages, sort_keys=True).encode()).hexdigest()


def condition(seed):
    cell = (seed - FIRST) % 4
    side, draw = divmod(cell, 2)
    return SEATS[side], SEATS[side ^ draw]


def normalized(text, seed):
    """Preserve the renderer's object links but give both branches equal aliases."""
    aliases = {}

    def new(m):
        if m[0] not in aliases:
            ref = sha256(f"alias:{seed}:{len(aliases)}".encode()).hexdigest()
            aliases[m[0]] = "#" + ref[:8]
        return aliases[m[0]]

    answer = re.sub(r"#[a-f0-9]{8,}", new, text)
    assert len(aliases) == len(set(aliases.values()))
    return answer


def combat_rule(o):
    (g,) = o["view"]["combat"]
    assert not g["isBlocked"] and not g["blockers"]
    (attacker,) = g["attackers"]
    return next(a["index"] for a in o["actions"] if a.get("value") == attacker)


def validate_pair(records):
    a, b = records
    assert [x["correct"] for x in records] == [0, 1]
    assert a["labels"] == b["labels"] and set(a["labels"][:2]) <= CREATURES
    assert a["messages"][0] == b["messages"][0]
    u, v = (x["messages"][1]["content"] for x in records)
    assert u.split(MARKER)[1] == v.split(MARKER)[1]
    changes = [
        (s, t) for s, t in zip(u.splitlines(), v.splitlines(), strict=True) if s != t
    ]
    assert len(changes) == 3
    status = set()
    for s, t in changes:
        if s.startswith("  attackers="):
            assert s.startswith("  attackers=" + a["labels"][0] + " #")
            assert t.startswith("  attackers=" + a["labels"][1] + " #")
            assert s.split(" -> ")[1] == t.split(" -> ")[1]
        else:
            assert s.replace("; untapped;", "; tapped;") == t.replace(
                "; untapped;", "; tapped;"
            )
            k = next(i for i in (0, 1) if s.startswith("  " + a["labels"][i] + " #"))
            assert ("; tapped;" in s) == (k == 0)
            status.add(k)
    assert status == {0, 1}


def discard(o, red, board):
    names = {c["name"] for c in board.values()}

    def priority(a):
        name = o["view"]["myHand"][a["value"]]["name"]
        if red:
            return name == "Shock" or (name == "Mountain" and not board)
        return name in CREATURES - names or name == "Plains"

    return min(o["actions"], key=priority)["index"]


def generate(session, seed, attacker, target):
    """Reach the position without consulting hidden state or the test answers."""
    red, starter = condition(seed)
    cast = False
    case = None
    glossary = {}
    survived = False
    final_attack = None
    responses = set()
    while True:
        m = session.receive()
        if m["type"] == "result":
            if case is None:
                return dict(reason="no_shock")
            assert [p["name"] for p in m["players"] if p["won"]] == [
                SEATS[1 - SEATS.index(red)]
            ]
            assert survived == (attacker == target)
            return dict(
                **case,
                survived=int(survived),
                decisions=m["decisions"],
                red_reply=int(red in responses),
                white_reply=int(bool(responses - {red})),
            )
        o = m["observation"]
        v = o["view"]
        actor = o["player"]
        turn = v["turn"]
        mine = next(p for p in v["players"] if p["name"] == actor)["battlefield"]
        defending = next(p for p in v["players"] if p["name"] == red)
        hp = defending["life"]
        acts = o["actions"]
        if turn > 40 and not case:
            return dict(reason="turn_limit")
        if o["decision"] > 1200:
            raise RuntimeError("Unexpected action loop")
        by = {}
        for a in acts:
            by.setdefault(a["kind"], []).append(a)
        if (
            actor == red
            and case is None
            and automatic_answer(o, auto_pass_priority=True, auto_forced=True) is None
        ):
            glossary.update(public_card_rules(o))

        if case and turn > final_attack:
            # Tactical outcome measured here. Finish with passes and one later
            # attack only to give the ordinary terminal verifier a complete game.
            assert hp == 2
            survived = True
        if cast and not case:
            assert actor == red and turn == final_attack and hp == 2
            assert [a["kind"] for a in acts] == TARGETS
            labels = [a["label"] for a in acts]
            assert len(set(labels)) == 5 and set(labels[:2]) <= CREATURES
            assert labels[2:4] == list(SEATS)
            assert combat_rule(o) == attacker and advance_action(o) == 3 - SEATS.index(
                red
            )
            text = render_observation(o, starting_player=starter)
            messages = [
                dict(
                    role="system",
                    content=system_message(session.deck_contexts[red], glossary),
                ),
                dict(role="user", content=normalized(text, seed)),
            ]
            case = dict(
                correct=attacker,
                decision=o["decision"],
                turn=turn,
                labels=labels,
                messages=messages,
                sha256=digest(messages),
            )
            session.send(o, target)
            continue
        if (
            case
            and not survived
            and (v["combat"] or v["stack"])
            and "pass" in by
            and len(acts) > 1
        ):
            responses.add(actor)

        def choose():
            nonlocal cast, final_attack
            if "no" in by:
                return by["no"][0]["index"]
            if "mana" in by:
                return by["mana"][0]["index"]
            if "attack" in by and "remove_attacker" not in by:
                assert actor != red
                if hp > 2 or survived:
                    return by["attack"][0]["index"]
                if len(by["attack"]) == 2:
                    assert hp == 2
                    final_attack = turn
                    return by["attack"][attacker]["index"]
            if not case:
                if actor == red:
                    if "land" in by and not mine:
                        return by["land"][0]["index"]
                    if turn == final_attack and v["combat"]:
                        for a in by.get("cast", ()):
                            if a["label"] == "Shock":
                                cast = True
                                return a["index"]
                else:
                    owned = [c["name"] for c in mine.values()]
                    if "land" in by and owned.count("Plains") < 3:
                        return by["land"][0]["index"]
                    if len(set(owned) & CREATURES) < 2:
                        for a in by.get("cast", ()):
                            if a["label"] in CREATURES and a["label"] not in owned:
                                return a["index"]
            if "pass" in by:
                return by["pass"][0]["index"]
            if "target" in by:
                return discard(o, actor == red, mine)
            if len(acts) == 1:
                return 0
            raise RuntimeError((turn, o["query_type"], list(by)))

        session.send(o, choose())


def run(seed, attacker, target):
    red, starter = condition(seed)
    decks = [ROOT / ("decks/red.txt" if k == red else "decks/white.txt") for k in SEATS]
    with tempfile.TemporaryDirectory(prefix="xse-tactic-") as tmp:
        path = Path(tmp) / "game"
        game = GameSession(
            path,
            seed,
            deck_a=decks[0],
            deck_b=decks[1],
            starting_player=starter,
            recording_mode="benchmark",
        )
        try:
            result = generate(game, seed, attacker, target)
        finally:
            game.close()
        if "reason" not in result:
            audit = verify(path)
            assert audit["privacy_passed"] and audit["decisions"] == result["decisions"]
        return result


def collect(seed):
    store = VIEW / f"{seed}.json"
    if store.exists():
        return json.loads(store.read_text())
    cases = []
    checks = []
    for attacker in [0, 1]:
        for idx in range(4):
            r = run(seed, attacker, idx)
            if "reason" in r:
                assert not cases
                result = dict(seed=seed, **r)
                store.write_text(json.dumps(result))
                return result
            checks.append(
                {
                    k: r.pop(k)
                    for k in ("survived", "decisions", "red_reply", "white_reply")
                }
            )
            if idx == 0:
                cases.append(r)
            else:
                assert cases[-1] == r
    validate_pair(cases)
    result = dict(seed=seed, cases=cases, checks=checks)
    store.write_text(json.dumps(result))
    return result


def batch(cell):
    count = 0
    out = []
    for seed in range(FIRST + cell, FIRST + 256, 4):
        record = collect(seed)
        if "cases" in record:
            count += 1
        out.append(record)
        if count == 16:
            break
    return out


def extract():
    paths, branches = [], []
    with ProcessPoolExecutor(max_workers=4, mp_context=get_context("spawn")) as pool:
        for records in pool.map(batch, range(4)):
            for r in records:
                seed = r["seed"]
                cases = r.get("cases")
                paths.append(
                    dict(
                        seed=seed,
                        cell=(seed - FIRST) % 4,
                        reason=r.get("reason", ""),
                        decision=cases[0]["decision"] if cases else "",
                        turn=cases[0]["turn"] if cases else "",
                        names="/".join(cases[0]["labels"][:2]) if cases else "",
                        first=cases[0]["sha256"] if cases else "",
                        second=cases[1]["sha256"] if cases else "",
                    )
                )
                for j, x in enumerate(r.get("checks", ())):
                    branches.append(dict(seed=seed, attacker=j // 4, choice=j % 4, **x))
    write_csv(CASES, sorted(paths, key=lambda x: x["seed"]))
    write_csv(DATA / "tactic_branches.csv", sorted(branches, key=lambda x: x["seed"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", type=int)
    options = parser.parse_args()
    VIEW.mkdir(exist_ok=True, mode=0o700)
    if options.check:
        assert options.check >= 99000
        result = collect(options.check)
        print(result.get("reason", "eligible"), len(result.get("checks", ())))
    else:
        extract()
