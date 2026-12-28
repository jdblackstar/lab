"""Rate models and bots on one Elo scale per eval (Bradley-Terry).

README.md documents the record format and the rules.
"""

import argparse
import io
import json
import math
import random
import subprocess
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

# Trace stop conditions the model itself caused; they forfeit an unfinished game.
MODEL_FAILURES = {"max_turns", "compaction_failed"}
MODEL_FAILURES |= {f"max_{kind}_tokens" for kind in ("input", "output", "total")}
# Sampling settings that are part of a player's identity.
IDENTITY_SETTINGS = ("temperature", "reasoning_effort", "thinking")
# Why a record was not rated, by the key the `--output` JSON uses.
SKIP_REASONS = {
    "error": "provider or other error",
    "timeout": "timeout",
    "unfinished": "unfinished, no forfeit",
    "mirror": "mirror match",
    "no_match": "no match record",
}
# Per-player counts; a forfeit win is a win over an opponent that forfeited.
OUTCOMES = ("wins", "losses", "draws", "forfeit_wins", "forfeits")


@dataclass(frozen=True)
class Game:
    eval: str
    id: str
    players: dict[str, str]  # seat to player
    winner: str | None  # the winning seat, or None for a draw
    cluster: str | int | None = None  # resampled together; None is its own
    forfeit: bool = False  # the loser forfeited an unfinished game


def player(agent_config: dict) -> str:
    """A model seat's player: model id plus endpoint host and identity settings."""
    sampling = agent_config.get("sampling") or {}
    base_url = (agent_config.get("client") or {}).get("base_url")
    # The host without its port: a local proxy on another port is the same endpoint.
    host = urlparse(base_url).hostname if base_url else None
    settings = ([f"host={host}"] if host else []) + [
        f"{key}={value if isinstance(value, str) else json.dumps(value, sort_keys=True)}"
        for key in IDENTITY_SETTINGS
        if (value := sampling.get(key)) is not None
    ]
    model = agent_config["model"]
    return f"{model} [{', '.join(settings)}]" if settings else model


def read_game(record: dict) -> Game | str:
    """The rateable game in one record, else the `SKIP_REASONS` key for why not."""
    if (traces := record.get("traces")) is None:
        match, seats = record.get("match"), {}
    else:
        match = traces[0]["info"].get("match") if traces else None
        seats = {t["info"].get("seat"): t for t in traces}
    if match is None:
        return "no_match"
    if None in seats:  # the episode failed before a model took its seat
        return "error"
    seat_names = [t["info"].get("seat") for t in traces] if traces else []
    if len(set(seat_names)) != len(seat_names):
        return "error"  # duplicate seats collapse one player's record
    players = {
        **(match.get("bots") or {}),
        **{seat: player(t["agent"]["config"]) for seat, t in seats.items()},
    }
    winner = match.get("winner")
    if winner is not None and winner not in players:
        return "error"  # a winner seat that is not a player silently mis-rates it
    if len(players) != 2:
        return "error"  # not two seats: a three-player game or a seat collision
    if len(set(players.values())) != 2:
        return "mirror"
    eval_name, cluster = match.get("eval") or "", match.get("cluster")
    game_id = match.get("id")
    if not game_id:
        return "error"
    if match.get("finished"):
        if "winner" not in match:
            return "error"
        return Game(eval_name, game_id, players, winner, cluster)
    stops = [t.get("stop_condition") or "" for t in seats.values()]
    errored = any(t.get("errors") or [] for t in seats.values())
    if errored or any(s == "error" or s.endswith("_error") for s in stops):
        return "error"
    if any(s.endswith("_timeout") for s in stops):
        return "timeout"
    forfeited = [
        seat for seat, t in seats.items() if t.get("stop_condition") in MODEL_FAILURES
    ]
    if len(forfeited) != 1:
        return "unfinished"
    (winner,) = set(players) - set(forfeited)
    return Game(eval_name, game_id, players, winner, cluster, forfeit=True)


def games(records):
    """Rateable games, one per eval and match id (the last wins), and skip counts."""
    found, skipped = {}, Counter()
    for record in records:
        try:
            game = read_game(record)
        except Exception:  # a malformed record skips as an error, never kills the run
            game = "error"
        if isinstance(game, str):
            skipped[game] += 1
        else:
            found[game.eval, game.id] = game
    return list(found.values()), skipped


def ratings(games, *, anchor, prior=1.0):
    """Maximum-likelihood Bradley-Terry ratings on the Elo scale, anchor at 0.
    `prior` (positive) virtual draws with the anchor keep every rating finite."""
    if not 0 < prior < math.inf:
        raise ValueError("prior must be positive and finite")
    score, played = defaultdict(float), Counter()

    def record(a, b, a_score, weight=1.0):
        score[a] += weight * a_score
        score[b] += weight * (1 - a_score)
        played[a, b] += weight
        played[b, a] += weight

    for game in games:
        (seat_a, a), (_, b) = sorted(game.players.items())
        if a != b:
            record(a, b, 0.5 if game.winner is None else float(game.winner == seat_a))
    for name in {p for pair in played for p in pair} - {anchor}:
        record(name, anchor, 0.5, prior)
    opponents = defaultdict(list)
    for a, b in played:
        opponents[a].append(b)

    # Hunter's MM algorithm: each step raises the likelihood, and the prior's
    # draws give every player a win and a loss, so it converges.
    strength = dict.fromkeys(opponents, 1.0)
    converged = False
    for _ in range(100_000):
        updated = {
            p: score[p]
            / sum(played[p, o] / (strength[p] + strength[o]) for o in opponents[p])
            for p in strength
        }
        updated = {p: s / updated[anchor] for p, s in updated.items()}
        done = all(abs(math.log(updated[p] / strength[p])) < 1e-9 for p in strength)
        strength = updated
        if done:
            converged = True
            break
    if not converged:
        print(
            "lab-ratings: warning: the Bradley-Terry fit did not converge within"
            " 100000 iterations",
            file=sys.stderr,
        )
    return {p: 400 * math.log10(s) for p, s in strength.items()}


def intervals(games, *, anchor, prior=1.0, samples=1000, level=0.95, seed=0):
    """Percentile bootstrap intervals, resampling whole clusters of games. A
    player a resample leaves out has only the prior's draws, so it rates 0."""
    rng = random.Random(seed)
    by_cluster = defaultdict(list)
    for i, game in enumerate(games):
        key = ("game", i) if game.cluster is None else ("cluster", game.cluster)
        by_cluster[key].append(game)
    clusters = list(by_cluster.values())
    names = {name for game in games for name in game.players.values()}
    draws = defaultdict(list)
    for _ in range(samples):
        sample = [g for c in rng.choices(clusters, k=len(clusters)) for g in c]
        rating = ratings(sample, anchor=anchor, prior=prior)
        for name in names:
            draws[name].append(rating.get(name, 0.0))
    tail = (1 - level) / 2
    if samples < 1:
        return {p: (math.nan, math.nan) for p in names}
    return {
        p: (v[int(tail * (len(v) - 1))], v[int((1 - tail) * (len(v) - 1))])
        for p, v in ((p, sorted(v)) for p, v in draws.items())
    }


STREAM_FILES = {"traces.jsonl", "games.jsonl"}


def record_files(path: Path):
    """The record files under `path`, and the ones skipped by name, in order."""
    files = [path] if path.is_file() else sorted(path.rglob("*.jsonl*"))
    kept, skipped = [], []
    for f in files:
        if f is path or f.parent.name == "stream":
            kept.append(f)
            continue
        name = f.name[:-4] if f.name.endswith(".zst") else f.name
        (kept if name in STREAM_FILES else skipped).append(f)
    return kept, skipped


def read_records(path: Path):
    """Records from a file, or from every trace stream, `traces.jsonl`, and
    `games.jsonl` under a directory."""
    files, skipped = record_files(path)
    for f in skipped:
        print(f"lab-ratings: skipped {f}: not a trace stream file", file=sys.stderr)
    for f in files:
        malformed = 0
        try:
            if f.suffix == ".zst":
                # Check the chunk before rating any of its records.
                lines = io.BytesIO(
                    subprocess.check_output(
                        ["zstd", "-dc", str(f)], stderr=subprocess.PIPE
                    )
                )
            else:
                lines = f.open("rb")
            with lines:
                for line in lines:
                    if not line.strip():
                        continue
                    try:
                        yield json.loads(line)
                    except ValueError:
                        malformed += 1
        except subprocess.CalledProcessError as exc:
            errors = exc.stderr.decode(errors="replace").strip().splitlines()
            print(
                f"lab-ratings: skipped {f}: {errors[-1] if errors else exc}",
                file=sys.stderr,
            )
        except OSError as exc:
            print(f"lab-ratings: skipped {f}: {exc}", file=sys.stderr)
        if malformed:
            print(
                f"lab-ratings: skipped {malformed} malformed lines in {f}",
                file=sys.stderr,
            )


def resolve_anchor(anchor: str, names) -> tuple[str | None, list[str]]:
    """The one player `anchor` names among `names`, else None and the candidates.

    A bare model id names that model's player only when the eval ran it once;
    when hosted players of the same model exist beside it, both are listed and
    none is picked."""
    hosted = sorted(n for n in names if n != anchor and n.startswith(f"{anchor} ["))
    if anchor in names:
        if hosted:
            return None, [anchor, *hosted]
        return anchor, []
    if len(hosted) == 1:
        return hosted[0], []
    return None, hosted


def _jsonable(obj):
    """The report with non-finite floats as null, so `--output` stays strict JSON."""
    if isinstance(obj, dict):
        return {k: _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    return obj


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "paths",
        nargs="+",
        type=Path,
        help="Eval output directories, or .jsonl / .jsonl.zst trace and game files",
    )
    parser.add_argument(
        "--anchor",
        action="append",
        metavar="[EVAL=]PLAYER",
        help="Player rated 0, for every eval or one (default: random)",
    )
    parser.add_argument(
        "--prior",
        type=float,
        default=1.0,
        help="Drawn games added between each player and the anchor (default: 1)",
    )
    parser.add_argument(
        "--samples",
        type=int,
        default=1000,
        help="Bootstrap resamples for the intervals (default: 1000)",
    )
    parser.add_argument("--output", type=Path, help="Also write the ratings as JSON")
    args = parser.parse_args(argv)
    if not 0 < args.prior < math.inf:
        parser.error("--prior must be positive and finite")
    if args.samples < 1:
        parser.error("--samples must be at least 1")
    rated, skipped = games(r for path in args.paths for r in read_records(path))
    by_eval = defaultdict(list)
    for game in rated:
        by_eval[game.eval].append(game)
    skips = ", ".join(
        f"{n} {SKIP_REASONS[k]}" for k in SKIP_REASONS if (n := skipped[k])
    )
    if not by_eval:
        parser.error(f"no rateable games ({skips or 'no records'})")
    # Only '=' before the player's [host=..., ...] settings scopes an anchor.
    anchors = {}
    for a in args.anchor or []:
        if "=" in a.partition(" [")[0]:
            eval_name, player = a.split("=", 1)
            anchors[eval_name] = player
        else:
            anchors[""] = a
    failures, resolved = [], {}
    for eval_name, played in sorted(by_eval.items()):
        anchor = anchors.get(eval_name, anchors.get("", "random"))
        names = {name for g in played for name in g.players.values()}
        player, listing = resolve_anchor(anchor, names)
        if player is None:
            failures.append(
                f"anchor {anchor!r} names {len(listing)} players in "
                f"{eval_name or 'unnamed'}; pass --anchor {eval_name}=<player>"
                + "".join(f"\n  {n}" for n in listing)
            )
        else:
            resolved[eval_name] = player
    if failures:  # every eval's anchor first: one message, nothing rated yet
        parser.error("\n\n".join(failures))
    print(f"{len(rated)} games rated; skipped: {skips or 'none'}")
    report = {"skipped": {k: skipped[k] for k in SKIP_REASONS}, "evals": {}}
    for eval_name, played in sorted(by_eval.items()):
        anchor = resolved[eval_name]
        point = ratings(played, anchor=anchor, prior=args.prior)
        ci = intervals(played, anchor=anchor, prior=args.prior, samples=args.samples)
        tally = Counter()
        for g in played:
            won, lost = ("forfeit_wins", "forfeits") if g.forfeit else OUTCOMES[:2]
            for seat, name in g.players.items():
                outcome = won if g.winner == seat else lost
                tally[name, "draws" if g.winner is None else outcome] += 1
        rows = report["evals"][eval_name] = {
            name: {
                "rating": point[name],
                "ci95": list(ci.get(name, (math.nan, math.nan))),
                **{k: tally[name, k] for k in OUTCOMES},
            }
            for name in sorted(point, key=point.get, reverse=True)
        }
        print(f"\n{eval_name or 'unnamed'}: {len(played)} games; {anchor} = 0")
        width = max(32, *map(len, point))
        print(
            f"{'player':<{width}} {'rating':>7} {'95% CI':>15}"
            "   W / L / D   forfeit W / L"
        )
        for name, row in rows.items():
            low, high = row["ci95"]
            print(
                f"{name:<{width}} {row['rating']:>7.0f} {f'{low:.0f} to {high:.0f}':>15}"
                f"   {row['wins']} / {row['losses']} / {row['draws']}"
                f"   {row['forfeit_wins']} / {row['forfeits']}"
            )
    if args.output:
        args.output.write_text(json.dumps(_jsonable(report), indent=2) + "\n")


if __name__ == "__main__":
    main()
