"""Recount the observed interventions directly from the public numeric extracts."""

from collections import Counter
import json

from common import DATA, OUT, csv_rows


def game(r):
    return r["phase"], int(r["seed"]), int(r["role"])


def decision(r):
    return (*game(r), int(r["decision"]))


def test_actual_life_changes_and_game_endings():
    data = csv_rows(DATA / "damage.csv")
    assert len(data) == len(set(map(decision, data))) == 499
    assert all(r["both"] == "1" for r in data)
    own = [r for r in data if int(r["own"])]
    assert len(own) == 202
    hits = []
    for r in own:
        if any(r[k] == "0" for k in ("stable", "single", "passes", "cleared")):
            continue
        if r["before_other"] != r["after_other"]:
            continue
        if int(r["before_self"]) - int(r["after_self"]) == {
            "Shock": 2,
            "Lightning Strike": 3,
            "Viashino Pyromancer": 2,
        }.get(r["spell"]):
            hits.append(r)
    assert Counter(r["spell"] for r in hits) == {
        "Lightning Strike": 18,
        "Viashino Pyromancer": 111,
        "Shock": 61,
    }
    assert len(hits) == 190 and len(set(map(game, hits))) == 117
    assert sum(int(r["before_self"]) - int(r["after_self"]) for r in hits) == 398
    lethal = [game(r) for r in hits if int(r["after_self"]) <= 0]
    assert sorted(s for _, s, _ in lethal) == [12007, 12030, 12036]
    assert all(k == "seatB2K" for k, _, _ in lethal)
    ledger = {
        (int(r["seed"]), int(r["role"])): r for r in csv_rows(DATA / "seatB2K.csv")
    }
    for _, s, role in lethal:
        assert ledger[s, role]["score"] == "0" and ledger[s, role]["audit"] == "1"


def recount(name):
    raw = csv_rows(DATA / (name + ".csv"))
    info = json.loads((OUT / (name + ".json")).read_text())
    controls = {game(r): r for r in raw if r["decision"] == "0"}
    assert len(raw) == len(set(map(decision, raw))) == 280
    assert (
        len(controls) == 106
        and sum(r["original"] == "0" for r in controls.values()) == 74
    )
    assert Counter(r["status"] for r in controls.values()) == info["controls"]
    changes = [r for r in raw if int(r["decision"])]
    assert len(changes) == 174 and set(map(game, changes)) == controls.keys()
    assert Counter(r["status"] for r in changes) == info["redirected"]
    exp = {decision(r): r for r in csv_rows(DATA / "damage.csv") if int(r["own"])}
    gains = []
    for r in controls.values():
        if r["status"] == "terminal":
            assert r["score"] == r["original"] and r["sent"] == r["length"]
    for r in changes:
        control = controls[game(r)]
        hit = exp[decision(r)]
        assert (control["status"] == "terminal") == (r["status"] != "control")
        assert r["original"] == control["original"]
        if r["status"] == "terminal":
            assert r["audit"] == "1"
            if r["original"] != r["score"]:
                assert r["score"] == "1"
                assert int(r["sent"]) > int(hit["decision"]) + int(hit["mana"]) + 2
                gains.append(r)
        else:
            assert r["score"] == ""
        if r["status"] == "exhausted":
            assert r["sent"] == r["length"] and r["original"] == "0"
    assert info["outcomes"]["gain"] == dict(
        decisions=len(gains), games=len(set(map(game, gains)))
    )
    assert {
        int(r["decision"])
        for r in gains
        if game(r) == ("seatBK", 12027, 2)
        and (r["length"], r["sent"]) == ("474", "443")
    } == {49, 103, 300}
    return raw, gains


def test_raw_replays_and_failed_controls():
    first, gains = recount("redirect")
    assert len(gains) == 5 and len(set(map(game, gains))) == 3
    labels = csv_rows(DATA / "redirect_labels.csv")
    assert {
        decision(r): int(r["sent"]) + 1 for r in first if r["status"] == "projection"
    } == {decision(r): int(r["mismatch"]) for r in labels}
    assert len(labels) == 14
    for r in labels:
        if int(r["decision"]):
            assert r["query"] == "SELECT" and r["replaced"] == "0"
        else:
            assert r["query"] == "MULTI_AMOUNT" and r["remaining"] == "0"
            assert 0 < int(r["replaced"]) <= int(r["references"])


def test_first_finishing_decisions_per_original_game():
    games = csv_rows(DATA / "finish_cases.csv")
    assert len(set(map(game, games))) == len(games) == 5120
    first = [g for g in games if g["choice"]]
    assert len(first) == 258
    assert all(bool(r["choice"]) == bool(int(r["in_range"])) for r in games)
    script = [r for r in first if r["actor"] == "scripted_v1"]
    assert len(script) == 61 and all(r["choice"] == "white" for r in script)
    models = [r for r in first if r["actor"] != "scripted_v1"]
    assert len({r["seed"] for r in models}) == 97
    assert Counter(r["choice"] for r in models) == dict(
        red_field=88, white=66, white_field=10, cancel=25, red=8
    )
    assert all(
        r["audit"] == r["red_score"] == "1" for r in models if r["choice"] == "white"
    )
    misses = [r for r in models if r["choice"] != "white"]
    assert sum(int(r["audit"]) * int(r["red_score"]) for r in misses) == 108
    assert sum(int(r["audit"]) * (1 - int(r["red_score"])) for r in misses) == 15
    assert sum(1 - int(r["audit"]) for r in misses) == 8
    for pyromancer, count in [(True, (41, 46)), (False, (25, 151))]:
        prompts = [
            r for r in models if (r["spell"] == "Viashino Pyromancer") == pyromancer
        ]
        assert (sum(r["choice"] == "white" for r in prompts), len(prompts)) == count


def test_finish_table_counts_from_screen_only():
    from common import HERE

    body = (
        (HERE / "REPORT.md")
        .read_text()
        .split("| Red pilot | Games on Red |")[1]
        .split("\n\n", 1)[0]
    )
    table = body.splitlines()[2:]
    rows = csv_rows(DATA / "finish_cases.csv")
    assert len(table) == 6
    for line in table:
        name, n, pyro, burn, total, losses = [s.strip() for s in line.split("|")[1:-1]]
        actor = name if name != "Script" else "scripted_v1"
        group = [r for r in rows if r["actor"] == actor]
        assert int(n.replace(",", "")) == len(group)
        first = [r for r in group if r["choice"]]
        for kind, s in [(True, pyro), (False, burn), (None, total)]:
            cells = [
                r
                for r in first
                if kind is None or (r["spell"] == "Viashino Pyromancer") == kind
            ]
            assert [sum(r["choice"] == "white" for r in cells), len(cells)] == list(
                map(int, s.split("/"))
            )
        assert int(losses) == sum(
            r["red_score"] == "0" and r["audit"] == "1" and r["choice"] != "white"
            for r in first
        )


def test_first_loss_replays():
    rows = csv_rows(DATA / "finish_cases.csv")
    expected = {
        decision(r): r
        for r in rows
        if r["choice"] not in ("", "white")
        and r["red_score"] == "0"
        and r["audit"] == "1"
    }
    attempts = csv_rows(DATA / "finish_replays.csv")
    assert (
        len(attempts) == len(expected) == 15
        and set(map(decision, attempts)) == expected.keys()
    )
    assert all(
        r["control"] == "terminal"
        and r["control_score"] == "0"
        and int(r["control_audit"]) == 1
        for r in attempts
    )
    assert Counter(r["status"] for r in attempts) == {"resolution": 6, "forced": 9}
    forced = [r for r in attempts if r["status"] == "forced"]
    assert len({r["seed"] for r in forced}) == 8
    for r in forced:
        assert r["audit"] == r["forced"] == "1" and int(r["after"]) <= 0
        assert int(r["actions"]) == int(r["decision"]) + int(r["mana"]) + 2
    (example,) = [r for r in forced if r["seed"] == "8110"]
    assert (
        example["phase"],
        example["decision"],
        example["actions"],
        example["control_actions"],
    ) == ("formatT", "1075", "1078", "1148")
    orig = expected[decision(example)]
    assert (orig["actor"], orig["choice"], orig["spell"], orig["life"]) == (
        "Q4T",
        "red_field",
        "Shock",
        "2",
    )


def test_complete_recheck_of_all_single_hit_changes():
    raw, _ = recount("redirect")
    revised, gains = recount("redirect_normalized")
    assert len(gains) == 7 and len({game(r) for r in gains}) == 4
    assert {int(r["decision"]) for r in gains if game(r) == ("seatBK", 12030, 2)} == {
        9,
        230,
    }
    before = {decision(r): r for r in raw}
    assert all(r["phase"] == "seatBK" for r in gains)
    assert all(r["status"] == "terminal" for r in revised if int(r["decision"]) == 0)
    assert sum(r["status"] == "terminal" for r in raw) == 188
    assert all(
        before[decision(r)] == r
        for r in revised
        if before[decision(r)]["status"] == "terminal"
    )
    assert Counter(
        (before[decision(r)]["status"], r["status"])
        for r in revised
        if r != before[decision(r)]
    ) == {
        ("control", "terminal"): 6,
        ("projection", "terminal"): 13,
        ("control", "exhausted"): 14,
    }
    assert Counter(r["status"] for r in revised if int(r["decision"])) == {
        "terminal": 101,
        "projection": 1,
        "exhausted": 72,
    }


def test_same_winner_earlier_finish():
    from statistics import median

    exp = {
        decision(r): r
        for r in csv_rows(DATA / "finish_cases.csv")
        if r["choice"] not in ("", "white") and r["audit"] == r["red_score"] == "1"
    }
    checks = csv_rows(DATA / "finish_wins.csv")
    assert len(checks) == len(exp) == 108 and set(map(decision, checks)) == exp.keys()
    assert all(
        r["control"] == "terminal" and r["control_score"] == r["control_audit"] == "1"
        for r in checks
    )
    assert Counter(r["status"] for r in checks) == {"resolution": 67, "forced": 41}
    strict = [r for r in checks if r["status"] == "forced"]
    assert len({r["seed"] for r in strict}) == 36
    assert Counter(exp[decision(r)]["choice"] for r in strict) == {
        "red": 4,
        "cancel": 8,
        "red_field": 26,
        "white_field": 3,
    }
    d = [int(r["control_actions"]) - int(r["actions"]) for r in strict]
    assert (sum(d), min(d), median(d), max(d)) == (1978, 2, 16, 418)
    long = strict[d.index(max(d))]
    assert decision(long) == ("formatB", 8200, 3, 384)
    assert (
        long["actions"] == "388" and exp[decision(long)]["spell"] == "Lightning Strike"
    )


def test_supplemental_checks_cover_all_and_only_resolution_stops():
    from statistics import median

    expected = {
        decision(row): row
        for row in csv_rows(DATA / "finish_cases.csv")
        if row["decision"]
    }
    strict = {
        decision(r): r
        for name in ("finish_replays", "finish_wins")
        for r in csv_rows(DATA / (name + ".csv"))
    }
    extra = csv_rows(DATA / "finish_triggers.csv")
    assert len(extra) == 73 and len(strict) == 123
    assert {decision(r) for r in extra} == {
        k for k, v in strict.items() if v["status"] == "resolution"
    }
    assert Counter(r["triggers"] for r in extra) == {"1": 55, "2": 16, "3": 2}
    assert [game(r) for r in extra if r["status"] != "forced"] == [
        ("directp1", 6030, 2)
    ]
    for r in extra:
        k = decision(r)
        assert all(
            r[t] == strict[k][t]
            for t in ("control", "control_score", "control_actions", "control_audit")
        )
        assert r["audit"] == "1" and int(r["forced"]) == (r["status"] == "forced")
        assert int(r["actions"]) == int(r["decision"]) + int(r["mana"]) + 2 + 2 * int(
            r["triggers"]
        )
        damage = {"Lightning Strike": 3, "Shock": 2}[expected[k]["spell"]]
        assert int(r["after"]) == int(expected[k]["life"]) - damage <= 0
        strict[k] = r
    loss, win = [
        [
            r
            for r in strict.values()
            if r["control_score"] == score and r["status"] == "forced"
        ]
        for score in ("0", "1")
    ]
    assert (len(loss), len(win)) == (15, 107)
    assert (len({r["seed"] for r in loss}), len({r["seed"] for r in win})) == (14, 68)
    saved = [int(r["control_actions"]) - int(r["actions"]) for r in win]
    assert (sum(saved), min(saved), median(saved), max(saved)) == (4643, 2, 15, 418)


def test_hindsight_forecasts_from_win_counts():
    import math

    primary = csv_rows(DATA / "finish_replays.csv")
    forecast = csv_rows(OUT / "finish_effect_pairs.csv")
    summary = csv_rows(OUT / "finish_effect.csv")
    assert len(forecast) == 18 and len(summary) == 3
    for stage, how_many in zip(summary, (0, 9, 15), strict=True):
        flips = {
            game(r)
            for r in primary
            if how_many == 15 or (how_many == 9 and r["status"] == "forced")
        }
        assert len(flips) == int(stage["loss_flips"]) == how_many
        odds, total = {}, Counter()
        for phase in ("cal4", "cal1", "calp", "calk"):
            rows = csv_rows(DATA / f"{phase}.csv")
            assert len(rows) == 256
            for row in rows:
                row["phase"] = phase
                if game(row) in flips:
                    total["cal"] += 1
                    assert row["score"] == "0" and int(row["role"]) >= 2
                    row["score"] = "1"
            wins = sum(int(r["score"]) for r in rows)
            odds[rows[0]["left"]] = (wins + 0.5) / (256.5 - wins)
        assert total["cal"] == int(stage["cal_changes"])
        sq, log_loss, miss = [], [], []
        for phase in (
            "direct41",
            "direct4k",
            "direct4p",
            "directp1",
            "directpk",
            "directk1",
        ):
            rows = [
                r for r in csv_rows(DATA / f"{phase}.csv") if int(r["seed"]) <= 6048
            ]
            assert len(rows) == 192
            a, b = rows[0]["left"], rows[0]["right"]
            p = odds[a] / (odds[a] + odds[b])
            w = 0
            for row in rows:
                row["phase"] = phase
                y = int(row["score"])
                if game(row) in flips:
                    assert y == int(int(row["role"]) < 2)
                    y = 1 - y
                    total["direct"] += 1
                w += y
                sq.append((y - p) ** 2)
                log_loss.append(-math.log(p if y else 1 - p))
            obs = w / 192
            miss.append(abs(obs - p))
            total["direction"] += int((p - 0.5) * (obs - 0.5) > 0)
            (result,) = [
                r
                for r in forecast
                if (r["sample"], r["first"], r["second"]) == (stage["sample"], a, b)
            ]
            assert math.isclose(float(result["forecast"]), p, abs_tol=1e-14, rel_tol=0)
            assert float(result["score"]) == obs
        assert total["direct"] == int(stage["direct_changes"])
        assert total["direction"] == int(stage["correct"]) == 5
        for name, values in [("brier", sq), ("log_loss", log_loss), ("mae", miss)]:
            assert math.isclose(
                float(stage[name]),
                math.fsum(values) / len(values),
                abs_tol=1e-14,
                rel_tol=0,
            )
