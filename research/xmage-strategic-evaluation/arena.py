"""Run audited, model-free experiments. Each game has an independent JVM."""

from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path
import random
import shutil
import tempfile
import time
import traceback

from xmage_poc.transport import GameSession, ROOT, other_seat, resolve_java
from xmage_poc.verify import verify

from policies import Controller, SCRIPT, STYLES, PANEL

HERE = Path(__file__).resolve().parent
POOL = (*PANEL, SCRIPT)
PAIRS = list(itertools.combinations(POOL, 2))
STAGES = {
    "train": (1001, 64, PAIRS + [(SCRIPT, SCRIPT)]),
    "test": (2001, 128, PAIRS),
    "seats": (2001, 16, PAIRS),
    "repeat_a": (2001, 16, PAIRS),
    "repeat_b": (2001, 16, PAIRS),
    "smoke": (99011, 1, [(a, SCRIPT) for a in PANEL] + [("Start", "Guard")]),
}
KEYS = ("left", "right", "seed", "role", "seat")
FIELDS = KEYS + (
    "score",
    "turn",
    "decisions",
    "snapshots",
    "audit",
    "left_attacks",
    "right_attacks",
    "left_blocks",
    "right_blocks",
    "left_casts",
    "right_casts",
    "left_mull",
    "right_mull",
)


def fingerprint():
    release = json.loads((ROOT / "runtime/release.json").read_text())
    for name, expected in release["sha256"].items():
        if (
            hashlib.sha256((ROOT / "runtime" / name).read_bytes()).hexdigest()
            != expected
        ):
            raise RuntimeError("Runtime differs from pinned release")
    return {
        "runtime": release["sha256"],
        "sources": {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in [
                HERE / "policies.py",
                ROOT / "transport.py",
                ROOT / "verify.py",
                ROOT / "decks/red.txt",
                ROOT / "decks/white.txt",
            ]
        },
    }


def tasks(start, n, pairs, seat):
    from xmage_poc.environment import XMageConfig, XMageTaskset

    taskset = XMageTaskset(
        XMageConfig(id="xmage-poc", num_games=4 * n, seed=start, pilot_seat=seat)
    )
    cases = []
    for t in taskset:
        d = t.data
        role = 2 * int(d.pilot_deck == "deck_b") + int(d.pilot_play_order == "draw")
        for left, right in pairs:
            cases.append((left, right, d.seed, role, seat))
    assert len(set(cases)) == 4 * n * len(pairs)
    return cases


def play(job, *, agents=None):
    """Pass each controller only its own observation. Audit then discard bulk recordings."""
    key, styles, keep = job
    left, right, seed, role, seat = key
    decks = [ROOT / "decks/white.txt", ROOT / "decks/red.txt"]
    if (role >= 2) != (seat == "player_b"):
        decks.reverse()
    starter = other_seat(seat) if role % 2 else seat
    names = (left, right)
    counts = [[0, 0] for _ in range(4)]
    if agents is None:
        agents = [Controller(styles[name]) for name in names]
    parent = Path(tempfile.mkdtemp(prefix="xse-"))
    folder = parent / "record"
    try:
        game = GameSession(
            folder,
            seed,
            deck_a=decks[0],
            deck_b=decks[1],
            recording_mode="benchmark",
            starting_player=starter,
        )
        try:
            while True:
                reply = game.receive(timeout=100)
                if reply["type"] == "result":
                    break
                obs = reply["observation"]
                if obs["decision"] > 8000:
                    raise RuntimeError("Too many prompts")
                i = int(obs["player"] != seat)
                idx = agents[i](obs)
                action = obs["actions"][idx]
                for j, kind in enumerate(("attack", "block", "cast", "yes")):
                    if action["kind"] == kind and (
                        j != 3 or (obs.get("message") or "").startswith("Mulligan")
                    ):
                        counts[j][i] += 1
                game.send(obs, idx)
        finally:
            game.close()
        audit = verify(folder)
        assert (
            audit["privacy_passed"]
            and audit["players"] == 2
            and audit["decisions"] == reply["decisions"]
        )
        assert json.loads((folder / "internal/result.json").read_text()) == reply
        assert (
            reply["starting_player"] == starter
            and reply["ended"]
            and not reply["errors"]
        )
        wins = [r["name"] for r in reply["players"] if r["won"]]
        assert len(wins) < 2
        score = 0.5 if not wins else int(wins[0] == seat)
        row = (
            *key,
            score,
            obs["view"]["turn"],
            audit["decisions"],
            audit["snapshots"],
            1,
            *(v for pair in counts for v in pair),
        )
        if keep:
            target = HERE / "private/examples" / ("-".join(map(str, key)))
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(folder, target)
        return row, None
    except Exception as error:
        err = traceback.format_exc()
        target = HERE / "private/errors" / parent.name
        target.parent.mkdir(parents=True, exist_ok=True)
        if folder.exists():
            shutil.move(folder, target)
            if isinstance(error, json.JSONDecodeError):
                # Distinguish startup warnings on stdout from truncated updates.
                # A malformed line might contain a seat view. Keep it local.
                (target / "malformed.txt").write_text(error.doc)
        return key, (str(target), err)
    finally:
        shutil.rmtree(parent, ignore_errors=True)


def run(name, start, n, pairs, seat, styles, workers=6, *, keep=False, folder=None):
    from multiprocessing import get_context

    resolve_java()
    directory = folder or HERE / "data"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{name}.csv"
    manifest = path.with_suffix(".json")
    jobs = tasks(start, n, pairs, seat)
    spec = {
        **fingerprint(),
        "stage": name,
        "start": start,
        "seeds": n,
        "pairs": [list(p) for p in pairs],
        "seat": seat,
        "policies": {
            key: asdict(styles[key]) if styles[key] else key
            for key in sorted({k for p in pairs for k in p})
        },
    }
    if manifest.exists():
        if json.loads(manifest.read_text()) != spec:
            raise RuntimeError("Refusing to mix different runs")
    else:
        if path.exists():
            raise RuntimeError("Missing provenance")
        manifest.write_text(json.dumps(spec, indent=2) + "\n")
    already = {}
    if path.exists():
        with path.open() as f:
            for row in csv.DictReader(f):
                k = (
                    row["left"],
                    row["right"],
                    int(row["seed"]),
                    int(row["role"]),
                    row["seat"],
                )
                assert (
                    k not in already
                    and row["audit"] == "1"
                    and float(row["score"]) in (0, 0.5, 1)
                    and None not in row.values()
                )
                already[k] = row
    assert set(already) <= set(jobs)
    # Interleave pairings within every seed, vary the order of roles.
    rng = random.Random(20261229)
    batch = 4 * len(pairs)
    pending = []
    for i in range(0, len(jobs), batch):
        group = [k for k in jobs[i : i + batch] if k not in already]
        rng.shuffle(group)
        pending.extend(group)
    if not pending:
        print(name, "already complete", len(jobs), flush=True)
        return
    active = [
        (
            key,
            styles,
            bool(keep) and key[3] == 0 and (key[2] == start or keep == "openings"),
        )
        for key in pending
    ]
    now = time.monotonic()
    errors = 0
    with (
        path.open("a", newline="") as f,
        ProcessPoolExecutor(workers, mp_context=get_context("spawn")) as pool,
    ):
        writer = csv.writer(f, lineterminator="\n")
        if not f.tell():
            writer.writerow(FIELDS)
        for i, (row, error) in enumerate(pool.map(play, active), 1):
            if error is not None:
                with (HERE / "private/failures.jsonl").open("a") as log:
                    log.write(json.dumps(dict(name=name, key=row, log=error)) + "\n")
                errors += 1
                print("failure", row, error[1].splitlines()[-1][:160], flush=True)
            else:
                writer.writerow(row)
                f.flush()
            if i % 50 == 0 or i in {1, workers, len(active)}:
                print(
                    time.strftime("%FT%TZ", time.gmtime()),
                    name,
                    len(already) + i,
                    len(jobs),
                    "errors",
                    errors,
                    "wall s/game",
                    round((time.monotonic() - now) / i, 3),
                    flush=True,
                )
    if errors:
        raise RuntimeError(
            f"{errors} failures. Inspect private/failures.jsonl and resume the same run."
        )
    # Canonical row order makes a fresh run comparable even across worker counts.
    with path.open() as f:
        contents = list(csv.DictReader(f))
    assert len(contents) == len(jobs)
    with path.with_suffix(".tmp").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(
            sorted(
                contents,
                key=lambda r: (int(r["seed"]), r["left"], r["right"], int(r["role"])),
            )
        )
    path.with_suffix(".tmp").replace(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=list(STAGES))
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--folder", type=Path)
    a = parser.parse_args()
    if (
        a.stage in ("test", "seats", "repeat_a", "repeat_b")
        and not (HERE / "results/bot_forecasts.csv").is_file()
    ):
        parser.error("Freeze calibration forecasts before validation")
    start, n, pairs = STAGES[a.stage]
    run(
        a.stage,
        start,
        n,
        pairs,
        "player_b" if a.stage in ("seats", "repeat_b") else "player_a",
        {**STYLES, SCRIPT: None},
        a.workers,
        keep=a.stage == "smoke",
        folder=a.folder or (HERE / "private" if a.stage == "smoke" else None),
    )


if __name__ == "__main__":
    main()
