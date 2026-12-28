import json
import shutil
import sys
from pathlib import Path

import pytest
from xmage_poc.factory import (
    Rollouts,
    alpha,
    analyze_decision,
    analyze_game,
    checkpoint_of,
    confirm,
    consistent_candidates,
    main,
    model_decisions,
    seat_rows,
    sign_test,
    summarize,
)

FIXTURE = Path(__file__).parent / "fixtures/factory"
A, B, C = (f"{n:08x}-0000-0000-0000-000000000000" for n in (1, 2, 3))
X, Y = (f"{n:08x}-1111-1111-1111-111111111111" for n in (8, 9))


def options(cache, **extra):
    return {
        "playouts": 16,
        "seed": 1,
        "confirm_seed": None,
        "policy": "greedy",
        "skill": 1,
        "turn_cap": 20,
        "z": 2.0,
        "win_threshold": 0.5,
        "workers": 2,
        "decisions": None,
        "cache": cache,
        "java_bin": None,
        "jar": cache / "missing.jar",
        **extra,
    }


def recorded_game(tmp_path, name="game"):
    """The fixture recording plus its saved seed-1 rollouts, served from the cache."""
    recording = tmp_path / name
    shutil.copytree(FIXTURE / "game", recording)
    (recording / "internal/checkpoints/000394.game.gz").touch()
    rows = {r["decision"]: r for r in seat_rows(recording, "player_a")}
    cache = tmp_path / "cache"
    rollouts = Rollouts(options(cache))
    for path in (FIXTURE / "rollouts").glob("*.json"):
        target = rollouts.cache_path(recording, rows[int(path.stem)], 1, None)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    return recording, cache


def payload(decision):
    return json.loads((FIXTURE / f"rollouts/{decision}.json").read_text())


def row(decision, message, selected, actions=()):
    return {
        "decision": decision,
        "observation": {"message": message, "player": "p", "actions": list(actions)},
        "selected": selected,
    }


def pick(kind, value, index=0):
    return {"index": index, "kind": kind, "label": kind, "value": value}


DONE = {"index": 9, "kind": "pass", "label": "Done / pass priority", "value": True}


def test_a_double_block_matches_the_assignment_with_both_blockers(tmp_path):
    recording, _ = recorded_game(tmp_path)
    rows = seat_rows(recording, "player_a")
    start = [r["decision"] for r in rows].index(96)
    # Hawk, then Lions, then Done: both block the Swiftspear (candidate 3), not
    # "Hawk blocks" alone (candidate 2), which a match on the first toggle picks.
    assert consistent_candidates(rows, start, payload(96)["candidates"]) == [3]


def test_a_cast_matches_the_same_named_copy_the_rollout_refined(tmp_path):
    recording, _ = recorded_game(tmp_path)
    rows = seat_rows(recording, "player_a")
    start = [r["decision"] for r in rows].index(220)
    assert rows[start]["selected"]["index"] == 0
    assert payload(220)["candidates"][0]["bridge_action"] == 1  # the other Mighty Leap
    assert consistent_candidates(rows, start, payload(220)["candidates"]) == [0]


def test_every_target_of_the_recorded_cast_is_a_refinement():
    actions = [
        {"index": 0, "kind": "cast", "label": "Shock"},
        {"index": 1, "kind": "pass", "label": "Done / pass priority"},
    ]
    rows = [
        row(1, "Play spells", {"index": 0, "kind": "cast", "label": "Shock"}, actions)
    ]
    cands = [
        {"ref_label": f"Cast {A} -> {X}", "bridge_action": 0},
        {"ref_label": f"Cast {A} -> {Y}", "bridge_action": 0},
        {"ref_label": "Pass priority", "bridge_action": 1},
    ]
    assert consistent_candidates(rows, 0, cands) == [0, 1]


def test_attack_toggles_rebuild_the_final_attacker_set():
    attack = [
        {"index": i, "kind": "attack", "label": "", "value": v}
        for i, v in enumerate((A, B, C))
    ]
    rows = [
        row(1, "Select attackers", pick("attack", A), attack),
        row(2, "Select attackers", pick("attack_all", "special")),
        row(3, "Select attackers", pick("remove_attacker", C)),
        row(4, "Select attackers", DONE),
    ]
    cands = [
        {"ref_label": "No attack"},
        {"ref_label": f"Attack with {A}"},
        {"ref_label": f"Attack with {A}, {B}"},
        {"ref_label": f"Attack with {A}, {B}, {C}"},
    ]
    assert consistent_candidates(rows, 0, cands) == [2]
    assert consistent_candidates(
        [row(1, "Select attackers", DONE, attack)], 0, cands
    ) == [0]


def test_a_follow_up_pick_pins_which_attacker_a_blocker_blocks():
    cands = [
        {"ref_label": "No blocks"},
        {"ref_label": f"{A} blocks {X}"},
        {"ref_label": f"{A} blocks {Y}"},
    ]
    unpinned = [
        row(1, "Select blockers", pick("block", A)),
        row(2, "Select blockers", DONE),
    ]
    assert consistent_candidates(unpinned, 0, cands) == [1, 2]
    pinned = [
        unpinned[0],
        row(2, "Select attacker to block", pick("target", Y)),
        unpinned[1],
    ]
    assert consistent_candidates(pinned, 0, cands) == [2]


def test_sign_test_does_not_call_four_discordant_playouts_significant():
    # A normal approximation puts this at 2.1 standard errors; exactly, p = 1/16.
    mean, _, p = sign_test("WWWW" + "L" * 28, "LLLL" + "L" * 28)
    assert mean == 0.125 and p == 1 / 16 and p > alpha(2.0, 1)
    # A failed playout counts against the best, so it never helps a blunder.
    assert sign_test("EEEE", "LLLL")[2] == 1.0


def strong(outcomes_best, outcomes_recorded):
    return {
        "turn": 3,
        "step": "PRECOMBAT_MAIN",
        "seed": 1,
        "candidates": [
            {
                "candidate": 0,
                "label": "Cast X",
                "ref_label": f"Cast {A}",
                "bridge_action": 0,
                "outcomes": outcomes_best,
                "win_rate": outcomes_best.count("W") / 16,
            },
            {
                "candidate": 1,
                "label": "Pass priority",
                "ref_label": "Pass priority",
                "bridge_action": 1,
                "outcomes": outcomes_recorded,
                "win_rate": outcomes_recorded.count("W") / 16,
            },
        ],
    }


def test_a_flagged_blunder_needs_a_fresh_seed_to_agree():
    actions = [
        {"index": 0, "kind": "cast", "label": "X"},
        {"index": 1, "kind": "pass", "label": "Done / pass priority"},
    ]
    rows = [
        row(
            7,
            "Play spells",
            {"index": 1, "kind": "pass", "label": "Done / pass priority"},
            actions,
        )
    ]
    stats = analyze_decision(rows, 0, strong("W" * 16, "L" * 16), z=2.0)
    assert (
        stats["flagged"] and stats["recorded_candidate"] == 1 and stats["regret"] == 1.0
    )
    assert confirm(stats, strong("W" * 16, "L" * 16), 2.0)["confirmed"]
    assert not confirm(stats, strong("WL" * 8, "WL" * 8), 2.0)["confirmed"]


def test_every_possible_target_must_lose_the_paired_test_on_both_seeds():
    actions = [pick("cast", A), pick("pass", True, 1)]
    rows = [row(7, "Play spells", actions[0], actions)]
    # Both targets win 5/16. Pass beats the first 7–0 in discordant worlds,
    # but only 11–4 against the second, which is not significant on either seed.
    first = "W" * 5 + "L" * 11
    second = "L" * 11 + "W" * 5
    result = strong(first, "W" * 12 + "L" * 4)
    cast, _ = result["candidates"]
    cast["ref_label"] = f"Cast {A} -> {X}"
    other = {**cast, "candidate": 2, "ref_label": f"Cast {A} -> {Y}"}
    result["candidates"].append(other)
    flagged = analyze_decision(rows, 0, result, 2.0)
    assert flagged["flagged"]
    other["outcomes"] = second
    assert not analyze_decision(rows, 0, result, 2.0)["flagged"]
    result["seed"] = 2
    assert not confirm(flagged, result, 2.0)["confirmed"]
    result["candidates"].pop()
    assert not confirm(flagged, result, 2.0)["confirmed"]


def test_a_lost_game_writes_tasks_whose_prompt_lists_the_candidates(tmp_path):
    recording, cache = recorded_game(tmp_path)
    game = analyze_game(recording, "player_a", options(cache))
    assert game["rollout_failures"] == []
    # 97 and 98 carry remove_blocker toggles, so only 96 and 220 can be resumed.
    assert game["decisions_scanned"] == [96, 220]
    by_decision = {s["decision"]: s for s in game["stats"]}
    assert by_decision[96]["recorded_candidate"] == 3 and not by_decision[96]["blunder"]
    assert game["blunders"] == [] and game["no_return"] == 220
    [task] = game["position_tasks"]
    assert task["decision"] == 220 and task["reason"] == "no_return"
    assert task["recorded"]["candidate"] == 0
    actions = task["prompt"].split("Actions (choose index):")[1]
    assert (
        "0: candidate | Cast" in actions and "1: candidate | Pass priority" in actions
    )
    assert "Done / pass priority" not in actions
    assert task["answer"] in (None, 0, 1)


@pytest.mark.parametrize(
    "unscored", [0, 1, 2], ids=["timeout", "one move", "all moves"]
)
def test_an_unknown_final_decision_cannot_prove_a_permanent_dip(
    tmp_path, monkeypatch, unscored
):
    recording, cache = recorded_game(tmp_path)
    late = payload(220)
    for candidate in late["candidates"][:unscored]:
        candidate.update(
            win_rate=None, outcomes="E" * 16, errors=16, wins=0, draws=0, losses=0
        )
    runs = {
        96: (payload(96), None),
        220: (late, None) if unscored else (None, "timeout"),
    }
    monkeypatch.setattr(
        Rollouts, "run", lambda self, path, row, seed: runs[row["decision"]]
    )
    game = analyze_game(recording, "player_a", options(cache, win_threshold=0.7))
    assert game["decisions_requested"] == [96, 220]
    assert game["stats"][0]["v_best"] < 0.7
    assert game["no_return"] is None
    assert game["position_tasks"] == []


def test_factory_writes_questions_under_a_new_directory(tmp_path, monkeypatch):
    recording, cache = recorded_game(tmp_path)
    manifest = tmp_path / "manifest.jsonl"
    questions = tmp_path / "questions/tasks.jsonl"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "factory",
            str(recording),
            "--seat=player_a",
            f"--output={manifest}",
            f"--questions={questions}",
            f"--cache={cache}",
            "--playouts=16",
            f"--jar={cache / 'missing.jar'}",
            "--no-confirm",
        ],
    )
    main()
    assert json.loads(manifest.read_text())["no_return"] == 220
    assert json.loads(questions.read_text())["decision"] == 220


def test_the_cache_never_serves_one_recording_to_another(tmp_path):
    first, cache = recorded_game(tmp_path, "one")
    second = tmp_path / "two"
    shutil.copytree(FIXTURE / "game", second)
    rollouts = Rollouts(options(cache))
    last = seat_rows(first, "player_a")[-1]
    cached = rollouts.cache_path(first, last, 1, None)
    assert cached.is_file()
    assert rollouts.cache_path(second, last, 1, None) != cached
    assert rollouts.cache_path(first, last, 1, [0, 1]) != cached
    checkpoint = checkpoint_of(first, last)
    checkpoint.write_bytes(b"x" * checkpoint.stat().st_size)
    assert rollouts.cache_path(first, last, 1, None) != cached


def stat(decision, v_best, regret=0.0, blunder=False):
    return {
        "decision": decision,
        "v_best": v_best,
        "regret": regret,
        "blunder": blunder,
        "turn": 1,
        "step": "MAIN",
        "message": "Play spells",
    }


def test_point_of_no_return_is_the_earliest_permanent_dip():
    stats = [stat(1, 0.9), stat(5, 0.4), stat(9, 0.3), stat(12, 0.2)]
    assert summarize(stats, 0.5)["no_return"] == 5


def test_a_dip_that_recovers_is_not_the_point_of_no_return():
    stats = [stat(1, 0.9), stat(5, 0.4), stat(9, 0.8), stat(12, 0.2)]
    assert summarize(stats, 0.5)["no_return"] == 12
    stats[2] = None
    assert summarize(stats, 0.5)["no_return"] == 12


def test_onset_is_the_earliest_blunder():
    stats = [
        stat(0, 0.9, regret=0.1, blunder=True),
        stat(3, 0.5),
        stat(7, 0.4, regret=0.4, blunder=True),
    ]
    summary = summarize(stats, 0.5)
    assert summary["onset_blunder"] == 0
    assert summary["blunders"] == [0, 7]
    assert summary["worst_blunder"] == 7


def test_checkpoint_of_reports_the_shipped_stub_and_misses_without_one(tmp_path):
    recording = tmp_path / "game"
    shutil.copytree(FIXTURE / "game", recording)
    rows = seat_rows(recording, "player_a")
    found = checkpoint_of(recording, rows[-1])
    assert found == recording / "internal/checkpoints/000927.game.gz"
    assert found.is_file()
    assert checkpoint_of(recording, rows[0]) is None


def test_model_decisions_builds_the_set_from_the_prompts_variant(tmp_path):
    recording = tmp_path / "game"
    shutil.copytree(FIXTURE / "game", recording)
    assert model_decisions(recording, "player_a") is None
    shutil.copyfile(
        FIXTURE / "prompts/model-prompts.jsonl", recording / "model-prompts.jsonl"
    )
    assert model_decisions(recording, "player_a") == {96, 220}
    assert model_decisions(recording, "player_b") == {7}
