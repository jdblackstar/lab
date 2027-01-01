"""Verify an unfinished, non-model control from its retained private prefix."""

from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path

from common import DATA, csv_rows, write_csv
from menu_matches import (
    GAMES,
    PROVENANCE,
    PRIVATE,
    Match,
    key,
    plan,
    source,
    validate,
)
from prefix_audit import (
    SEATS,
    audit_observation,
    check_decision,
    check_state_snapshot,
    deck_context,
    manifest_role,
)
from script_loop import signature

FILE = DATA / "menu_stalls.csv"


def repeats(steps):
    """Count only complete trailing pairs, allowing a final unmatched block."""
    stop = len(steps) - int(steps[-1][0] == "block")
    block, cancel = steps[stop - 2 : stop]
    assert (block[0], cancel[0]) == ("block", "cancel")
    start = stop
    while start >= 2 and steps[start - 2 : start] == [block, cancel]:
        start -= 2
    if stop < len(steps):
        assert steps[-1] == block
    return start + 1, (stop - start) // 2


def check(job, path, make_match=Match):
    internal = path / "internal"
    assert not (internal / "result.json").exists()
    m = json.loads((internal / "manifest.json").read_text())
    assert (m["seed"], manifest_role(m)) == job[2:4]
    assert m["recording_mode"] == "benchmark" and set(m["players"]) == set(
        m["bridge_players"]
    )
    trial = make_match(job)
    first_stop = None
    steps = []
    digest = sha256()
    with ExitStack() as files:

        def stream(name):
            return map(
                json.loads, files.enter_context((path / (name + ".jsonl")).open())
            )

        transcripts = {s: stream("players/" + s) for s in SEATS}
        for seat, k in zip(SEATS, ("deck_a", "deck_b"), strict=True):
            assert json.loads(
                (path / "players" / (seat + ".context.json")).read_text()
            ) == deck_context(m[k], seat)
        states = stream("internal/states")
        decisions = stream("internal/decisions")
        for i, state in enumerate(states):
            assert i <= 8001 and state["sequence"] == i + 1
            check_state_snapshot(path, state, "benchmark")
            who = {p["id"]: p["name"] for p in state["players"]}
            assert set(who) == set(m["players"])
            if i == 0:
                assert state["reason"] == "start"
                continue
            if state["turn"] == 1 and state["active_player"]:
                assert who[state["active_player"]] == m["starting_player"]
            assert state["reason"] == "decision" and state["event"]["decision"] == i
            actor = state["event"]["actor"]
            obs = next(transcripts[who[actor]])
            assert (obs["decision"], obs["player_id"], obs["player"]) == (
                i,
                actor,
                who[actor],
            )
            sig = signature(obs)
            digest.update(sig)
            if i == 8001:
                audit_observation(obs, state)
                break
            action = next(decisions)
            assert action["state_sequence"] == i + 1 and action["observation"] == obs
            check_decision(action, state)
            index = trial.choose(obs)
            if trial.stop and first_stop is None:
                first_stop = i
                assert trial.players[trial.stop].calls == 256
            assert action["response"]["action"] == index
            digest.update(f"{index}\n".encode())
            move = action["selected"]
            steps.append((move["kind"], sig, move.get("value")))
        assert i == 8001 and len(steps) == 8000
        for stream_rows in (states, decisions, *transcripts.values()):
            assert next(stream_rows, None) is None
    start, pairs = repeats(steps)
    assert pairs >= 64 and obs["view"]["step"] == "DECLARE_BLOCKERS"
    if first_stop is not None:
        print("earlier cap", job, trial.stop, first_stop, flush=True)
    result = dict(zip(("left", "right", "seed", "role", "draw"), job, strict=True))
    result.update(
        decisions=len(steps),
        snapshots=i + 1,
        turn=obs["view"]["turn"],
        actor=obs["player"],
        first_block=start,
        block_cancel=pairs,
        stop=trial.stop,
        digest=digest.hexdigest(),
    )
    for side, policy in trial.players.items():
        result[side + "_calls"] = policy.calls if policy else 0
        result[side + "_fallback"] = policy.fallbacks if policy else 0
    if hasattr(trial, "decisions"):
        result["choices"] = trial.decisions()
    return result


def audit():
    assert json.loads(PROVENANCE.read_text()) == source(live=False)
    scheduled = set(plan())
    cases = {}
    for record in csv_rows(FILE) if FILE.exists() else []:
        cases[key(record)] = record
    logs = set()
    with (PRIVATE / "menu_failures.jsonl").open() as records:
        for x in map(json.loads, records):
            job = tuple(x["job"])
            folder, trace = x["error"]
            assert job in scheduled and job not in logs
            logs.add(job)
            assert trace.endswith("RuntimeError: Too many prompts\n")
            p = Path(folder)
            assert p.resolve().parent == (PRIVATE / "errors").resolve()
            row = check(job, p)
            if job in cases:
                assert cases[job] == {k: str(v) for k, v in row.items()}
            cases[job] = row
            print(
                "verified",
                job,
                row["actor"],
                row["first_block"],
                row["block_cancel"],
                "pairs",
                flush=True,
            )
    assert cases.keys() == logs
    write_csv(FILE, sorted(cases.values(), key=key))


def ledger():
    assert json.loads(PROVENANCE.read_text()) == source(live=False)
    rows = csv_rows(GAMES)
    complete = validate(rows, complete=False)
    failed = csv_rows(FILE) if FILE.exists() else []
    cells = {key(r) for r in failed}
    assert len(cells) == len(failed) and not cells & complete
    assert cells | complete == set(plan())
    for r in failed:
        assert r["actor"] in SEATS and r["stop"] in ("", "a", "b")
        assert int(r["decisions"]) == 8000 and int(r["snapshots"]) == 8002
        n = int(r["block_cancel"])
        assert n >= 64 and int(r["first_block"]) + 2 * n in (8000, 8001)
        assert len(bytes.fromhex(r["digest"])) == 32
        for side in "ab":
            assert 0 <= int(r[side + "_fallback"]) <= int(r[side + "_calls"]) <= 256
            if r["stop"] == side:
                assert int(r[side + "_calls"]) == 256
    return rows


if __name__ == "__main__":
    audit()
