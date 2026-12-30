"""Audit the actual controller inputs against the paired omniscient records."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from .render import (
    PROMPT_VERSION,
    UUID,
    public_card_rules,
    render_observation,
    system_message,
)
from .transport import automatic_answer, deck_context

# Corrections are fixed controller strings; nothing from the game state but
# the decision number and an offered fallback index may appear in them.
OLD_PROMPT_BLESSING = (
    "If you omit reasoning, a bare JSON object or a single JSON code fence is also valid."
)

CORRECTION_TEXT = {
    "error": {
        "Your reply could not be parsed. Follow the response format in the system message.",
        "The selected action is not offered for this decision.",
    },
    "instruction": {
        "Choose an offered index from the unchanged observation above.",
        "Attempt limit reached; the fallback action was submitted.",
    },
}


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def read_lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def strings(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)
    elif isinstance(value, str):
        yield value


def audit_observation(obs: dict, state: dict) -> None:
    actor = obs["player_id"]
    players = {p["id"]: p for p in state["players"]}
    view = obs["view"]
    require(
        {p["playerId"] for p in view["players"]} == set(players),
        "Public player roster differs from the engine's players",
    )
    require(
        set(view["myHand"]) == {c["id"] for c in players[actor]["hand"]},
        "Own hand does not match engine",
    )
    for public in view["players"]:
        internal = players[public["playerId"]]
        require(
            public["handCount"] == len(internal["hand"]),
            "Public hand count differs from the engine's hand size",
        )
        require(
            public["libraryCount"] == len(internal["library"]),
            "Public library count differs from the engine's library size",
        )
        require(
            public["life"] == internal["life"],
            "Public life total differs from the engine's life total",
        )
        require(not public["sideboard"], "Unexpected deck/sideboard disclosure")
        require(
            public.get("topCard") is None,
            "Library top card disclosed; these fixtures never reveal library tops",
        )
    hidden = {c["id"] for p in players.values() for c in p["library"]}
    hidden |= {c["id"] for p in players.values() if p["id"] != actor for c in p["hand"]}
    payload = json.dumps(obs)
    require(
        not any(card_id in payload for card_id in hidden),
        "Hidden card identifiers leaked into controller input",
    )
    require(
        not {"library", "deck_a", "deck_b", "checkpoint", "sha256"} & set(strings(obs)),
        "Internal recording leaked",
    )
    require(
        not view["opponentHands"] and not view["watchedHands"],
        "Opponent or watched hands disclosed in controller input",
    )


def check_correction(fix: dict, shown: list[int], by_decision: dict) -> None:
    """A correction is a fixed notice about the observation just shown."""
    require(shown, "Correction precedes any observation in the prompt")
    offered = {a["index"] for a in by_decision[shown[-1]]["observation"]["actions"]}
    require(
        fix["decision"] == shown[-1],
        "Correction names a decision other than the preceding observation's",
    )
    require(
        set(fix) - {"fallback_action"}
        == {"error", "decision", "attempts_remaining", "instruction"},
        "Correction fields differ from the fixed correction schema",
    )
    require(
        all(fix[k] in v for k, v in CORRECTION_TEXT.items()),
        "Correction text is not a fixed controller notice",
    )
    require(
        type(fix["attempts_remaining"]) is int,
        "Correction attempts_remaining is not an integer",
    )
    fallback = fix.get("fallback_action")
    if fallback is None:
        require(
            fix["attempts_remaining"] > 0,
            "Exhausted correction must name its fallback_action",
        )
        require(offered, "Correction without fallback_action needs offered actions")
    else:
        require(
            fallback in offered,
            "Correction fallback action is not offered by the preceding observation",
        )


def check_prompt_history(
    messages: list[dict], window: list[int], rendered: dict, by_decision: dict
) -> None:
    """User messages are the rendered observations of `window`, in order, each
    optionally followed by corrections; assistant messages are model replies."""
    shown = []
    for message in messages[1:]:
        role, content = message["role"], message["content"]
        if role == "assistant":
            # None is a reply with no text, such as a provider refusal.
            require(
                content is None or isinstance(content, str),
                "Invalid model history reply",
            )
            continue
        require(role == "user", "Unexpected prompt message role")
        try:
            fix = json.loads(content)
        except ValueError:
            fix = None
        if isinstance(fix, dict) and "error" in fix:
            check_correction(fix, shown, by_decision)
            continue
        require(
            len(shown) < len(window) and content == rendered[window[len(shown)]][1],
            "Rendered model prompt differs from audited observation/history",
        )
        shown.append(window[len(shown)])
    require(
        shown == window,
        "Model prompt history differs from its seat's recent decisions",
    )
    require(
        messages[-1]["role"] == "user",
        "Model prompt does not end with an observation or correction",
    )


def audit_model_prompts(output: Path, decisions: list[dict], controller: dict) -> int:
    """Reconstruct every inference input (retries included) from audited seat
    observations. Public play/draw metadata is the only extra input; it is
    restricted to the player roster and play/draw enum."""
    version = controller.get("prompt_version")
    if version is not None and version != PROMPT_VERSION:
        require(
            False,
            f"Recording was made with prompt version {version!r}; current is "
            f"{PROMPT_VERSION!r}: re-record it",
        )
    expected = [
        d
        for d in decisions
        if (
            controller["opponent"] == "self_play"
            or d["observation"]["player"] == controller["pilot_seat"]
        )
        and automatic_answer(
            d["observation"],
            auto_pass_priority=controller["auto_pass_priority"],
            # Recordings from before the setting sent every forced prompt to the model.
            auto_forced=controller.get("auto_forced", False),
        )
        is None
    ]
    prompts = read_lines(output / "model-prompts.jsonl")
    # Each model decision has one run of prompts (retries repeat it), in order.
    covered = [
        p["decision"]
        for i, p in enumerate(prompts)
        if i == 0 or p["decision"] != prompts[i - 1]["decision"]
    ]
    require(
        covered == [d["decision"] for d in expected],
        "Model prompt coverage differs from model decisions",
    )
    by_decision = {d["decision"]: d for d in expected}
    seats: dict[str, tuple[list[int], dict]] = {}  # shown decisions, glossary
    # (system prompt, user message) per decision, rendered at its first prompt.
    rendered: dict[int, tuple[str, str]] = {}
    for prompt in prompts:
        obs = by_decision[prompt["decision"]]["observation"]
        require(prompt["player"] == obs["player"], "Prompt sent to the wrong seat")
        order, starter = prompt["pilot_play_order"], prompt["starting_player"]
        roster = {p["playerId"]: p["name"] for p in obs["view"]["players"]}
        require(order in {None, "play", "draw"}, "Invalid public play/draw factor")
        require(
            starter is None or starter in {*roster, *roster.values()},
            "Invalid public starting player",
        )
        if starter is not None and order is not None:
            own = starter in {obs["player"], obs["player_id"]}
            require(
                order == ("play" if own else "draw"), "Inconsistent play/draw factors"
            )
        shown, glossary = seats.setdefault(obs["player_id"], ([], {}))
        if not shown or shown[-1] != obs["decision"]:
            shown.append(obs["decision"])
            text = controller["observation_format"] == "text"
            if text:
                glossary.update(public_card_rules(obs))
                user = render_observation(
                    obs, pilot_play_order=order, starting_player=starter
                )
            else:
                require(
                    controller["observation_format"] == "json",
                    "Unknown observation format",
                )
                user = json.dumps(obs)
            context = (output / "players" / f"{obs['player']}.context.json").read_text()
            system = system_message(json.loads(context), glossary if text else None)
            rendered[obs["decision"]] = system, user
        messages = prompt["messages"]
        if (
            messages[0].get("content") != rendered[obs["decision"]][0]
            and OLD_PROMPT_BLESSING in (messages[0].get("content") or "")
        ):
            require(
                False,
                "Recording predates the current prompt; re-record it instead of replaying",
            )
        require(
            messages[0] == {"role": "system", "content": rendered[obs["decision"]][0]},
            "Rendered system prompt differs from audited seat context",
        )
        window = shown[-controller["history_decisions"] :]
        check_prompt_history(messages, window, rendered, by_decision)
    return len(prompts)


def check_state_snapshot(output: Path, state: dict, mode: str) -> None:
    if mode == "full_audit":
        checkpoint = output / "internal" / state["checkpoint"]
        require(
            hashlib.sha256(checkpoint.read_bytes()).hexdigest() == state["sha256"],
            "Checkpoint corrupt: SHA-256 differs from its state record",
        )
    else:
        require(
            "checkpoint" not in state and "sha256" not in state,
            "Benchmark projections must not claim engine checkpoints",
        )
        require(
            state["reason"] in {"start", "decision", "end"},
            "Unexpected benchmark projection reason",
        )
    require(len(state["players"]) == 2, "State snapshot does not have two players")
    ids = [
        c["id"]
        for p in state["players"]
        for zone in ("hand", "library", "graveyard", "sideboard")
        for c in p[zone]
    ]
    ids += [c["id"] for c in state["battlefield"]]
    # Spell stack IDs differ from the underlying card IDs. Complete card
    # conservation is checked at decision boundaries with an empty stack.
    require(len(ids) == len(set(ids)), "A card occurs in multiple zones")


def exiled_count(state: dict) -> int:
    """Exiled objects: card UUIDs when the bridge lists them, else its count line."""
    text = state.get("exile") or ""
    ids = UUID.findall(text)
    if ids:
        return len(ids)
    match = re.match(r"Cards:\s*(\d+)", text)
    return int(match.group(1)) if match else 0


def decklist_total(manifest: dict) -> int:
    """Cards the two registered decks put in play, or 120 for legacy recordings."""
    total = 0
    for seat, key in (("player_a", "deck_a"), ("player_b", "deck_b")):
        lines = manifest.get(key)
        if lines is None:
            return 120
        try:
            total += deck_context(lines, seat)["deck_size"]
        except ValueError:
            return 120
    return total or 120


def check_decision(decision: dict, state: dict, expected_total: int = 120) -> None:
    """A decision is recorded against its own decision checkpoint."""
    obs, actor = decision["observation"], decision["actor"]
    require(
        obs["player_id"] == actor,
        "Observation player differs from the decision's actor",
    )
    require(
        state["reason"] == "decision" and state["event"]["actor"] == actor,
        "Decision checkpoint actor differs",
    )
    require(
        obs["decision"]
        == decision["decision"]
        == decision["response"]["decision"]
        == state["event"]["decision"],
        "Decision identifiers differ",
    )
    audit_observation(obs, state)
    index = decision["response"]["action"]
    require(
        type(index) is int and 0 <= index < len(obs["actions"]),
        "Invalid recorded action index",
    )
    require(
        decision["selected"] == obs["actions"][index],
        "Recorded selected action differs from the offered action at its index",
    )
    if not state["stack"]:
        players = {p["id"]: p for p in state["players"]}.values()
        total = (
            sum(
                len(p[z])
                for p in players
                for z in ("hand", "library", "graveyard", "sideboard")
            )
            + len(state["battlefield"])
            + exiled_count(state)
        )
        require(
            total == expected_total,
            f"Card conservation failed: {total} != {expected_total}",
        )


def verify(output: Path, *, require_finished: bool = True) -> dict:
    states = read_lines(output / "internal/states.jsonl")
    decisions = read_lines(output / "internal/decisions.jsonl")
    require(states and decisions, "No recorded gameplay")
    manifest = json.loads((output / "internal/manifest.json").read_text())
    mode = manifest.get("recording_mode", "full_audit")
    require(mode in {"full_audit", "benchmark"}, "Unknown recording mode")
    # Older recordings predate static deck contexts; audit them when present.
    for seat, key in (("player_a", "deck_a"), ("player_b", "deck_b")):
        context = output / "players" / f"{seat}.context.json"
        if context.exists():
            require(
                json.loads(context.read_text()) == deck_context(manifest[key], seat),
                "Deck context differs from its seat's registered deck",
            )
    by_sequence = {s["sequence"]: s for s in states}
    require(len(by_sequence) == len(states), "Duplicate state sequence")
    resumed_midgame = "source_decision" in manifest and states[0]["turn"] > 1
    if "starting_player" in manifest and not resumed_midgame:
        # Benchmark recordings omit event snapshots such as BEGIN_TURN; every
        # snapshot in turn 1 with an active player names the starting player.
        first = next((s for s in states if s["turn"] == 1 and s["active_player"]), None)
        require(first is not None or not require_finished, "No turn began")
        if first is not None:
            active = next(
                p["name"] for p in first["players"] if p["id"] == first["active_player"]
            )
            require(
                active == manifest["starting_player"],
                "Starting player differs from the manifest",
            )
    require(
        [s["sequence"] for s in states] == list(range(1, len(states) + 1)),
        "State sequence is not contiguous from 1",
    )
    for state in states:
        check_state_snapshot(output, state, mode)
    require(
        [d["decision"] for d in decisions] == list(range(1, len(decisions) + 1)),
        "Decision sequence has gaps",
    )
    observed = set()
    transcripts = {}
    expected_total = decklist_total(manifest)
    for decision in decisions:
        state = by_sequence[decision["state_sequence"]]
        name = {p["id"]: p["name"] for p in state["players"]}[decision["actor"]]
        observed.add(decision["actor"])
        transcripts.setdefault(name, []).append(decision["observation"])
        check_decision(decision, state, expected_total)
    # Native AI acts inside XMage, without the pipe's prompts or responses. Older
    # manifests imply two bridge seats; never drop the pilot's audit coverage.
    bridge_players = set(manifest.get("bridge_players", manifest["players"]))
    require(bridge_players, "Manifest names no bridge controller seats")
    require(
        bridge_players <= set(manifest["players"]),
        "Bridge controller seats are not all manifest players",
    )
    require(observed == bridge_players, "Every controller seat must receive decisions")
    for name, expected in transcripts.items():
        require(
            read_lines(output / "players" / f"{name}.jsonl") == expected,
            "Player transcript differs from delivered input",
        )
    if require_finished:
        result = json.loads((output / "internal/result.json").read_text())
        require(result["ended"], "Game result is not marked ended")
        require(not result["errors"], "Game result records errors")
        require(
            result["technical_failure"] is None,
            "Game result records a technical failure",
        )
        for key, rows, what in (
            ("decisions", decisions, "decision count differs from recorded decisions"),
            ("snapshots", states, "snapshot count differs from recorded states"),
        ):
            require(result[key] == len(rows), f"Game result {what}")
        require(
            states[-1]["reason"] == "end", "Final state snapshot is not the game end"
        )
        # Land plays and damage are gameplay choices, not integrity invariants: a
        # passive game that ends by decking is valid and must still be scored.
        require(any(s["turn"] > 1 for s in states), "No turns were played")
    audit = {
        "privacy_passed": True,
        "recording_mode": mode,
        "privacy_scope": "all delivered observations/actions vs paired decision projections; fixture-limited",
        "checkpoint_hashes_checked": len(states) if mode == "full_audit" else 0,
        # Python verifies projections/hashes; the separate Java verify command
        # performs restoration and hidden-state counterfactual checks.
        "checkpoint_restoration_checked": False,
        "decisions": len(decisions),
        "snapshots": len(states),
        "players": len(observed),
    }
    controller_path = output / "model-controller.json"
    if controller_path.exists():
        controller = json.loads(controller_path.read_text())
        # Recordings that predate renderer logging have no prompts to audit.
        if "observation_format" in controller:
            audit["model_prompts"] = audit_model_prompts(output, decisions, controller)
            audit["model_prompt_privacy_passed"] = True
    return audit


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    print(json.dumps(verify(parser.parse_args().output), indent=2))
