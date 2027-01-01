"""New control fixtures for DEAL_MATCH.md and POSITIVE.md, with no model calls."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
from functools import cache
from hashlib import sha256
import json
from multiprocessing import get_context
from pathlib import Path
from random import Random
from time import monotonic

from common import DATA, HERE, RNG, csv_rows, write_csv, write_json
from menu_policy import PRIVATE, UNDO, Policy, first, signature
from menu_matches import Match, fixture, key, source
from menu_stalls import check
from arena import FIELDS, SCRIPT, play
from policies import Controller, STYLES
from xmage_poc.transport import advance_action

PEERS = ("Q1K", "Phi")
STAGES = ("matched", "raid_fit", "raid_test")
TRAINING = DATA / "raid_counts.csv"
TEACHER, COPY = "Raid", "RaidTable"


def plan(stage, smoke=False):
    if stage == "matched":
        seeds = [99091] if smoke else range(12001, 12041)
        pairs = [
            (a, b, 1 if smoke else 8) for p in PEERS for a, b in (("Q4", p), (p, "Q4"))
        ]
    elif stage == "raid_fit":
        seeds = [99092] if smoke else range(5001, 5065)
        pairs = [(TEACHER, SCRIPT, 1)]
    elif stage == "raid_test":
        seeds = [99093] if smoke else range(8101, 8229)
        pairs = [(TEACHER, SCRIPT, 1), (COPY, SCRIPT, 1 if smoke else 4)]
    else:
        raise ValueError(stage)
    jobs = [
        (a, b, s, r, d)
        for s in seeds
        for a, b, n in pairs
        for r in range(4)
        for d in range(n)
    ]
    assert len(set(jobs)) == len(jobs)
    Random(RNG + 3500 + STAGES.index(stage)).shuffle(jobs)
    return jobs


def dataset(stage, smoke=False):
    return (PRIVATE / f"smoke_{stage}.csv") if smoke else DATA / f"{stage}.csv"


def training_file(smoke):
    return PRIVATE / "smoke_raid_counts.csv" if smoke else TRAINING


def spec(stage, live=False):
    env = source(live=live)
    jobs = plan(stage)
    files = [Path(__file__), HERE / "menu_stalls.py"]
    if stage == "raid_test":
        files.append(TRAINING)
    env.update(
        stage=stage,
        jobs=len(jobs),
        jobs_digest=sha256(json.dumps(jobs).encode()).hexdigest(),
    )
    env["control"].update({x.name: sha256(x.read_bytes()).hexdigest() for x in files})
    return env


def counts(rows):
    """Tally choices, never receiving feedback from the score in the game."""
    result = Counter()
    for row in rows:
        local = 0
        for m, words, i, n in json.loads(row["choices"]):
            kinds = words.split()
            assert m in (0, 1) and len(kinds) > 1 and 0 <= i < len(kinds)
            assert kinds[i] not in UNDO and n > 0
            result[m, words, i] += n
            local += n
        assert local == (int(row["a_calls"]) if row["left"] == TEACHER else 0)
    return [
        dict(opening=m, kinds=k, index=i, count=n)
        for (m, k, i), n in sorted(result.items())
    ]


def frequencies(rows):
    ft = defaultdict(dict)
    for r in rows:
        k = int(r["opening"]), tuple(r["kinds"].split())
        i = int(r["index"])
        assert i not in ft[k] and 0 <= i < len(k[1]) and int(r["count"]) > 0
        ft[k][i] = int(r["count"])
    assert ft
    return dict(ft)


@cache
def lookup(smoke):
    return frequencies(csv_rows(training_file(smoke)))


class RaidMatch:
    """Observe only the teacher's active choices. The copy receives the projection."""

    def __init__(self, job):
        assert job[0] in (TEACHER, COPY) and job[1] == SCRIPT
        self.stop = ""
        # The untrained priority policy starts with an empty table.
        self.policy = Policy("Priority", (job, "a"))
        self.players = {"a": self.policy, "b": None}
        self.chosen = Counter()
        self.teacher = None
        if job[0] == TEACHER:
            self.teacher = Controller(STYLES[TEACHER])
        else:
            self.policy.table = lookup(job[2] == 99093)

    def choose(self, o):
        if o["player"] == "player_b":
            return advance_action(o)
        assert o["player"] == "player_a"
        m, kinds = signature(o)
        if len(kinds) == 1:
            return 0
        if self.policy.calls == 256:
            self.stop = "a"
            return first(kinds)
        if self.teacher is None:
            return self.policy.choose(m, kinds)
        i = self.teacher(o)
        assert 0 <= i < len(kinds) and kinds[i] not in UNDO
        self.chosen[m, " ".join(kinds), i] += 1
        self.policy.calls += 1
        return i

    def decisions(self):
        return json.dumps(
            [(*k, n) for k, n in sorted(self.chosen.items())], separators=(",", ":")
        )


def study_game(job):
    if job[1] != SCRIPT:
        return fixture(job)
    actor, _, seed, role, draw = job
    match = RaidMatch(job)
    row, error = play(
        ((actor, SCRIPT, seed, role, "player_a"), {}, False), agents=[match.choose] * 2
    )
    if error:
        return job, error
    result = dict(zip(FIELDS, row, strict=True))
    result.update(
        draw=draw,
        stop=match.stop,
        terminal_score=result["score"],
        a_calls=match.policy.calls,
        a_fallback=match.policy.fallbacks,
        b_calls=0,
        b_fallback=0,
        choices=match.decisions(),
    )
    if match.stop:
        result["score"] = 0
    return result, None


def inspect(stage):
    """A stalled audit is a separate, nonterminal observation. Never retry it."""
    records = PRIVATE / f"{stage}_failures.jsonl"
    incomplete = []
    if records.exists():
        schedule = set(plan(stage))
        for info in map(json.loads, records.read_text().splitlines()):
            job = tuple(info["job"])
            folder, trace = info["error"]
            assert job in schedule
            schedule.remove(job)
            assert Path(folder).resolve().parent == (PRIVATE / "errors").resolve()
            assert trace.endswith("RuntimeError: Too many prompts\n")
            r = check(job, Path(folder), Match if stage == "matched" else RaidMatch)
            incomplete.append(r)
            print(
                "verified stalled prefix", job, r["stop"], r["block_cancel"], flush=True
            )
    dest = DATA / f"{stage}_stalls.csv"
    if incomplete:
        incomplete.sort(key=key)
        if dest.exists():
            assert csv_rows(dest) == [
                {k: str(v) for k, v in row.items()} for row in incomplete
            ]
        else:
            write_csv(dest, incomplete)
    else:
        assert not dest.exists()


def validate(stage, rows, stalls, *, smoke=False, partial=False):
    seen = set()
    for done, records in [(True, rows), (False, stalls)]:
        for r in records:
            idx = key(r)
            assert idx not in seen
            seen.add(idx)
            stop = r["stop"]
            assert stop in ("", "a", "b")
            assert int(r["decisions"]) + 2 == int(r["snapshots"])
            if done:
                assert int(r["audit"]) == 1 and r["seat"] == "player_a"
                score = float(r["terminal_score"])
                assert score in (0, 0.5, 1)
                assert float(r["score"]) == (int(stop == "b") if stop else score)
            else:
                assert "score" not in r and "terminal_score" not in r
                assert (
                    int(r["decisions"]) == 8000
                    and len(bytes.fromhex(r["digest"])) == 32
                )
                pairs = int(r["block_cancel"])
                assert pairs >= 64 and int(r["first_block"]) + 2 * pairs in (8000, 8001)
            for side in "ab":
                n = int(r[side + "_calls"])
                assert 0 <= int(r[side + "_fallback"]) <= n <= 256
                if side == stop:
                    assert n == 256
                if side == "b" and idx[1] == SCRIPT:
                    assert not n
    target = set(plan(stage, smoke))
    assert seen <= target and (partial or seen == target)
    if stage != "matched":
        counts(rows + stalls)
    return seen


def read(stage, smoke=False):
    path = dataset(stage, smoke)
    if not smoke:
        assert json.loads(path.with_suffix(".json").read_text()) == spec(stage)
    rows = csv_rows(path)
    pending = DATA / f"{stage}_stalls.csv"
    stalls = csv_rows(pending) if not smoke and pending.exists() else []
    validate(stage, rows, stalls, smoke=smoke)
    return rows, stalls


def freeze(smoke=False):
    rows, stalls = read("raid_fit", smoke)
    # A verified unfinished history contributes only the actions it actually took.
    choices = counts(rows + stalls)
    path = training_file(smoke)
    if path.exists():
        assert csv_rows(path) == [
            {k: str(v) for k, v in row.items()} for row in choices
        ]
    else:
        assert not dataset("raid_test", smoke).exists()
        write_csv(path, choices)
    lookup.cache_clear()
    print(
        "verified",
        len(lookup(smoke)),
        "trained menus",
        sha256(path.read_bytes()).hexdigest(),
    )


def collect(stage, workers, smoke=False):
    path = dataset(stage, smoke)
    if stage == "raid_test":
        freeze(smoke)
    log = PRIVATE / f"{stage}_failures.jsonl"
    if not smoke:
        meta = path.with_suffix(".json")
        if not meta.exists():
            assert not path.exists() and not log.exists()
            write_json(meta, spec(stage, True))
        assert json.loads(meta.read_text()) == spec(stage, True)
    rows = csv_rows(path) if path.exists() else []
    old = (
        set()
        if smoke or not log.exists()
        else {tuple(json.loads(x)["job"]) for x in log.read_text().splitlines()}
    )
    have = validate(stage, rows, [], smoke=smoke, partial=True)
    assert not have & old
    jobs = [x for x in plan(stage, smoke) if x not in have | old]
    errors = 0
    t = monotonic()
    if jobs:
        with (
            path.open("a", newline="") as stream,
            ProcessPoolExecutor(workers, mp_context=get_context("spawn")) as pool,
        ):
            writer = None
            for i, (result, err) in enumerate(pool.map(study_game, jobs), 1):
                if err:
                    if smoke:
                        raise RuntimeError((result, err))
                    with log.open("a") as f:
                        print(json.dumps(dict(job=result, error=err)), file=f)
                    print("failure", result, flush=True)
                    errors += 1
                else:
                    if writer is None:
                        writer = csv.DictWriter(
                            stream, fieldnames=list(result), lineterminator="\n"
                        )
                        if not stream.tell():
                            writer.writeheader()
                    writer.writerow(result)
                    stream.flush()
                if i in (1, workers, len(jobs)) or i % 100 == 0:
                    print(
                        stage,
                        len(have) + len(old) + i,
                        "of",
                        len(plan(stage, smoke)),
                        "errors",
                        len(old) + errors,
                        "s/game",
                        round((monotonic() - t) / i, 3),
                        flush=True,
                    )
    if not smoke:
        inspect(stage)
    rows, stalls = read(stage, smoke)
    print("verified", len(rows), "terminal histories and", len(stalls), "stalls")
    if stage == "raid_fit":
        freeze(smoke)
        if smoke:
            # Compare the full teacher to its unwrapped implementation on these deals.
            for rec in rows:
                ident = (
                    TEACHER,
                    SCRIPT,
                    int(rec["seed"]),
                    int(rec["role"]),
                    "player_a",
                )
                raw, error = play(
                    (ident, {TEACHER: STYLES[TEACHER], SCRIPT: None}, False)
                )
                assert not error and not rec["stop"]
                assert [rec[name] for name in FIELDS] == list(map(str, raw))
            print("unwrapped Raid agrees on all retained smoke fields")


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("stage", choices=STAGES)
    args.add_argument("--workers", type=int, default=8)
    args.add_argument("--smoke", action="store_true")
    options = args.parse_args()
    collect(options.stage, options.workers, options.smoke)
