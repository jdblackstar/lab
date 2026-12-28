from __future__ import annotations

import asyncio
import json
import traceback
import uuid
from collections import Counter
from contextlib import AsyncExitStack
from itertools import product
from pathlib import Path
from typing import Literal

import httpx
import verifiers.v1 as vf
from openai import APIError, AsyncOpenAI
from pydantic import Field, field_validator
from verifiers.v1.dialects.chat import message_to_wire
from verifiers.v1.harnesses.null import NullHarness
from verifiers.v1.runtimes import ProgramResult

from .render import (
    PROMPT_VERSION,
    public_card_rules,
    render_observation,
    system_message,
)
from .transport import (
    ROOT,
    SEATS,
    GameSession,
    PilotSession,
    automatic_answer,
    other_seat,
    resolve_java,
)
from .verify import verify

FACTORS = {
    "seed",
    "pilot_seat",
    "pilot_deck",
    "opponent_deck",
    "pilot_play_order",
    "starting_player",
}


class InvalidAnswerError(ValueError):
    """A reply that does not commit to exactly one integer action."""


def completion_action(messages) -> int:
    text = messages[-1].content
    try:
        text = (text or "").strip()
        if "<answer>" in text or "</answer>" in text:
            if (
                text.count("<answer>") != 1
                or text.count("</answer>") != 1
                or not text.endswith("</answer>")
            ):
                raise ValueError("Expected one final answer block")
            text = text[text.index("<answer>") + len("<answer>") : -len("</answer>")]
            text = text.strip()
        if not text:
            raise ValueError("Expected an answer")
        if text.startswith("```"):
            lines = text.splitlines()
            if (
                len(lines) < 3
                or lines[0] not in {"```", "```json"}
                or lines[-1] != "```"
            ):
                raise ValueError("Expected one complete JSON code fence")
            text = "\n".join(lines[1:-1])
        # Preserve object pairs so duplicate action keys cannot silently win.
        result = json.loads(text, object_pairs_hook=tuple)
        if (
            type(result) is not tuple
            or len(result) != 1
            or result[0][0] != "action"
            or type(result[0][1]) is not int
        ):
            raise ValueError("Expected a single integer action")
        return result[0][1]
    except (TypeError, ValueError, KeyError) as exc:
        raise InvalidAnswerError(
            'End with one <answer>{"action": <offered index>}</answer> block'
        ) from exc


def recording_validity(info) -> float:
    """POC score measures a completed, verified recording, not pilot strength."""
    return float(info.get("recording_audit", {}).get("privacy_passed", False))


def seat_win(info, seat) -> float:
    """A win counts only after a complete game passes the recording audit."""
    if not recording_validity(info):
        return 0.0
    for player in info.get("game_result", {}).get("players", []):
        if player["name"] == seat:
            return float(bool(player["won"]))
    return 0.0


def pilot_win(info) -> float:
    return seat_win(info, info.get("pilot_seat"))


def match_record(info) -> dict:
    """Who played whom and who won, in the form `lab_ratings` reads. `bots` names
    the seats played inside the engine; every other seat is the agent whose trace
    carries that `seat`. `finished` means the game ended and passed the audit. Games
    from one seed block share a `cluster`, since they are paired, not independent."""
    result = info.get("game_result", {})
    finished = bool(recording_validity(info) and result.get("ended"))
    winners = [p["name"] for p in result.get("players", []) if p["won"]]
    other = other_seat(info["pilot_seat"])
    return {
        "eval": "xmage-poc",
        "id": info["recording_path"],
        "bots": {} if info["opponent"] == "self_play" else {other: info["opponent"]},
        "finished": finished,
        "winner": winners[0] if finished and len(winners) == 1 else None,
        "cluster": info["seed"],
    }


class XMageData(vf.TaskData):
    """One game: the seed block plus the pilot's seat, matchup deck, and play/draw."""

    seed: int
    pilot_seat: Literal["player_a", "player_b"]
    pilot_deck: Literal["deck_a", "deck_b"]
    opponent_deck: Literal["deck_a", "deck_b"]
    pilot_play_order: Literal["play", "draw"]
    starting_player: Literal["player_a", "player_b"]


class XMageTask(vf.Task[XMageData]):
    """Scoring lives on the task, not inside `Env.run`: the decorated signals below
    delegate to the module-level helpers, so `defer_scoring()` and judge wiring see
    the same rewards the rollout recorded imperatively before."""

    @vf.reward
    async def seat_win(self, trace: vf.Trace):
        """Each self-play seat's own win, gated on a complete audited recording."""
        info = trace.info
        if info.get("opponent") != "self_play":
            return {}
        return seat_win(info, info["seat"])

    @vf.reward
    async def pilot_win(self, trace: vf.Trace):
        """The pilot's win against an in-engine opponent."""
        info = trace.info
        if info.get("opponent") == "self_play":
            return {}
        return pilot_win(info)

    @vf.reward(weight=0.0)
    async def recording_validity(self, trace: vf.Trace):
        """Whether the recording completed and passed the privacy audit."""
        return recording_validity(trace.info)

    @vf.metric
    async def seat_metrics(self, trace: vf.Trace):
        """Per-seat attempt counters, stashed by `XMageEnv.run` under `seat_metrics`."""
        metrics = trace.info.get("seat_metrics")
        return metrics if isinstance(metrics, dict) else {}

    @vf.stop
    async def match_finished(self, trace: vf.Trace) -> bool:
        """Stop once the recorded match finished; mid-game the trace's info is empty,
        so this stays False until `XMageEnv.run` lands the match at run end."""
        match = trace.info.get("match")
        return bool(match.get("finished")) if isinstance(match, dict) else False

    async def validate(self, runtime: vf.Runtime) -> bool:
        """Model-free gold check: the scoring helpers must agree with hand-built
        ground truth (an audited win scores, an unaudited one does not, an untouched
        rollout earns nothing) and the task names a real seat. No engine needed."""
        audited = {
            "seed": 7,
            "recording_path": "/tmp/gold-recording",
            "pilot_seat": "player_a",
            "opponent": "random",
            "recording_audit": {"privacy_passed": True},
            "game_result": {
                "ended": True,
                "players": [
                    {"name": "player_a", "won": True},
                    {"name": "player_b", "won": False},
                ],
            },
        }
        unaudited = {
            **audited,
            "recording_audit": {"privacy_passed": False},
        }
        untouched = {
            "seed": 7,
            "recording_path": "/tmp/gold-untouched",
            "pilot_seat": "player_a",
            "opponent": "random",
        }
        checks = [
            pilot_win(audited) == 1.0,
            seat_win(audited, "player_a") == 1.0,
            seat_win(audited, "player_b") == 0.0,
            recording_validity(audited) == 1.0,
            pilot_win(unaudited) == 0.0,
            seat_win(unaudited, "player_a") == 0.0,
            recording_validity(unaudited) == 0.0,
            pilot_win(untouched) == 0.0,
            recording_validity(untouched) == 0.0,
            match_record(audited)["finished"] is True,
            match_record(audited)["winner"] == "player_a",
            match_record(audited)["bots"] == {"player_b": "random"},
            match_record(untouched)["finished"] is False,
            match_record(untouched)["winner"] is None,
            self.data.pilot_seat in SEATS,
        ]
        return all(checks)


class XMageConfig(vf.TasksetConfig):
    """Cross seat × matchup deck × play/draw within each seed block.

    num_games is the total row count, not the seed count. With all factors varying,
    use multiples of eight for balance (short prefixes are only behavior smokes).
    Fix any factor independently for ablations. deck_a/deck_b name matchup lists
    (default White/Red), not permanent seat assignments.
    """

    num_games: int = Field(1, ge=1)
    """Total games (rows); seeds advance once per block of crossed factors."""
    seed: int = 7
    """First seed block's engine seed."""
    deck_a: Path | None = None
    """Matchup decklist A (default: bundled White)."""
    deck_b: Path | None = None
    """Matchup decklist B (default: bundled Red)."""
    pilot_seat: Literal["alternate", "player_a", "player_b"] = "alternate"
    pilot_deck: Literal["balanced", "deck_a", "deck_b"] = "balanced"
    pilot_play_order: Literal["balanced", "play", "draw"] = "balanced"

    @field_validator("deck_a", "deck_b")
    @classmethod
    def _decklist_exists(cls, path: Path | None) -> Path | None:
        if path is not None and not path.is_file():
            raise ValueError(f"Decklist does not exist: {path}")
        return path.resolve() if path is not None else None


class XMageTaskset(vf.Taskset[XMageTask, XMageConfig]):
    def load(self):
        config = self.config

        def levels(value, balanced, choices):
            return choices if value == balanced else (value,)

        conditions = list(
            product(
                levels(config.pilot_deck, "balanced", ("deck_a", "deck_b")),
                levels(config.pilot_play_order, "balanced", ("play", "draw")),
                levels(config.pilot_seat, "alternate", SEATS),
            )
        )
        for i in range(config.num_games):
            deck, order, seat = conditions[i % len(conditions)]
            seed = config.seed + i // len(conditions)
            yield XMageTask(
                XMageData(
                    name=f"seed{seed}-{seat}-{deck}-{order}",
                    seed=seed,
                    pilot_seat=seat,
                    pilot_deck=deck,
                    opponent_deck="deck_b" if deck == "deck_a" else "deck_a",
                    pilot_play_order=order,
                    starting_player=seat if order == "play" else other_seat(seat),
                ),
                config.task,
            )

    def decks_for(self, data: XMageData) -> tuple[Path, Path]:
        """Matchup deck identities stay fixed even when their seats change."""
        decks = {
            "deck_a": self.config.deck_a or ROOT / "decks/white.txt",
            "deck_b": self.config.deck_b or ROOT / "decks/red.txt",
        }
        pair = (decks[data.pilot_deck], decks[data.opponent_deck])
        return pair if data.pilot_seat == "player_a" else pair[::-1]


class XMageHarness(NullHarness):
    """The tool-less `null` chat loop, minus its replay and its per-segment program.

    XMage rebuilds each seat's whole prompt per decision, so every model call must be
    exactly the audited prompt in `model-prompts.jsonl`. A game makes hundreds of
    calls, so each runs in-process; it still goes through the rollout's interception
    endpoint, which records the trace.
    """

    async def setup(self, runtime) -> None:
        pass

    async def launch(
        self,
        ctx,
        trace,
        runtime,
        endpoint,
        secret,
        mcp_urls,
        data,
        tool_interception_url=None,
    ) -> ProgramResult:
        if mcp_urls:
            raise ValueError("The xmage-poc harness does not offer tools")
        system, prompt = self.resolve_prompt(data)
        if isinstance(prompt, str):
            messages = [{"role": "user", "content": prompt}]
        else:
            messages = [message_to_wire(message) for message in prompt or []]
        if system:
            messages.insert(0, {"role": "system", "content": system})
        try:
            # Like the null chat program: no read limit; the rollout timeouts bound it.
            async with AsyncOpenAI(
                base_url=endpoint,
                api_key=secret,
                timeout=httpx.Timeout(None, connect=5.0),
            ) as client:
                stream = await client.chat.completions.create(
                    model=ctx.model,
                    messages=messages,
                    stream=True,
                    stream_options={"include_usage": True},
                )
                async for _ in stream:
                    pass
        except APIError:
            # Exit like the chat program would; the rollout reads the cause from
            # the interception record or the stop condition.
            return ProgramResult(exit_code=1, stdout="", stderr=traceback.format_exc())
        return ProgramResult(exit_code=0, stdout="", stderr="")

    async def resume(
        self,
        ctx,
        trace,
        runtime,
        endpoint,
        secret,
        mcp_urls,
        data,
        messages,
        tool_interception_url=None,
    ) -> ProgramResult:
        data = data.model_copy(update={"prompt": list(messages), "system_prompt": None})
        return await self.launch(ctx, trace, runtime, endpoint, secret, mcp_urls, data)


def seat_agent() -> vf.AgentConfig:
    # No harness pin: an unpinned seat runs this package's XMageHarness, and run()
    # refuses any other. Seats are tool-less host chat loops, so stay local.
    return vf.AgentConfig(runtime=vf.SubprocessConfig(), max_turns=4000)


class XMageEnvConfig(vf.EnvConfig):
    """The pilot seat is always played by `pilot`; `rival` plays the other seat only
    under self_play. Every other opponent plays in-engine and measures the pilot's wins.

    Opponents: random, scripted_v1 (alias scripted), or native xmage_mad.
    MAD uses ComputerPlayer7 at fixed skill 4 (depth 4). It is omniscient:
    simulations copy the full game, including the pilot's real hand and exact
    library order. Its 12s wall-clock search budget uses a shared 5-thread pool;
    strength depends on hardware/load and search is not deterministic.
    Pilot observations remain private.

    benchmark recording keeps privacy projections, not restorable checkpoints.
    Text observations remove engine/UI serialization overhead; json is the raw
    ablation. max_turns caps model attempts (including invalid-reply retries) per
    seat, not per game.
    """

    pilot: vf.AgentConfig = seat_agent()
    """Plays the row's pilot seat."""
    rival: vf.AgentConfig = seat_agent()
    """Plays the other seat under self_play; unused otherwise."""
    opponent: Literal["self_play", "random", "scripted", "scripted_v1", "xmage_mad"] = (
        "self_play"
    )
    output_dir: Path = Path("environments/xmage_poc/outputs/games")
    """Each game's recording directory is created under this one."""
    java_bin: str | None = None
    """Java 21 executable (default: XMAGE_JAVA_BIN, then PATH)."""
    history_decisions: int = Field(4, ge=1)
    """Most recent own decisions kept in each seat's prompt."""
    auto_pass_priority: bool = True
    """Submit pass-only priority prompts without a model call."""
    auto_forced: bool = True
    """Submit every other prompt that offers exactly one action without a model call."""
    observation_format: Literal["json", "text"] = "text"
    recording_mode: Literal["full_audit", "benchmark"] = "full_audit"
    max_action_attempts: int = Field(3, ge=1)
    """Replies per decision before the fallback action is submitted."""

    @field_validator("max_action_attempts", mode="before")
    @classmethod
    def _not_a_bool(cls, value):
        # CLI values arrive as strings, so stay lax except for booleans.
        if isinstance(value, bool):
            # Pydantic reports ValueError, not TypeError, as a ValidationError.
            raise ValueError("max_action_attempts must be an integer")  # noqa: TRY004
        return value

    @field_validator("opponent")
    @classmethod
    def _canonical_opponent(cls, opponent: str) -> str:
        return "scripted_v1" if opponent == "scripted" else opponent


def append_jsonl(path: Path, record: dict) -> None:
    with path.open("a") as log:
        log.write(json.dumps(record) + "\n")


class SeatPrompt:
    """One seat's private prompt state, rebuilt in full for every inference.

    Each decision opens one *block*: the rendered observation, then each model reply
    and, after every rejected reply, a JSON *correction*. `messages()` is the system
    message (this seat's deck and, for text, the glossary of every public card rule
    shown to it) followed by the newest `history_decisions` whole blocks, so
    corrections never evict the current observation. Nothing from the other seat
    ever enters a SeatPrompt.
    """

    def __init__(self, deck_context: dict, *, text: bool):
        self.deck_context = deck_context
        self.glossary: dict[str, str] | None = {} if text else None
        self.blocks: list[list] = []

    def show(self, obs: dict, factors: dict) -> None:
        if self.glossary is None:
            rendered = json.dumps(obs)
        else:
            self.glossary.update(public_card_rules(obs))
            rendered = render_observation(obs, **factors)
        self.blocks.append([vf.UserMessage(content=rendered)])

    def messages(self, history_decisions: int) -> list:
        system = system_message(self.deck_context, self.glossary)
        return [
            vf.SystemMessage(content=system),
            *(m for block in self.blocks[-history_decisions:] for m in block),
        ]


class XMageGame:
    """One game's host-side controller: the engine plays the user of every seat."""

    def __init__(self, config: XMageEnvConfig, data: XMageData, session):
        self.config = config
        self.data = data
        self.session = session
        self.automatic = {"priority": 0, "forced": 0}
        self.stats = {seat: Counter() for seat in SEATS}  # by seat name
        self.seats: dict[str, SeatPrompt] = {}  # by obs["player_id"]
        self.result: dict | None = None  # the engine's final message
        self.audit: dict | None = None  # verify() of the finished recording

    def metrics(self, seat: str) -> dict[str, float]:
        stats = self.stats[seat]
        attempts, invalid = stats["attempts"], stats["invalid"]
        return {
            "model_action_attempts": float(attempts),
            # All rejected model replies, including unparseable replies.
            "invalid_action_count": float(invalid),
            "unparseable_reply_count": float(stats["unparseable"]),
            # Rejected replies / model attempts, including corrective attempts.
            "invalid_action_rate": invalid / attempts if attempts else 0.0,
            "fallback_action_count": float(stats["fallback"]),
        }

    def receive_for_model(self) -> dict:
        """Answer one-option prompts the config automates; return the next message
        that needs a model, or the result."""
        session = self.session
        while True:
            message = session.receive()
            if message["type"] == "result":
                return message
            obs = message["observation"]
            reason = automatic_answer(
                obs,
                auto_pass_priority=self.config.auto_pass_priority,
                auto_forced=self.config.auto_forced,
            )
            if reason is None:
                return message
            # The Java bridge records this prompt and response as usual.
            action = obs["actions"][0]["index"]
            session.send(obs, action)
            self.automatic[reason] += 1
            append_jsonl(
                session.output / f"automatic-{reason}.jsonl",
                {
                    "decision": obs["decision"],
                    "player": obs["player"],
                    "action": action,
                },
            )

    def factors(self, obs: dict) -> dict:
        """Public play/draw factors, rendered into text observations and recorded
        with every prompt."""
        starter = self.data.starting_player
        own = starter in {obs["player"], obs["player_id"]}
        return {
            "pilot_play_order": "play" if own else "draw",
            "starting_player": starter,
        }

    def prompt(self, seat: SeatPrompt, obs: dict) -> list:
        """Exactly the messages for this inference, recorded before it is sent."""
        prompt = seat.messages(self.config.history_decisions)
        record = {
            "decision": obs["decision"],
            "player": obs["player"],
            **self.factors(obs),
            "messages": [{"role": m.role, "content": m.content} for m in prompt],
        }
        append_jsonl(self.session.output / "model-prompts.jsonl", record)
        return prompt

    def reply(self, seat: SeatPrompt, obs: dict, messages, attempt: int) -> bool:
        """Apply one model reply; True once the decision was submitted."""
        stats = self.stats[obs["player"]]
        block = seat.blocks[-1]
        block.extend(messages)
        stats["attempts"] += 1
        try:
            action = completion_action(messages)
        except InvalidAnswerError:
            stats["unparseable"] += 1
            error = "Your reply could not be parsed. Follow the response format in the system message."
        else:
            try:
                self.session.send(obs, action)
                return True
            except ValueError:
                error = "The selected action is not offered for this decision."
        stats["invalid"] += 1
        correction = {
            "error": error,
            "decision": obs["decision"],
            "attempts_remaining": self.config.max_action_attempts - attempt,
            "instruction": "Choose an offered index from the unchanged observation above.",
        }
        exhausted = attempt >= self.config.max_action_attempts
        if exhausted:
            if not obs["actions"]:
                raise InvalidAnswerError(
                    "The decision offers no actions; no fallback action exists"
                )
            # Avoid a fresh shuffle or strategic help from advance_action.
            # Some decisions (targets, mana, etc.) have no pass option.
            action = next(
                (
                    a["index"]
                    for kind in ("pass", "no", "cancel")
                    for a in obs["actions"]
                    if a["kind"] == kind
                ),
                obs["actions"][0]["index"],
            )
            correction["fallback_action"] = action
            correction["instruction"] = (
                "Attempt limit reached; the fallback action was submitted."
            )
            self.session.send(obs, action)
            stats["fallback"] += 1
        block.append(vf.UserMessage(content=json.dumps(correction)))
        return exhausted

    async def play(self, interactions: dict) -> None:
        """Run the game until it ends or a seat's run does (turn cap, model error)."""
        pending = await asyncio.to_thread(self.receive_for_model)
        while pending["type"] != "result":
            obs = pending["observation"]
            interaction = interactions.get(obs["player"])
            if interaction is None:
                raise RuntimeError(f"Engine requested unseated {obs['player']}")
            seat = self.seats.get(obs["player_id"])
            if seat is None:
                seat = self.seats[obs["player_id"]] = SeatPrompt(
                    self.session.deck_contexts[obs["player"]],
                    text=self.config.observation_format == "text",
                )
            seat.show(obs, self.factors(obs))
            attempt = 0
            while True:
                attempt += 1
                prompt = await asyncio.to_thread(self.prompt, seat, obs)
                segment = await interaction.turn(prompt)
                if segment.terminated:
                    return
                if await asyncio.to_thread(
                    self.reply, seat, obs, segment.messages, attempt
                ):
                    break
            pending = await asyncio.to_thread(self.receive_for_model)
        self.result = pending
        try:
            self.audit = await asyncio.to_thread(verify, self.session.output)
        except (AssertionError, OSError, ValueError) as exc:
            raise RuntimeError(f"Recording failed audit: {exc}") from exc


class XMageEnv(vf.Env[XMageEnvConfig]):
    """The engine steps host-side as each seat's user; the Java bridge lives in run()."""

    async def start(self) -> None:
        resolve_java(self.config.java_bin)

    async def setup(self, agents):
        # A rival pinned to its own model is a fixed opponent, so its tokens are
        # never training data. Unpinned self-play is the policy in both seats.
        if self.config.rival.model is not None:
            agents.rival.trainable = False

    async def run(self, task, agents):
        config = self.config
        data = task.data
        seats = {data.pilot_seat: agents.pilot}
        if config.opponent == "self_play":
            seats[other_seat(data.pilot_seat)] = agents.rival
        for agent in seats.values():
            if not isinstance(agent.harness, XMageHarness):
                raise TypeError(
                    "XMage seats need the xmage-poc harness: it sends each audited "
                    "prompt verbatim instead of appending to the conversation"
                )
        java = resolve_java(config.java_bin)
        path = config.output_dir.resolve() / uuid.uuid4().hex
        controller = {
            **data.model_dump(include=FACTORS),
            "opponent": config.opponent,
            "auto_pass_priority": config.auto_pass_priority,
            "auto_forced": config.auto_forced,
            "observation_format": config.observation_format,
            "prompt_version": PROMPT_VERSION,
            "history_decisions": config.history_decisions,
            "max_action_attempts": config.max_action_attempts,
            "invalid_action_fallback": "pass_no_cancel_else_first",
        }
        session = None
        pilot_only = {"pilot_seat": data.pilot_seat, "opponent": config.opponent}
        try:
            async with AsyncExitStack() as stack:
                interactions = {
                    seat: await stack.enter_async_context(agent.interaction(task))
                    for seat, agent in seats.items()
                }
                session = await asyncio.to_thread(
                    GameSession if config.opponent == "self_play" else PilotSession,
                    path,
                    data.seed,
                    java,
                    *self.taskset.decks_for(data),
                    starting_player=data.starting_player,
                    recording_mode=config.recording_mode,
                    **({} if config.opponent == "self_play" else pilot_only),
                )
                await asyncio.to_thread(
                    (path / "model-controller.json").write_text,
                    json.dumps(controller, indent=2) + "\n",
                )
                game = XMageGame(config, data, session)
                await game.play(interactions)
                traces = {seat: i.trace for seat, i in interactions.items()}
                info = {
                    "seed": data.seed,
                    "pilot_seat": data.pilot_seat,
                    "opponent": config.opponent,
                    "recording_path": str(path),
                    "auto_passed_priority": game.automatic["priority"],
                    "auto_forced_decisions": game.automatic["forced"],
                }
                if game.result is not None:
                    info["game_result"] = game.result
                    info["recording_audit"] = game.audit
                info["match"] = match_record(info)
                for seat, trace in traces.items():
                    trace.info.update(seat=seat, **info)
                    # Task scoring is decorated on XMageTask; the per-seat counters
                    # the seat_metrics metric reads ride along in the trace's info.
                    trace.info["seat_metrics"] = game.metrics(seat)
        finally:
            if session is not None:
                await asyncio.to_thread(session.close)
