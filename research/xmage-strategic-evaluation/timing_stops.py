"""Check what exhausted each timing imitation. No replacements for the original games."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from collections import Counter
import json
from multiprocessing import get_context
from statistics import median

from common import DATA, OUT, csv_rows, write_csv
from timing_games import LOCK, Trial, key, read, spec
from trace_data import repetitions, PRIVATE
from arena import FIELDS, play

FILE = DATA / "timing_stops.csv"


class Replay(Trial):
    def __init__(self, job):
        super().__init__(job)
        self.moves = []

    def choose(self, o):
        before = self.policy.calls
        i = super().choose(o)
        if self.policy.calls > before:
            a = o["actions"][i]
            assert o["player"] == "player_a" and not self.stop
            self.moves.append((o["view"]["turn"], a["kind"], a.get("value")))
        return i


def measure(r):
    job = key(r)
    trial = Replay(job)
    data, error = play(((*job[:4], "player_a"), {}, False), agents=[trial.choose] * 2)
    if error:
        return None, {"job": job, "error": error}
    row = dict(zip(FIELDS, data, strict=True))
    row.update(
        draw=job[4],
        stop=trial.stop,
        terminal_score=row["score"],
        a_calls=trial.policy.calls,
        a_fallback=trial.policy.fallbacks,
        b_calls=0,
        b_fallback=0,
        choices=trial.decisions(),
    )
    if trial.stop:
        row["score"] = 0
    bad = [k for k in set(row) | set(r) if str(row.get(k)) != r.get(k)]
    if bad:
        return None, {"job": job, "differences": sorted(bad)}
    actions = trial.moves
    assert trial.stop == "a" and len(actions) == 256
    count, run = repetitions(actions)
    tally = Counter(kind for _, kind, _ in actions)
    return dict(
        left=job[0],
        right=job[1],
        seed=job[2],
        role=job[3],
        draw=job[4],
        cast=tally["cast"],
        cancel=tally["cancel"],
        passed=tally["pass"],
        pairs=count,
        longest=run,
        last_turn=actions[-1][0],
        unique_turns=len({t for t, _, _ in actions}),
    ), None


def collect(records, workers):
    assert json.loads(LOCK.read_text()) == spec(True)
    rows, errors = [], []
    with ProcessPoolExecutor(workers, mp_context=get_context("spawn")) as pool:
        for n, (r, e) in enumerate(pool.map(measure, records), 1):
            if e:
                errors.append(e)
                with (PRIVATE / "timing_stop_errors.jsonl").open("a") as f:
                    print(json.dumps(e), file=f)
            else:
                rows.append(r)
            if n in (1, workers, len(records)) or n % 100 == 0:
                print(n, "of", len(records), "errors", len(errors), flush=True)
    assert not errors and len(rows) == len(records)
    if FILE.exists():
        assert csv_rows(FILE) == [{k: str(v) for k, v in r.items()} for r in rows]
    else:
        write_csv(FILE, rows)


def summarize(records, rows):
    assert len(records) == len(rows) > 0
    for old, new in zip(records, rows, strict=True):
        assert key(old) == key(new) and old["stop"] == "a"
        moves = json.loads(old["choices"])
        assert int(new["cast"]) == moves["cast"]
        assert int(new["passed"]) >= moves["pass_cast"]
        assert (
            0
            <= int(new["longest"])
            <= int(new["pairs"])
            <= min(int(new["cast"]), int(new["cancel"]))
        )
        assert sum(int(new[k]) for k in ("cast", "cancel", "passed")) <= 256
        assert (
            1 <= int(new["unique_turns"]) <= int(new["last_turn"]) <= int(old["turn"])
        )
    for arm in sorted({r["left"] for r in rows}):
        subset = [r for r in rows if r["left"] == arm]
        stat = dict(
            arm=arm,
            stops=len(subset),
            run_5=sum(int(r["longest"]) >= 5 for r in subset),
        )
        for k in (
            "cast",
            "cancel",
            "passed",
            "pairs",
            "longest",
            "last_turn",
            "unique_turns",
        ):
            v = [int(r[k]) for r in subset]
            stat.update(
                {k + "_min": min(v), k + "_median": median(v), k + "_max": max(v)}
            )
        yield stat


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", action="store_true")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    data = sorted((r for r in read() if r["stop"]), key=key)
    if args.replay:
        collect(data, args.workers)
    write_csv(OUT / "timing_stops.csv", summarize(data, csv_rows(FILE)))


if __name__ == "__main__":
    main()
