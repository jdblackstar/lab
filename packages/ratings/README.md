# lab-ratings

Rates models and bots from every lab eval on one Elo scale, with a Bradley-Terry fit over all their games at once. Players that never met are compared through the opponents they share.

```bash
uv run --project packages/ratings lab-ratings <eval output dir | trace stream file | games.jsonl>... --anchor random
```

The command prints each player's rating, a 95% interval from resampling whole games, and its wins, losses, and draws. `zstd` must be on `PATH` to read prime-rl's compressed trace streams.

## What an environment writes

Each trace carries the game in `info["match"]`, and each model seat's trace carries `info["seat"]`:

```json
{"id": "<unique per game>", "bots": {"player_b": "scripted_v1"}, "finished": true, "winner": "player_a"}
```

- `bots` names the seats no model played. Every other seat is the agent whose trace has that `seat`.
- `finished` means the game ended and passed the environment's own checks.
- `winner` is a seat, or `null` for a draw.

A JSON line with a `match` and no `traces` is a bot-vs-bot game. `xmage_poc` writes these records today (see its README), and `xmage_poc.baseline` writes the bot-vs-bot records.

## Rules

- **Players**: a bot's name, or a model id plus the sampling settings that change how it plays (`temperature`, `reasoning_effort`, `thinking`). The same model run with two settings is two players.
- **Anchor**: rated 0, and `random` by default, because a random player is a floor that never changes. Negative ratings are fine, since ratings are only differences.
- **Unfinished games**: when exactly one model seat stopped on a turn or token limit (`max_turns`, `max_*_tokens`, `compaction_failed`) and no trace recorded an error, that seat forfeits. Any other unfinished game, such as one with a provider or connection error or a timeout, is skipped.
- **Draws** count as half a win for each side. A game between two seats of the same player is ignored.
- **Prior**: `--prior` (default 1) adds that many drawn games between each player and the anchor. This keeps an unbeaten player's rating finite.
