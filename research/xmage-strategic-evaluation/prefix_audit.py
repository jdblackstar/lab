"""Additional read-only audit of interrupted games, never a terminal audit."""

from collections import Counter, deque
from contextlib import ExitStack
import json
from pathlib import Path
import sys

from common import DATA, ENV, csv_rows, write_csv
from local_models import PLANS, PRIVATE, segments
from trace_data import SEATS, records, manifest_role, prestart

sys.path.insert(0, str(ENV))
from xmage_poc.verify import (  # noqa: E402
    audit_model_prompts,
    audit_observation,
    check_decision,
    check_state_snapshot,
    deck_context,
)


def check(path, loop=None):
    internal = path / "internal"
    assert not (internal / "result.json").exists()
    manifest = json.loads((internal / "manifest.json").read_text())
    mode = manifest["recording_mode"]
    assert mode == "benchmark"
    ctl = json.loads((path / "model-controller.json").read_text())
    if loop is not None:
        assert manifest["seed"] == 5058 and manifest_role(manifest) == 2
        assert ctl["opponent"] == "scripted_v1" and ctl["pilot_seat"] == SEATS[0]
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
            act = next(decisions, None)
            if act is None and loop is not None:
                # Manually stopped in an automatic opponent turn. The last
                # script transcript is torn. No action or model reply is missing
                # from the *preceding* completed transcript pairs.
                loop.partial(transcripts[seat], n, seat)
                pending = True
                continue
            obs = next(transcripts[seat])
            assert (
                obs["decision"] == n
                and obs["player"] == seat
                and obs["player_id"] == event["actor"]
            )
            if act is None:
                audit_observation(obs, state)
                pending = True
            else:
                assert act["state_sequence"] == n + 1 and act["observation"] == obs
                check_decision(act, state)
                if loop is not None:
                    loop.observe(obs, act)
                    # Only the pilot can generate a prompt in this controller.
                    if seat == SEATS[1]:
                        continue
            # The renderer requires only these two fields, including on the
            # last question where no response or selected action exists.
            items.append(dict(decision=n, observation=obs))
        assert pending and next(decisions, None) is None
        assert all(next(transcripts[s], None) is None for s in SEATS)
    expected = set(SEATS) if loop is None else {SEATS[0]}
    assert {x["observation"]["player"] for x in items} == expected
    count = audit_model_prompts(path, items, ctl)
    with (path / "model-prompts.jsonl").open() as f:
        last = json.loads(deque(f, maxlen=1).pop())
    if loop is None:
        assert last["decision"] == len(items) == n
    else:
        assert count == 44 and last["decision"] == 428
    return dict(
        seed=manifest["seed"],
        role=manifest_role(manifest),
        actions=n - 1,
        states=n + 1,
        prompts=count,
        unanswered=int(loop is None),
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
                if not int(r["attempts"]) and not int(r["unmatched"]):
                    assert all(
                        not int(r[k]) for k in ("input", "output", "engine_result")
                    )
                    expected[key(phase, "prestart", r) + (0, 0)] += 1
                    continue
                if key(phase, "script_loop", r) == ("calk", "script_loop", 5058, 2):
                    spec = json.loads((DATA / "script_loop.json").read_text())
                    assert (spec["seed"], spec["role"]) == (5058, 2) and spec[
                        "partial_script_bytes"
                    ] > 0
                    assert (
                        int(r["attempts"]) == 44
                        and not int(r["unmatched"])
                        and not int(r["engine_result"])
                    )
                    actions = len(spec["indices"]) + 2 * spec["script_pairs"]
                    expected[key(phase, "script_loop", r) + (44, actions)] += 1
                    continue
                assert int(r["unmatched"]) == 1 and not int(r["engine_result"])
                expected[
                    key(phase, "interrupted", r) + (int(r["attempts"]) + 1, None)
                ] += 1
    actual = Counter()
    for r in rows:
        act = int(r["actions"])
        assert int(r["unanswered"]) == int(r["kind"] in ("cap", "interrupted"))
        assert int(r["states"]) == act + (0 if r["kind"] == "prestart" else 2)
        actual[
            key(r["phase"], r["kind"], r)
            + (int(r["prompts"]), None if r["kind"] == "interrupted" else act)
        ] += 1
    assert expected == actual, "Prefix audit must cover every incomplete recording"


def audit_phases(phases):
    """Audit only the named, already extracted ledgers and their recordings."""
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
                if not (path / "internal").exists():
                    assert kind == "interrupted"
                    kind = "prestart"
                    row = dict(
                        **prestart(path), actions=0, states=0, prompts=0, unanswered=0
                    )
                elif phase == "calk" and kind == "interrupted":
                    from script_loop import Loop, FILE

                    loop = Loop()
                    row = check(path, loop)
                    info = loop.result()
                    if FILE.exists():
                        assert json.loads(FILE.read_text()) == info
                    else:
                        with FILE.open("x") as f:
                            f.write(json.dumps(info) + "\n")
                    kind = "script_loop"
                else:
                    row = check(path)
                result.append(dict(phase=phase, kind=kind, **row))
        print(phase, len(result), flush=True)
    reconcile(result, phases)
    return sorted(result, key=lambda r: tuple(r.values()))


def main():
    from formats import register
    import change
    import orientation
    import rival

    register()
    change.register()
    orientation.register()
    rival.register()
    phases = [p for p in PLANS if (DATA / (p + ".csv")).is_file()]
    write_csv(DATA / "prefix_audits.csv", audit_phases(phases))


if __name__ == "__main__":
    main()
