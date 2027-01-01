"""Check every literal alternative on the two controllers' actual damage prompts."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import re
from types import SimpleNamespace

from aim import DEST, PAIRS, count_game, ledger
from common import DATA, OUT, csv_rows, write_csv
from local_models import ANSWER, MARKER, PRIVATE, Q4, TARGET, grammar
from trace_data import SEATS, manifest_role, retained_folders

FILE = DATA / "aim_indices.csv"
FIXED = DATA / "aim_positions.csv"
LITERAL = re.compile(r'"(?:[^"\\]|\\.)*"')


def alternatives(text, integer):
    """Expand this study's literal-only grammars. Reject other constructions."""
    g, n = grammar(text, "hybrid" if integer else "commit")
    tokens = [json.loads(m.group()) for m in LITERAL.finditer(g)]
    if integer:
        assert LITERAL.sub("_", g) == "root ::= _ (" + " | ".join(["_"] * n) + ") _"
        prefix, *body, suffix = tokens
        assert body == list(map(str, range(n)))
    else:
        assert LITERAL.sub("_", g) == "root ::= _ (" + " | ".join(["_"] * n) + ")"
        prefix, *body = tokens
        suffix = ""
    replies = [prefix + k + suffix for k in body]
    assert [int(ANSWER.search(r)[1]) for r in replies] == list(range(n))
    return replies


def roundtrip(user, options, integer):
    from xmage_poc.environment import completion_action

    body = user.rsplit(MARKER, 1)[1].splitlines()
    replies = alternatives(user, integer)
    for k, (opt, line, response) in enumerate(zip(options, body, replies, strict=True)):
        assert line.startswith(f"  {k}: {opt['kind']} | ")
        if opt["label"] in SEATS:
            assert line.split(" | ", 1)[1].split(" [", 1)[0] == opt["label"]
        assert (
            completion_action([SimpleNamespace(content=response)]) == k == opt["index"]
        )


def phase_records(phase, actor):
    folder = PRIVATE / phase
    sent = {}
    with (folder / "local-requests.jsonl").open() as f:
        for x in map(json.loads, f):
            if x["model"] == actor:
                assert x["prompt_sha"] not in sent and x["valid"]
                sent[x["prompt_sha"]] = x
    for game in retained_folders(folder):
        m = json.loads((game / "internal/manifest.json").read_text())
        role = manifest_role(m)
        if role < 2:
            continue
        moves = {}
        count_game(game, damage_records=moves)
        with (game / "model-prompts.jsonl").open() as f:
            for q in map(json.loads, f):
                i = q["decision"]
                if i not in moves:
                    continue
                opts, where, idx = moves.pop(i)
                assert q["player"] == SEATS[0]
                digest = sha256(
                    json.dumps(q["messages"], sort_keys=True).encode()
                ).hexdigest()
                request = sent.pop(digest)
                assert request["index"] == idx and request["choices"] == len(opts)
                roundtrip(q["messages"][1]["content"], opts, actor == TARGET)
                yield dict(
                    phase=phase,
                    seed=m["seed"],
                    role=role,
                    decision=i,
                    order=" ".join(where),
                    index=idx,
                    answers=len(opts),
                )
        assert not moves


def summarize(rows):
    by_game = Counter()
    grouped = {}
    seen = set()
    for r in rows:
        p, k, a, i = r["phase"], int(r["seed"]), int(r["role"]), int(r["decision"])
        assert a >= 2 and (p, k, a, i) not in seen
        seen.add((p, k, a, i))
        opts = r["order"].split()
        assert len(opts) == int(r["answers"]) >= 3 and opts[-1] == "cancel"
        assert all(opts.count(x) == 1 for x in ("self", "other", "cancel"))
        assert set(opts) <= set(DEST)
        j = int(r["index"])
        assert 0 <= j < len(opts)
        by_game[p, k, a, opts[j]] += 1
        b = grouped.setdefault((p, len(opts) > 3), Counter())
        b["decisions"] += 1
        b["all_alternatives"] += len(opts)
        b[opts[j]] += 1
        b["zero"] += j == 0
        b["first_own"] += opts[0] == "own_field"
        b["last_players"] += opts[-3:-1] == ["self", "other"]
        b["chose_before_players"] += j < min(opts.index("self"), opts.index("other"))
    assert by_game == Counter(
        {(*cell, d): r["damage_" + d] for cell, r in ledger().items() for d in DEST}
    )
    fields = (
        "decisions",
        "all_alternatives",
        "zero",
        "last_players",
        "first_own",
        "chose_before_players",
        *DEST,
    )
    return [
        dict(phase=phase, permanents=int(many), **{name: c[name] for name in fields})
        for (phase, many), c in sorted(grouped.items())
    ]


def positions():
    from cancel_probe import schedule, render

    rows = csv_rows(DATA / "cancel_probe.csv")
    scope = csv_rows(DATA / "aim_probe.csv")
    for (case, sample, mode, swap), request, move in zip(
        schedule(), rows, scope, strict=True
    ):
        assert int(request["rng"]) == sample
        assert all(int(request[k]) == case[k] for k in ("seed", "role", "choices"))
        assert request["mode"] == mode and int(request["first"]) == swap
        if move["category"] != "damage" or (mode, swap) != ("index", 0):
            continue
        base, changed = (render(case["messages"], j) for j in (0, 1))
        assert base[0] == changed[0]
        a, b = [msg[1]["content"] for msg in [base, changed]]
        assert grammar(a, "index") == grammar(b, "index")
        first, second = (x.rsplit(MARKER, 1) for x in (a, b))
        assert first[0] == second[0]
        left, right = first[1].splitlines(), second[1].splitlines()
        assert len(left) == len(right) == case["choices"]
        assert (
            left[1:-1] == right[1:-1] and left[0] != right[0] and left[-1] != right[-1]
        )
        assert left[0].split(":", 1)[1] == right[-1].split(":", 1)[1]
        assert right[0].split(":", 1)[1] == left[-1].split(":", 1)[1]

        def player_index(lines, name):
            (idx,) = [
                i
                for i, s in enumerate(lines)
                if s.startswith(f"  {i}: target | {name}")
            ]
            return idx

        yield dict(
            seed=case["seed"],
            role=case["role"],
            choices=len(left),
            white=player_index(left, SEATS[1]),
            white_new=player_index(right, SEATS[1]),
            red=player_index(left, SEATS[0]),
            red_new=player_index(right, SEATS[0]),
        )


def fixed_cases():
    """Compare the two reply formats on identical previously sampled decisions."""
    cases = {}
    places = {(r["seed"], r["role"]): r for r in csv_rows(FIXED)}
    assert len(places) == 100
    for r, a in zip(
        csv_rows(DATA / "aim_probe.csv"),
        csv_rows(DATA / "cancel_probe.csv"),
        strict=True,
    ):
        assert all(r[k] == a[k] for k in ("seed", "role", "mode", "first"))
        if r["category"] != "damage":
            continue
        size = int(a["choices"])
        assert size >= 3
        x = places[r["seed"], r["role"]]
        assert int(x["choices"]) == size
        suffix = "_new" if int(r["first"]) else ""
        for who, cat in [("white", "other"), ("red", "self")]:
            assert (x[who + suffix] == a["index"]) == (r["target"] == cat)
        k = (size > 3, r["seed"], r["role"])
        d = cases.setdefault(k, {})
        setting = r["mode"], int(r["first"])
        assert setting not in d and r["target"] in DEST
        d[setting] = r["target"]
    assert len(cases) == 100 and all(len(d) == 4 for d in cases.values())
    for many in (False, True):
        group = [d for (flag, _, _), d in cases.items() if many == flag]
        for swapped in (0, 1):
            for mode, other in (("label", "index"), ("index", "label")):
                f = Counter(d[mode, swapped] for d in group)
                yield dict(
                    permanents=int(many),
                    swapped=swapped,
                    response=mode,
                    cases=len(group),
                    **{dest: f[dest] for dest in DEST},
                    white_here_only=sum(
                        d[mode, swapped] == "other" and d[other, swapped] != "other"
                        for d in group
                    ),
                    white_order_only=sum(
                        d[mode, swapped] == "other" and d[mode, 1 - swapped] != "other"
                        for d in group
                    ),
                )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--extract", action="store_true")
    cli.add_argument("--positions", action="store_true")
    args = cli.parse_args()
    if args.positions:
        if FIXED.exists():
            raise FileExistsError(FIXED)
        write_csv(FIXED, sorted(positions(), key=lambda r: (r["seed"], r["role"])))
    if args.extract:
        if FILE.exists():
            raise FileExistsError(FILE)
        rows = []
        for pair in PAIRS:
            for phase, actor in zip(pair, (Q4, TARGET), strict=True):
                rows.extend(phase_records(phase, actor))
                print("checked", phase, flush=True)
        summarize(rows)
        write_csv(
            FILE,
            sorted(
                rows, key=lambda r: (r["phase"], r["seed"], r["role"], r["decision"])
            ),
        )
    write_csv(OUT / "aim_fixed.csv", fixed_cases())
    if not args.positions or args.extract:
        write_csv(OUT / "aim_indices.csv", summarize(csv_rows(FILE)))
