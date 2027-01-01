"""Play fixed menu policies with or without the single TIMING.md feature."""

import argparse
from collections import Counter
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
from random import Random

from common import DATA, HERE, RNG, csv_rows, write_json
from casting import FILES, ACTORS, TEACHER, original, timing, verify
from control_batch import run
from imitation import TRAINING, COPY
from menu_matches import key, source
from menu_policy import PRIVATE, Policy, first, signature
from arena import FIELDS, SCRIPT, play
from xmage_poc.transport import advance_action

GAMES = DATA / "timing_games.csv"
LOCK = GAMES.with_suffix(".json")
ARMS = {"mode": 1, "timed": 4, "timed_mode": 1}


def plan(smoke=False):
    seeds = (99302,) if smoke else range(8101, 8229)
    jobs = [
        (actor + "." + arm, SCRIPT, s, k, d)
        for actor in ACTORS
        for arm, n in ARMS.items()
        for s in seeds
        for k in range(4)
        for d in range(1 if smoke else n)
    ]
    assert len(jobs) == len(set(jobs)) == (24 if smoke else 6144)
    Random(RNG + 3741).shuffle(jobs)
    return jobs


def spec(live=False):
    m = source(live=live)
    files = [
        Path(__file__),
        TRAINING,
        *(FILES[a, "fit"] for a in ACTORS),
        *(
            HERE / name
            for name in (
                "casting.py",
                "imitation.py",
                "control_batch.py",
                "menu_stalls.py",
            )
        ),
    ]
    m["control"].update({p.name: sha256(p.read_bytes()).hexdigest() for p in files})
    jobs = plan()
    m.update(
        stage="casting",
        jobs=len(jobs),
        jobs_digest=sha256(json.dumps(jobs).encode()).hexdigest(),
    )
    return m


def tag(when):
    """Keep keys 0 and 1 for unsplit non-opening and opening menus."""
    return 2 + int(when)


@cache
def frequencies(actor):
    base = original(actor, "fit")
    extra = verify(actor, csv_rows(FILES[actor, "fit"]), ("fit",))["fit"]
    return {**base, **{(tag(bit), k): v for (bit, k), v in extra.items()}}


def freeze():
    for actor in ACTORS:
        frequencies(actor)
    m = spec()
    if LOCK.exists():
        assert json.loads(LOCK.read_text()) == m
    else:
        assert not GAMES.exists()
        write_json(LOCK, m)
    print(m["jobs"], sha256(LOCK.read_bytes()).hexdigest())


def mode(counts):
    return min(counts, key=lambda i: (-counts[i], i))


class Trial:
    def __init__(self, job):
        name, rival, seed, k, d = job
        actor, arm = name.split(".")
        assert actor in ACTORS and arm in ARMS and rival == SCRIPT and d < ARMS[arm]
        previous = COPY if actor == TEACHER else actor
        stream = ((previous, rival, seed, k, d), "a")
        self.policy = Policy("Priority", stream)
        self.policy.table = frequencies(actor)
        self.players = {"a": self.policy, "b": None}
        self.stop = ""
        self.modal = arm != "timed"
        self.timed = arm != "mode"
        self.tally = Counter(menus=0, cast=0, pass_cast=0, split_missing=0)

    def choose(self, o):
        if o["player"] == "player_b":
            return advance_action(o)
        assert o["player"] == "player_a"
        m, k = signature(o)
        if len(k) == 1:
            return 0
        if self.policy.calls == 256:
            self.stop = "a"
            return first(k)
        table = self.policy.table
        if self.timed and "cast" in k:
            assert not m
            q = tag(timing(o))
            if (q, k) in table:
                m = q
            else:
                self.tally["split_missing"] += 1
        if self.modal and (m, k) in table:
            i = mode(table[m, k])
            self.policy.calls += 1
        else:
            i = self.policy.choose(m, k)
        if "cast" in k:
            self.tally["menus"] += 1
            self.tally["cast"] += int(k[i] == "cast")
            self.tally["pass_cast"] += int(k[i] == "pass")
        return i

    def decisions(self):
        return json.dumps(dict(self.tally), separators=(",", ":"))


def fixture(job):
    t = Trial(job)
    row, error = play(((*job[:4], "player_a"), {}, False), agents=[t.choose] * 2)
    if error:
        return job, error
    r = dict(zip(FIELDS, row, strict=True))
    r.update(
        draw=job[4],
        stop=t.stop,
        terminal_score=r["score"],
        a_calls=t.policy.calls,
        a_fallback=t.policy.fallbacks,
        b_calls=0,
        b_fallback=0,
        choices=t.decisions(),
    )
    if t.stop:
        r["score"] = 0
    return r, None


def validate(r):
    assert r["stop"] in ("", "a")
    n = int(r["a_calls"])
    assert 0 <= int(r["a_fallback"]) <= n <= 256
    assert not int(r["b_calls"]) and not int(r["b_fallback"])
    assert not r["stop"] or n == 256
    c = json.loads(r["choices"])
    assert 0 <= c["cast"] + c["pass_cast"] <= c["menus"] <= n
    assert 0 <= c["split_missing"] <= c["menus"]
    assert int(r["snapshots"]) == int(r["decisions"]) + 2
    if "score" in r:
        assert r["seat"] == "player_a" and int(r["audit"]) == 1
        assert float(r["terminal_score"]) in (0.0, 0.5, 1.0)
        assert float(r["score"]) == (0 if r["stop"] else float(r["terminal_score"]))
    else:
        assert int(r["decisions"]) == 8000 and len(bytes.fromhex(r["digest"])) == 32
        pairs = int(r["block_cancel"])
        assert pairs >= 64 and int(r["first_block"]) + 2 * pairs in (8000, 8001)


def path(smoke):
    return PRIVATE / "smoke_timing_games.csv" if smoke else GAMES


def read(smoke=False, partial=False):
    if not smoke:
        assert json.loads(LOCK.read_text()) == spec()
    f = path(smoke)
    stalled = f.with_name(f.stem + "_stalls.csv")
    rows = (csv_rows(f) if f.exists() else []) + (
        csv_rows(stalled) if stalled.exists() else []
    )
    pending = set(plan(smoke))
    for r in rows:
        pending.remove(key(r))
        validate(r)
    assert partial or not pending
    return rows


def collect(workers, smoke=False):
    if not smoke:
        assert json.loads(LOCK.read_text()) == spec(True)
    have = {key(r) for r in read(smoke, True)}
    jobs = [j for j in plan(smoke) if j not in have]
    pending = run(path(smoke), jobs, workers, fixture, Trial)
    rows = read(smoke)
    assert {key(r) for r in rows if "score" not in r} == pending
    print(
        "verified",
        len(rows) - len(pending),
        "terminal histories and",
        len(pending),
        "stalls",
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("freeze", "smoke", "play"))
    cli.add_argument("--workers", type=int, default=8)
    opts = cli.parse_args()
    if opts.action == "freeze":
        freeze()
    else:
        collect(opts.workers, opts.action == "smoke")
