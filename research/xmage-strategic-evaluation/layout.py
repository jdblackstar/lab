"""Run LAYOUT.md with the frozen Q1K frequencies. No model responses."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from hashlib import sha256
import json
from multiprocessing import get_context
from pathlib import Path
from random import Random
from time import monotonic

from common import DATA, HERE, OUT, RNG, csv_rows, write_csv, write_json
from menu_matches import key, source
from menu_policy import PRIVATE, SEATS, Policy, first, signature
from menu_stalls import check
from arena import FIELDS, play
from policies import REFERENCES, SCRIPT, STYLES, Controller

ACTOR = "Q1K"
RIVALS = (SCRIPT, *REFERENCES)
CHOICE = OUT / "layout_choice.json"


def plan(stage, smoke=False):
    if stage == "fit":
        seeds = (99201,) if smoke else range(41001, 41065)
        rivals, seats = (SCRIPT,), (0,)
    elif stage == "test":
        seeds = (99202,) if smoke else range(42001, 42129)
        rivals, seats = RIVALS, (0, 1)
    else:
        raise ValueError(stage)
    jobs = [
        (a, b, seed, role, order)
        for seed in seeds
        for rival in rivals
        for seat in seats
        for a, b in [(rival, ACTOR) if seat else (ACTOR, rival)]
        for role in range(4)
        for order in (0, 1)
    ]
    assert len(set(jobs)) == len(jobs)
    Random(RNG + (3700 if stage == "fit" else 3701)).shuffle(jobs)
    return jobs


def cell(job):
    a, b, seed, role, order = job
    seat = int(b == ACTOR)
    assert seat != int(a == ACTOR) and order in (0, 1)
    return seed, (a if seat else b), seat, (3 - role if seat else role), order


def player_indices(obs):
    players = {p["playerId"]: p["name"] for p in obs["view"]["players"]}
    assert set(players.values()) == set(SEATS)
    assert players[obs["player_id"]] == obs["player"]
    both = {}
    for a in obs["actions"]:
        if a["kind"] == "target" and a["value"] in players:
            name = players[a["value"]]
            assert a["label"] == name and name not in both
            both[name] = a["index"]
    return tuple(both[s] for s in SEATS) if len(both) == 2 else ()


def assign(indices, order, seat):
    """The table still sees 'target' in both slots, so invert only its chosen index."""
    earlier, later = sorted(indices)
    assert earlier < later
    absolute = {earlier: indices[order], later: indices[1 - order]}
    # Self first in A for A-first, and in B for B-first. The other cases are rival first.
    own, opponent = indices[seat], indices[1 - seat]
    relative = (own, opponent) if order == seat else (opponent, own)
    assert (absolute[earlier], absolute[later]) == relative
    return absolute


class Trial:
    def __init__(self, job):
        seed, rival, self.seat, role, self.order = cell(job)
        self.rival = Controller(STYLES.get(rival))
        assert rival in RIVALS
        self.policy = Policy(ACTOR, ("layout", seed, role, rival))
        self.players = {
            s: self.policy if j == self.seat else None for j, s in enumerate("ab")
        }
        self.stop = ""
        self.tally = dict(offered=0, b_earlier=0, earlier=0, later=0, own=0, opponent=0)

    def choose(self, o):
        if o["player"] != SEATS[self.seat]:
            return self.rival(o)
        question, kinds = signature(o)
        if len(kinds) == 1:
            return 0
        if self.policy.calls == 256:
            self.stop = "ab"[self.seat]
            return first(kinds)
        i = self.policy.choose(question, kinds)
        if kinds.count("target") < 2:
            return i
        indices = player_indices(o)
        if not indices:
            return i
        mapping = assign(indices, self.order, self.seat)
        self.tally["offered"] += 1
        self.tally["b_earlier"] += int(indices[1] < indices[0])
        if i not in mapping:
            return i
        self.tally["earlier" if i == min(indices) else "later"] += 1
        j = mapping[i]
        self.tally["own" if j == indices[self.seat] else "opponent"] += 1
        return j

    def decisions(self):
        return json.dumps(self.tally, separators=(",", ":"))


def fixture(job):
    t = Trial(job)
    row, failure = play(((*job[:4], "player_a"), {}, False), agents=[t.choose] * 2)
    if failure:
        return job, failure
    r = dict(zip(FIELDS, row, strict=True))
    r.update(draw=job[4], stop=t.stop, terminal_score=r["score"], choices=t.decisions())
    if t.stop:
        r["score"] = int(t.stop == "b")
    for side, policy in t.players.items():
        r[side + "_calls"] = policy.calls if policy else 0
        r[side + "_fallback"] = policy.fallbacks if policy else 0
    return r, None


def score(r):
    """Return a Q1K imitation score or None for a stall without a prior cap."""
    if r["stop"]:
        return 0.0
    if "score" not in r:
        return None
    v = float(r["score"])
    return v if r["left"] == ACTOR else 1 - v


def validate(r):
    _, _, h, _, j = cell(key(r))
    assert int(r["snapshots"]) == int(r["decisions"]) + 2
    assert r["stop"] in ("", "ab"[h])
    if "score" in r:
        assert int(r["audit"]) == 1 and r["seat"] == "player_a"
        assert float(r["terminal_score"]) in (0.0, 0.5, 1.0)
        assert float(r["score"]) == (h if r["stop"] else float(r["terminal_score"]))
    else:
        pairs = int(r["block_cancel"])
        assert int(r["decisions"]) == 8000 and pairs >= 64
        assert int(r["first_block"]) + 2 * pairs in (8000, 8001)
        assert len(bytes.fromhex(r["digest"])) == 32
    for i, s in enumerate("ab"):
        n = int(r[s + "_calls"])
        assert (i == h or n == 0) and (r["stop"] != s or n == 256)
        assert 0 <= int(r[s + "_fallback"]) <= n <= 256
    c = json.loads(r["choices"])
    assert all(isinstance(v, int) and v >= 0 for v in c.values())
    assert c["b_earlier"] <= c["offered"] <= int(r["ab"[h] + "_calls"])
    assert c["earlier"] + c["later"] == c["own"] + c["opponent"] <= c["offered"]
    assert c["own"] == c["earlier" if h == j else "later"]


def path_for(stage, smoke=False):
    return (PRIVATE if smoke else DATA) / (
        ("smoke_" if smoke else "") + f"layout_{stage}.csv"
    )


def spec(stage, live=False):
    m = source(live=live)
    files = [Path(__file__), HERE / "menu_stalls.py"]
    if stage == "test":
        files.append(CHOICE)
    m["control"].update({p.name: sha256(p.read_bytes()).hexdigest() for p in files})
    jobs = plan(stage)
    m.update(
        stage=stage,
        jobs=len(jobs),
        jobs_digest=sha256(json.dumps(jobs).encode()).hexdigest(),
    )
    return m


def read(stage, smoke=False, partial=False):
    f = path_for(stage, smoke)
    if not smoke:
        assert json.loads(f.with_suffix(".json").read_text()) == spec(stage)
    stalled = f.with_name(f.stem + "_stalls.csv")
    rows = (csv_rows(f) if f.exists() else []) + (
        csv_rows(stalled) if stalled.exists() else []
    )
    left = set(plan(stage, smoke))
    for r in rows:
        left.remove(key(r))
        validate(r)
    assert partial or not left
    return rows


def selection(rows):
    bounds = []
    for i in (0, 1):
        x = [score(r) for r in rows if key(r)[-1] == i]
        assert len(x) * 2 == len(rows)
        lo = sum(v for v in x if v is not None)
        bounds.append([lo, lo + x.count(None)])
    a, b = bounds
    return dict(
        games_per_arm=len(rows) // 2,
        a_first=a,
        b_first=b,
        selected="b" if b[0] > a[1] else "a" if a[0] >= b[1] else "ambiguous",
    )


def freeze():
    record = selection(read("fit"))
    if CHOICE.exists():
        assert record == json.loads(CHOICE.read_text())
    else:
        assert not path_for("test").exists()
        write_json(CHOICE, record)
    return record


def collect(stage, workers, smoke=False):
    f = path_for(stage, smoke)
    meta = f.with_suffix(".json")
    stalled = f.with_name(f.stem + "_stalls.csv")
    log = PRIVATE / (f.stem + "_failures.jsonl")
    if not smoke:
        if stage == "test":
            # Full recheck before dispatch. Training outcomes must already be frozen.
            assert CHOICE.exists()
            freeze()
        m = spec(stage, True)
        if not meta.exists():
            assert not f.exists() and not stalled.exists() and not log.exists()
            write_json(meta, m)
        assert json.loads(meta.read_text()) == m
    rows = read(stage, smoke, partial=True)
    cases = {key(r) for r in rows}
    jobs = [j for j in plan(stage, smoke) if j not in cases]
    pending = {}
    if log.exists():
        for line in log.read_text().splitlines():
            record = json.loads(line)
            job = tuple(record["job"])
            if record["error"][1].endswith("RuntimeError: Too many prompts\n"):
                assert job not in pending
                pending[job] = record["error"]
        jobs = [j for j in jobs if j not in pending]
    start = monotonic()
    if jobs:
        with (
            f.open("a", newline="") as stream,
            ProcessPoolExecutor(workers, mp_context=get_context("spawn")) as pool,
        ):
            writer = None
            for i, (r, error) in enumerate(pool.map(fixture, jobs), 1):
                if error:
                    with log.open("a") as record:
                        print(json.dumps(dict(job=r, error=error)), file=record)
                    if not error[1].endswith("RuntimeError: Too many prompts\n"):
                        raise RuntimeError(f"technical failure on {r}, inspect {log}")
                    pending[r] = error
                else:
                    if writer is None:
                        writer = csv.DictWriter(
                            stream, fieldnames=list(r), lineterminator="\n"
                        )
                        if not stream.tell():
                            writer.writeheader()
                    writer.writerow(r)
                    stream.flush()
                if i in (1, workers, len(jobs)) or i % 100 == 0:
                    print(
                        stage,
                        i,
                        "of",
                        len(jobs),
                        "pending stalls",
                        len(pending),
                        "s/game",
                        round((monotonic() - start) / i, 3),
                        flush=True,
                    )
    if pending:
        stops = []
        for job, (folder, _) in sorted(pending.items()):
            folder = Path(folder)
            assert folder.resolve().parent == (PRIVATE / "errors").resolve()
            stops.append(check(job, folder, Trial))
        if stalled.exists():
            assert csv_rows(stalled) == [
                {k: str(v) for k, v in r.items()} for r in stops
            ]
        else:
            write_csv(stalled, stops)
    rows = read(stage, smoke)
    assert {key(r) for r in rows if "score" not in r} == pending.keys()
    print(
        "verified",
        len(rows) - len(pending),
        "terminal histories and",
        len(pending),
        "stalls",
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("fit", "test", "freeze"))
    cli.add_argument("--smoke", action="store_true")
    cli.add_argument("--workers", type=int, default=8)
    args = cli.parse_args()
    if args.stage == "freeze":
        assert not args.smoke
        print(freeze())
    else:
        collect(args.stage, args.workers, args.smoke)
