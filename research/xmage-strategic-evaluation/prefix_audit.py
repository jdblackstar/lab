"""Additional read-only audit of interrupted games, never a terminal audit."""

from collections import Counter, deque
from contextlib import ExitStack
import json
from pathlib import Path
import sys

from common import DATA, ENV, csv_rows, write_csv
from local_models import PLANS, PRIVATE, segments
from trace_data import SEATS, records, manifest_role

sys.path.insert(0, str(ENV))
from xmage_poc.verify import (  # noqa: E402
    audit_model_prompts,
    audit_observation,
    check_decision,
    check_state_snapshot,
    deck_context,
)


def check(path):
    internal = path / "internal"
    assert not (internal / "result.json").exists()
    manifest = json.loads((internal / "manifest.json").read_text())
    mode = manifest["recording_mode"]
    assert mode == "benchmark"
    ctl = json.loads((path / "model-controller.json").read_text())
    items = []
    with ExitStack() as files:

        def stream(key):
            return map(
                json.loads, files.enter_context((path / (key + ".jsonl")).open())
            )

        states = stream("internal/states")
        decisions = stream("internal/decisions")
        transcripts = {s: stream("players/" + s) for s in SEATS}
        for seat, key in zip(SEATS, ["deck_a", "deck_b"], strict=True):
            recorded = json.loads(
                (path / "players" / (seat + ".context.json")).read_text()
            )
            assert recorded == deck_context(manifest[key], seat)
        first = next(states)
        check_state_snapshot(path, first, mode)
        assert first["reason"] == "start" and first["sequence"] == 1
        assert (
            set(manifest["players"])
            == set(manifest["bridge_players"])
            == {p["id"] for p in first["players"]}
        )
        pending = False
        for n, state in enumerate(states, 1):
            assert (
                not pending
                and state["sequence"] == n + 1
                and state["reason"] == "decision"
            )
            check_state_snapshot(path, state, mode)
            event = state["event"]
            assert event["decision"] == n
            who = {p["id"]: p["name"] for p in state["players"]}
            if state["turn"] == 1 and state["active_player"]:
                assert who[state["active_player"]] == manifest["starting_player"]
            seat = who[event["actor"]]
            obs = next(transcripts[seat])
            assert (
                obs["decision"] == n
                and obs["player"] == seat
                and obs["player_id"] == event["actor"]
            )
            act = next(decisions, None)
            if act is None:
                audit_observation(obs, state)
                pending = True
            else:
                assert act["state_sequence"] == n + 1 and act["observation"] == obs
                check_decision(act, state)
            # The renderer requires only these two fields, including on the
            # last question where no response or selected action exists.
            items.append(dict(decision=n, observation=obs))
        assert pending and next(decisions, None) is None
        assert all(next(transcripts[s], None) is None for s in SEATS)
    assert {x["observation"]["player"] for x in items} == set(SEATS)
    count = audit_model_prompts(path, items, ctl)
    with (path / "model-prompts.jsonl").open() as f:
        last = json.loads(deque(f, maxlen=1).pop())
    assert last["decision"] == len(items)
    return dict(
        seed=manifest["seed"],
        role=manifest_role(manifest),
        actions=len(items) - 1,
        states=len(items) + 1,
        prompts=count,
        unanswered=1,
    )


def reconcile(rows, phases):
    def key(phase, kind, r):
        return phase, kind, int(r["seed"]), int(r["role"])

    expected = Counter()
    for phase in phases:
        for r in csv_rows(DATA / (phase + ".csv")):
            if int(r["forfeit"]):
                count = sum(int(r[side + "_attempts"] or 0) for side in "ab")
                assert sum(int(r[side + "_unsent"] or 0) for side in "ab") == 1
                expected[key(phase, "cap", r) + (count + 1, int(r["decisions"]))] += 1
        extra = DATA / (phase + "_interrupted.csv")
        if extra.exists():
            for r in csv_rows(extra):
                assert int(r["unmatched"]) == 1 and not int(r["engine_result"])
                expected[
                    key(phase, "interrupted", r) + (int(r["attempts"]) + 1, None)
                ] += 1
    actual = Counter()
    for r in rows:
        act = int(r["actions"])
        assert int(r["unanswered"]) == 1 and int(r["states"]) == act + 2
        actual[
            key(r["phase"], r["kind"], r)
            + (int(r["prompts"]), act if r["kind"] == "cap" else None)
        ] += 1
    assert expected == actual, "Prefix audit must cover every incomplete recording"


def main():
    from formats import register

    register()
    phases = [p for p in PLANS if (DATA / (p + ".csv")).is_file()]
    result = []
    for phase in phases:
        for folder, _ in segments(phase):
            top = PRIVATE / folder
            paths = [
                p
                for p in (top / "games").iterdir()
                if not (p / "internal/result.json").exists()
            ]
            if not paths:
                continue
            kept = {
                Path(r["traces"][0]["info"]["recording_path"])
                for r in records(top / "eval/monitors/file")
            }
            for path in paths:
                kind = "cap" if path in kept else "interrupted"
                result.append(dict(phase=phase, kind=kind, **check(path)))
        print(phase, len(result), flush=True)
    reconcile(result, phases)
    write_csv(
        DATA / "prefix_audits.csv", sorted(result, key=lambda r: tuple(r.values()))
    )


if __name__ == "__main__":
    main()
