"""Mine recorded games for where a seat started losing, and recreate those states.

For every decision the analyzed seat answered in a ``full_audit`` recording, the
bridge resumes the engine checkpoint and plays every complete candidate action
out many times from the same resampled hidden worlds (common random numbers), so
candidates pair up world by world. That yields, per decision:

* ``v_best`` -- the best candidate's win rate: how strong the position still is
  under the rollout policy, whoever plays it;
* ``regret`` -- the paired score difference between the best candidate and the
  recorded action: how much the seat's own move gave away at that point.

The recorded action is a complete candidate only after the seat's follow-up
choices, so it is rebuilt from the recording: the final attacker set or blocker
assignment from the combat toggles that follow, and for a spell every target
refinement of the cast it chose, of which the most favorable counts. Regret is
thus never larger than what the seat's move can be shown to have given away.

A game the seat lost is then summarized as:

* **blunders** -- decisions where the best candidate beats the recorded action
  significantly: an exact sign test on the playouts whose outcomes differ,
  Bonferroni-corrected for picking the best among the alternatives, then
  confirmed by a second rollout with a fresh seed (``--confirm-seed``), which
  also keeps the earliest of many tested decisions from being noise. The
  earliest blunder is where the seat's own play started losing.
* **point of no return** -- the earliest decision after which even the best
  candidate never clears ``--win-threshold`` again: the position itself is lost
  from there, no matter the move.

Every blunder and the point of no return become *position tasks* in the format
``xmage_poc.positions`` writes (board, candidates with rollout win rates, and an
``answer`` only when the best clears the paired margin), plus the recorded action
and its regret. Resume the engine at that decision (``PocMain continue``) to play
on from exactly that state. Regret is relative to the rollout policy (greedy by
default): a filter for what to train on, not ground truth.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import math
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import NormalDist

from .environment import resolve_java
from .positions import SCORE, label, question, resumable
from .transport import ROOT

UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def seat_lost(recording: Path, seat: str) -> bool | None:
    result = json.loads((recording / "internal/result.json").read_text())
    for player in result.get("players", []):
        if player["name"] == seat:
            return bool(player["lost"]) and not bool(player["won"])
    return None


def model_decisions(recording: Path, seat: str) -> set[int] | None:
    """Decisions the environment sent to a model for this seat, when recorded."""
    path = recording / "model-prompts.jsonl"
    if not path.is_file():
        return None
    found = set()
    for line in path.read_text().splitlines():
        record = json.loads(line)
        if record.get("player") == seat:
            found.add(record["decision"])
    return found


def seat_rows(recording: Path, seat: str) -> list[dict]:
    rows = [
        json.loads(line)
        for line in (recording / "internal/decisions.jsonl").read_text().splitlines()
    ]
    return [r for r in rows if r["observation"]["player"] == seat]


def scanned(rows: list[dict], wanted: set[int] | None, model_only: bool) -> list[dict]:
    """Decisions worth rolling out: resumable, a real choice, and when the
    recording has model prompts, actually sent to a model."""
    out = []
    for row in rows:
        observation = row["observation"]
        if not resumable(observation) or len(observation["actions"]) < 2:
            continue
        if wanted is not None and model_only and row["decision"] not in wanted:
            continue
        out.append(row)
    return out


def combat_choice(rows: list[dict], start: int) -> tuple[str, set, dict] | None:
    """The seat's final attack or block, rebuilt from the toggles from `start` on.

    Returns ("attack", attacker ids, {}) or ("block", blocker ids, {blocker:
    attacker}) where the attacker a blocker was assigned to is known from a
    follow-up pick. None when the sequence cannot be followed to its "Done".
    """
    first = rows[start]["observation"]["message"]
    attacking = first.startswith("Select attackers")
    prompt = "Select attackers" if attacking else "Select blockers"
    chosen: set = set()
    assigned: dict = {}
    pending = None
    everyone = {
        a["value"]
        for a in rows[start]["observation"]["actions"]
        if a["kind"] == "attack"
    }
    for row in rows[start:]:
        observation = row["observation"]
        selected = row["selected"]
        if not observation["message"].startswith(prompt):
            # A pick between blocker selections names the blocked attacker.
            if pending is None or not isinstance(selected.get("value"), str):
                return None
            assigned[pending] = selected["value"]
            pending = None
            continue
        pending = None
        kind = selected["kind"]
        if kind in ("attack", "block"):
            chosen.add(selected["value"])
            pending = selected["value"] if kind == "block" else None
        elif kind in ("remove_attacker", "remove_blocker"):
            chosen.discard(selected["value"])
            assigned.pop(selected["value"], None)
        elif kind == "attack_all":
            chosen |= everyone
        elif kind == "pass":
            return ("attack" if attacking else "block"), chosen, assigned
        else:
            return None
    return None


def consistent_candidates(
    rows: list[dict], start: int, candidates: list[dict]
) -> list[int]:
    """Indices of the rollout candidates the seat's recorded choice could be.

    Priority: candidates refining the offered action the seat picked (by
    ``bridge_action``), or one with the same kind and card name, since
    same-named hand cards are interchangeable. A cast with several target
    choices yields several. Combat: the one attacker subset, or every blocker
    assignment with the recorded blockers and any recorded pairings.
    """
    row = rows[start]
    observation = row["observation"]
    if observation["message"].startswith(("Select attackers", "Select blockers")):
        choice = combat_choice(rows, start)
        if choice is None:
            return []
        kind, chosen, assigned = choice
        out = []
        for i, c in enumerate(candidates):
            ref = c["ref_label"]
            if kind == "attack":
                ids = set(UUID.findall(ref)) if ref.startswith("Attack with") else set()
                if (
                    ref.startswith("Attack with") or ref == "No attack"
                ) and ids == chosen:
                    out.append(i)
                continue
            pairs = (
                [p.split(" blocks ") for p in ref.split("; ")]
                if ref != "No blocks"
                else []
            )
            blockers = {b for b, _ in pairs}
            if blockers == chosen and all(
                dict(pairs).get(b) == a for b, a in assigned.items()
            ):
                out.append(i)
        return out
    selected = row["selected"]
    offered = {a["index"]: a for a in observation["actions"]}
    out = []
    for i, c in enumerate(candidates):
        action = offered.get(c.get("bridge_action"))
        if action is None:
            continue
        if action["index"] == selected["index"] or (
            action["kind"] == selected["kind"] and action["label"] == selected["label"]
        ):
            out.append(i)
    return out


def sign_test(best: str, other: str) -> tuple[float, float, float]:
    """Paired regret of `other` against `best`: mean score difference, its
    standard error, and the one-sided exact sign-test p-value on the playouts
    whose outcomes differ.

    A failed playout counts against `best` (a loss for it, a win for `other`),
    so errors can only hide a blunder, never create one.
    """
    diffs = [
        (0.0 if a == "E" else SCORE[a]) - (1.0 if b == "E" else SCORE[b])
        for a, b in zip(best, other, strict=True)
    ]
    n = len(diffs)
    if n == 0:
        return 0.0, math.inf, 1.0
    mean = sum(diffs) / n
    var = sum((d - mean) ** 2 for d in diffs) / (n - 1) if n > 1 else math.inf
    wins = sum(d > 0 for d in diffs)
    discordant = wins + sum(d < 0 for d in diffs)
    p = (
        sum(math.comb(discordant, k) for k in range(wins, discordant + 1))
        / 2**discordant
    )
    return mean, math.sqrt(var / n), p


def alpha(z: float, tests: int) -> float:
    """One-sided level for z standard errors, Bonferroni-split across `tests`."""
    return (1 - NormalDist().cdf(z)) / max(tests, 1)


def regret(best: dict, candidates: list[dict], refinements: list[int]) -> dict:
    """Report the smallest regret, but require significance for every refinement.

    Equal win rates need not imply equal evidence on the paired worlds.
    """
    tests = {
        i: sign_test(best["outcomes"], candidates[i]["outcomes"]) for i in refinements
    }
    chosen = min(tests, key=lambda i: tests[i][0])
    mean, se, _ = tests[chosen]
    return {
        "candidate": candidates[chosen]["candidate"],
        "win_rate": candidates[chosen]["win_rate"],
        "regret": mean,
        "regret_se": se,
        "p": max(p for _, _, p in tests.values()),
    }


def analyze_decision(
    rows: list[dict], start: int, payload: dict, z: float
) -> dict | None:
    """Rollout stats for one decision: position value, best action, regret."""
    candidates = payload["candidates"]
    if len(candidates) < 2:
        return None
    verdict = label(payload, z)
    by_id = {c["candidate"]: c for c in candidates}
    best = by_id[verdict["best"]]
    row = rows[start]
    refinements = consistent_candidates(rows, start, candidates)
    # An unscored move could still save the position.
    complete = all(c["win_rate"] is not None for c in candidates)
    stats = {
        "decision": row["decision"],
        "turn": payload["turn"],
        "step": payload["step"],
        "message": row["observation"]["message"],
        "v_best": best["win_rate"] if complete else None,
        "best": verdict["best"],
        "best_label": best["label"],
        "answer": verdict["answer"],
        "recorded_label": row["selected"].get("label"),
        "recorded_index": row["selected"]["index"],
        "recorded_candidates": refinements,
        "candidates": [
            {
                key: c[key]
                for key in (
                    "candidate",
                    "label",
                    "ref_label",
                    "win_rate",
                    "bridge_action",
                )
            }
            for c in candidates
        ],
        "recorded_candidate": None,
        "v_recorded": None,
        "regret": None,
        "regret_se": None,
        "regret_p": None,
        "flagged": False,
        "blunder": False,
    }
    if not refinements:
        return stats
    ref_ids = {candidates[i]["candidate"] for i in refinements}
    if verdict["best"] in ref_ids:
        stats.update(
            recorded_candidate=verdict["best"],
            v_recorded=best["win_rate"],
            regret=0.0,
            regret_se=0.0,
            regret_p=1.0,
        )
        return stats
    found = regret(best, candidates, refinements)
    stats.update(
        recorded_candidate=found["candidate"],
        v_recorded=found["win_rate"],
        regret=found["regret"],
        regret_se=found["regret_se"],
        regret_p=found["p"],
    )
    # The best is picked from the playouts it is tested on: Bonferroni over the alternatives.
    stats["flagged"] = found["regret"] > 0 and found["p"] < alpha(
        z, len(candidates) - 1
    )
    stats["blunder"] = stats["flagged"]
    return stats


def confirm(stats: dict, payload: dict, z: float) -> dict:
    """Re-test a flagged blunder on a fresh-seed rollout of the same candidates.

    The best is fixed in advance now. It must beat every possible recorded
    refinement at the one-sided z level.
    """
    candidates = payload["candidates"]
    by_ref = {c["ref_label"]: c for c in candidates}
    trimmed = {c["candidate"]: c for c in stats["candidates"]}
    best_entry = trimmed.get(stats["best"])
    best = by_ref.get(best_entry["ref_label"]) if best_entry else None
    refs = {stats["candidates"][i]["ref_label"] for i in stats["recorded_candidates"]}
    refinements = [i for i, c in enumerate(candidates) if c["ref_label"] in refs]
    if best is None or not refs or not refs.issubset(by_ref):
        return {
            "seed": payload["seed"],
            "confirmed": False,
            "reason": "candidates changed",
        }
    found = regret(best, candidates, refinements)
    return {
        "seed": payload["seed"],
        "regret": found["regret"],
        "regret_se": found["regret_se"],
        "p": found["p"],
        "confirmed": found["regret"] > 0 and found["p"] < alpha(z, 1),
    }


def summarize(stats: list[dict | None], threshold: float) -> dict:
    """Blunders in order, the point of no return, and the worst single blunder."""
    blunders = [s for s in stats if s is not None and s.get("blunder")]
    onset = blunders[0] if blunders else None
    # Only a fully evaluated run of low values at the end proves a permanent dip.
    no_return = None
    for s in reversed(stats):
        if s is None or s["v_best"] is None or s["v_best"] >= threshold:
            break
        no_return = s
    worst = max(blunders, key=lambda s: s.get("regret") or 0.0) if blunders else None
    return {
        "blunders": [s["decision"] for s in blunders],
        "onset_blunder": onset["decision"] if onset else None,
        "onset_turn": onset["turn"] if onset else None,
        "onset_step": onset["step"] if onset else None,
        "onset_message": onset["message"] if onset else None,
        "no_return": no_return["decision"] if no_return else None,
        "no_return_turn": no_return["turn"] if no_return else None,
        "worst_blunder": worst["decision"] if worst else None,
        "worst_regret": worst.get("regret") if worst else None,
    }


def position_task(
    recording: Path, row: dict, payload: dict, z: float, stats: dict, reason: str
) -> dict:
    """A training item at one decision, in the `positions` question format: the
    prompt lists the rollout candidates, so `answer` indexes what is shown."""
    item = question(recording, row, payload, label(payload, z), boundary="any")
    item["reason"] = reason
    item["message"] = row["observation"]["message"]
    item["recorded"] = {
        "index": stats["recorded_index"],
        "label": stats["recorded_label"],
        "candidates": stats["recorded_candidates"],
        "candidate": stats["recorded_candidate"],
        "win_rate": stats["v_recorded"],
        "regret": stats["regret"],
        "regret_se": stats["regret_se"],
        "regret_p": stats["regret_p"],
        "blunder": stats["blunder"],
        "confirmation": stats.get("confirmation"),
    }
    return item


def checkpoint_of(recording: Path, row: dict) -> Path | None:
    path = recording / "internal/checkpoints" / f"{row['state_sequence']:06d}.game.gz"
    return path if path.is_file() else None


class Rollouts:
    """Bridge rollouts, cached per recording, runtime, and options so rescanning
    a game is cheap. Java is resolved only when a rollout actually runs."""

    def __init__(self, options: dict):
        self.options = options
        self.jar = Path(options.get("jar") or ROOT / "runtime/xmage-poc.jar")
        self.cache = options.get("cache")
        self._java = None

    @property
    def java(self) -> str:
        if self._java is None:
            self._java = resolve_java(self.options.get("java_bin"))
        return self._java

    def runtime_tag(self) -> str:
        try:
            stat = self.jar.stat()
        except OSError:
            return "nojar"
        return f"{stat.st_size:x}{int(stat.st_mtime):x}"

    def cache_path(
        self, recording: Path, row: dict, seed: int, candidates: list[int] | None
    ) -> Path | None:
        if self.cache is None:
            return None
        checkpoint = checkpoint_of(recording, row)
        if checkpoint is None:
            return None
        try:
            with checkpoint.open("rb") as file:
                digest = hashlib.file_digest(file, "sha256").hexdigest()
        except OSError:
            return None
        o = self.options
        game = hashlib.sha1(str(recording.resolve()).encode()).hexdigest()[:10]
        only = ".c" + "-".join(map(str, candidates)) if candidates else ""
        stamp = (
            f"{row['decision']}.p{o['playouts']}.s{seed}.{o['policy']}.k{o['skill']}"
            f".t{o['turn_cap']}{only}.{self.runtime_tag()}.json"
        )
        return self.cache / f"{recording.name}-{game}" / digest / stamp

    def run(
        self,
        recording: Path,
        row: dict,
        seed: int,
        candidates: list[int] | None = None,
    ) -> tuple[dict | None, str | None]:
        """(payload, None) or (None, why the rollout is unusable)."""
        if not isinstance(row.get("state_sequence"), int):
            return None, "missing checkpoint sequence"
        cached = self.cache_path(recording, row, seed, candidates)
        if cached is not None and cached.is_file():
            try:
                return json.loads(cached.read_text()), None
            except (OSError, ValueError):
                pass
        o = self.options
        flags = [
            f"--playouts={o['playouts']}",
            f"--seed={seed}",
            f"--policy={o['policy']}",
            f"--skill={o['skill']}",
            f"--turn-cap={o['turn_cap']}",
        ]
        if candidates:
            flags.append("--candidates=" + ",".join(map(str, candidates)))
        try:
            result = subprocess.run(
                [
                    self.java,
                    "-Djava.awt.headless=true",
                    "-Xmx1g",
                    "-cp",
                    str(self.jar),
                    "lab.xmage.PocMain",
                    "rollout",
                    str(recording),
                    str(row["decision"]),
                    *flags,
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=o.get("timeout", 900),
            )
        except subprocess.TimeoutExpired:
            return None, "timeout"
        except subprocess.CalledProcessError as e:
            tail = (e.stderr or "").strip().splitlines()
            return None, f"bridge exited {e.returncode}: {tail[-1] if tail else ''}"
        try:
            payload = json.loads(result.stdout)
        except ValueError:
            return None, "unparseable bridge output"
        checks = payload.get("checks", {})
        failed = [
            k for k in ("seat_view_matches", "sources_match") if not checks.get(k)
        ]
        if failed:
            return None, "check failed: " + ", ".join(failed)
        if cached is not None:
            try:
                cached.parent.mkdir(parents=True, exist_ok=True)
                cached.write_text(json.dumps(payload))
            except OSError:
                pass
        return payload, None


def analyze_game(recording: Path, seat: str, options: dict) -> dict | None:
    try:
        lost = seat_lost(recording, seat)
        if options.get("lost_only", True) and lost is not True:
            return None
        rows = seat_rows(recording, seat)
        position = {row["decision"]: i for i, row in enumerate(rows)}
        wanted = options.get("decisions")
        work = [
            row
            for row in scanned(
                rows, model_decisions(recording, seat), options.get("model_only", True)
            )
            if not wanted or row["decision"] in wanted
        ]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(
            f"{recording}: unreadable recording, skipping: {exc!r}",
            file=sys.stderr,
            flush=True,
        )
        return None
    rollouts = Rollouts(options)
    z = options["z"]
    failures: list[dict] = []
    payloads: dict[int, dict] = {}
    results: dict[int, dict | None] = {r["decision"]: None for r in work}

    with ThreadPoolExecutor(max_workers=options.get("workers", 8)) as pool:
        runs = pool.map(lambda r: rollouts.run(recording, r, options["seed"]), work)
        for row, (payload, error) in zip(work, runs, strict=True):
            if payload is None:
                failures.append(
                    {"decision": row["decision"], "stage": "rollout", "reason": error}
                )
                continue
            try:
                found = analyze_decision(rows, position[row["decision"]], payload, z)
            except (KeyError, TypeError, ValueError, ZeroDivisionError) as e:
                failures.append(
                    {"decision": row["decision"], "stage": "analyze", "reason": repr(e)}
                )
                continue
            if found is not None:
                payloads[row["decision"]] = payload
                results[row["decision"]] = found

        stats = [s for s in results.values() if s is not None]
        confirm_seed = options.get("confirm_seed")
        flagged = [s for s in stats if s["flagged"]]
        if confirm_seed is not None and flagged:

            def recheck(s):
                keep = sorted(
                    {s["best"]}
                    | {
                        s["candidates"][i]["candidate"]
                        for i in s["recorded_candidates"]
                    }
                )
                return rollouts.run(
                    recording, rows[position[s["decision"]]], confirm_seed, keep
                )

            for s, (payload, error) in zip(
                flagged, pool.map(recheck, flagged), strict=True
            ):
                if payload is None:
                    s["confirmation"] = {
                        "seed": confirm_seed,
                        "confirmed": False,
                        "reason": error,
                    }
                    failures.append(
                        {"decision": s["decision"], "stage": "confirm", "reason": error}
                    )
                else:
                    s["confirmation"] = confirm(s, payload, z)
                s["blunder"] = s["confirmation"]["confirmed"]

    for failure in failures:
        print(
            f"{recording} decision {failure['decision']}: {failure['stage']} failed: "
            f"{failure['reason']}",
            file=sys.stderr,
            flush=True,
        )
    summary = summarize(list(results.values()), options["win_threshold"])
    try:
        result = json.loads((recording / "internal/result.json").read_text())
    except (OSError, ValueError) as exc:
        print(
            f"{recording}: unreadable result.json, skipping: {exc!r}",
            file=sys.stderr,
            flush=True,
        )
        return None
    game = {
        "recording": str(recording),
        "seat": seat,
        "seat_lost": lost,
        "winner": result.get("winner"),
        "decisions_requested": list(results),
        "decisions_scanned": [s["decision"] for s in stats],
        "rollout_failures": failures,
        "confirm_seed": options.get("confirm_seed"),
        **summary,
        "stats": stats,
    }
    onset = summary["onset_blunder"]
    if onset is None:
        onset = summary["no_return"]
    if onset is not None:
        game["onset_checkpoint"] = str(
            checkpoint_of(recording, rows[position[onset]]) or ""
        )
        game["continue_command"] = (
            f"java -cp {rollouts.jar} lab.xmage.PocMain continue "
            f"{recording.resolve()} {onset} --output=<new-game-dir>"
        )
    reasons = {d: "blunder" for d in summary["blunders"]}
    if summary["no_return"] is not None:
        reasons.setdefault(summary["no_return"], "no_return")
    game["position_tasks"] = [
        position_task(
            recording,
            rows[position[s["decision"]]],
            payloads[s["decision"]],
            z,
            s,
            reasons[s["decision"]],
        )
        for s in stats
        if s["decision"] in reasons
    ]
    return game


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("recordings", nargs="*", type=Path)
    parser.add_argument(
        "--dir", type=Path, help="scan every game directory under this one"
    )
    parser.add_argument("--seat", required=True)
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="per-game manifest JSONL (overwritten)",
    )
    parser.add_argument(
        "--questions", type=Path, help="position tasks JSONL (overwritten)"
    )
    parser.add_argument("--playouts", type=int, default=32)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument(
        "--confirm-seed",
        type=int,
        help="seed of the rollout that confirms each flagged blunder "
        "(default: --seed + 1)",
    )
    parser.add_argument(
        "--no-confirm",
        action="store_true",
        help="keep blunders flagged by the first rollout unconfirmed",
    )
    parser.add_argument(
        "--policy", choices=["greedy", "random", "mad"], default="greedy"
    )
    parser.add_argument("--skill", type=int, default=1)
    parser.add_argument("--turn-cap", type=int, default=20)
    parser.add_argument("--z", type=float, default=2.0)
    parser.add_argument("--win-threshold", type=float, default=0.5)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--timeout", type=int, default=900)
    parser.add_argument("--decisions", type=int, nargs="*")
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--java-bin")
    parser.add_argument("--jar", type=Path, default=ROOT / "runtime/xmage-poc.jar")
    parser.add_argument(
        "--any-outcome",
        action="store_true",
        help="analyze wins too, not only games the seat lost",
    )
    parser.add_argument(
        "--all-decisions",
        action="store_true",
        help="roll out every resumable seat decision, not only model calls",
    )
    args = parser.parse_args()
    recordings = list(args.recordings)
    if args.dir:
        recordings += sorted(
            p for p in args.dir.iterdir() if (p / "internal/decisions.jsonl").is_file()
        )
    if args.no_confirm:
        confirm_seed = None
    else:
        confirm_seed = (
            args.confirm_seed if args.confirm_seed is not None else args.seed + 1
        )
        if confirm_seed == args.seed:
            parser.error("--confirm-seed must differ from --seed")
    options = {
        "playouts": args.playouts,
        "seed": args.seed,
        "confirm_seed": confirm_seed,
        "policy": args.policy,
        "skill": args.skill,
        "turn_cap": args.turn_cap,
        "z": args.z,
        "win_threshold": args.win_threshold,
        "workers": args.workers,
        "timeout": args.timeout,
        "decisions": set(args.decisions) if args.decisions else None,
        "cache": args.cache,
        "java_bin": args.java_bin,
        "jar": args.jar,
        "lost_only": not args.any_outcome,
        "model_only": not args.all_decisions,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.questions:
        args.questions.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.ExitStack() as stack:
        out = stack.enter_context(args.output.open("w"))
        questions = (
            stack.enter_context(args.questions.open("w")) if args.questions else None
        )
        for recording in recordings:
            game = analyze_game(recording, args.seat, options)
            if game is None:
                continue
            out.write(json.dumps(game) + "\n")
            out.flush()
            if questions:
                for item in game["position_tasks"]:
                    questions.write(json.dumps(item) + "\n")
                questions.flush()
            keys = ["recording", "onset_blunder", "no_return", "worst_blunder"]
            print(
                json.dumps(
                    {k: game.get(k) for k in keys}
                    | {"rollout_failures": len(game["rollout_failures"])}
                ),
                flush=True,
            )


if __name__ == "__main__":
    main()
