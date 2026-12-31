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
    choices = []
    observed = finish.scan(tmp_path, 0, True, choices=choices)
    assert choices == [(False, "cancel", True), (False, "white", True)]
    assert observed == finish.scan(tmp_path, 0, True)
    assert observed["in_range"] == observed["offered"] == 2
    assert observed["decision"] == 2 and observed["choice"] == "cancel"


def test_first_in_range_selection_precedes_menu_filter():
    from target_scope import summarize

    summary = list(
        summarize(
            "phase",
            [
                [],
                [(True, "cancel", True), (False, "white", True)],
                [
                    (False, "red", False),
                    (False, "red", False),
                    (True, "white_field", True),
                ],
            ],
        )
    )
    all_rows, players, _, first, players_first, other_first = summary
    assert all_rows["games"] == 3 and all_rows["reached"] == 2
    assert players["red"] == 2 and players["games_red"] == 1
    assert first["reached"] == 2 and first["white"] == 0
    assert players_first["decisions"] == 0
    assert other_first["cancel"] == other_first["white_field"] == 1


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


def effect():
    return dict(
        name="Ability",
        sourceCard={"name": "Monastery Swiftspear"},
        abilityType="TRIGGERED_NONMANA",
        targets=[],
        rules=["Prowess (when you cast a noncreature spell)"],
    )


def test_only_matching_prowess_abilities_are_admitted():
    from finish_triggers import outstanding

    q = move()
    assert outstanding(q, "Shock") == 0
    assert outstanding(q, "Lightning Strike") is None
    for n in range(1, 6):
        q["view"]["stack"] = {
            **{str(i): effect() for i in range(n)},
            "card": {"name": "Shock"},
        }
        assert outstanding(q, "Shock") == (n if n <= 4 else None)
    for key, value in (
        ("name", "Different"),
        ("sourceCard", dict(name="Other")),
        ("targets", ["other"]),
        ("abilityType", "ACTIVATED"),
        ("rules", ["Protection"]),
    ):
        q["view"]["stack"] = {
            "ability": dict(effect(), **{key: value}),
            "card": {"name": "Shock"},
        }
        assert outstanding(q, "Shock") is None
    q["view"]["stack"] = {"card": {"name": "Shock"}, "ability": effect()}
    assert outstanding(q, "Shock") is None


@pytest.mark.parametrize("side", [0, 1])
@pytest.mark.parametrize("n", [1, 2, 4])
def test_extra_passes_are_exact_and_opponent_responses_remain_visible(
    side, n, tmp_path, monkeypatch
):
    q = move(side)
    steps = [(projection(q, side), side)]
    case = dict(
        decision=1, turn=7, spell="Shock", white_index=1 - side, choice="red", life=2
    )
    seq = [q, dict(q, decision=2, actions=[dict(kind="mana", index=0, label="mana")])]
    for depth in reversed(range(n + 1)):
        for actor in [side, 1 - side]:
            obs = deepcopy(q)
            obs.update(
                player=SEATS[actor],
                decision=len(seq) + 1,
                actions=[dict(kind="pass", index=0, label="pass")],
            )
            obs["view"]["stack"] = {
                **{str(i): effect() for i in range(depth)},
                **q["view"]["stack"],
            }
            seq.append(obs)
    win = SEATS[side]
    end = dict(
        type="result",
        decisions=len(seq),
        players=[dict(name=p, won=p == win) for p in SEATS],
    )
    state = deepcopy(q["view"])
    state["players"][1 - side]["life"] = 0
    (tmp_path / "internal").mkdir()
    (tmp_path / "internal/states.jsonl").write_text(json.dumps(state) + "\n")
    monkeypatch.setattr(
        replay, "verify", lambda path: dict(privacy_passed=True, decisions=len(seq))
    )

    def run(extra=True):
        it = iter([dict(type="decision", observation=o) for o in seq] + [end])
        m = SimpleNamespace(
            process=SimpleNamespace(wait=lambda timeout: 0),
            receive=it.__next__,
            send=lambda obs, idx: None,
        )
        return replay.resolve(m, tmp_path, case, side, steps, prowess=extra)

    assert run(False)["status"] == "resolution"
    result = run()
    assert (result["triggers"], result["status"], result["actions"]) == (
        n,
        "forced",
        len(seq),
    )
    seq[3]["actions"].append(dict(kind="cast", index=1, label="cast"))
    assert run()["status"] == "voluntary"
    # The next pair has to see one fewer trigger.
    seq[4]["view"]["stack"] = seq[2]["view"]["stack"]
    assert run()["status"] == "resolution"
