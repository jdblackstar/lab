# lab-ratings

Rates models and bots from every lab eval, one Elo scale per eval, with a Bradley-Terry fit over all of that eval's games at once. Players that never met are compared through the opponents they share.

```bash
uv run --project packages/ratings lab-ratings <eval output dir | .jsonl or .jsonl.zst file>... \
  --anchor random --anchor menu-taste=<model> --output ratings.json
```

Under a directory it reads prime-rl trace streams, verifiers `traces.jsonl` files, and `games.jsonl` files. It prints how many records it skipped and why, then for each eval each player's rating, a 95% interval from resampling clusters of games, its wins, losses, and draws, and its forfeit wins and forfeits apart from those; `--output` writes the same as JSON (`{"skipped": {<reason>: <count>}, "evals": {<eval>: {<player>: {...}}}}`). `zstd` must be on `PATH` to read prime-rl's compressed trace streams.

## What an environment writes

Each trace carries the game in `info["match"]`, and each model seat's trace carries `info["seat"]`:

```json
{"eval": "xmage-poc", "id": "<unique per game>", "bots": {"player_b": "scripted_v1"}, "finished": true, "winner": "player_a", "cluster": 7}
```

- `eval` names the scale. Each eval is fit separately, since a model's skill at one eval says little about another.
- `bots` names the seats no model played. Every other seat is the agent whose trace has that `seat`.
- `finished` means the game ended and passed the environment's own checks.
- `winner` is a seat, or `null` for a draw.
- `cluster` (optional) groups games that are not independent, such as the games of one seed block in `xmage_poc` or the questions cut from one menu in `menu_taste`. A game without one is its own cluster.

A JSON line with a `match` and no `traces` is a bot-vs-bot game. `xmage_poc` writes these records (see its README), and `xmage_poc.baseline` writes the bot-vs-bot ones. `menu_taste` records each answer as a match against its question, a bot that wins when the answer is wrong, so the question's rating is its difficulty.

## Rules

- **Players**: a bot's name, or a model id plus the endpoint host it was served from (`client.base_url` without its port, such as `host=openrouter.ai`, so a local proxy moved to another port stays one player) and the sampling settings that change how it plays (`temperature`, `reasoning_effort`, `thinking`). The same model run with two settings, or through two providers, is two players, since providers can serve the same id differently.
- **Anchor**: rated 0 in each eval, and `random` by default, because a random player is a floor that never changes. Negative ratings are fine, since ratings are only differences. `--anchor EVAL=PLAYER` sets one eval's anchor, such as a model for `menu-taste`, which has no `random` player. A bare model id names that model's player when the eval has only one; when it ran with several hosts or settings, the error lists them and you pass the full name.
- **Intervals**: a percentile bootstrap that resamples clusters, not games, so paired games do not make an interval look tighter than the evidence supports.
- **Unfinished games**: when exactly one model seat stopped on a turn or token limit (`max_turns`, `max_*_tokens`, `compaction_failed`) and no trace recorded an error or a timeout, that seat forfeits. A forfeit counts as a loss in the fit but is reported in its own column, so a model that runs out of turns is not mistaken for one that plays badly. Any other unfinished game, including an episode that failed before a model took its seat, is skipped.
- **Skips** are counted by reason: `error` (a provider or other error), `timeout`, `unfinished` (no single seat forfeited), `mirror` (both seats the same player), and `no_match` (no match record, such as a rollout that failed before scoring).
- **Draws** count as half a win for each side.
- **Prior**: `--prior` (default 1) adds that many drawn games between each player and the anchor. This keeps an unbeaten player's rating finite.
