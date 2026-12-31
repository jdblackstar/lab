"""A policy using only action kinds, menu order and the opening-hand question."""

import argparse
from collections import Counter, defaultdict
from functools import cache
import json
from random import Random

from common import DATA, RNG, csv_rows, write_csv
from trace_data import PRIVATE, SEATS, manifest_role, retained_folders

CALIBRATION = {"Q4": "cal4", "Q1": "cal1", "Phi": "calp", "Q1K": "calk"}
FILE = DATA / "action_counts.csv"
ORDER = ("no", "attack", "block", "land", "cast", "mana", "target", "pass")
UNDO = ("remove_attacker", "remove_blocker")


def signature(o):
    kinds = tuple(a["kind"] for a in o["actions"])
    assert all(i == a["index"] for i, a in enumerate(o["actions"]))
    return int((o.get("message") or "").startswith("Mulligan")), kinds


def first(kinds):
    for kind in ORDER:
        if kind in kinds:
            return kinds.index(kind)
    return next(i for i, k in enumerate(kinds) if k not in UNDO)


def extract():
    """Only aggregate responses on the script calibration before any play."""
    rows = []
    for actor, phase in CALIBRATION.items():
        expected = {
            (int(r["seed"]), int(r["role"])): r for r in csv_rows(DATA / f"{phase}.csv")
        }
        assert len(expected) == 256
        counts = Counter()
        for path in retained_folders(PRIVATE / phase):
            m = json.loads((path / "internal/manifest.json").read_text())
            g = expected.pop((m["seed"], manifest_role(m)))
            assert g["left"] == actor and g["right"] == "scripted_v1"
            with (path / "model-prompts.jsonl").open() as f:
                sent = {r["decision"] for r in map(json.loads, f)}
            calls, mull, zero = 0, 0, 0
            with (path / "internal/decisions.jsonl").open() as f:
                for line in f:
                    row = json.loads(line)
                    o, a = row["observation"], row["selected"]
                    if o["player"] != SEATS[0]:
                        continue
                    if row["decision"] not in sent:
                        assert len(o["actions"]) == 1
                        continue
                    sent.remove(row["decision"])
                    flag, ks = signature(o)
                    assert len(ks) > 1 and ks[a["index"]] == a["kind"]
                    assert a["kind"] not in UNDO
                    counts[flag, ks, a["index"]] += 1
                    calls += 1
                    mull += flag and a["kind"] == "yes"
                    zero += a["index"] == 0
            assert (calls, mull, zero, len(sent)) == tuple(
                int(g["a_" + k]) for k in ("attempts", "mulligans", "zero", "unsent")
            )
        assert not expected
        rows.extend(
            dict(actor=actor, opening=m, kinds=" ".join(k), index=i, count=v)
            for (m, k, i), v in sorted(counts.items())
        )
        print(actor, sum(counts.values()), len(counts), flush=True)
    write_csv(FILE, rows)
    tables.cache_clear()
    tables()


@cache
def tables():
    per = {a: defaultdict(dict) for a in CALIBRATION}
    for r in csv_rows(FILE):
        actor, k = r["actor"], tuple(r["kinds"].split())
        m, i, n = map(int, (r["opening"], r["index"], r["count"]))
        assert len(k) >= 2 and 0 <= i < len(k) and k[i] not in UNDO and n > 0
        assert m in (0, 1)
        row = per[actor][m, k]
        assert i not in row
        row[i] = n
    for actor, table in per.items():
        data = csv_rows(DATA / f"{CALIBRATION[actor]}.csv")
        assert sum(sum(r.values()) for r in table.values()) == sum(
            int(q["a_attempts"]) for q in data
        )
        assert sum(r.get(0, 0) for r in table.values()) == sum(
            int(q["a_zero"]) for q in data
        )
        assert sum(
            n
            for (m, ks), counts in table.items()
            if m
            for i, n in counts.items()
            if ks[i] == "yes"
        ) == sum(int(q["a_mulligans"]) for q in data)
    return per


class Policy:
    def __init__(self, actor, stream):
        self.table = {} if actor == "Priority" else tables()[actor]
        self.rng = Random(f"{RNG}/menu-only/{stream}")
        self.calls = self.fallbacks = 0

    def choose(self, opening, kinds):
        if len(kinds) == 1:
            return 0
        self.calls += 1
        choices = self.table.get((opening, kinds))
        if not choices:
            self.fallbacks += 1
            return first(kinds)
        draw = self.rng.randrange(sum(choices.values()))
        for i, weight in choices.items():
            draw -= weight
            if draw < 0:
                return i
        raise AssertionError("Invalid sample")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--extract", action="store_true")
    if cli.parse_args().extract:
        extract()
    for who, options in tables().items():
        print(who, len(options), "lists")
