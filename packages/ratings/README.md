# lab-ratings

Rates models and bots from every lab eval, one Elo scale per eval, with a Bradley-Terry fit over all of that eval's games at once. Players that never met are compared through the opponents they share.

```bash
uv run --project packages/ratings lab-ratings <eval output dir | .jsonl or .jsonl.zst file>... \
  --anchor random --anchor menu-taste=<model> --output ratings.json
```

Under a directory it reads prime-rl trace streams, verifiers `traces.jsonl` files, and `games.jsonl` files. For each eval it prints each player's rating, a 95% interval from resampling whole games, and its wins, losses, and draws; `--output` writes the same as JSON. `zstd` must be on `PATH` to read prime-rl's compressed trace streams.

## What an environment writes

Each trace carries the game in `info["match"]`, and each model seat's trace carries `info["seat"]`:

```json
{"eval": "xmage-poc", "id": "<unique per game>", "bots": {"player_b": "scripted_v1"}, "finished": true, "winner": "player_a"}
```

- `eval` names the scale. Each eval is fit separately, since a model's skill at one eval says little about another.
- `bots` names the seats no model played. Every other seat is the agent whose trace has that `seat`.
- `finished` means the game ended and passed the environment's own checks.
- `winner` is a seat, or `null` for a draw.

A JSON line with a `match` and no `traces` is a bot-vs-bot game. `xmage_poc` writes these records (see its README), and `xmage_poc.baseline` writes the bot-vs-bot ones. `menu_taste` records each answer as a match against its question, a bot that wins when the answer is wrong, so the question's rating is its difficulty.

## Rules

- **Players**: a bot's name, or a model id plus the sampling settings that change how it plays (`temperature`, `reasoning_effort`, `thinking`). The same model run with two settings is two players.
- **Anchor**: rated 0 in each eval, and `random` by default, because a random player is a floor that never changes. Negative ratings are fine, since ratings are only differences. `--anchor EVAL=PLAYER` sets one eval's anchor, such as a model for `menu-taste`, which has no `random` player.
- **Unfinished games**: when exactly one model seat stopped on a turn or token limit (`max_turns`, `max_*_tokens`, `compaction_failed`) and no trace recorded an error, that seat forfeits. Any other unfinished game, such as one with a provider or connection error or a timeout, is skipped.
- **Draws** count as half a win for each side. A game between two seats of the same player is ignored.
- **Prior**: `--prior` (default 1) adds that many drawn games between each player and the anchor. This keeps an unbeaten player's rating finite.
