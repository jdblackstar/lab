# xmage-poc examples

## `scripted-v1-100-game-results.csv`

One row per game and model for the four published 100-game runs against `scripted_v1` ([Results](../README.md#results-claude-vs-scripted_v1-100-games-each)). Every number in that section except the truncated/errored counts can be recomputed from this file.

| Column | Meaning |
| --- | --- |
| `model` | `claude-haiku-4-5`, `claude-sonnet-4-5`, `claude-haiku-5-5`, or `claude-sonnet-5-5` |
| `seed` | Game seed, 7 to 31 |
| `pilot_deck` | `white` (`deck_a`) or `red` (`deck_b`) |
| `pilot_play_order` | `play` or `draw` |
| `result` | `win` or `loss` for the pilot |
| `model_calls` | Model calls in the game, including retries after invalid replies |
| `invalid_replies` | Replies that were rejected and retried; `unparseable_replies` counts those that could not be parsed as one answer |
| `fallbacks` | Decisions answered with the fallback action after every retry failed |
| `auto_forced` | One-option prompts answered without the model |
| `auto_passed_priority` | Pass-only priority prompts answered without the model |
| `input_tokens`, `output_tokens` | Tokens across the game's model calls |
| `cost_usd` | Cost as paid, from token counts with no cache discounts |
| `pricing` | `list` or `batch` (half of list), the price `cost_usd` uses |
| `minutes` | Wall-clock minutes for the game; for the 5.5 runs this is mostly batch waiting |

## `pilot-walkthrough.md`

A play-by-play of one recorded game (seed 17) from October 2026, with an agent choosing White's moves interactively against `scripted_v1`. It shows what a recording contains and what a seat sees. It predates the current prompts, registered-deck context, automatic priority passing, and the fixture decks (commit `a722770` replaced them after this recording), so it is a protocol demonstration, not a benchmark result.
