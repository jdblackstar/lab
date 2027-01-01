"""Offline resume must retain the plan and match every request to a recording."""

from collections import defaultdict, deque
from hashlib import sha256
import json

import pytest

from local_models import previous_port
from trace_data import check_previous, interrupted, repetitions


def test_reuse_original_loopback_only(tmp_path):
    path = tmp_path / "eval/monitors/file"
    path.mkdir(parents=True)
    config = path / "eval.json"

    def write(url):
        config.write_text(json.dumps({"client": {"base_url": url}}))

    write("http://127.0.0.1:48103/v1")
    with pytest.raises(ValueError, match="ledger"):
        previous_port(tmp_path)
    (tmp_path / "local-requests.jsonl").touch()
    assert previous_port(tmp_path) == 48103
    for url in (
        "https://127.0.0.1:48103/v1",
        "http://localhost:48103/v1",
        "http://127.0.0.1:42/v1",
        "http://127.0.0.1:65536/v1",
        "http://127.0.0.1:48103/v1/chat",
    ):
        write(url)
        with pytest.raises(ValueError, match="loopback"):
            previous_port(tmp_path)


def test_interrupted_game_requires_resume_archive_and_linked_attempts(tmp_path):
    used = tmp_path / "games/done"
    used.mkdir(parents=True)
    extra = tmp_path / "games/extra"
    (extra / "internal").mkdir(parents=True)
    (extra / "internal/manifest.json").write_text(
        json.dumps(dict(seed=100, deck_a=["# Red spells"], starting_player="player_b"))
    )
    messages = [{"content": "opening"}]
    prompt = dict(decision=1, player="player_a", messages=messages)
    (extra / "model-prompts.jsonl").write_text(
        json.dumps(prompt)
        + "\n"
        + json.dumps(dict(prompt, decision=2, messages=[{"content": "next"}]))
        + "\n"
    )
    digest = sha256(json.dumps(messages, sort_keys=True).encode()).hexdigest()
    sent = defaultdict(deque)
    sent[digest].append(dict(input=52, output=17))
    with pytest.raises(ValueError, match="Unexpected extra"):
        interrupted(tmp_path, {used}, sent)
    (tmp_path / "eval/monitors/file.attempt_1").mkdir(parents=True)
    assert interrupted(tmp_path, {used}, sent) == [
        dict(
            seed=100,
            role=3,
            attempts=1,
            input=52,
            output=17,
            unmatched=1,
            engine_result=0,
        )
    ]
    assert not any(sent.values())
    sent["orphan"].append(dict(input=52, output=17))
    with pytest.raises(AssertionError, match="Unmatched"):
        interrupted(tmp_path, {used}, sent)


def test_repetition_needs_same_card_turn_and_contiguous_cast_cancel_pairs():
    a = [(5, "cast", "a"), (5, "cancel", False)]
    b = [(5, "cast", "b"), (5, "cancel", False)]
    c = [(6, "cast", "a"), (6, "cancel", False)]
    assert repetitions([]) == (0, 0)
    assert repetitions(a + b + a) == (3, 1)
    assert repetitions(a * 2 + c * 4) == (6, 4)
    assert repetitions(a * 3 + [(5, "pass", None)] + a * 2) == (5, 3)
    assert repetitions(a[:1] + c[1:]) == (0, 0)
    assert repetitions(a * 5 + a[:1]) == (5, 5)


def test_resume_retains_truncated_episodes(tmp_path):
    folder = tmp_path / "file.attempt_1/traces"
    folder.mkdir(parents=True)
    good = dict(
        id="g",
        ok=True,
        num_errors=0,
        timeout=False,
        trace_ids=["a", "b"],
        reward=0,
        stop_condition="max_input_tokens",
        truncated=True,
        input_tokens=299034,
        output_tokens=2031,
        turns=134,
    )
    bad = dict(id="h", ok=False)
    (folder / "stream.index.jsonl").write_text(
        json.dumps(good) + "\n" + json.dumps(bad)
    )
    check_previous(tmp_path / "file", {"g": good, "new": {}})
    with pytest.raises(AssertionError, match="trace_ids"):
        check_previous(tmp_path / "file", {"g": dict(good, trace_ids=["x", "y"])})
    with pytest.raises(KeyError):
        check_previous(tmp_path / "file", {"new": {}})


def test_startup_loss_has_decks_and_no_recorded_decisions(tmp_path, monkeypatch):
    from common import ENV, write_csv
    import prefix_audit as audit
    from trace_data import deck_context

    folder = tmp_path / "games/starting"
    players = folder / "players"
    players.mkdir(parents=True)
    (tmp_path / "eval/monitors/file.attempt_1").mkdir(parents=True)
    cfg = dict(
        seed=8106,
        pilot_seat="player_a",
        opponent="scripted_v1",
        pilot_deck="deck_b",
        opponent_deck="deck_a",
        pilot_play_order="draw",
        starting_player="player_b",
    )
    (folder / "model-controller.json").write_text(json.dumps(cfg))
    for side, deck in (("player_a", "red"), ("player_b", "white")):
        lines = (ENV / "xmage_poc/decks" / (deck + ".txt")).read_text().splitlines()
        (players / (side + ".context.json")).write_text(
            json.dumps(deck_context(lines, side))
        )
    cell = dict(seed=8106, role=3)
    extras = interrupted(tmp_path, set(), {})
    assert extras == [
        dict(**cell, attempts=0, input=0, output=0, unmatched=0, engine_result=0)
    ]
    monkeypatch.setattr(audit, "DATA", tmp_path)
    write_csv(tmp_path / "formatT.csv", [dict(**cell, forfeit=0)])
    write_csv(tmp_path / "formatT_interrupted.csv", extras)
    row = dict(
        **cell,
        kind="prestart",
        phase="formatT",
        states=0,
        actions=0,
        prompts=0,
        unanswered=0,
    )
    audit.reconcile([row], ["formatT"])
    for patch in (
        dict(states=2),
        dict(unanswered=1),
        dict(prompts=1),
        dict(kind="interrupted"),
    ):
        with pytest.raises(AssertionError):
            audit.reconcile([row | patch], ["formatT"])
    with pytest.raises(AssertionError):
        audit.reconcile([], ["formatT"])
    (players / "player_a.jsonl").touch()
    with pytest.raises(AssertionError):
        interrupted(tmp_path, set(), {})


def test_partial_automatic_action_checks_raw_prefix_and_no_pending_reply(
    tmp_path, monkeypatch
):
    import prefix_audit as audit
    from common import write_csv

    view = dict(
        decision=255,
        player="player_a",
        player_id="synthetic",
        actions=[dict(kind="pass")],
        board="a" * 9000,
    )
    encoded = json.dumps(view).encode()
    header = (
        json.dumps(
            dict(decision=255, state_sequence=256, actor="synthetic"),
            separators=(",", ":"),
        ).encode()[:-1]
        + b',"observation":'
    )
    part = (header + encoded)[:8192]
    monkeypatch.setattr(audit, "TORN", sha256(part).hexdigest())
    audit.check_partial(part, encoded, view)
    wrong = dict(view, board="b" * 9000)
    with pytest.raises(AssertionError):
        audit.check_partial(part, json.dumps(wrong).encode(), wrong)
    with pytest.raises(AssertionError):
        audit.check_partial(part[:-1], encoded, view)

    monkeypatch.setattr(audit, "DATA", tmp_path)
    write_csv(tmp_path / "seatBK.csv", [dict(forfeit=0)])
    extra = dict(seed=12006, role=2, unmatched=0, attempts=39, engine_result=0)
    write_csv(tmp_path / "seatBK_interrupted.csv", [extra])
    row = dict(
        phase="seatBK",
        kind="partial_action",
        seed=12006,
        role=2,
        unanswered=0,
        states=256,
        actions=254,
        prompts=39,
    )
    audit.reconcile([row], ["seatBK"])
    for change in [
        dict(actions=255, states=257),
        dict(unanswered=1),
        dict(kind="interrupted", unanswered=1),
        dict(prompts=40),
    ]:
        with pytest.raises(AssertionError):
            audit.reconcile([row | change], ["seatBK"])
