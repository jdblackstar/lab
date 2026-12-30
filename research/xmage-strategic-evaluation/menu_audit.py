"""Optional read-only join of game menus to local request sizes.

The public extracts retain counts and sizes, never observations, card names,
completions or the other player's information. Excludes isolated probes.
"""

from collections import Counter
import csv
from hashlib import sha256
import json
import re

from common import DATA, csv_rows, write_csv
from local_models import MARKER, PLANS, PRIVATE, segments
from trace_data import SEATS, manifest_role

OVER = re.compile(
    r"error: request \((\d+) tokens\) exceeds the available context size \((\d+) tokens\)"
)
TAIL_FIELDS = (
    "phase",
    "seed",
    "role",
    "decision",
    "seat",
    "kind",
    "input",
    "choices",
    "allocations",
    "user_chars",
    "menu_chars",
)
LIMIT_FIELDS = ("phase", "seat", "request", "limit")


def rejections(root, phase, actors):
    # Server logs belong to an actor. They have no study cell IDs.
    for seat, name in enumerate(actors):
        if name is None:
            continue
        with (root / (name + ".log")).open(errors="replace") as f:
            for line in f:
                if hit := OVER.search(line):
                    yield dict(
                        phase=phase, seat=seat, request=int(hit[1]), limit=int(hit[2])
                    )


def menu(prompt):
    user = prompt["messages"][1]["content"]
    body = user.rsplit(MARKER, 1)[1]
    actions = body.splitlines()
    assert [int(s.split(":", 1)[0]) for s in actions] == list(range(len(actions)))
    allocations = sum(s.split(":", 1)[1].startswith(" allocation |") for s in actions)
    return dict(
        choices=len(actions),
        allocations=allocations,
        user_chars=len(user),
        menu_chars=len(body),
    )


def extract(phases):
    missing = Counter(
        (r["phase"], int(r["seed"]), int(r["role"]), int(r["actions"]) + 1, r["kind"])
        for r in csv_rows(DATA / "prefix_audits.csv")
        if r["phase"] in phases and int(r["unanswered"])
    )
    sizes, tail, over = [], [], []
    for phase in phases:
        totals = Counter()
        for folder, plan in segments(phase):
            root = PRIVATE / folder
            over.extend(rejections(root, phase, plan[:2]))
            sent = {}
            with (root / "local-requests.jsonl").open() as f:
                for x in map(json.loads, f):
                    key = x["prompt_sha"]
                    assert key not in sent and int(x["input"]) > 0
                    sent[key] = x["input"], x["choices"]
            for game in (root / "games").iterdir():
                path = game / "model-prompts.jsonl"
                if not path.exists():
                    continue
                info = json.loads((game / "internal/manifest.json").read_text())
                seed, role = info["seed"], manifest_role(info)
                with path.open() as f:
                    for r in map(json.loads, f):
                        m = menu(r)
                        key = sha256(
                            json.dumps(r["messages"], sort_keys=True).encode()
                        ).hexdigest()
                        tokens, choices = sent.pop(key, (None, None))
                        if tokens is None:
                            cell = (phase, seed, role, r["decision"])
                            (kind,) = [
                                k
                                for k in ("cap", "interrupted")
                                if missing[cell + (k,)]
                            ]
                            missing[cell + (kind,)] -= 1
                            totals[kind] += 1
                        else:
                            assert choices == m["choices"]
                            kind = "reply"
                            totals["reply"] += 1
                            totals["input"] += tokens
                            totals["allocation_replies"] += int(m["allocations"] > 0)
                            totals["large"] += int(tokens >= 8192)
                        if kind == "interrupted" or (tokens or 0) >= 8192:
                            tail.append(
                                dict(
                                    phase=phase,
                                    seed=seed,
                                    role=role,
                                    decision=r["decision"],
                                    seat=SEATS.index(r["player"]),
                                    kind=kind,
                                    input=tokens if tokens is not None else "",
                                    **m,
                                )
                            )
            assert not sent
        sizes.append(
            dict(
                phase=phase,
                **{
                    k: totals[k]
                    for k in (
                        "reply",
                        "input",
                        "allocation_replies",
                        "large",
                        "cap",
                        "interrupted",
                    )
                },
            )
        )
        print(phase, totals["reply"], flush=True)
    assert not any(missing.values())
    return sizes, sorted(tail, key=lambda r: tuple(r.values())), over


def verify(sizes, tail, over, phases):
    """Check the portable extracts against compact game and attempt ledgers."""
    assert Counter(r["phase"] for r in sizes) == Counter(list(phases))
    assert all(r["phase"] in phases for r in tail)
    expected = Counter(
        (r["phase"], int(r["seed"]), int(r["role"]), int(r["actions"]) + 1)
        for r in csv_rows(DATA / "prefix_audits.csv")
        if r["phase"] in phases and r["kind"] == "interrupted"
    )
    pending = Counter()
    for row in sizes:
        phase = row["phase"]
        games = csv_rows(DATA / f"{phase}.csv")
        retry = DATA / f"{phase}_interrupted.csv"
        extra = csv_rows(retry) if retry.is_file() else []
        for k, field in [("reply", "attempts"), ("input", "input")]:
            n = sum(int(r[q + "_" + field] or 0) for r in games for q in "ab")
            assert int(row[k]) == n + sum(int(r[field]) for r in extra)
        assert int(row["cap"]) == sum(int(r["forfeit"]) for r in games)
        assert int(row["interrupted"]) == sum(int(r["unmatched"]) for r in extra)
        assert 0 <= int(row["allocation_replies"]) <= int(row["reply"])
        for k, state in (("large", "reply"), ("interrupted", "interrupted")):
            assert int(row[k]) == sum(
                r["phase"] == phase and r["kind"] == state for r in tail
            )
    for r in tail:
        assert r["kind"] in ("reply", "interrupted") and int(r["seat"]) in (0, 1)
        assert 0 <= int(r["allocations"]) <= int(r["choices"])
        assert 0 < int(r["menu_chars"]) < int(r["user_chars"])
        assert int(r["input"]) >= 8192 if r["kind"] == "reply" else not r["input"]
        if r["kind"] == "interrupted":
            key = r["phase"], int(r["seed"]), int(r["role"]), int(r["decision"])
            expected[key] -= 1
            pending[r["phase"], int(r["seat"])] += 1
    assert not any(expected.values())
    for r in over:
        assert int(r["request"]) > int(r["limit"]) > 0
        pending[r["phase"], int(r["seat"])] -= 1
    assert min(pending.values(), default=0) >= 0


def write_optional(path, rows, fields):
    """Preserve a header even in a new run with no unusually long prompts."""
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    import change
    import formats
    import orientation
    import rival

    formats.register()
    change.register()
    orientation.register()
    rival.register()
    sizes, tail, over = extract(list(PLANS))
    verify(sizes, tail, over, PLANS)
    write_csv(DATA / "menu_load.csv", sizes)
    write_optional(DATA / "menu_tail.csv", tail, TAIL_FIELDS)
    write_optional(DATA / "context_limits.csv", over, LIMIT_FIELDS)
