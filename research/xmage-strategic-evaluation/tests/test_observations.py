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
