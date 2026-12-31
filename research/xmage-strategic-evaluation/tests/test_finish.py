"""Separate public eligibility from an audited terminal line."""

from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

import finish
import finish_replay as replay
from redirect import SEATS, projection


def move(side=0, spell="Shock"):
    zones = dict(handCount=1, libraryCount=9, battlefield={}, graveyard={})
    ps = [
        dict(**zones, name=p, playerId=p, life=8 if i == side else 2)
        for i, p in enumerate(SEATS)
    ]
    stack = dict(name=spell)
    if spell == finish.PYRO:
        stack = dict(
            name="Ability",
            rules=["it deals 2 damage to target player or planeswalker."],
            sourceCard=dict(name=spell),
        )
    return dict(
        view=dict(turn=7, players=ps, stack={"card": stack}),
        decision=1,
        query_type="PICK_TARGET",
        player=SEATS[side],
        player_id=SEATS[side],
        actions=[
            dict(label=p, kind="target", index=j, value=p) for j, p in enumerate(SEATS)
        ],
    )


@pytest.mark.parametrize("side", [0, 1])
@pytest.mark.parametrize("spell", list(finish.DAMAGE))
def test_requires_single_matching_source_both_players_and_matching_turn(side, spell):
    q = move(side, spell)
    assert finish.question(q, side, (7, spell)) == (spell, 2, 1 - side)
    assert not finish.question(q, side, (6, spell))
    assert not finish.question(q, side, (7, "Pacifism"))
    assert finish.category(q, q["actions"][side], side) == "red"
    assert finish.category(q, q["actions"][1 - side], side) == "white"
    assert finish.category(q, dict(kind="cancel"), side) == "cancel"
    assert not finish.question(dict(q, actions=q["actions"][:1]), side, (7, spell))
    q["view"]["stack"]["extra"] = dict(name="Other")
    assert not finish.question(q, side, (7, spell))


@pytest.mark.parametrize("side", [0, 1])
@pytest.mark.parametrize("other", [False, True])
def test_actual_terminal_damage_and_legal_opponent_responses(
    side, other, monkeypatch, tmp_path
):
    q = move(side)
    steps = [(projection(q, side), side)]
    r = dict(
        decision=1, turn=7, spell="Shock", white_index=1 - side, choice="red", life=2
    )
    messages = [q]
    for n, (who, choices) in enumerate(
        (
            (side, ["mana"]),
            (side, ["pass"]),
            (1 - side, ["pass", "cast"] if other else ["pass"]),
        ),
        2,
    ):
        actions = [dict(kind=c, label=c, index=i) for i, c in enumerate(choices)]
        messages.append(dict(q, player=SEATS[who], actions=actions, decision=n))
    winner = SEATS[side]
    end = dict(
        type="result",
        players=[dict(name=p, won=p == winner) for p in SEATS],
        decisions=4,
    )
    monkeypatch.setattr(
        replay, "verify", lambda path: dict(privacy_passed=True, decisions=4)
    )
    (tmp_path / "internal").mkdir()
    state = deepcopy(q["view"])
    state["players"][1 - side]["life"] = 0
    path = tmp_path / "internal/states.jsonl"
    path.write_text(json.dumps(state) + "\n")

    def result(seq):
        sent = []
        source = iter([dict(type="decision", observation=o) for o in seq] + [end])
        m = SimpleNamespace(
            process=SimpleNamespace(wait=lambda timeout: 0),
            receive=source.__next__,
            send=lambda obs, idx: sent.append(idx),
        )
        return replay.resolve(m, tmp_path, r, side, steps), sent

    v, sent = result(messages)
    assert sent == [1 - side, 0, 0, 0] and v["actions"] == 4
    assert v["status"] == ("voluntary" if other else "forced")
    assert v["audit"] == 1 and v["mana"] == 1
    assert result([dict(q, decision=2)])[0]["status"] == "prefix"
    state["players"][1 - side]["life"] = 1
    path.write_text(json.dumps(state) + "\n")
    assert result(messages)[0]["status"] == "other_result"
    messages[1]["view"] = dict(q["view"], stack={})
    assert result(messages)[0]["status"] == "resolution"


def test_first_only_even_if_cancel_and_recast(tmp_path):
    (tmp_path / "internal").mkdir()
    q = move()
    cast = dict(kind="cast", value="id")
    q["view"]["myHand"] = dict(id=dict(name="Shock"))
    cancel = dict(kind="cancel", index=2, label="cancel")
    q["actions"].append(cancel)
    data = [
        dict(decision=i, observation=dict(q, decision=i), selected=action)
        for i, action in enumerate([cast, cancel, cast, q["actions"][1]], 1)
    ]
    (tmp_path / "internal/decisions.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in data)
    )
    (tmp_path / "model-prompts.jsonl").write_text(
        "".join(
            json.dumps(dict(decision=i, player=SEATS[0])) + "\n" for i in (1, 2, 3, 4)
        )
    )
    observed = finish.scan(tmp_path, 0, True)
    assert observed["in_range"] == observed["offered"] == 2
    assert observed["decision"] == 2 and observed["choice"] == "cancel"


def test_folders_include_late_blocks(monkeypatch, tmp_path):
    """The five larger secondary collections were made in two segments."""
    monkeypatch.setattr(finish, "PRIVATE", tmp_path)
    phase = "direct4k"
    for tag, seed in [(phase, 6001), (phase + "-extra", 6033)]:
        target = tmp_path / tag / "g/internal"
        target.mkdir(parents=True)
        (target / "manifest.json").write_text(
            json.dumps(dict(seed=seed, deck_a=["# Red"], starting_player="player_a"))
        )
    monkeypatch.setattr(finish, "retained_folders", lambda root: [root / "g"])
    assert [k for k, _ in finish.folders(phase)] == [(phase, 6001, 2), (phase, 6033, 2)]
