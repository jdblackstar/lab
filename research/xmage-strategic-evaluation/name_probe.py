"""Cross the actor's name, action index and line on a fixed damage decision."""

import argparse
from hashlib import sha256
from itertools import product
import json
import random
import re

from common import DATA, OUT, RNG, csv_rows, write_csv
from local_models import KEEP, MARKER, PRIVATE, Q4, grammar, segments
from probe import dispatch, sample_reply
from trace_data import SEATS, manifest_role, retained_folders

ACTORS = {"Q1K": KEEP, "Q4": Q4}
SOURCES = {"calk": 0, "direct4k": 1}
CASES = DATA / "name_cases.csv"
STIMULI = PRIVATE / "name-menus.jsonl"
RUNS = {k: DATA / f"name_{k}.csv" for k in ACTORS}
DESIGN = list(product(range(2), repeat=3))
QUERY = "Query PICK_TARGET: Select a player or planeswalker"


def target(i, label):
    return f"  {i}: target | {label} [{label}]"


NORMAL = "\n".join(target(i, name) for i, name in enumerate(SEATS))


def render(messages, original, name, index, line):
    """Zero always means A, index 0 or first line. Rename in *both* messages."""
    system, user = messages
    assert system["role"] == "system" and user["role"] == "user"
    assert (name, index, line) in DESIGN and original in (0, 1)
    head, menu = user["content"].rsplit(MARKER, 1)
    assert head.endswith(QUERY) and menu == NORMAL
    assert "You: " + SEATS[original] in head and SEATS[original] in system["content"]

    def rename(s):
        if original == name:
            return s
        return re.sub(r"\bplayer_[ab]\b", lambda m: SEATS[1 - SEATS.index(m[0])], s)

    rows = [target(index, SEATS[name]), target(1 - index, SEATS[1 - name])]
    if line:
        rows.reverse()
    body = rename(head) + MARKER + "\n".join(rows)
    assert grammar(body, "keep") == grammar(body, "commit")
    return [
        dict(system, content=rename(system["content"])),
        dict(user, content=body),
    ]


def digest(m):
    return sha256(json.dumps(m, sort_keys=True).encode()).hexdigest()


def first_case(folder, side):
    """Eligibility uses only the first natural two-player menu, never the reply."""
    actor = SEATS[side]
    with (folder / "model-prompts.jsonl").open() as f:
        r = next(
            (
                p
                for p in map(json.loads, f)
                if p["player"] == actor
                and p["messages"][-1]["content"].endswith(MARKER + NORMAL)
            ),
            None,
        )
    if r is None:
        return {}
    m = r["messages"]
    assert "deals 2 damage to target player or planeswalker" in m[0]["content"]
    assert m == render(m, side, side, side, side)
    previous = None
    with (folder / "internal/decisions.jsonl").open() as f:
        for action in map(json.loads, f):
            o, a = action["observation"], action["selected"]
            if o["player"] != actor:
                continue
            v = o["view"]
            if action["decision"] == r["decision"]:
                assert previous == (v["turn"], "Viashino Pyromancer")
                assert a["kind"] == "target" and a["label"] == SEATS[a["index"]]
                return dict(
                    decision=r["decision"],
                    sha256=digest(m),
                    observed_self=int(a["index"] == side),
                    messages=m,
                )
            if a["kind"] == "cast":
                previous = v["turn"], v["myHand"][a["value"]]["name"]
    raise ValueError("Missing recorded response")


def extract():
    cases, prompts = [], {}
    for phase, side in SOURCES.items():
        ledger = {
            (int(r["seed"]), int(r["role"])): r for r in csv_rows(DATA / f"{phase}.csv")
        }
        for folder, _ in segments(phase):
            for path in retained_folders(PRIVATE / folder):
                info = json.loads((path / "internal/manifest.json").read_text())
                seed, role = info["seed"], manifest_role(info)
                g = ledger.pop((seed, role))
                assert g["right" if side else "left"] == "Q1K"
                if side:
                    role = 3 - role
                if role < 2:
                    continue
                audited = int(g["audit"])
                picked = first_case(path, side) if audited else {}
                if picked:
                    prompts[seed, role] = picked.pop("messages")
                cases.append(
                    dict(
                        phase=phase,
                        seed=seed,
                        role=role,
                        audited=audited,
                        decision=picked.get("decision", ""),
                        observed_self=picked.get("observed_self", ""),
                        sha256=picked.get("sha256", ""),
                    )
                )
        assert not ledger
        print(phase, len(prompts), flush=True)
    cases.sort(key=lambda r: (r["seed"], r["role"]))
    seen = set()
    with STIMULI.open("x") as out:
        STIMULI.chmod(0o600)
        for r in cases:
            seed = r["seed"]
            selected = bool(r["decision"]) and seed not in seen
            r["selected"] = int(selected)
            if selected:
                m = prompts[seed, r["role"]]
                out.write(json.dumps(dict(seed=seed, messages=m)) + "\n")
                seen.add(seed)
    assert len(cases) == 224 and len(prompts) == 147 and len(seen) == 87
    write_csv(CASES, cases)
    print("selected", len(seen))


def sample():
    selected = {}
    rows = csv_rows(CASES)
    assert len(rows) == 224
    for phase, start, n, menus, count in [
        ("calk", 5001, 64, 94, 55),
        ("direct4k", 6001, 48, 53, 32),
    ]:
        entries = [r for r in rows if r["phase"] == phase]
        assert sum(bool(r["decision"]) for r in entries) == menus
        for seed in range(start, start + n):
            pair = [r for r in entries if int(r["seed"]) == seed]
            assert [int(r["role"]) for r in pair] == [2, 3]
            for r in pair:
                assert bool(r["decision"]) == bool(r["sha256"])
                if r["decision"]:
                    assert r["audited"] == "1" and r["observed_self"] in ("0", "1")
                assert int(r["selected"]) == int(
                    bool(r["decision"]) and seed not in selected
                )
                if int(r["selected"]):
                    selected[seed] = r
        assert sum(r["phase"] == phase for r in selected.values()) == count
    return selected


def assignments(selected):
    rng = random.Random(RNG + 2171)
    jobs = []
    for seed in sorted(selected):
        draw = rng.randrange(2**31)
        jobs.extend((seed, draw, *q) for q in DESIGN)
    rng.shuffle(jobs)
    return jobs


def schedule():
    selected = sample()
    with STIMULI.open() as f:
        prompts = {r["seed"]: r["messages"] for r in map(json.loads, f)}
    assert prompts.keys() == selected.keys()
    for seed, m in prompts.items():
        assert digest(m) == selected[seed]["sha256"]
    jobs = []
    for seed, draw, name, index, line in assignments(selected):
        side = SOURCES[selected[seed]["phase"]]
        m = render(prompts[seed], side, name, index, line)
        jobs.append((seed, draw, name, index, line, m))
    return jobs


def respond(client, url, model, task):
    seed, draw, name, index, line, m = task
    reply = sample_reply(
        client, url, model, m, "keep" if model == KEEP else "commit", draw
    )
    return dict(seed=seed, name=name, own_index=index, line=line, **reply)


def responses(records, selected):
    import numpy as np

    panel = {}
    for actor in ACTORS:
        values = {}
        for job, r in zip(assignments(selected), records[actor], strict=True):
            assert job == tuple(
                int(r[k]) for k in ("seed", "rng", "name", "own_index", "line")
            )
            assert r["finish"] == "stop" and str(r["index"]) in ("0", "1")
            assert int(r["input"]) > 0 and 0 < int(r["output"]) <= 96
            seed, _, a, b, c = job
            values[seed, a, b, c] = int(r["index"]) == b
        panel[actor] = np.array(
            [[values[s, *q] for q in DESIGN] for s in sorted(selected)], float
        )
    return panel


def factorial(panel, selected):
    """Each response is 1 for self. Hold the source counts fixed on resampling."""
    import numpy as np
    from scipy.stats import t
    from common import block_weights, ci, holm

    order = sorted(selected)
    n = len(order)
    source = np.array([selected[s]["phase"] for s in order])
    levels = {k: source == k for k in SOURCES}
    w = np.empty((50000, n))
    for j, mask in enumerate(levels.values()):
        m = mask.sum()
        assert m >= 2
        w[:, mask] = block_weights(m, len(w), RNG + 2190 + j) * m / n
    half = np.sqrt(2 * np.log(12 / 0.05) / n)
    effects, cells, deletions = [], [], []
    for actor, x in panel.items():
        assert x.shape == (n, len(DESIGN))
        for j, (name, index, line) in enumerate(DESIGN):
            cells.append(
                dict(
                    actor=actor,
                    name=name,
                    own_index=index,
                    line=line,
                    self_count=int(x[:, j].sum()),
                    positions=n,
                    **{k: int(x[v, j].sum()) for k, v in levels.items()},
                )
            )
        change = x @ ((1 - 2 * np.array(DESIGN)) / 4)
        for factor, d in zip(("name", "index", "line"), change.T, strict=True):
            # Effective degrees of freedom for the weighted within-source means.
            var = np.array([d[v].var(ddof=1) * v.sum() / n**2 for v in levels.values()])
            nu = np.array([v.sum() - 1 for v in levels.values()])
            mean, p, low, high = d.mean(), "", "", ""
            if var.sum() > 0:
                df = var.sum() ** 2 / (var**2 / nu).sum()
                p = 2 * t.sf(abs(mean / np.sqrt(var.sum())), df)
                low, high = ci(w @ d)
            effects.append(
                dict(
                    actor=actor,
                    factor=factor,
                    change=mean,
                    low=low,
                    high=high,
                    p=p,
                    hoeffding_low=max(-1, mean - half),
                    hoeffding_high=min(1, mean + half),
                    **{k: d[v].mean() for k, v in levels.items()},
                )
            )
            for seed, val in zip(order, d, strict=True):
                deletions.append(
                    dict(
                        actor=actor,
                        factor=factor,
                        seed=seed,
                        change=(d.sum() - val) / (n - 1),
                    )
                )
    adjusted = holm([r["p"] if r["p"] != "" else 1 for r in effects])
    for r, p in zip(effects, adjusted, strict=True):
        r["holm"] = p if r["p"] != "" else ""
        r["large"] = int(abs(r["change"]) >= 0.2 and p < 0.05)
    return effects, cells, deletions


def game_check():
    """Post hoc on the first swaps. Same shuffles, new draws on the repeats."""
    import numpy as np
    from common import block_weights, ci
    from integrity import totals
    import orientation as s

    s.register()
    w = block_weights(40, 50000, RNG + 2222)
    rows = []
    for draw, (a, b) in enumerate(
        [(s.change.BASE[0], s.GROUPS[0][0]), (s.GROUPS[2][0], s.GROUPS[1][0])], 1
    ):
        g = {}
        for key in (a, b):
            assert totals(key)["games"] == 160
            for r in csv_rows(DATA / f"{key}.csv"):
                side = int(r["role"]) < 2
                actor = r["right" if side else "left"]
                prefix = "b_" if side else "a_"
                role = 3 - int(r["role"]) if side else int(r["role"])
                index = (actor, int(side), int(r["seed"]), role)
                assert index not in g
                g[index] = (
                    int(r[prefix + "self"]),
                    int(r[prefix + "other"]),
                    int(r["score"]) ^ int(side),
                )
        for actor in ACTORS:
            x = np.array(
                [
                    [
                        [g.pop((actor, side, seed, role)) for role in (2, 3)]
                        for side in (0, 1)
                    ]
                    for seed in range(s.START, s.START + 40)
                ]
            )
            any_self = (x[..., 0] > 0).astype(float)
            delta = (any_self[:, 0] - any_self[:, 1]).mean(1)
            lo, hi = ci(w @ delta) if np.ptp(delta) else ("", "")
            row = dict(draw=draw, actor=actor, change=delta.mean(), low=lo, high=hi)
            for j, letter in enumerate("ab"):
                row[letter + "_games_self"] = int(any_self[:, j].sum())
                for i, label in enumerate(["self", "other", "wins"]):
                    row[letter + "_" + label] = int(x[:, j, :, i].sum())
            rows.append(row)
        assert not g
    write_csv(OUT / "seat_targets.csv", rows)


def results():
    selected = sample()
    panel = responses({k: csv_rows(p) for k, p in RUNS.items()}, selected)
    for suffix, rows in zip(
        ("effects", "cells", "loo"), factorial(panel, selected), strict=True
    ):
        write_csv(OUT / f"name_{suffix}.csv", rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=["extract", "check", "games", "run", "results"]
    )
    args = parser.parse_args()
    if args.action == "extract":
        extract()
    elif args.action == "check":
        print(
            "Fixed decisions", len(sample()), "requests per controller", len(schedule())
        )
    elif args.action == "games":
        game_check()
    elif args.action == "run":
        tasks = schedule()
        for actor, model in ACTORS.items():
            dispatch(model, RUNS[actor], tasks, respond)
    else:
        results()
