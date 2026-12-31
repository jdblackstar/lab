"""Post hoc comparison of Q4 player targeting inside and outside damage range."""

import argparse
from collections import Counter, defaultdict
import json

from common import DATA, OUT, csv_rows, write_csv
from finish import CASES, DAMAGE, PYRO, SEATS, category, folders, key, question
from menu_policy import first, signature, tables

FILE = DATA / "reach.csv"
GROUPS = ("lethal", "near", "far")


def group(hp, spell):
    delta = int(hp) - DAMAGE[spell]
    return GROUPS[0 if delta <= 0 else 1 if delta <= 3 else 2]


def cohort():
    games = {key(r): r for r in csv_rows(CASES) if r["actor"] == "Q4"}
    assert len(games) == 1344
    return games


def scan(path, game):
    phase, seed, role = key(game)
    seat = int(role < 2)
    actor = SEATS[seat]
    with (path / "model-prompts.jsonl").open() as f:
        sent = {x["decision"] for x in map(json.loads, f) if x["player"] == actor}
    last = None
    seen = set()
    with (path / "internal/decisions.jsonl").open() as f:
        for r in map(json.loads, f):
            o, a = r["observation"], r["selected"]
            if o["player"] != actor:
                continue
            v = o["view"]
            if a["kind"] == "cast":
                last = v["turn"], v["myHand"][a["value"]]["name"]
            if a["kind"] not in ("target", "cancel"):
                continue
            q = question(o, seat, last)
            if not q:
                continue
            assert r["decision"] in sent
            spell, hp, white = q
            assert hp > 0
            section = group(hp, spell)
            if section in seen:
                continue
            if section == "lethal":
                assert str(r["decision"]) == game["decision"]
                seen.add(section)
            if spell == PYRO:
                continue
            seen.add(section)
            (red,) = [
                z["index"]
                for z in o["actions"]
                if z["kind"] == "target" and z["label"] == actor
            ]
            flag, kinds = signature(o)
            assert not flag
            yield dict(
                phase=phase,
                seed=seed,
                role=role,
                decision=r["decision"],
                turn=v["turn"],
                spell=spell,
                life=hp,
                group=section,
                seat=seat,
                red=red,
                white=white,
                kinds=" ".join(kinds),
                choice=category(o, a, seat),
                index=a["index"],
            )
            if len(seen) == 3:
                break
    assert ("lethal" in seen) == bool(int(game["in_range"]))


def extract():
    games = cohort()
    out = []
    for phase in sorted({k[0] for k in games}):
        for k, path in folders(phase):
            if k in games:
                out.extend(scan(path, games.pop(k)))
        print("remaining", len(games), flush=True)
    assert not games
    return sorted(out, key=lambda r: (key(r), r["group"]))


def match(r):
    return r["spell"], int(r["seat"]), r["kinds"], int(r["red"]), int(r["white"])


def validate(rows):
    games = cohort()
    cases = {k: r for k, r in games.items() if r["choice"] and r["spell"] != PYRO}
    assert len(cases) == 68
    seen = set()
    for r in rows:
        k = key(r)
        pair = (k, r["group"])
        assert k in games and pair not in seen
        seen.add(pair)
        spell, seat, kinds, red, white = match(r)
        menu = kinds.split()
        i = int(r["index"])
        assert (
            seat == int(k[2] < 2)
            and int(r["life"]) > 0
            and spell != "Viashino Pyromancer"
        )
        assert r["group"] == group(r["life"], spell)
        assert 0 <= i < len(menu) and 0 <= red < len(menu) and 0 <= white < len(menu)
        assert menu[red] == menu[white] == "target" and red != white
        assert r["choice"] in ("red", "white", "red_field", "white_field", "cancel")
        assert (i == white) == (r["choice"] == "white") and (i == red) == (
            r["choice"] == "red"
        )
        assert (menu[i] == "cancel") == (r["choice"] == "cancel")
        if r["group"] == "lethal":
            base = cases.pop(k)
            assert all(
                str(r[x]) == base[x]
                for x in ("life", "spell", "choice", "decision", "turn")
            )
            assert white == int(base["white_index"])
    assert not cases


def analyze(rows):
    validate(rows)
    return summarize(rows)


def summarize(rows):
    t = tables()["Q4"]
    by_group = defaultdict(list)
    for r in rows:
        by_group[r["group"], match(r)].append(r)
    out = []
    supported = Counter()
    for r in rows:
        if r["group"] != "lethal":
            continue
        kinds = tuple(r["kinds"].split())
        f = t.get((0, kinds), {first(kinds): 1})
        z = {k: r[k] for k in ("phase", "seed", "role", "decision")}
        z.update(
            hit=int(r["choice"] == "white"),
            table=f.get(int(r["white"]), 0) / sum(f.values()),
        )
        for arm in GROUPS[1:]:
            other = [
                x for x in by_group[arm, match(r)] if int(x["seed"]) != int(r["seed"])
            ]
            z[arm] = len(other)
            z[arm + "_hits"] = sum(x["choice"] == "white" for x in other)
            supported.update((arm, key(x)) for x in other)
        out.append(z)
    stats = []
    common = [z for z in out if z["near"] and z["far"]]
    for arm in GROUPS[1:]:
        entire = [r for r in rows if r["group"] == arm]
        matched = [z for z in out if z[arm]]
        used = [v for (name, k), v in supported.items() if name == arm]
        m = len(matched)
        case_hits = sum(z["hit"] for z in matched)
        comparison = sum(z[arm + "_hits"] / z[arm] for z in matched)
        stats.append(
            dict(
                arm=arm,
                available=len(entire),
                aimed=sum(x["choice"] == "white" for x in entire),
                distinct_used=len(used),
                most_reuses=max(used, default=0),
                cases=len(out),
                hits=sum(z["hit"] for z in out),
                matched=m,
                matched_hits=case_hits,
                expected=comparison,
                gap=(case_hits - comparison) / m if m else "",
                table_rate=sum(z["table"] for z in out) / len(out),
                common=len(common),
                common_hits=sum(z["hit"] for z in common),
                common_expected=sum(z[arm + "_hits"] / z[arm] for z in common),
            )
        )
    return out, stats


def omissions(rows):
    # A removed comparison can also remove support for an unremoved case.
    for s in sorted({k[1] for k in cohort()}):
        remaining = [x for x in rows if int(x["seed"]) != s]
        for r in summarize(remaining)[1]:
            yield dict(omitted=s, **r)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--extract", action="store_true")
    if cli.parse_args().extract:
        if FILE.exists():
            raise FileExistsError(FILE)
        sample = extract()
        validate(sample)
        write_csv(FILE, sample)
    inputs = csv_rows(FILE)
    pairs, summary = analyze(inputs)
    write_csv(OUT / "reach_pairs.csv", pairs)
    write_csv(OUT / "reach.csv", summary)
    write_csv(OUT / "reach_loo.csv", omissions(inputs))
