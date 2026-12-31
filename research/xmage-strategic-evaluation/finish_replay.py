"""Verify both the original finish and one immediate damage line in v5."""

import argparse
from collections import deque
from concurrent.futures import ProcessPoolExecutor
import json
from multiprocessing import get_context
from pathlib import Path
import tempfile

from common import csv_rows, write_csv
from damage import DAMAGE
from finish import CASES, REPLAYS, WINS, counts, folders, key, lone, question, validate
from redirect import SEATS, GameSession, ROOT, execute, projection as project, verify


def projection(o, side):
    return project(o, side, normalize=True)


def resolve(session, path, r, side, steps, *, prowess=False):
    n, turn = int(r["decision"]), int(r["turn"])
    red, white = SEATS[side], SEATS[1 - side]
    out = dict(status="prefix", actions=0, audit=0, forced="", mana=0, after="")
    if prowess:
        from finish_triggers import outstanding

        out["triggers"] = 0
    for i in range(1, n + 1):
        m = session.receive()
        if m["type"] == "result":
            session.process.wait(timeout=10)
            assert verify(path)["privacy_passed"]
            out["audit"] = 1
            return out
        o = m["observation"]
        expected, idx = steps[i - 1]
        if projection(o, side) != expected:
            return out
        if i == n:
            q = question(o, side, (turn, r["spell"]))
            if q != (r["spell"], int(r["life"]), int(r["white_index"])):
                return out
            assert (idx == q[2]) == (r["choice"] == "white")
            idx = q[2]
        session.send(o, idx)
        out["actions"] = i
    out.update(status="resolution", forced=1)
    passed = []
    pairs = 1
    while True:
        m = session.receive()
        if m["type"] == "result":
            session.process.wait(timeout=10)
            audit = verify(path)
            assert (
                audit["privacy_passed"]
                and audit["decisions"] == m["decisions"] == out["actions"]
            )
            out["audit"] = 1
            with (path / "internal/states.jsonl").open() as f:
                last = json.loads(deque(f, maxlen=1).pop())
            final = {p["name"]: p["life"] for p in last["players"]}
            out["after"] = final[white]
            winner = [p["name"] for p in m["players"] if p["won"]]
            if (
                len(passed) == 2 * pairs
                and set(passed) == set(SEATS)
                and winner == [red]
                and last["turn"] == turn
                and final[white] == int(r["life"]) - DAMAGE[r["spell"]]
                and final[red] == steps[n - 1][0][1][0]
            ):
                out["status"] = "forced" if out["forced"] else "voluntary"
            else:
                out["status"] = "other_result"
            return out
        o = m["observation"]
        depth = (
            outstanding(o, r["spell"])
            if prowess
            else 0
            if lone(o, r["spell"])
            else None
        )
        if (
            o["view"]["turn"] != turn
            or depth is None
            or len(passed) >= 2 * pairs
            or projection(o, side)[1] != steps[n - 1][0][1]
        ):
            return out
        opts = o["actions"]
        mana = [a["index"] for a in opts if a["kind"] == "mana"]
        passes = [a["index"] for a in opts if a["kind"] == "pass"]
        if mana and o["player"] == red and not passed and out["mana"] < 2:
            if depth:
                return out
            idx = mana[0]
            out["mana"] += 1
        elif len(passes) == 1:
            if prowess:
                if not passed:
                    out["triggers"] = depth
                    pairs = depth + 1
                if depth != pairs - 1 - len(passed) // 2:
                    return out
                if len(passed) % 2 and passed[-1] == o["player"]:
                    return out
            passed.append(o["player"])
            if o["player"] == white and len(opts) > 1:
                out["forced"] = 0
            idx = passes[0]
        else:
            return out
        session.send(o, idx)
        out["actions"] += 1


def play(job, *, prowess=False):
    r, total, side, folder = job
    phase, seed, role = key(r)
    assert side == int(role < 2)
    with (folder / "internal/decisions.jsonl").open() as f:
        steps = [
            (projection(z["observation"], side), z["response"]["action"])
            for z in map(json.loads, f)
        ]
    assert len(steps) == total

    def run(control):
        with tempfile.TemporaryDirectory(prefix="xse-finish-") as tmp:
            path = Path(tmp) / "game"
            decks = [ROOT / "decks/red.txt", ROOT / "decks/white.txt"]
            session = GameSession(
                path,
                seed,
                deck_a=decks[side],
                deck_b=decks[1 - side],
                recording_mode="benchmark",
                starting_player=SEATS[role % 2],
            )
            try:
                if control:
                    return execute(session, path, steps, side, normalize=True)
                return resolve(session, path, r, side, steps, prowess=prowess)
            finally:
                session.close()

    original = run(True)
    valid = (
        original["status"] == "terminal"
        and original["sent"] == total
        and original["score"] == int(r["red_score"])
    )
    outcome = (
        run(False)
        if valid
        else dict(status="control", actions=0, audit=0, forced="", mana=0, after="")
    )
    if prowess:
        outcome.setdefault("triggers", "")
    return dict(
        phase=phase,
        seed=seed,
        role=role,
        decision=r["decision"],
        control=original["status"],
        control_audit=original["audit"],
        control_actions=original["sent"],
        control_score=original["score"],
        **outcome,
    )


def find(paths):
    todo = []
    for phase in sorted({k[0] for k in paths}):
        for k, path in folders(phase):
            if k in paths:
                todo.append((*paths[k], path))
    assert len(todo) == len(paths)
    return sorted(todo, key=lambda v: key(v[0]))


def smoke():
    """Reproduce a known win from the previous damage audit, outside the loss sample."""
    from finish import scan, red
    from common import DATA

    phase, seed, role = k = ("targetBaseK", 12020, 1)
    (g,) = [
        g
        for g in csv_rows(DATA / (phase + ".csv"))
        if int(g["seed"]) == seed and int(g["role"]) == role
    ]
    side, actor, score = red(g)
    assert (side, actor, score) == (1, "Q1K", 1)
    (path,) = [p for c, p in folders(phase) if k == c]
    r = dict(
        phase=phase, seed=seed, role=role, red_score=score, **scan(path, side, True)
    )
    assert r["choice"] == "white" and r["decision"] == 407
    result = play((r, int(g["decisions"]), side, path))
    print(result)
    assert result["status"] in ("forced", "voluntary") and result["actions"] == 409


def main(workers, *, wins=False):
    path = WINS if wins else REPLAYS
    if path.exists():
        raise FileExistsError(path)
    rows = csv_rows(CASES)
    jobs = find(validate(rows, wins=wins))
    results = []
    with ProcessPoolExecutor(workers, mp_context=get_context("spawn")) as pool:
        for i, result in enumerate(pool.map(play, jobs), 1):
            results.append(result)
            print("checked", i, "of", len(jobs), flush=True)
    counts(rows, results, wins=wins)
    if results:
        write_csv(path, results)
    else:
        path.write_text("phase,seed,role,decision,status\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--workers", type=int, default=4)
    cli.add_argument("--smoke", action="store_true")
    cli.add_argument(
        "--wins", action="store_true", help="Separate check on audited wins"
    )
    args = cli.parse_args()
    if args.smoke:
        smoke()
    else:
        main(args.workers, wins=args.wins)
