"""Rate models and bots on one Elo scale per eval (Bradley-Terry).

README.md documents the record format and the rules.
"""

import argparse
import json
import math
import random
import subprocess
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
    players = {
        **match["bots"],
        **{seat: player(t["agent"]["config"]) for seat, t in seats.items()},
    }
    if len(players) != 2 or len(set(players.values())) != 2:
        return "mirror"
    eval_name, cluster = match.get("eval", ""), match.get("cluster")
    if match["finished"]:
        return Game(eval_name, match["id"], players, match["winner"], cluster)
    stops = [t.get("stop_condition") or "" for t in seats.values()]
    errored = any(t.get("errors") for t in seats.values())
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
    return Game(eval_name, match["id"], players, winner, cluster, forfeit=True)


def games(records):
    """Rateable games, one per eval and match id (the last wins), and skip counts."""
    found, skipped = {}, Counter()
    for record in records:
        if isinstance(game := read_game(record), str):
            skipped[game] += 1
        else:
            found[game.eval, game.id] = game
    return list(found.values()), skipped


def ratings(games, *, anchor, prior=1.0):
    """Maximum-likelihood Bradley-Terry ratings on the Elo scale, anchor at 0.
    `prior` (positive) virtual draws with the anchor keep every rating finite."""
    if prior <= 0:
        raise ValueError("prior must be positive")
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
            break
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
    return {
        p: (v[int(tail * (len(v) - 1))], v[int((1 - tail) * (len(v) - 1))])
        for p, v in ((p, sorted(v)) for p, v in draws.items())
    }


def read_records(path: Path):
    """Records from a file, or from every trace stream, `traces.jsonl`, and
    `games.jsonl` under a directory."""
    for f in [path] if path.is_file() else sorted(path.rglob("*.jsonl*")):
        if f is not path and f.parent.name != "stream":
            if f.name not in {"traces.jsonl", "games.jsonl"}:
                continue
        if f.suffix == ".zst":
            text = subprocess.run(
                ["zstd", "-dc", str(f)], check=True, capture_output=True, text=True
            ).stdout
        else:
            text = f.read_text()
        yield from (json.loads(line) for line in text.splitlines() if line)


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
    anchors = dict(
        a.split("=", 1) if "=" in a else ("", a) for a in args.anchor or ["random"]
    )
    rated, skipped = games(r for path in args.paths for r in read_records(path))
    by_eval = defaultdict(list)
    for game in rated:
        by_eval[game.eval].append(game)
    skips = ", ".join(
        f"{n} {SKIP_REASONS[k]}" for k in SKIP_REASONS if (n := skipped[k])
    )
    if not by_eval:
        parser.error(f"no rateable games ({skips or 'no records'})")
    print(f"{len(rated)} games rated; skipped: {skips or 'none'}")
    report = {"skipped": {k: skipped[k] for k in SKIP_REASONS}, "evals": {}}
    for eval_name, played in sorted(by_eval.items()):
        anchor = anchors.get(eval_name, anchors.get("", "random"))
        names = {name for g in played for name in g.players.values()}
        # A bare model id names its only player, whatever host and settings it had.
        matches = sorted(n for n in names if n.startswith(f"{anchor} ["))
        if anchor in names:
            matches = [anchor]
        if len(matches) != 1:
            parser.error(
                f"anchor {anchor!r} names {len(matches)} players in "
                f"{eval_name or 'unnamed'}; pass --anchor {eval_name}=<player>"
                + "".join(f"\n  {n}" for n in matches)
            )
        (anchor,) = matches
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
        args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
