"""New XMage games with the legal-menu policies specified in MENU_ONLY.md."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import hashlib
import json
from multiprocessing import get_context
from random import Random
from time import monotonic

from common import DATA, HERE, RNG, csv_rows, write_csv, write_json
from menu_policy import FILE, PRIVATE, Policy, first, signature
from arena import FIELDS, SCRIPT, fingerprint, play
from xmage_poc.transport import advance_action

PAIRS = (
    ("Q4", "Q1"),
    ("Q4", "Q1K"),
    ("Q4", "Phi"),
    ("Phi", "Q1"),
    ("Phi", "Q1K"),
    ("Q1K", "Q1"),
)
GAMES = DATA / "menu_games.csv"
PROVENANCE = GAMES.with_suffix(".json")


def plan(smoke=False):
    script = range(99081, 99082) if smoke else range(8101, 8229)
    direct = range(99082, 99083) if smoke else range(6001, 6049)
    jobs = []
    for pairs, seeds, repeats in (
        ([("Q4", SCRIPT)], script, 4),
        ([("Priority", SCRIPT)], script, 1),
        (PAIRS, direct, 4),
    ):
        for seed in seeds:
            for a, b in pairs:
                for role in range(4):
                    for d in range(1 if smoke else repeats):
                        jobs.append((a, b, seed, role, d))
    assert len(jobs) == len(set(jobs)) == (32 if smoke else 7168)
    Random(RNG + 3402).shuffle(jobs)
    return jobs


class Match:
    """Only the policy for the current actor receives a projected menu."""

    def __init__(self, job):
        self.stop = ""
        self.players = {
            side: None if name == SCRIPT else Policy(name, (job, side))
            for name, side in zip(job[:2], "ab", strict=True)
        }

    def choose(self, o):
        side = {"player_a": "a", "player_b": "b"}[o["player"]]
        policy = self.players[side]
        if policy is None:
            return advance_action(o)
        question, kinds = signature(o)
        if not self.stop and len(kinds) > 1 and policy.calls == 256:
            self.stop = side
        if self.stop:
            return first(kinds)
        return policy.choose(question, kinds)


def fixture(job):
    a, b, s, r, d = job
    match = Match(job)
    row, failure = play(
        ((a, b, s, r, "player_a"), {}, False), agents=[match.choose, match.choose]
    )
    if failure:
        return job, failure
    result = dict(zip(FIELDS, row, strict=True))
    result["draw"] = d
    result["stop"] = match.stop
    result["terminal_score"] = result["score"]
    if match.stop:
        result["score"] = int(match.stop == "b")
    for side, policy in match.players.items():
        result[side + "_calls"] = policy.calls if policy else 0
        result[side + "_fallback"] = policy.fallbacks if policy else 0
    return result, None


def key(r):
    return r["left"], r["right"], int(r["seed"]), int(r["role"]), int(r["draw"])


def source(*, live=True):
    if live:
        env = fingerprint()
    else:
        from common import ENV
        from integrity import source_hashes

        runtime = json.loads((ENV / "xmage_poc/runtime/release.json").read_text())
        env = {"runtime": runtime["sha256"], "sources": source_hashes()}
    return {
        **env,
        "control": {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in [
                FILE,
                HERE / "menu_policy.py",
                HERE / "menu_matches.py",
                HERE / "arena.py",
            ]
        },
        "rng": RNG,
        "jobs": len(plan()),
        "jobs_digest": hashlib.sha256(json.dumps(plan()).encode()).hexdigest(),
    }


def validate(rows, *, complete=True, smoke=False):
    jobs = {key(r) for r in rows}
    target = set(plan(smoke))
    assert len(jobs) == len(rows) and jobs <= target
    if complete:
        assert jobs == target
    for r in rows:
        assert r["seat"] == "player_a" and int(r["audit"]) == 1
        assert int(r["snapshots"]) == int(r["decisions"]) + 2
        assert float(r["terminal_score"]) in (0, 0.5, 1)
        who = r["stop"]
        assert who in ("", "a", "b")
        for side in "ab":
            calls = int(r[side + "_calls"])
            unknown = int(r[side + "_fallback"])
            assert 0 <= unknown <= calls <= 256
            if side == who:
                assert calls == 256
            if side == "b" and r["right"] == SCRIPT:
                assert calls == 0
            if side == "a" and r["left"] == "Priority":
                assert calls == unknown
        assert float(r["score"]) == (
            int(who == "b") if who else float(r["terminal_score"])
        )
    return jobs


def ledger():
    assert json.loads(PROVENANCE.read_text()) == source(live=False)
    rows = csv_rows(GAMES)
    validate(rows)
    return rows


def run(workers, smoke):
    path = PRIVATE / "menu_smoke.csv" if smoke else GAMES
    if not smoke:
        if not PROVENANCE.exists():
            assert not path.exists()
            write_json(PROVENANCE, source())
        assert json.loads(PROVENANCE.read_text()) == source()
    rows = csv_rows(path) if path.is_file() else []
    done = validate(rows, complete=False, smoke=smoke)
    pending = [j for j in plan(smoke) if j not in done]
    start, failures = monotonic(), 0
    with (
        path.open("a", newline="") as stream,
        ProcessPoolExecutor(workers, mp_context=get_context("spawn")) as pool,
    ):
        writer = None
        for i, (result, error) in enumerate(pool.map(fixture, pending), 1):
            if error:
                failures += 1
                with (PRIVATE / "menu_failures.jsonl").open("a") as f:
                    print(json.dumps(dict(job=result, error=error)), file=f)
                print("failure", result, flush=True)
            else:
                if writer is None:
                    writer = csv.DictWriter(
                        stream, fieldnames=list(result), lineterminator="\n"
                    )
                    if not stream.tell():
                        writer.writeheader()
                writer.writerow(result)
                stream.flush()
            if i in (1, workers, len(pending)) or i % 100 == 0:
                print(
                    "checked",
                    len(done) + i,
                    "of",
                    len(done) + len(pending),
                    "errors",
                    failures,
                    "s/game",
                    round((monotonic() - start) / i, 3),
                    flush=True,
                )
    if failures:
        raise RuntimeError("Check menu_failures.jsonl before resuming")
    rows = csv_rows(path)
    validate(rows, smoke=smoke)
    stage = path.with_suffix(".tmp")
    write_csv(stage, sorted(rows, key=key))
    stage.replace(path)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--smoke", action="store_true")
    cli.add_argument("--workers", type=int, default=6)
    args = cli.parse_args()
    run(args.workers, args.smoke)
