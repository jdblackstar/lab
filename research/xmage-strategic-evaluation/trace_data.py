"""Audit the local inference/runner join, expose only per-game numeric outcomes."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict, deque
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from common import DATA, ENV, ROOT, write_csv
from local_models import (
    PLANS,
    PRIVATE,
    Q1,
    Q4,
    KEEP,
    PHI,
    TARGET,
    segments,
    target_menu,
)

sys.path.insert(0, str(ROOT / "packages/ratings"))
sys.path.insert(0, str(ENV))
from lab_ratings import read_game  # noqa: E402
from xmage_poc.transport import deck_context  # noqa: E402

SEATS = ("player_a", "player_b")
SHORT = {
    Q1: "Q1",
    Q4: "Q4",
    KEEP: "Q1K",
    PHI: "Phi",
    TARGET: "Q4T",
    None: "scripted_v1",
}
COUNT = (
    "attempts",
    "invalid",
    "fallback",
    "input",
    "output",
    "zero",
    "pass",
    "cast",
    "land",
    "attack",
    "attack_all",
    "block",
    "undo",
    "cancel",
    "yes",
    "target",
    "self",
    "other",
    "mulligans",
    "putback",
    "both_players",
    "develop_offered",
    "develop_pass",
    "undo_offered",
    "would_force",
    "unique",
    "unsent",
    "cast_cancel",
    "longest_repeat",
    "target_menus",
    "menu_cancel",
)


def records(monitor):
    """Avoid materializing all expanded traces in memory at once."""
    for p in sorted((monitor / "traces/stream").glob("*.jsonl.zst")):
        with subprocess.Popen(["zstd", "-dc", str(p)], stdout=subprocess.PIPE) as proc:
            for line in proc.stdout:
                yield json.loads(line)
            assert proc.wait() == 0


def retained_folders(top):
    """Only the final runner sample can supply a fixed-position probe."""
    seen = set()
    for record in records(top / "eval/monitors/file"):
        assert record["ok"] and not record["errors"] and not record["is_timeout"]
        path = Path(record["traces"][0]["info"]["recording_path"])
        assert path.parent.resolve() == (top / "games").resolve() and path not in seen
        seen.add(path)
        yield path


def prompts(folder, sent):
    expected = {}
    unused = Counter()
    with (folder / "model-prompts.jsonl").open() as f:
        for r in map(json.loads, f):
            digest = sha256(
                json.dumps(r["messages"], sort_keys=True).encode()
            ).hexdigest()
            if sent[digest]:
                assert r["decision"] not in expected, (
                    "Multiple attempts need explicit treatment"
                )
                expected[r["decision"]] = (r["player"], sent[digest].popleft())
            else:
                unused[r["player"]] += 1
    return expected, unused


def manifest_role(info):
    color = info["deck_a"][0].split()[1]
    assert color in ("Red", "White") and info["starting_player"] in SEATS
    return 2 * int(color == "Red") + int(info["starting_player"] == SEATS[1])


def prestart(path, opponent="scripted_v1"):
    """Verify the launch metadata if the JVM never wrote a first state."""
    assert not (path / "internal").exists() and not list(path.rglob("*.jsonl"))
    ctl = json.loads((path / "model-controller.json").read_text())
    assert opponent in ("scripted_v1", "self_play")
    assert ctl["pilot_seat"] == SEATS[0] and ctl["opponent"] == opponent
    order = (ctl["pilot_deck"], ctl["opponent_deck"])
    assert set(order) == {"deck_a", "deck_b"}
    files = {"deck_a": "white.txt", "deck_b": "red.txt"}
    for seat, key in zip(SEATS, order, strict=True):
        lines = (ENV / "xmage_poc/decks" / files[key]).read_text().splitlines()
        observed = json.loads((path / "players" / (seat + ".context.json")).read_text())
        assert observed == deck_context(lines, seat)
    draw = ("play", "draw").index(ctl["pilot_play_order"])
    assert ctl["starting_player"] == SEATS[draw]
    return dict(seed=ctl["seed"], role=2 * int(order[0] == "deck_b") + draw)


def interrupted(top, retained, sent, opponent="scripted_v1"):
    """Account for every duplicate attempt separately after a native resume."""
    extra = set((top / "games").iterdir()) - retained
    if extra and not any((top / "eval/monitors").glob("file.attempt_*")):
        raise ValueError("Unexpected extra recording without a resumed attempt")
    rows = []
    for path in sorted(extra):
        if (path / "internal").exists():
            info = json.loads((path / "internal/manifest.json").read_text())
            cell = dict(seed=info["seed"], role=manifest_role(info))
        else:
            cell = prestart(path, opponent)
        used, unused = (
            prompts(path, sent) if (path / "model-prompts.jsonl").exists() else ({}, {})
        )
        rows.append(
            dict(
                **cell,
                attempts=len(used),
                input=sum(r["input"] for _, r in used.values()),
                output=sum(r["output"] for _, r in used.values()),
                unmatched=sum(unused.values()),
                engine_result=int((path / "internal/result.json").exists()),
            )
        )
    assert not any(sent.values()), "Unmatched request receipts"
    return sorted(rows, key=lambda r: tuple(r.values()))


def check_previous(monitor, index):
    """Every successful episode in every archived attempt must be retained."""
    for path in monitor.parent.glob("file.attempt_*/traces/stream.index.jsonl"):
        with path.open() as archive:
            for r in map(json.loads, archive):
                if r["ok"] and not r["num_errors"] and not r["timeout"]:
                    kept = index[r["id"]]
                    for key in (
                        "trace_ids",
                        "reward",
                        "stop_condition",
                        "truncated",
                        "input_tokens",
                        "output_tokens",
                        "turns",
                    ):
                        assert kept[key] == r[key], f"Resumed episode changed {key}"


def repetitions(moves):
    """Adjacent cast/cancel pairs and longest consecutive run for one card and turn."""
    count = longest = run = 0
    previous = None
    for i, ((turn, kind, card), (next_turn, following, _)) in enumerate(
        zip(moves, moves[1:])
    ):
        if kind == "cast" and following == "cancel" and turn == next_turn:
            assert card is not None
            count += 1
            run = run + 1 if previous == (i - 2, turn, card) else 1
            longest = max(longest, run)
            previous = (i, turn, card)
    return count, longest


def counters(folder, expected):
    counts = defaultdict(Counter)
    moves = defaultdict(list)
    opening_sizes = {}
    turn = 0
    decisions = 0
    with (folder / "internal/decisions.jsonl").open() as f:
        for r in map(json.loads, f):
            decisions += 1
            obs = r["observation"]
            turn = obs["view"]["turn"]
            if turn == 1 and obs["view"].get("step") == "UPKEEP":
                opening_sizes.setdefault(obs["player"], len(obs["view"]["myHand"]))
            if r["decision"] not in expected:
                continue
            seat, log = expected.pop(r["decision"])
            selected = r["selected"]
            opts = obs["actions"]
            assert obs["player"] == seat and log["choices"] == len(opts)
            assert log.get("index", selected["index"]) == selected["index"]
            ct = counts[seat]
            moves[seat].append((turn, selected["kind"], selected.get("value")))
            ct["attempts"] += 1
            ct["input"] += log["input"]
            ct["output"] += log["output"]
            ct["zero"] += selected["index"] == 0
            ct[selected["kind"]] += 1
            ct["undo"] += selected["kind"].startswith("remove_")
            if target_menu([a["kind"] for a in opts]):
                ct["target_menus"] += 1
                ct["menu_cancel"] += selected["kind"] == "cancel"
            msg = obs.get("message") or ""
            ct["mulligans"] += selected["kind"] == "yes" and msg.startswith("Mulligan")
            ct["putback"] += (
                selected["kind"] == "target"
                and "to put on the bottom of your library" in msg
            )
            ct["both_players"] += set(SEATS).issubset(
                a["label"] for a in opts if a["kind"] == "target"
            )
            if selected["kind"] == "target" and selected["label"] in SEATS:
                ct["self" if selected["label"] == seat else "other"] += 1
            kinds = [
                a["kind"]
                for a in opts
                if a["kind"] not in ("remove_attacker", "remove_blocker")
            ]
            if "pass" in kinds and ("cast" in kinds or "land" in kinds):
                ct["develop_offered"] += 1
                ct["develop_pass"] += selected["kind"] == "pass"
            ct["undo_offered"] += len(kinds) < len(opts)
            ct["would_force"] += len(kinds) == 1
            ct["unique"] += len({(a["kind"], a["label"]) for a in opts}) == 1
    assert not expected, "A model reply was not played"
    for seat, actions in moves.items():
        ct = counts[seat]
        if seat in opening_sizes:
            assert opening_sizes[seat] == 7 - ct["mulligans"]
        ct["cast_cancel"], ct["longest_repeat"] = repetitions(actions)
    return counts, decisions, turn


def extract(record, plan, top, sent, *, recheck=False):
    data = record["task"]["data"]
    assert record["ok"] and not record["errors"] and not record["is_timeout"]
    left, right = plan[:2]
    outcome = read_game(record)
    if isinstance(outcome, str):
        raise ValueError(f"Investigate unrateable episode {data['name']}: {outcome}")
    assert data["pilot_seat"] == SEATS[0] and data["seed"] == outcome.cluster
    role = 2 * int(data["pilot_deck"] == "deck_b") + int(
        data["pilot_play_order"] == "draw"
    )
    value = 0.5 if outcome.winner is None else int(outcome.winner == SEATS[0])
    traces = {t["info"]["seat"]: t for t in record["traces"]}
    actors = {SEATS[0]: left}
    if right:
        actors[SEATS[1]] = right
    assert actors.keys() == traces.keys()
    info = traces[SEATS[0]]["info"]
    path = Path(info["recording_path"])
    assert path.parent.resolve() == (top / "games").resolve()
    audit = info.get("recording_audit", {})
    if not outcome.forfeit:
        assert audit["privacy_passed"] and audit["model_prompt_privacy_passed"]
        assert audit["recording_mode"] == "benchmark"
        if recheck:
            from xmage_poc.verify import verify

            assert verify(path) == audit, "Recorded and recomputed audits disagree"
        result = json.loads((path / "internal/result.json").read_text())
        assert (
            result["ended"]
            and result["starting_player"] == data["starting_player"]
            and not result["errors"]
        )
        assert [p["name"] for p in result["players"] if p["won"]] == (
            [outcome.winner] if outcome.winner else []
        )
    expected, unused = prompts(path, sent)
    for player, log in expected.values():
        assert (
            actors[player] == log["model"] and log["valid"] and log["finish"] == "stop"
        )
    counts, decisions, turn = counters(path, expected)
    if not outcome.forfeit:
        assert not unused and decisions == audit["decisions"]
        assert audit["model_prompts"] == sum(c["attempts"] for c in counts.values())
    else:
        assert sum(unused.values()) <= 2
    row = dict(
        left=SHORT[left],
        right=SHORT[right],
        seed=data["seed"],
        role=role,
        seat=data["pilot_seat"],
        score=value,
        forfeit=int(outcome.forfeit),
        audit=int(bool(audit.get("privacy_passed"))),
        turn=turn,
        decisions=decisions,
    )
    for seat, actor in zip(SEATS, (left, right), strict=True):
        prefix = seat[-1] + "_"
        c = counts[seat]
        if actor:
            t = traces[seat]
            assert (
                t["agent"]["config"]["model"] == actor and t["ok"] and not t["errors"]
            )
            assert t["info"]["match"] == info["match"]
            assert (
                len(t["calls"])
                == c["attempts"]
                == t["metrics"]["model_action_attempts"]
            )
            assert (
                t["num_input_tokens"] == c["input"]
                and t["num_output_tokens"] == c["output"]
            )
            c["invalid"] = int(t["metrics"]["invalid_action_count"])
            c["fallback"] = int(t["metrics"]["fallback_action_count"])
            c["unsent"] = unused[seat]
            row[prefix + "stop"] = t["stop_condition"]
            row[prefix + "reward"] = t["rewards"]["seat_win" if right else "pilot_win"][
                "score"
            ]
        else:
            row[prefix + "stop"] = row[prefix + "reward"] = ""
        row.update({prefix + k: c[k] if actor else "" for k in COUNT})
    return row


def batch(phase, plan, *, recheck=False):
    top = PRIVATE / phase
    sent = defaultdict(deque)
    with (top / "local-requests.jsonl").open() as f:
        for q in map(json.loads, f):
            assert not sent[q["prompt_sha"]], "Ambiguous prompt digest"
            sent[q["prompt_sha"]].append(q)
    monitor = top / "eval/monitors/file"
    _, _, start, n, _ = plan
    count = sum(
        sum(x.values())
        for x in json.loads((monitor / "plan.json").read_text()).values()
    )
    index = {
        r["id"]: r
        for r in map(
            json.loads, (monitor / "traces/stream.index.jsonl").read_text().splitlines()
        )
    }
    assert count == 4 * n == len(index)
    check_previous(monitor, index)
    rows = []
    retained = set()
    for record in records(monitor):
        meta = index.pop(record["id"])
        assert meta["ok"] and not meta["num_errors"] and not meta["timeout"]
        retained.add(Path(record["traces"][0]["info"]["recording_path"]))
        rows.append(extract(record, plan, top, sent, recheck=recheck))
    assert not index and len(retained) == 4 * n
    extras = interrupted(top, retained, sent, "self_play" if plan[1] else "scripted_v1")

    def key(r):
        return (r["seed"], r["role"])

    assert sorted(map(key, rows)) == [
        (s, r) for s in range(start, start + n) for r in range(4)
    ]
    rows.sort(key=key)
    assert set(map(key, extras)) <= set(map(key, rows))
    return rows, extras


def compare_ledgers(phase, rows, extras):
    """Compare exact CSV bytes without writing to the observed data directory."""
    import tempfile

    with tempfile.TemporaryDirectory() as stage:
        for suffix, data in [(".csv", rows), ("_interrupted.csv", extras)]:
            original = DATA / (phase + suffix)
            if data:
                generated = Path(stage) / original.name
                write_csv(generated, data)
                assert original.read_bytes() == generated.read_bytes(), original.name
            else:
                assert not original.exists(), original.name


def convert(phase, *, recheck=False):
    _, _, start, n, _ = PLANS[phase]
    parts = segments(phase)
    if sum(p[3] for _, p in parts) != n:
        raise ValueError("Lock the final coverage before extracting secondary matches")
    rows, extras = [], []
    for tag, plan in parts:
        scored, failed = batch(tag, plan, recheck=recheck)
        rows.extend(scored)
        extras.extend(failed)
    assert [(r["seed"], r["role"]) for r in rows] == [
        (s, r) for s in range(start, start + n) for r in range(4)
    ]
    if recheck:
        compare_ledgers(phase, rows, extras)
        print(
            "verified",
            phase,
            len(rows),
            sum(int(r["audit"]) for r in rows),
            sum(int(r["forfeit"]) for r in rows),
            len(extras),
            flush=True,
        )
        return
    if extras:
        write_csv(DATA / (phase + "_interrupted.csv"), extras)
        print(
            phase,
            "interrupted",
            len(extras),
            "calls",
            sum(r["attempts"] for r in extras),
        )
    write_csv(DATA / (phase + ".csv"), rows)
    print(
        phase,
        len(rows),
        "games",
        sum(r["score"] for r in rows),
        "points",
        sum(r["forfeit"] for r in rows),
        "forfeits",
    )


if __name__ == "__main__":
    import change
    import formats
    import orientation
    import rival

    formats.register()
    change.register()
    orientation.register()
    rival.register()
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--recheck",
        action="store_true",
        help="Rerun terminal audits and compare ledgers read-only",
    )
    parser.add_argument("phases", nargs="+", choices=PLANS)
    args = parser.parse_args()
    for phase in args.phases:
        convert(phase, recheck=args.recheck)
