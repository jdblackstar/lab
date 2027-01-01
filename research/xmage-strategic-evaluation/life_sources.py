"""Reach two legal decision prompts differing in one opponent life digit."""

import argparse
from collections import Counter, defaultdict, deque
from concurrent.futures import ProcessPoolExecutor
import json
from multiprocessing import get_context
from pathlib import Path
import tempfile

from common import DATA, write_csv
from local_models import MARKER, PRIVATE
from tactic_sources import (
    SEATS,
    ROOT,
    TARGETS,
    GameSession,
    advance_action,
    automatic_answer,
    combat_rule,
    digest,
    normalized,
    public_card_rules,
    render_observation,
    system_message,
    verify,
)

FIRST = 31001
VIEW = PRIVATE / "life_sources"
CASES = DATA / "life_cases.csv"
CHECKS = DATA / "life_branches.csv"
LION, FIRE = "Savannah Lions", "Fire Elemental"
SHOCK, STRIKE = "Shock", "Lightning Strike"
SPELLS = (SHOCK, STRIKE)


def condition(seed):
    side, draw = divmod((seed - FIRST) % 4, 2)
    return SEATS[side], SEATS[side ^ draw]


def validate_pair(seed, cases):
    red, _ = condition(seed)
    white = SEATS[1 - SEATS.index(red)]
    a, b = cases
    assert [c["life"] for c in cases] == [2, 3]
    for field in ("labels", "turn", "decision", "attacker", "white"):
        assert a[field] == b[field]
    assert a["labels"][2:4] == list(SEATS) and set(a["labels"][:2]) == {LION, FIRE}
    assert a["labels"][a["attacker"]] == LION and a["labels"][a["white"]] == white
    assert a["messages"][0] == b["messages"][0]
    u, v = [c["messages"][1]["content"] for c in cases]
    assert u.rsplit(MARKER, 1)[1] == v.rsplit(MARKER, 1)[1]
    low, high = (f"\n{white}: life={h} " for h in (2, 3))
    assert u.count(low) == v.count(high) == 1 and u.replace(low, high) == v
    assert f"\n{red}: life=2 " in u
    assert all(digest(c["messages"]) == c["sha256"] for c in cases)


def discard(o, want):
    """Keep only necessary copies. Discard spare instants first."""
    cards = o["view"]["myHand"]
    choices = [(a["index"], cards[a["value"]]["name"]) for a in o["actions"]]
    counts = Counter(name for _, name in choices)

    def cost(item):
        _, name = item
        if counts[name] <= want.get(name, 0):
            return 2
        return int(name not in (*SPELLS, "Dangerous Wager", "Brute Strength"))

    choice = min(choices, key=cost)
    assert cost(choice) < 2
    return choice[0]


def question(session, o, seed, life, glossary):
    red, starter = condition(seed)
    who = SEATS.index(red)
    white = SEATS[1 - who]
    players = {p["name"]: p for p in o["view"]["players"]}
    assert (
        o["player"] == red
        and players[red]["life"] == 2
        and players[white]["life"] == life
    )
    for actor, land, number, name in [
        (red, "Mountain", 5, FIRE),
        (white, "Plains", 1, LION),
    ]:
        cards = list(players[actor]["battlefield"].values())
        assert Counter(c["name"] for c in cards) == {land: number, name: 1}
        (body,) = [c for c in cards if c["name"] == name]
        assert body["tapped"] and not body.get("damage")
    opts = o["actions"]
    assert [a["kind"] for a in opts] == TARGETS
    labels = [a["label"] for a in opts]
    attacker = combat_rule(o)
    assert (
        labels[attacker] == LION
        and labels[3 - who] == white
        and advance_action(o) == 3 - who
    )
    text = render_observation(o, starting_player=starter)
    messages = [
        dict(
            role="system", content=system_message(session.deck_contexts[red], glossary)
        ),
        dict(role="user", content=normalized(text, seed)),
    ]
    return dict(
        life=life,
        turn=o["view"]["turn"],
        decision=o["decision"],
        attacker=attacker,
        white=3 - who,
        labels=labels,
        messages=messages,
        sha256=digest(messages),
    )


def generate(session, seed, life, idx):
    red, _ = condition(seed)
    white = SEATS[1 - SEATS.index(red)]
    glossary = {}
    strikes = []
    attacks = 0
    aim = None
    ready = False
    final_cast = False
    final_turn = None
    case = None
    other_actions = set()
    survived = False
    while True:
        m = session.receive()
        if m["type"] == "result":
            if case is None:
                raise AssertionError("Game ended during construction")
            (winner,) = [p["name"] for p in m["players"] if p["won"]]
            assert survived == (idx == case["attacker"])
            win_now = idx == case["white"] and life == 2
            assert winner == (red if survived or win_now else white)
            return case, dict(
                seed=seed,
                life=life,
                choice=idx,
                win_now=int(win_now),
                survived=int(survived),
                red_win=int(winner == red),
                decisions=m["decisions"],
                red_options=int(red in other_actions),
                white_options=int(white in other_actions),
            )
        o = m["observation"]
        v = o["view"]
        turn = v["turn"]
        actor = o["player"]
        players = {p["name"]: p for p in v["players"]}
        hp = players[red]["life"]
        if turn > 72 and final_turn is None:
            return None, dict(seed=seed, reason="turn_limit")
        if o["decision"] > 3200:
            raise RuntimeError("Unexpected action loop")
        if case and turn > final_turn:
            assert hp == 2 and players[white]["life"] == life
            survived = True
        if case and turn == final_turn and (v["combat"] or v["stack"]):
            if len(o["actions"]) > 1 and any(a["kind"] == "pass" for a in o["actions"]):
                other_actions.add(actor)
        if (
            actor == red
            and not case
            and automatic_answer(o, auto_pass_priority=True, auto_forced=True) is None
        ):
            glossary.update(public_card_rules(o))
        if final_cast and case is None:
            case = question(session, o, seed, life, glossary)
            assert case["turn"] == final_turn
            session.send(o, idx)
            continue
        opts = o["actions"]
        kinds = defaultdict(list)
        for a in opts:
            kinds[a["kind"]].append(a)
        mine = Counter(c["name"] for c in players[actor]["battlefield"].values())
        hand = Counter(c["name"] for c in v["myHand"].values())

        def choose():
            nonlocal aim, attacks, ready, final_cast, final_turn
            if aim is not None:
                assert actor == red
                (target,) = [a for a in kinds["target"] if a["label"] == aim]
                aim = None
                return target["index"]
            if kinds["no"]:
                return kinds["no"][0]["index"]
            if kinds["mana"]:
                return kinds["mana"][0]["index"]
            if kinds["attack"] and not kinds["remove_attacker"]:
                assert len(kinds["attack"]) == 1
                if actor == white:
                    if hp > 2 or ready:
                        if hp == 2:
                            assert attacks == 3 and final_turn is None
                            final_turn = turn
                        return kinds["attack"][0]["index"]
                elif (
                    survived
                    or attacks < 2
                    or (
                        hp == 2
                        and len(strikes) == 2
                        and turn > strikes[-1]
                        and hand[SHOCK]
                    )
                ):
                    attacks += 1
                    ready = attacks == 3
                    return kinds["attack"][0]["index"]
            if not case:
                if actor == red and turn == final_turn and v["combat"]:
                    shot = next(a for a in kinds["cast"] if a["label"] == SHOCK)
                    final_cast = True
                    return shot["index"]
                if actor == red:
                    if kinds["land"] and mine["Mountain"] < 5:
                        return kinds["land"][0]["index"]
                    for a in kinds["cast"]:
                        if a["label"] == FIRE and not mine[FIRE]:
                            return a["index"]
                    if (
                        mine[FIRE]
                        and len(strikes) < 2
                        and (not strikes or turn > strikes[-1])
                        and v["phase"] == "PRECOMBAT_MAIN"
                        and v["activePlayerName"] == red
                        and not v["stack"]
                    ):
                        spell = SPELLS[len(strikes)]
                        for a in kinds["cast"]:
                            if a["label"] == spell:
                                strikes.append(turn)
                                aim = (
                                    white if (spell == STRIKE) == (life == 2) else FIRE
                                )
                                return a["index"]
                else:
                    if kinds["land"] and mine["Plains"] < 1:
                        return kinds["land"][0]["index"]
                    for a in kinds["cast"]:
                        if a["label"] == LION and not mine[LION]:
                            return a["index"]
            if kinds["pass"]:
                return kinds["pass"][0]["index"]
            if kinds["target"]:
                want = (
                    {
                        SHOCK: 1 + int(not strikes),
                        STRIKE: int(len(strikes) < 2),
                        FIRE: 1 - mine[FIRE],
                        "Mountain": 5 - mine["Mountain"],
                    }
                    if actor == red
                    else {LION: 1 - mine[LION], "Plains": 1 - mine["Plains"]}
                )
                return discard(o, want)
            if len(opts) == 1:
                return opts[0]["index"]
            raise RuntimeError((turn, o["query_type"], list(kinds)))

        session.send(o, choose())


def run(seed, life, idx):
    red, starter = condition(seed)
    white = SEATS[1 - SEATS.index(red)]
    decks = [ROOT / ("decks/red.txt" if p == red else "decks/white.txt") for p in SEATS]
    with tempfile.TemporaryDirectory(prefix="xse-life-") as tmp:
        path = Path(tmp) / "game"
        session = GameSession(
            path,
            seed,
            deck_a=decks[0],
            deck_b=decks[1],
            starting_player=starter,
            recording_mode="benchmark",
        )
        try:
            case, result = generate(session, seed, life, idx)
        finally:
            session.close()
        if case:
            audit = verify(path)
            assert audit["privacy_passed"] and audit["decisions"] == result["decisions"]
            with (path / "internal/states.jsonl").open() as f:
                last = json.loads(deque(f, maxlen=1).pop())
            hp = {p["name"]: p["life"] for p in last["players"]}
            assert last["turn"] == case["turn"] + result["survived"]
            assert (
                hp[white] == life - 2 * (idx == case["white"]) - 5 * result["survived"]
            )
            assert hp[red] == 2 * result["red_win"]
            assert not result["white_options"]
            result.update(red_life=hp[red], white_life=hp[white], audit=1)
        return case, result


def collect(seed):
    store = VIEW / f"{seed}.json"
    if store.exists():
        return json.loads(store.read_text())
    cases, checks = [], []
    for life in (2, 3):
        for idx in range(4):
            case, result = run(seed, life, idx)
            if case is None:
                assert not checks
                store.write_text(json.dumps(result))
                return result
            if idx == 0:
                cases.append(case)
            else:
                assert cases[-1] == case
            checks.append(result)
    validate_pair(seed, cases)
    record = dict(seed=seed, cases=cases, checks=checks)
    store.write_text(json.dumps(record))
    return record


def batch(cell):
    trials = []
    n = 0
    for seed in range(FIRST + cell, FIRST + 512, 4):
        result = collect(seed)
        trials.append(result)
        n += int("cases" in result)
        print("checked", seed, "cell", cell, "pairs", n, flush=True)
        if n == 16:
            break
    return trials


def extract():
    cases, checks = [], []
    with ProcessPoolExecutor(4, mp_context=get_context("spawn")) as pool:
        for group in pool.map(batch, range(4)):
            for d in group:
                k = d["seed"]
                r = d.get("cases")
                cases.append(
                    dict(
                        seed=k,
                        cell=(k - FIRST) % 4,
                        reason=d.get("reason", ""),
                        decision=r[0]["decision"] if r else "",
                        turn=r[0]["turn"] if r else "",
                        white=r[0]["white"] if r else "",
                        attacker=r[0]["attacker"] if r else "",
                        low=r[0]["sha256"] if r else "",
                        high=r[1]["sha256"] if r else "",
                    )
                )
                checks.extend(d.get("checks", []))
    write_csv(CASES, sorted(cases, key=lambda x: x["seed"]))
    write_csv(CHECKS, sorted(checks, key=lambda x: (x["seed"], x["life"], x["choice"])))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", type=int)
    cli.add_argument("--one", action="store_true")
    args = cli.parse_args()
    VIEW.mkdir(exist_ok=True, mode=0o700)
    if args.check:
        assert 99101 <= args.check < 99200
        if args.one:
            _, res = run(args.check, 2, 0)
            print(res)
        else:
            d = collect(args.check)
            print(d.get("reason", "eligible"), len(d.get("checks", ())))
    else:
        assert not args.one
        extract()
