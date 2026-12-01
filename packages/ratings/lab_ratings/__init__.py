"""Rate models and bots from every eval on one Elo scale (Bradley-Terry).

A *match* is one game between two seats. An environment writes it to each
trace's `info["match"]`:

    {"eval": <eval name>, "id": <unique per game>, "bots": {<seat>: <bot name>},
     "finished": <the game ended and passed its checks>,
     "winner": <seat, or None for a draw>,
     "cluster": <optional: games sharing it are not independent, such as one seed>}

`bots` names the seats no model played, such as an in-engine opponent; every
other seat is the agent whose trace carries that `info["seat"]`. A record with
a `match` and no traces is a bot-vs-bot game, such as `xmage_poc.baseline`
writes.

A *player* is a bot name, or a model id plus the endpoint host it was served
from and the sampling settings that change how it plays (temperature, reasoning
effort, thinking), so one model run two ways, or through two providers, is two
players. A bot can be a fixed item, such as a question that wins
when the model answers it wrong; its rating is then the item's difficulty.

Each eval gets its own scale, since skill at one says little about another.
Within an eval, ratings are fit jointly over every game, so players that never
met are compared through the opponents they share, and the anchor is fixed at 0
(default `random`, a floor that never changes; `--anchor EVAL=PLAYER` picks
another for one eval).

Intervals come from a bootstrap that resamples clusters, so games that share a
seed or a menu count as one draw; a game without a cluster is its own.

Unfinished games: when exactly one model seat stopped for a reason the model
caused (a turn or token limit) and no trace recorded an error or a timeout,
that seat forfeits. A forfeit counts as a win and a loss in the fit but is
reported apart from ordinary ones. Any other unfinished game is skipped, and
skips are reported by reason. A draw counts as half a win for each side, and a
game between two seats of the same player is skipped.

    lab-ratings <eval output dir, trace stream file, or games.jsonl>... \
        --anchor random --anchor menu-taste=<model> --output ratings.json
"""

from __future__ import annotations

import argparse
import json
import math
import random
import subprocess
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

MODEL_FAILURES = {
    "max_turns",
    "max_input_tokens",
    "max_output_tokens",
    "max_total_tokens",
    "compaction_failed",
}
"""Trace stop conditions the model itself caused; they forfeit an unfinished game."""

IDENTITY_SETTINGS = ("temperature", "reasoning_effort", "thinking")
"""Sampling settings that are part of a player's identity."""

SKIP_REASONS = {
    "error": "provider or other error",
    "timeout": "timeout",
    "unfinished": "unfinished, no forfeit",
    "mirror": "mirror match",
    "no_match": "no match record",
}
"""Why a record was not rated, by the key the `--output` JSON uses."""

OUTCOMES = ("wins", "losses", "draws", "forfeit_wins", "forfeits")
"""Per-player counts; a forfeit win is a win over an opponent that forfeited."""


@dataclass(frozen=True)
class Game:
    eval: str
    id: str
    players: dict[str, str]
    """Seat to player."""
    winner: str | None
    """The winning seat, or None for a draw."""
    cluster: str | int | None = None
    """Games with the same cluster are resampled together; None is its own."""
    forfeit: bool = False
    """The loser forfeited an unfinished game."""


def player(agent_config: dict) -> str:
    """A model seat's player: its model id plus its endpoint host and the identity
    settings it set."""
    sampling = agent_config.get("sampling") or {}
    base_url = (agent_config.get("client") or {}).get("base_url")
    host = urlparse(base_url).netloc if base_url else None
    settings = ([f"host={host}"] if host else []) + [
        f"{key}={value if isinstance(value, str) else json.dumps(value, sort_keys=True)}"
        for key in IDENTITY_SETTINGS
        if (value := sampling.get(key)) is not None
    ]
    model = agent_config["model"]
    return f"{model} [{', '.join(settings)}]" if settings else model


def read_game(record: dict) -> Game | str:
    """The rateable game in one episode or bot-vs-bot record, else the
    `SKIP_REASONS` key for why it is not rateable."""
    traces = record.get("traces")
    if traces is None:
        match, seats = record.get("match"), {}
    else:
        match = traces[0]["info"].get("match") if traces else None
        seats = {t["info"]["seat"]: t for t in traces}
    if match is None:
        return "no_match"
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
    if any(t.get("errors") for t in seats.values()) or any(
        s == "error" or s.endswith("_error") for s in stops
    ):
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


def games(records) -> tuple[list[Game], Counter[str]]:
    """Rateable games, one per eval and match id (the last record wins), and how
    many records were skipped for each `SKIP_REASONS` key."""
    found: dict[tuple[str, str], Game] = {}
    skipped: Counter[str] = Counter()
    for record in records:
        game = read_game(record)
        if isinstance(game, str):
            skipped[game] += 1
        else:
            found[game.eval, game.id] = game
    return list(found.values()), skipped


def ratings(games: list[Game], *, anchor: str, prior: float = 1.0) -> dict[str, float]:
    """Maximum-likelihood Bradley-Terry ratings on the Elo scale, anchor at 0.

    `prior` adds that many virtual drawn games between every player and the
    anchor, which keeps a player who never lost (or never won) finite and pulls
    thinly played players toward the anchor. It must be positive.
    """
    if prior <= 0:
        raise ValueError("prior must be positive")
    score: defaultdict[str, float] = defaultdict(float)
    played: Counter[tuple[str, str]] = Counter()

    def record(a: str, b: str, a_score: float, weight: float = 1.0) -> None:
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
    opponents: defaultdict[str, list[str]] = defaultdict(list)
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
        converged = all(
            abs(math.log(updated[p] / strength[p])) < 1e-9 for p in strength
        )
        strength = updated
        if converged:
            break
    return {p: 400 * math.log10(s) for p, s in strength.items()}


def intervals(
    games: list[Game],
    *,
    anchor: str,
    prior: float = 1.0,
    samples: int = 1000,
    level: float = 0.95,
    seed: int = 0,
) -> dict[str, tuple[float, float]]:
    """Percentile bootstrap intervals, resampling whole clusters of games, so
    games that share a seed or a menu are drawn together. A player a resample
    leaves out has only the prior's draws with the anchor, so it rates 0 there."""
    rng = random.Random(seed)
    by_cluster: defaultdict[object, list[Game]] = defaultdict(list)
    for i, game in enumerate(games):
        key = ("game", i) if game.cluster is None else ("cluster", game.cluster)
        by_cluster[key].append(game)
    clusters = list(by_cluster.values())
    names = {name for game in games for name in game.players.values()}
    draws: defaultdict[str, list[float]] = defaultdict(list)
    for _ in range(samples):
        sample = [g for c in rng.choices(clusters, k=len(clusters)) for g in c]
        rating = ratings(sample, anchor=anchor, prior=prior)
        for name in names:
            draws[name].append(rating.get(name, 0.0))
    tail = (1 - level) / 2
    return {
        name: (
            values[int(tail * (len(values) - 1))],
            values[int((1 - tail) * (len(values) - 1))],
        )
        for name, values in ((p, sorted(v)) for p, v in draws.items())
    }


def read_records(path: Path):
    """Records from a `.jsonl` or `.jsonl.zst` file, or from every prime-rl trace
    stream, verifiers `traces.jsonl`, and `games.jsonl` under a directory."""
    files = (
        [path]
        if path.is_file()
        else sorted(
            p
            for p in path.rglob("*.jsonl*")
            if p.parent.name == "stream" or p.name in {"traces.jsonl", "games.jsonl"}
        )
    )
    for file in files:
        text = (
            subprocess.run(
                ["zstd", "-dc", str(file)], check=True, capture_output=True, text=True
            ).stdout
            if file.suffix == ".zst"
            else file.read_text()
        )
        yield from (json.loads(line) for line in text.splitlines() if line)


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument(
        "--anchor",
        action="append",
        metavar="[EVAL=]PLAYER",
        help="Player rated 0, for every eval or one (default: random)",
    )
    parser.add_argument("--prior", type=float, default=1.0)
    parser.add_argument("--samples", type=int, default=1000)
    parser.add_argument("--output", type=Path, help="Also write the ratings as JSON")
    args = parser.parse_args(argv)
    anchors = dict(
        a.split("=", 1) if "=" in a else ("", a) for a in args.anchor or ["random"]
    )
    rated, skipped = games(r for path in args.paths for r in read_records(path))
    by_eval: defaultdict[str, list[Game]] = defaultdict(list)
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
        matches = (
            [anchor]
            if anchor in names
            else sorted(n for n in names if n.startswith(f"{anchor} ["))
        )
        if len(matches) != 1:
            parser.error(
                f"anchor {anchor!r} names {len(matches)} players in "
                f"{eval_name or 'unnamed'}; pass --anchor {eval_name}=<player>"
                + "".join(f"\n  {n}" for n in matches)
            )
        (anchor,) = matches
        point = ratings(played, anchor=anchor, prior=args.prior)
        ci = intervals(played, anchor=anchor, prior=args.prior, samples=args.samples)
        record: defaultdict[str, Counter] = defaultdict(Counter)
        for game in played:
            for seat, name in game.players.items():
                outcome = (
                    "draws"
                    if game.winner is None
                    else ("forfeit_wins" if game.forfeit else "wins")
                    if game.winner == seat
                    else ("forfeits" if game.forfeit else "losses")
                )
                record[name][outcome] += 1
        rows = report["evals"][eval_name] = {
            name: {
                "rating": point[name],
                "ci95": list(ci.get(name, (math.nan, math.nan))),
                **{k: record[name][k] for k in OUTCOMES},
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
