"""Do not credit the tactical player for a mechanical preference."""

from math import isclose

import reach


def test_life_threshold_is_spell_specific():
    assert [reach.group(i, "Shock") for i in (1, 2, 3, 5, 6)] == [
        "lethal",
        "lethal",
        "near",
        "near",
        "far",
    ]
    assert [reach.group(i, "Lightning Strike") for i in (3, 4, 6, 7)] == [
        "lethal",
        "near",
        "near",
        "far",
    ]


def test_compare_same_menu_on_other_shuffles_only(monkeypatch):
    monkeypatch.setattr(reach, "validate", lambda r: None)
    monkeypatch.setattr(
        reach,
        "tables",
        lambda: {"Q4": {(0, ("target", "target", "cancel")): {0: 2, 1: 3}}},
    )
    q = dict(
        phase="cal4",
        seed=5010,
        role=2,
        decision=3,
        spell="Shock",
        seat=0,
        kinds="target target cancel",
        red=0,
        white=1,
        choice="white",
        group="lethal",
    )
    near = dict(q, group="near")
    controls = [
        near,
        dict(near, phase="another"),
        dict(near, seed=5020),
        dict(near, seed=5040, choice="cancel"),
        dict(near, seed=5041, spell="Lightning Strike"),
        dict(near, seed=5042, seat=1),
        dict(near, seed=5043, red=1, white=0),
        dict(near, seed=5044, kinds="target target"),
    ]
    pairs, rates = reach.analyze([q, *controls])
    assert len(pairs) == 1 and pairs[0]["near"] == 2 and pairs[0]["near_hits"] == 1
    assert rates[0]["matched"] == 1 and rates[0]["gap"] == 0.5
    assert isclose(rates[0]["table_rate"], 0.6)
    assert rates[1]["gap"] == "" and rates[1]["matched"] == 0


def test_standardization_from_all_held_out_prompts():
    from common import DATA, OUT, csv_rows

    sample = csv_rows(DATA / "reach.csv")
    low = [x for x in sample if x["group"] == "lethal"]
    assert len(low) == 68 and sum(r["choice"] == "white" for r in low) == 25
    training = csv_rows(DATA / "action_counts.csv")
    prices = []
    for r in low:
        train = [
            x
            for x in training
            if (x["actor"], x["opening"], x["kinds"]) == ("Q4", "0", r["kinds"])
        ]
        prices.append(
            sum(int(x["count"]) for x in train if x["index"] == r["white"])
            / sum(int(x["count"]) for x in train)
            if train
            else float(int(r["white"]) == 0)
        )
    for row in csv_rows(OUT / "reach.csv"):
        assert isclose(float(row["table_rate"]), sum(prices) / 68)
        pool = [r for r in sample if r["group"] == row["arm"]]
        assert len(pool) == int(row["available"])
        deltas = []
        for r in low:
            own = [
                x["choice"] == "white"
                for x in pool
                if x["seed"] != r["seed"]
                and all(
                    x[k] == r[k] for k in ("spell", "kinds", "white", "red", "seat")
                )
            ]
            if own:
                deltas.append(float(r["choice"] == "white") - sum(own) / len(own))
        assert len(deltas) == int(row["matched"])
        if deltas:
            assert isclose(sum(deltas) / len(deltas), float(row["gap"]), abs_tol=1e-12)


def test_common_cases_and_influence_of_every_shuffle():
    from common import OUT, csv_rows

    pairs = csv_rows(OUT / "reach_pairs.csv")
    both = [r for r in pairs if int(r["near"]) and int(r["far"])]
    assert len(both) == 64 and sum(int(r["hit"]) for r in both) == 25
    omissions = csv_rows(OUT / "reach_loo.csv")
    for r in csv_rows(OUT / "reach.csv"):
        arm = r["arm"]
        total = sum(int(q[arm + "_hits"]) / int(q[arm]) for q in both)
        assert int(r["common"]) == 64 and int(r["common_hits"]) == 25
        assert isclose(float(r["common_expected"]), total)
        assert abs(total / 64 - {"near": 0.463, "far": 0.236}[arm]) < 0.0005
        loo = [v for v in omissions if v["arm"] == arm]
        assert len(loo) == len({x["omitted"] for x in loo}) == 296
        assert all((float(x["gap"]) < 0) == (arm == "near") for x in loo)
        for k in ("12036", "6037", "12039"):
            (b,) = [x for x in loo if x["omitted"] == k]
            clean = [x for x in csv_rows(reach.FILE) if x["seed"] != k]
            (z,) = [s for s in reach.summarize(clean)[1] if s["arm"] == arm]
            assert isclose(float(b["gap"]), z["gap"])


def test_tutorial_change_in_menu_composition():
    from common import csv_rows

    rows = csv_rows(reach.FILE)
    far = [r for r in rows if r["group"] == "far"]
    three = [r for r in far if len(r["kinds"].split()) == 3]
    assert {r["kinds"] for r in three} == {"target target cancel"}
    assert all(len(r["kinds"].split()) > 3 for r in rows if r["group"] == "lethal")
    assert (len(far), len(three)) == (1221, 501)
    assert [sum(r["choice"] == "white" for r in x) for x in (far, three)] == [710, 471]
