"""Only player observations cross the subprocess protocol; internal files stay private."""

from __future__ import annotations

import argparse
import functools
import json
import os
import random
import re
import selectors
import shutil
import subprocess
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SEATS = ("player_a", "player_b")

# First release with every published Java security fix (as of the November 2026
# update, CVE-2026-114938 "Java4Shell") in each supported line. Raise these after each
# Java security release. Lines below 21 and unsupported ones in between are refused;
# lines newer than the last listed one are accepted.
PATCHED_JAVA = {21: (21, 0, 13, 1), 25: (25, 0, 5, 1), 27: (27, 0, 1, 1)}


def other_seat(seat: str) -> str:
    return "player_b" if seat == "player_a" else "player_a"


def deck_context(lines: list[str], player: str) -> dict:
    """A seat's registered decklist: names and counts, never IDs or library order."""
    counts = Counter()
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        count, name = line.split(maxsplit=1)
        if not count.isdecimal() or int(count) < 1:
            raise ValueError(f"Invalid deck count: {count}")
        counts[name.strip()] += int(count)
    total = sum(counts.values())
    if total != 60:
        raise ValueError(f"Fixture must contain 60 cards; got {total}")
    decklist = [{"name": name, "count": n} for name, n in sorted(counts.items())]
    return {"player": player, "deck_size": total, "decklist": decklist}


@functools.cache
def check_java_version(java: str) -> None:
    try:
        result = subprocess.run(
            [java, "-version"], check=True, capture_output=True, text=True, timeout=30
        )
        reported = re.search(r'version "([^"]+)"', result.stderr).group(1)
    except (
        OSError,
        subprocess.TimeoutExpired,
        subprocess.CalledProcessError,
        AttributeError,
    ) as exc:
        raise RuntimeError(f"Could not read the version of Java at {java}") from exc
    version = tuple(int(part) for part in re.split(r"[-+_]", reported)[0].split("."))
    floor = PATCHED_JAVA.get(version[0])
    if version[0] <= max(PATCHED_JAVA) and (floor is None or version < floor):
        lines = ", ".join(".".join(map(str, v)) for v in PATCHED_JAVA.values())
        raise RuntimeError(
            f"Java {reported} at {java} has known security vulnerabilities; "
            f"install a patched release ({lines} or newer in its line)"
        )


def resolve_java(java_bin: str | None = None) -> str:
    java = java_bin or os.environ.get("XMAGE_JAVA_BIN") or shutil.which("java")
    if not java or not (ROOT / "runtime/xmage-poc.jar").is_file():
        raise RuntimeError(
            "XMage runtime missing: reinstall with `prime env install xmage-poc` to download "
            "the pinned JAR (or build it with scripts/build_xmage_poc.py), and provide "
            "Java 21 (XMAGE_JAVA_BIN or PATH)"
        )
    check_java_version(java)
    return java


class GameSession:
    def __init__(
        self,
        output: Path,
        seed: int = 7,
        java_bin: str | None = None,
        deck_a: Path | None = None,
        deck_b: Path | None = None,
        recording_mode: str = "full_audit",
        starting_player: str = "player_a",
        engine_ai_seat: str | None = None,
    ):
        if recording_mode not in {"full_audit", "benchmark"}:
            raise ValueError("recording_mode must be full_audit or benchmark")
        if starting_player not in SEATS:
            raise ValueError("starting_player must be player_a or player_b")
        if engine_ai_seat not in {None, *SEATS}:
            raise ValueError("engine_ai_seat must be player_a, player_b, or None")
        self.output = output.resolve()
        if self.output.exists():
            raise RuntimeError(f"output dir already exists: {self.output}")
        java = resolve_java(java_bin)
        deck_paths = [
            (deck_a or ROOT / "decks/white.txt").resolve(),
            (deck_b or ROOT / "decks/red.txt").resolve(),
        ]
        self.deck_contexts = {
            player: deck_context(path.read_text().splitlines(), player)
            for player, path in zip(SEATS, deck_paths, strict=True)
        }
        self.output.mkdir(parents=True)
        if (ROOT / "runtime/build.json").is_file():
            shutil.copyfile(
                ROOT / "runtime/build.json", self.output / "runtime-build.json"
            )
        # Capture the registered lists before the engine starts and shuffles.
        (self.output / "players").mkdir()
        for player, context in self.deck_contexts.items():
            (self.output / "players" / f"{player}.context.json").write_text(
                json.dumps(context, indent=2) + "\n"
            )
        self.stderr = (self.output / "engine.stderr.log").open("w")
        self.process = subprocess.Popen(
            [
                java,
                "-Djava.awt.headless=true",
                "-jar",
                str(ROOT / "runtime/xmage-poc.jar"),
                str(self.output),
                str(seed),
                *map(str, deck_paths),
                f"--recording-mode={recording_mode}",
                f"--starting-player={starting_player}",
                f"--engine-ai-seat={engine_ai_seat or 'none'}",
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self.stderr,
            text=True,
            bufsize=1,
            cwd=self.output,
        )
        self.selector = selectors.DefaultSelector()
        self.selector.register(self.process.stdout, selectors.EVENT_READ)

    def receive(self, timeout: float = 60) -> dict:
        if not self.selector.select(timeout):
            raise TimeoutError(
                "XMage did not produce a decision; see engine.stderr.log"
            )
        line = self.process.stdout.readline()
        if not line:
            raise RuntimeError(
                f"XMage exited with code {self.process.poll()}; see {self.output / 'engine.stderr.log'}"
            )
        value = json.loads(line)
        if value["type"] == "result" and (
            not value["ended"] or value["errors"] or value["technical_failure"]
        ):
            raise RuntimeError(f"Invalid game result: {value}")
        return value

    def send(self, observation: dict, action: int) -> None:
        if type(action) is not int or not 0 <= action < len(observation["actions"]):
            raise ValueError("Action must be an index in this observation's actions")
        try:
            self.process.stdin.write(
                json.dumps({"decision": observation["decision"], "action": action})
                + "\n"
            )
            self.process.stdin.flush()
        except OSError as exc:
            # The engine already exited (receive() raises RuntimeError on EOF); a
            # broken pipe must surface the same way so environment.py's ValueError
            # retry contract keeps holding instead of an unrelated OSError escaping.
            raise RuntimeError("engine closed the pipe") from exc

    def close(self) -> None:
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
        self.selector.close()
        self.process.stdin.close()
        self.process.stdout.close()
        self.stderr.close()


def automatic_answer(
    observation: dict, *, auto_pass_priority: bool, auto_forced: bool
) -> str | None:
    """Why the host answers this prompt without a model ("priority" or "forced"),
    or None when a model must decide. Pass-only priority is its own setting."""
    actions = observation["actions"]
    if len(actions) != 1:
        return None
    if (
        observation["query_type"] == "SELECT"
        and observation["message"]
        in {"Play spells and abilities", "Play instants and activated abilities"}
        and actions[0]["kind"] == "pass"
    ):
        return "priority" if auto_pass_priority else None
    return "forced" if auto_forced else None


def advance_action(observation: dict) -> int:
    """Simple local controller that uses ONLY the delivered observation."""
    actions = observation["actions"]
    for kind in ("no", "attack", "block", "land", "cast", "mana"):
        found = next((a for a in actions if a["kind"] == kind), None)
        if found is not None:
            return found["index"]
    # Prefer the other player as a burn target, using public player identifiers.
    opponent_ids = {
        p["playerId"]
        for p in observation["view"]["players"]
        if p["playerId"] != observation["player_id"]
    }
    for kind, values in (("target", opponent_ids), ("pass", None)):
        for action in actions:
            if action["kind"] == kind and (values is None or action["value"] in values):
                return action["index"]
    return actions[0]["index"]


class PilotSession:
    """Expose one seat, with a local observation-only policy or engine-native AI."""

    def __init__(
        self,
        output: Path,
        seed: int = 7,
        java_bin: str | None = None,
        deck_a: Path | None = None,
        deck_b: Path | None = None,
        pilot_seat: str = "player_a",
        auto_forced: bool = False,
        opponent: str = "scripted_v1",
        recording_mode: str = "full_audit",
        starting_player: str = "player_a",
    ):
        if pilot_seat not in SEATS:
            raise ValueError("pilot_seat must be player_a or player_b")
        if opponent == "scripted":
            opponent = "scripted_v1"
        if opponent not in {"random", "scripted_v1", "xmage_mad"}:
            raise ValueError("opponent must be random, scripted_v1, or xmage_mad")
        self.game = GameSession(
            output,
            seed,
            java_bin,
            deck_a,
            deck_b,
            recording_mode=recording_mode,
            starting_player=starting_player,
            engine_ai_seat=other_seat(pilot_seat) if opponent == "xmage_mad" else None,
        )
        self.output = self.game.output
        self.deck_contexts = self.game.deck_contexts
        self.pilot_seat = pilot_seat
        self.auto_forced = auto_forced
        self.opponent = opponent
        self.random = random.Random(seed)
        self.opponent_decisions = 0
        self.forced_pilot_decisions = 0
        controllers = {
            "pilot_seat": pilot_seat,
            "opponent": opponent,
            "auto_forced": auto_forced,
        }
        (self.output / "controllers.json").write_text(
            json.dumps(controllers, indent=2) + "\n"
        )

    def receive(self, timeout: float = 60) -> dict:
        while True:
            message = self.game.receive(timeout)
            if message["type"] == "result":
                message["pilot_seat"] = self.pilot_seat
                message["opponent_decisions"] = self.opponent_decisions
                message["forced_pilot_decisions"] = self.forced_pilot_decisions
                return message
            observation = message["observation"]
            if observation["player"] != self.pilot_seat:
                if self.opponent == "xmage_mad":
                    raise RuntimeError(
                        "Engine AI unexpectedly requested a controller action"
                    )
                self.game.send(
                    observation, policy_action(observation, self.opponent, self.random)
                )
                self.opponent_decisions += 1
            elif self.auto_forced and len(observation["actions"]) == 1:
                # Only the standalone CLI opts in here. XMageGame handles its own
                # priority passes and forced actions with separate settings.
                self.game.send(observation, 0)
                self.forced_pilot_decisions += 1
            else:
                return message

    def send(self, observation: dict, action: int) -> None:
        if observation["player"] != self.pilot_seat:
            raise ValueError("Observation belongs to the other seat")
        self.game.send(observation, action)

    def close(self) -> None:
        self.game.close()


def policy_action(observation: dict, policy: str, rng: random.Random) -> int:
    if policy == "random":
        return rng.choice(observation["actions"])["index"]
    return advance_action(observation)


def summary(observation: dict) -> dict:
    """What `--interactive` prints for a decision."""
    view = observation["view"]

    def names(cards):
        return {cid: c["name"] for cid, c in cards.items()}

    return {
        "decision": observation["decision"],
        "player": observation["player"],
        "turn": view["turn"],
        "step": view.get("step"),
        "hand": [c["name"] for c in view["myHand"].values()],
        "players": [
            {
                "name": p["name"],
                "life": p["life"],
                "hand_count": p["handCount"],
                "library_count": p["libraryCount"],
                "battlefield": [
                    {
                        "name": c["name"],
                        "power": c.get("power"),
                        "toughness": c.get("toughness"),
                        "tapped": c.get("tapped"),
                        "id": cid,
                    }
                    for cid, c in p["battlefield"].items()
                ],
            }
            for p in view["players"]
        ],
        "query": observation["message"],
        "actions": observation["actions"],
        "stack": [{"name": c["name"], "id": cid} for cid, c in view["stack"].items()],
        "combat": [
            {
                "attackers": names(group["attackers"]),
                "blockers": names(group["blockers"]),
                "defender": group.get("defenderName"),
                "blocked": group["isBlocked"],
            }
            for group in view["combat"]
        ],
    }


def run(
    output: Path,
    seed: int = 7,
    interactive: bool = False,
    java_bin: str | None = None,
    deck_a: Path | None = None,
    deck_b: Path | None = None,
    pilot_seat: str | None = None,
    auto_forced: bool = False,
    opponent: str = "scripted_v1",
    pilot_policy: str = "scripted_v1",
    recording_mode: str = "full_audit",
    starting_player: str = "player_a",
) -> dict:
    if pilot_policy not in {"scripted_v1", "random"}:
        raise ValueError("pilot_policy must be scripted_v1 or random")
    if not pilot_seat and opponent != "scripted_v1":
        raise ValueError("Choose pilot_seat to select an opponent")
    options = {"recording_mode": recording_mode, "starting_player": starting_player}
    if pilot_seat:
        options.update(
            pilot_seat=pilot_seat, auto_forced=auto_forced, opponent=opponent
        )
    session = (PilotSession if pilot_seat else GameSession)(
        output, seed, java_bin, deck_a, deck_b, **options
    )
    rng = random.Random(seed)
    try:
        if interactive:
            for player in [pilot_seat] if pilot_seat else SEATS:
                context = {"type": "deck_context", **session.deck_contexts[player]}
                print(json.dumps(context, indent=2), flush=True)
        while True:
            message = session.receive()
            if message["type"] == "result":
                return message
            observation = message["observation"]
            action = policy_action(observation, pilot_policy, rng)
            if interactive:
                print(json.dumps(summary(observation), indent=2), flush=True)
                answer = input(
                    f"Action [suggested {action}; 'auto' to finish]: "
                ).strip()
                if answer == "auto":
                    interactive = False
                elif answer:
                    action = int(answer)
            session.send(observation, action)
    finally:
        session.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--interactive", action="store_true")
    parser.add_argument("--java-bin")
    parser.add_argument("--deck-a", type=Path)
    parser.add_argument("--deck-b", type=Path)
    parser.add_argument(
        "--recording-mode",
        choices=["full_audit", "benchmark"],
        default="full_audit",
        help="benchmark audits every decision projection but omits restorable checkpoints",
    )
    parser.add_argument("--starting-player", choices=SEATS, default="player_a")
    parser.add_argument(
        "--pilot-seat",
        choices=SEATS,
        help="Control one seat against the selected opponent",
    )
    parser.add_argument(
        "--opponent",
        choices=["random", "scripted_v1", "scripted", "xmage_mad"],
        default="scripted_v1",
    )
    parser.add_argument(
        "--pilot-policy",
        choices=["scripted_v1", "random"],
        default="scripted_v1",
        help="Local pilot policy for opponent ladder checks (overridden by interactive input)",
    )
    parser.add_argument(
        "--auto-forced",
        action="store_true",
        help="Automatically take single-option pilot choices in single-seat mode",
    )
    args = parser.parse_args()
    print(json.dumps(run(**vars(args)), indent=2))


if __name__ == "__main__":
    main()
