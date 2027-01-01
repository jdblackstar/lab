"""Post hoc check of whom Q4 targeted. Public tables contain counts only."""

from collections import Counter
import json

from common import DATA, csv_rows, write_csv
from local_models import PRIVATE, target_menu
from trace_data import SEATS, manifest_role, retained_folders

# Classify only target-or-cancel menus after an identified cast on this turn.
# These are directions of choices. Neither resolution nor tactical value is known.
SPELLS = {
    "damage": {"Shock", "Lightning Strike"},
    "removal": {"Pacifism", "Reprisal"},
    "support": {"Mighty Leap", "Brute Strength", "Shelter"},
}
DEST = ("self", "other", "own_field", "other_field", "cancel")
PAIRS = [
    ("formatB", "formatT"),
    ("targetBaseK", "targetNewK"),
    ("targetBaseP", "targetNewP"),
]


def destination(o, a):
    assert o["player"] == SEATS[0]
    if a["kind"] == "cancel":
        return "cancel"
    assert a["kind"] == "target"
    for p in o["view"]["players"]:
        own = p["playerId"] == o["player_id"]
        if a["label"] == p["name"]:
            assert a["value"] == p["playerId"]
            return "self" if own else "other"
        if a["value"] in p["battlefield"]:
            return "own_field" if own else "other_field"
    raise ValueError("Unclassified spell target")


def count_game(folder, focal=None, *, damage_records=None):
    """Follow the same dispatched decisions as trace_data.counters."""
    with (folder / "model-prompts.jsonl").open() as f:
        sent = {r["decision"] for r in map(json.loads, f) if r["player"] == SEATS[0]}
    counts, case = Counter(), None
    previous = None
    with (folder / "internal/decisions.jsonl").open() as f:
        for r in map(json.loads, f):
            i = r["decision"]
            if i not in sent:
                continue
            o, chosen = r["observation"], r["selected"]
            turn = o["view"]["turn"]
            assert o["player"] == SEATS[0]
            counts["attempts"] += 1
            if chosen["kind"] == "target" and chosen["label"] == SEATS[0]:
                counts["self"] += 1
            opts = o["actions"]
            if target_menu([a["kind"] for a in opts]):
                counts["menus"] += 1
                category = "other"
                if previous and previous[0] == turn:
                    category = next(
                        (k for k, names in SPELLS.items() if previous[1] in names),
                        "other",
                    )
                if category in SPELLS:
                    where = [destination(o, a) for a in opts]
                    assert chosen == opts[chosen["index"]]
                    if category == "damage":
                        assert "self" in where and "other" in where
                        if damage_records is not None:
                            assert i not in damage_records
                            damage_records[i] = (opts, where, chosen["index"])
                    counts[category + "_" + where[chosen["index"]]] += 1
                    if i == focal:
                        case = category, where, chosen["kind"] == "cancel"
                else:
                    counts["other_menus"] += 1
            previous = None
            if chosen["kind"] == "cast":
                previous = (turn, o["view"]["myHand"][chosen["value"]]["name"])
    return counts, case


def classify_probe(cases):
    """Undo the experimental swap of first target and final cancel."""
    result = []
    for r in csv_rows(DATA / "cancel_probe.csv"):
        k = int(r["seed"]), int(r["role"])
        category, options, _ = cases[k]
        assert len(options) == int(r["choices"]) and options[-1] == "cancel"
        j = int(r["index"])
        if int(r["first"]) and j in (0, len(options) - 1):
            j = len(options) - 1 - j
        result.append(
            {q: r[q] for q in ["seed", "role", "mode", "first"]}
            | dict(category=category, target=options[j])
        )
    return result


def extract():
    selected = {
        (int(r["seed"]), int(r["role"])): r
        for r in csv_rows(DATA / "cancel_cases.csv")
        if int(r["eligible"])
    }
    rows, cases = [], {}
    for phase in ["cal4", *(k for pair in PAIRS for k in pair)]:
        ledger = {
            (int(r["seed"]), int(r["role"])): r for r in csv_rows(DATA / f"{phase}.csv")
        }
        for folder in retained_folders(PRIVATE / phase):
            info = json.loads((folder / "internal/manifest.json").read_text())
            key = info["seed"], manifest_role(info)
            row = ledger.pop(key)
            if phase == "cal4" and key not in selected:
                continue
            focal = int(selected[key]["decision"]) if phase == "cal4" else None
            counts, case = count_game(folder, focal)
            assert counts["attempts"] == int(row["a_attempts"])
            assert counts["menus"] == int(row["a_target_menus"])
            assert counts["self"] == int(row["a_self"])
            if phase == "cal4":
                assert case and int(case[2]) == int(selected[key]["observed_cancel"])
                cases[key] = case
            else:
                rows.append(
                    dict(
                        phase=phase,
                        seed=key[0],
                        role=key[1],
                        other_menus=counts["other_menus"],
                        **{
                            k + "_" + d: counts[k + "_" + d]
                            for k in SPELLS
                            for d in DEST
                        },
                    )
                )
        assert not ledger
        print(phase, len(rows), len(cases), flush=True)
    assert cases.keys() == selected.keys()
    write_csv(DATA / "aim_probe.csv", classify_probe(cases))
    write_csv(
        DATA / "aim_games.csv",
        sorted(rows, key=lambda r: (r["phase"], r["seed"], r["role"])),
    )


def ledger():
    """Verify against all rated cells, independently of the private histories."""
    rows = {}
    for x in csv_rows(DATA / "aim_games.csv"):
        key = (x["phase"], int(x["seed"]), int(x["role"]))
        assert key not in rows
        row = {k: int(v) for k, v in x.items() if k not in ("phase", "seed", "role")}
        assert min(row.values()) >= 0
        rows[key] = row
    output = {}
    for pair in PAIRS:
        for phase in pair:
            for g in csv_rows(DATA / (phase + ".csv")):
                key = phase, int(g["seed"]), int(g["role"])
                aim = rows.pop(key)
                assert sum(aim.values()) == int(g["a_target_menus"])
                assert aim["damage_self"] <= int(g["a_self"])
                if key[2] < 2:
                    assert sum(aim["damage_" + d] for d in DEST) == 0
                else:
                    assert sum(aim["removal_" + d] for d in DEST) == 0
                output[key] = {
                    **aim,
                    "score": int(g["score"]),
                    "cap": int(g["forfeit"]),
                    "actor_cap": int(g["forfeit"]) * (1 - int(g["score"])),
                    "attempts": int(g["a_attempts"]),
                    "self": int(g["a_self"]),
                }
    assert not rows
    return output


def describe(rows, pairs, start, n, color):
    """Each shuffle has two initiatives × every opponent × the two arms."""
    import numpy as np
    from common import RNG, block_weights, ci

    cells = [
        rows[name, s, role]
        for s in range(start, start + n)
        for pair in pairs
        for role in (2 * color, 2 * color + 1)
        for name in pair
    ]
    a = {k: np.array([r[k] for r in cells]).reshape(n, -1, 2) for k in cells[0]}
    w = block_weights(n, 20000, RNG + 1255)

    def rates(v):
        x = v.mean(1)
        d = x[:, 1] - x[:, 0]
        return dict(
            total=v.sum((0, 1)),
            rates=x.mean(0),
            change=d.mean(),
            ci95=ci(w @ d) if np.ptp(d) > 0 else None,
        )

    both = a["cap"].max(-1) == 0
    own = a["damage_self"] + a["damage_own_field"]
    theirs = a["damage_other"] + a["damage_other_field"]
    return dict(
        blocks=n,
        per_arm=both.size,
        totals={k: v.sum((0, 1)) for k, v in a.items()},
        both_finished=both.sum(),
        wins_both_finished=a["score"][both].sum(0),
        wins_any_stop=a["score"][~both].sum(0),
        requests=rates(a["attempts"]),
        actor_forfeit=rates(a["actor_cap"]),
        score=rates(a["score"]),
        damage_own_side=rates(own),
        damage_other_side=rates(theirs),
        any_damage_own_side=rates(own > 0),
        any_damage_other_side=rates(theirs > 0),
        removal_own=rates(a["removal_own_field"]),
        support_other=rates(a["support_other_field"]),
    )


def deck_mix(rows, pairs, start, n):
    """Weight White by w with fixed initiative and opponent balance within deck."""
    import numpy as np
    from confirm import opponent_mix

    decks = ("White", "Red")
    arms = ("Q4", "Q4T")
    scores = {}
    for j, arm in enumerate(arms):
        panel = np.array(
            [
                [[rows[x[j], s, r]["score"] for r in range(4)] for x in pairs]
                for s in range(start, start + n)
            ]
        )
        scores[arm, "White"] = panel[..., :2]
        scores[arm, "Red"] = panel[..., 2:]
    spec = dict(reversal=dict(players=arms[::-1], references=decks))
    grid = opponent_mix(spec, scores)
    red, white = (grid[i]["gap"] for i in (0, -1))
    possible = [r["weight"] for r in grid if r["low"] <= 0 <= r["high"]]
    return dict(
        crossing=-red / (white - red) if red * white < 0 else None,
        compatible_grid=[min(possible), max(possible)] if possible else [],
        examples=grid[::25],
    )


def probe(rows):
    """The earlier independent 240 cases and their four responses each."""
    import numpy as np
    from common import RNG, block_weights, ci
    from cancel_probe import DESIGN

    groups = {}
    original = csv_rows(DATA / "cancel_probe.csv")
    assert len(original) == 960
    for r, ref in zip(rows, original, strict=True):
        assert all(r[k] == ref[k] for k in ("seed", "role", "mode", "first"))
        assert r["target"] in DEST and r["category"] in SPELLS
        key = int(r["seed"]), int(r["role"])
        j = DESIGN.index((r["mode"], int(r["first"])))
        assert (r["target"] == "cancel") == (
            int(ref["index"]) == (0 if int(r["first"]) else int(ref["choices"]) - 1)
        )
        if key not in groups:
            groups[key] = r["category"], {}
        category, targets = groups[key]
        assert category == r["category"] and j not in targets
        targets[j] = r["target"]
    assert len(groups) == 240 and all(len(t) == 4 for _, t in groups.values())
    result = dict(
        order=[mode + ("_first" if first else "_last") for mode, first in DESIGN]
    )
    for category in SPELLS:
        cases = [
            (k[0], [t[j] for j in range(4)])
            for k, (c, t) in groups.items()
            if c == category
        ]
        assert cases
        s, ix = np.unique([x[0] for x in cases], return_inverse=True)
        z = np.array([x[1] for x in cases])
        counts = np.bincount(ix)
        w = block_weights(len(s), 20000, RNG + 1256)
        own = np.isin(z, ["self", "own_field"]).astype(int)
        g = np.bincount(ix, weights=own[:, 0] - own[:, 2])
        result[category] = dict(
            menus=len(cases),
            seeds=len(s),
            totals={k: (z == k).sum(0) for k in DEST},
            label_to_index={
                a: {b: int(((z[:, 2] == a) & (z[:, 0] == b)).sum()) for b in DEST}
                for a in DEST
            },
            own_index_minus_label=g.sum() / len(cases),
            ci95=ci((w @ g) / (w @ counts)) if np.ptp(g / counts) > 0 else None,
            own_transitions=[
                [int(((own[:, 2] == i) & (own[:, 0] == j)).sum()) for j in (0, 1)]
                for i in (0, 1)
            ],
        )
    return result


def main():
    from common import OUT, write_json

    rows = ledger()
    result = {"probe": probe(csv_rows(DATA / "aim_probe.csv"))}
    for name, pairs, start, n in [
        ("script", PAIRS[:1], 8101, 128),
        ("peers", PAIRS[1:], 12001, 40),
    ]:
        result[name] = {
            c: describe(rows, pairs, start, n, j)
            for j, c in enumerate(("White", "Red"))
        }
        result[name]["mixture"] = deck_mix(rows, pairs, start, n)
    write_json(OUT / "aim.json", result)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extract", action="store_true")
    if parser.parse_args().extract:
        extract()
    main()
