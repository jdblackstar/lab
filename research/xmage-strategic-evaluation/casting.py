"""Recover one pre-decision casting flag from Q4 traces and audited Raid replays."""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import cache
import json
from multiprocessing import get_context

from common import DATA, OUT, csv_rows, write_csv
from imitation import TRAINING, TEACHER, RaidMatch, frequencies, read
from arena import SCRIPT, FIELDS, play
from menu_policy import PRIVATE, tables, signature

ACTORS = ("Raid", "Q4")
PHASES = {"fit": "cal4", "test": "formatB"}
FILES = {(a, p): DATA / f"casting_{a}_{p}.csv" for a in ACTORS for p in PHASES}


def timing(o):
    view = o["view"]
    return int(
        view.get("activePlayerId") == o["player_id"]
        and view.get("step") in ("PRECOMBAT_MAIN", "POSTCOMBAT_MAIN")
        and not view["stack"]
    )


def add(c, o, i):
    flag, kinds = signature(o)
    if len(kinds) > 1 and "cast" in kinds:
        assert not flag and 0 <= i < len(kinds)
        c[timing(o), kinds, i] += 1


def q4_fixture(job):
    game, path = job
    with (path / "model-prompts.jsonl").open() as f:
        requested = {r["decision"] for r in map(json.loads, f)}
    c = Counter()
    n = 0
    with (path / "internal/decisions.jsonl").open() as f:
        for r in map(json.loads, f):
            o, a = r["observation"], r["selected"]
            if o["player"] != "player_a" or len(o["actions"]) == 1:
                continue
            requested.remove(r["decision"])
            add(c, o, a["index"])
            n += 1
    assert (n, len(requested)) == (int(game["a_attempts"]), int(game["a_unsent"]))
    return c


def q4_jobs(part):
    from finish import folders

    p = PHASES[part]
    games = {
        (p, int(r["seed"]), int(r["role"])): r for r in csv_rows(DATA / f"{p}.csv")
    }
    for k, path in folders(p):
        yield games.pop(k), path
    assert not games


class Recheck(RaidMatch):
    def __init__(self, job):
        super().__init__(job)
        self.cast = Counter()

    def choose(self, o):
        i = super().choose(o)
        if o["player"] == "player_a":
            assert not self.stop
            add(self.cast, o, i)
        return i


def replay(job):
    trial = Recheck(job)
    row, err = play(((*job[:4], "player_a"), {}, False), agents=[trial.choose] * 2)
    if err:
        return job, err
    measured = dict(zip(FIELDS, row, strict=True))
    measured.update(
        draw=0,
        stop=trial.stop,
        terminal_score=measured["score"],
        a_calls=trial.policy.calls,
        a_fallback=0,
        b_calls=0,
        b_fallback=0,
        choices=trial.decisions(),
    )
    return measured, trial.cast


def replay_counts(records, pool):
    jobs = [(TEACHER, SCRIPT, int(r["seed"]), int(r["role"]), 0) for r in records]
    c = Counter()
    for i, (old, (now, split)) in enumerate(
        zip(records, pool.map(replay, jobs), strict=True), 1
    ):
        if not isinstance(now, dict):
            with (PRIVATE / "casting_errors.jsonl").open("a") as f:
                print(json.dumps(dict(job=now, error=split)), file=f)
            raise RuntimeError(f"failed replay on {now}")
        assert old == {k: str(v) for k, v in now.items()}, jobs[i - 1]
        c.update(split)
        if i % 100 == 0:
            print("identical replays", i, "of", len(jobs), flush=True)
    return c


@cache
def original(actor, part):
    if actor == TEACHER:
        return frequencies(
            csv_rows(TRAINING if part == "fit" else OUT / "raid_choices.csv")
        )
    assert actor == "Q4"
    if part == "fit":
        return tables()[actor]
    return frequencies(
        r
        for r in csv_rows(DATA / "action_counts_test.csv")
        if r["actor"] == "Q4" and r["group"] == "script"
    )


def verify(actor, rows, parts=tuple(PHASES)):
    fitted = {part: {} for part in parts}
    for r in rows:
        bit, k, i, n = (
            int(r["main"]),
            tuple(r["kinds"].split()),
            int(r["index"]),
            int(r["count"]),
        )
        assert bit in (0, 1) and n > 0 and "cast" in k and 0 <= i < len(k)
        row = fitted[r["part"]].setdefault((bit, k), {})
        assert i not in row
        row[i] = n
    for part, split in fitted.items():
        merged = Counter()
        for (_, k), d in split.items():
            for i, n in d.items():
                merged[k, i] += n
        expected = Counter(
            {
                (k, i): n
                for (m, k), d in original(actor, part).items()
                if not m and "cast" in k
                for i, n in d.items()
            }
        )
        assert merged == expected and merged
    return fitted


def extract(actor, workers):
    rows = []
    with ProcessPoolExecutor(workers, mp_context=get_context("spawn")) as pool:
        for part, p in PHASES.items():
            size = 256 if part == "fit" else 512
            if actor == TEACHER:
                games, stalls = read("raid_" + part)
                records = [r for r in games if r["left"] == TEACHER]
                assert len(records) == size and not any(
                    r["left"] == TEACHER for r in stalls
                )
                c = replay_counts(records, pool)
            else:
                assert actor == "Q4"
                jobs = list(q4_jobs(part))
                assert len(jobs) == size
                c = Counter()
                for i, g in enumerate(pool.map(q4_fixture, jobs), 1):
                    c.update(g)
                    if i % 100 == 0:
                        print(p, i, "of", size, flush=True)
            print(
                actor,
                part,
                size,
                "games",
                c.total(),
                "casting opportunities",
                flush=True,
            )
            rows.extend(
                dict(part=part, main=m, kinds=" ".join(k), index=j, count=n)
                for (m, k, j), n in sorted(c.items())
            )
    verify(actor, rows)
    for p in PHASES:
        path = FILES[actor, p]
        subset = [r for r in rows if r["part"] == p]
        if path.exists():
            assert csv_rows(path) == [
                {k: str(v) for k, v in row.items()} for row in subset
            ]
        else:
            write_csv(path, subset)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("actor", choices=ACTORS)
    cli.add_argument("--workers", type=int, default=8)
    cli.add_argument("--smoke", action="store_true")
    args = cli.parse_args()
    if args.smoke:
        assert args.actor == TEACHER
        from imitation import study_game

        records = []
        for k in range(4):
            r, err = study_game((TEACHER, SCRIPT, 99301, k, 0))
            assert not err and not r["stop"]
            records.append({k: str(v) for k, v in r.items()})
        with ProcessPoolExecutor(args.workers, mp_context=get_context("spawn")) as pool:
            assert replay_counts(records, pool).total() > 0
        print("four practice ledgers reproduced")
    else:
        extract(args.actor, args.workers)
