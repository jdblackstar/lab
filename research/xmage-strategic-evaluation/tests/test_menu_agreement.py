from math import isclose

from menu_agreement import scores


def test_observed_predictability_with_ties_unseen_and_effective_singletons():
    A = (0, ("land", "cast", "pass"))
    B = (0, ("mana", "pass"))
    C = (1, ("yes", "no"))
    D = (0, ("remove_attacker", "pass"))
    test = {A: {0: 1, 1: 3, 2: 1}, B: {0: 2, 1: 1}, C: {1: 5}, D: {1: 2}}
    # An unseen menu selects mana. In a tie, the lower index wins.
    trained = {A: {0: 4, 1: 4}, C: {1: 2}}
    s = scores(test, trained, "Q1K", True)
    assert s["calls"] == 8 and s["hindsight"] == 5 / 8
    assert s["seen"] == 5 / 8 and s["unsupported"] == 2 / 8
    assert s["mode"] == s["priority"] == 3 / 8 and s["draw"] == 4 / 8
    assert isclose(s["uniform"], (5 / 3 + 3 / 2) / 8)
    combined = scores(test, trained, "Q1K", False)
    assert combined["calls"] == 15 and combined["draw"] == 11 / 15
    assert combined["seen"] == 10 / 15
    assert scores(test, trained, "Q4", True)["calls"] == 13
    assert scores(test, trained, "Q4", False)["uniform"] < combined["uniform"]


def test_action_lookup_on_held_out_games():
    from collections import Counter, defaultdict
    from common import DATA, OUT, csv_rows

    def histogram(path):
        rows = defaultdict(Counter)
        for x in csv_rows(DATA / path):
            rows[x.get("group"), x["actor"], x["opening"], x["kinds"]][
                int(x["index"])
            ] += int(x["count"])
        return rows

    train = histogram("action_counts.csv")
    test = histogram("action_counts_test.csv")
    assert sum(v.total() for v in train.values()) == 57080
    assert sum(v.total() for v in test.values()) == 164780
    for targets, source in [
        (False, "menu_agreement.csv"),
        (True, "menu_multiple_targets.csv"),
    ]:
        for s in csv_rows(OUT / source):
            if s["skip_forced"] == "1":
                continue
            used = seen = mode = best = none = 0
            draw = 0.0
            for (g, a, opening, kinds), choices in test.items():
                if g != s["group"] or a != s["actor"]:
                    continue
                menu = kinds.split()
                if targets and menu.count("target") < 2:
                    continue
                best += max(choices.values())
                used += choices.total()
                table = train.get((None, a, opening, kinds))
                if table:
                    seen += choices.total()
                else:
                    options = [
                        "no",
                        "attack",
                        "block",
                        "land",
                        "cast",
                        "mana",
                        "target",
                        "pass",
                    ]
                    position = next((menu.index(k) for k in options if k in menu), 0)
                    table = Counter({position: 1})
                mode += choices[
                    min(i for i, n in table.items() if n == max(table.values()))
                ]
                none += sum(n for i, n in choices.items() if i not in table)
                draw += sum(n * table[i] for i, n in choices.items()) / table.total()
            assert int(s["calls"]) == used
            for k, v in zip(
                ["seen", "mode", "unsupported", "hindsight", "draw"],
                [seen, mode, none, best, draw],
                strict=True,
            ):
                assert isclose(float(s[k]), v / used, abs_tol=1e-12)
            if s["group"] == "script":
                assert (used, mode, best) == (
                    (2160, 974, 989) if targets else (26813, 21390, 21477)
                )


def test_tutorial_worked_example():
    from common import HERE, DATA, csv_rows

    def counts(actor, sample=None):
        file = "action_counts_test.csv" if sample else "action_counts.csv"
        return [
            int(r["count"])
            for r in csv_rows(DATA / file)
            if r.get("group") == sample
            and r["actor"] == actor
            and r["opening"] == "0"
            and r["kinds"] == "target target cancel"
        ]

    body = (
        (HERE / "TEACH_ME.md")
        .read_text()
        .split("| Controller and sample |")[1]
        .split("\n\n", 1)[0]
    )
    t = [list(map(int, line.split("|")[2:-1])) for line in body.splitlines()[2:]]
    assert t == [
        counts("Q4"),
        counts("Q4", "script"),
        counts("Q1K"),
        counts("Q1K", "pairs"),
    ]
    train, test = t[:2]
    assert (
        abs(
            sum(a * b for a, b in zip(train, test, strict=True))
            / (sum(train) * sum(test))
            - 0.3402
        )
        < 0.00005
    )
