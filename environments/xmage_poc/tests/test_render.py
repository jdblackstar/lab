import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from xmage_poc.environment import XMageEnvConfig
from xmage_poc.render import glossary_text, public_card_rules, render_observation
from xmage_poc.verify import audit_model_prompts

A = "aaaaaaaa-0000-0000-0000-000000000001"
B = "bbbbbbbb-0000-0000-0000-000000000002"
C = "12345678-1000-0000-0000-000000000001"
D = "12345678-2000-0000-0000-000000000002"
E = "eeeeeeee-0000-0000-0000-000000000003"
F = "ffffffff-0000-0000-0000-000000000004"
G = "99999999-0000-0000-0000-000000000005"
H = "88888888-0000-0000-0000-000000000006"
K = "77777777-0000-0000-0000-000000000007"


def observation():
    def card(oid, power, rules):
        return {
            "id": oid,
            "name": "Twin",
            "power": power,
            "toughness": "3",
            "cardTypes": ["CREATURE"],
            "rules": rules,
            "tapped": oid == C,
            "damage": 2 if oid == C else 0,
            "nameController": "player_a",
        }

    one = card(C, "4", ["<i>Flying</i>"])
    two = card(D, "1", ["Vigilance"])
    one.update(
        counters=[{"name": "+1/+1", "count": 2}],
        attachments=[D],
        summoningSickness=True,
    )
    two.update(attachedTo=C)
    players = [
        {
            "playerId": oid,
            "name": name,
            "life": life,
            "handCount": hand,
            "libraryCount": library,
            "manaPool": {"red": 2} if oid == B else {"white": 1},
            "battlefield": {C: one, D: two} if oid == A else {},
            "graveyard": {G: {"id": G, "name": "Dead card"}} if oid == B else {},
            "exile": {F: {"id": F, "name": "Exiled"}} if oid == A else {},
        }
        for oid, name, life, hand, library in [
            (A, "player_a", 12, 3, 47),
            (B, "player_b", 8, 5, 42),
        ]
    ]
    return {
        "decision": 9,
        "player": "player_a",
        "player_id": A,
        "query_type": "SELECT",
        "message": "Select attackers",
        "view": {
            "turn": 6,
            "phase": "COMBAT",
            "step": "DECLARE_ATTACKERS",
            "activePlayerName": "player_b",
            "priorityPlayerName": "player_a",
            "players": players,
            "myHand": {E: {"id": E, "name": "Own secret", "rules": ["Lifelink"]}},
            "exiles": [{F: {"id": F, "name": "Exiled"}}],
            # Engine bookkeeping, shaped as XMage sends it; its count changes per spell.
            "myHelperEmblems": {
                K: {
                    "id": K,
                    "name": "Helper Emblem",
                    "manaValue": 0,
                    "rules": [
                        "Storm counter.",
                        "<br/><hintstart/>",
                        "Spells cast this turn: 2",
                    ],
                }
            },
            "stack": {
                H: {
                    "id": H,
                    "name": "Bolt",
                    "targets": [D, B],
                    "rules": ["Deal 3 damage."],
                }
            },
            "combat": [
                {
                    "attackers": {C: one},
                    "blockers": {D: two},
                    "defenderId": B,
                    "isBlocked": True,
                }
            ],
        },
        "actions": [
            {
                "index": i,
                "kind": "attack",
                "label": "Attack with Twin",
                "response_type": "uuid",
                "value": oid,
            }
            for i, oid in enumerate([C, D])
        ],
    }


def test_render_preserves_asymmetric_game_state_and_distinct_same_name_objects():
    obs = observation()
    original = copy.deepcopy(obs)
    rendered = render_observation(obs, pilot_play_order="draw", starting_player=B)
    for expected in (
        "COMBAT / DECLARE_ATTACKERS",
        "Active: player_b | Priority: player_a",
        "Starting player: player_b",
        "Play/draw: draw",
        "player_a: life=12 hand=3 library=47 mana=[W:1 U:0 B:0 R:0 G:0 C:0]",
        "player_b: life=8 hand=5 library=42 mana=[W:0 U:0 B:0 R:2 G:0 C:0]",
        "Twin #12345678-1; CREATURE; 4/3; tapped; damage=2; summoningSickness",
        "Twin #12345678-2; CREATURE; 1/3; untapped; damage=0",
        "counters=+1/+1:2",
        "attachments=Twin #12345678-2",
        "attachedTo=Twin #12345678-1",
        "targets=Twin #12345678-2, player_b",
        "attackers=Twin #12345678-1 -> player_b blockers=Twin #12345678-2 blocked=True",
        "0: attack | Attack with Twin [Twin #12345678-1]",
        "1: attack | Attack with Twin [Twin #12345678-2]",
        "Own secret #eeeeeeee",
        "Exiled #ffffffff",
        "Exile group 1: Exiled #ffffffff",
        "Dead card #99999999",
    ):
        assert expected in rendered
    assert "Flying" not in rendered
    glossary = glossary_text(public_card_rules(obs))
    assert "Twin: Flying" in glossary and "Twin: Vigilance" in glossary
    assert "Deal 3 damage." in glossary
    for text in (rendered, glossary):
        assert (
            "Helper" not in text
            and "Spells cast" not in text
            and "#77777777" not in text
        )
    assert obs == original
    assert rendered == render_observation(
        copy.deepcopy(obs), pilot_play_order="draw", starting_player=B
    )
    assert "Play/draw: unknown" in render_observation(obs)
    assert "Play/draw: play" in render_observation(obs, starting_player=A)


def test_system_glossary_survives_history_trimming_and_actual_prompt_audit(play):
    contexts = {
        name: {"player": name, "deck_size": 60, "decklist": []}
        for name in ("player_a", "player_b")
    }
    first = observation()
    other = copy.deepcopy(first)
    other.update(decision=10, player="player_b", player_id=B)
    other["view"]["myHand"] = {
        E: {"id": E, "name": "Other seat secret", "rules": ["Deathtouch"]}
    }
    last = copy.deepcopy(first)
    last["decision"] = 11
    last["view"]["myHand"] = {}
    observations = [first, other, last]

    class Session:
        def __init__(self, output, *args, **kwargs):
            self.output = output
            self.deck_contexts = contexts
            (output / "players").mkdir(parents=True)
            for name, context in contexts.items():
                (output / "players" / f"{name}.context.json").write_text(
                    json.dumps(context)
                )
            self.pending = iter(
                [{"type": "decision", "observation": obs} for obs in observations]
                + [{"type": "result", "winner": "player_a", "players": []}]
            )

        def receive(self):
            return next(self.pending)

        def send(self, observation, action):
            pass

        def close(self):
            pass

    prompts = iter(observations)
    calls = []

    def reply(prompt):
        calls.append(prompt)
        if len(calls) == 1:
            # A reply with no text, as a provider refusal returns; it is retried.
            return None
        obs = next(prompts)
        assert len(prompt) == (4 if len(calls) == 2 else 2)
        assert "Starting player: player_a" in prompt[1]["content"]
        assert ("Play/draw: draw" if obs is other else "Play/draw: play") in prompt[1][
            "content"
        ]
        if obs is last:
            assert "Own secret: Lifelink" in prompt[0]["content"]
            assert "Other seat secret" not in prompt[0]["content"]
            assert "Own secret" not in prompt[-1]["content"]
        return '{"action": 0}'

    episode, _ = play(
        Session,
        reply,
        taskset={"pilot_seat": "player_a", "pilot_play_order": "play"},
        history_decisions=1,
        auto_pass_priority=False,
    )
    assert episode.ok, episode.errors
    assert next(prompts, None) is None
    recording = Path(episode.traces[0].info["recording_path"])
    decisions = [
        {"decision": obs["decision"], "observation": obs, "response": {"action": 0}}
        for obs in observations
    ]
    controller = {
        "opponent": "self_play",
        "auto_pass_priority": False,
        "history_decisions": 1,
        "observation_format": "text",
    }
    assert audit_model_prompts(recording, decisions, controller) == 4
    path = recording / "model-prompts.jsonl"
    saved = path.read_text()
    rows = [json.loads(line) for line in saved.splitlines()]
    for index in (0, 1):  # A glossary leak and a user-message leak both fail.
        changed = copy.deepcopy(rows)
        changed[-1]["messages"][index]["content"] += " opponent-hidden-card"
        path.write_text("\n".join(json.dumps(row) for row in changed))
        with pytest.raises(
            AssertionError, match="Rendered (system|model) prompt differs"
        ):
            audit_model_prompts(recording, decisions, controller)
    path.write_text("\n".join(json.dumps(row) for row in rows[:-1]))
    with pytest.raises(AssertionError, match="coverage"):
        audit_model_prompts(recording, decisions, controller)


def test_format_contract():
    assert XMageEnvConfig().observation_format == "text"
    assert XMageEnvConfig(observation_format="json").observation_format == "json"
    with pytest.raises(ValidationError, match="observation_format"):
        XMageEnvConfig(observation_format="yaml")
