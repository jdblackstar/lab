# lab

Evals for language models, built as [verifiers](https://github.com/PrimeIntellect-ai/verifiers) v1 environments for Prime Intellect's [Environments Hub](https://app.primeintellect.ai/dashboard/environments). Each eval is its own installable package with deterministic scoring, checks that run without a model, and CI.

| Eval | What it tests | Type | Results |
| --- | --- | --- | --- |
| [`xmage-poc`](environments/xmage_poc) | Playing one seat of a two-player Magic: The Gathering game in the [XMage](https://github.com/magefree/mage) engine, seeing only its own hand and public information | Multi-turn game, one model call per decision | Four Claude models, 100 games each, against a scripted opponent (below) |
| [`dbt-debugger`](environments/dbt_debugger) | Debugging a dbt + DuckDB project from an ambiguous stakeholder report: investigate, cite evidence, diagnose, and recognize false alarms | Multi-turn tool use | None yet |
| [`menu-taste`](environments/menu_taste) | Picking which of four dishes was removed from a caterer's menu, judged on balance, pacing, season, and service | Single-turn multiple choice | None yet; the real menus are private (see below) |
| [`sql-traps`](environments/sql_traps) | Answering an analytics question with one DuckDB query that avoids a classic trap: join fan-out, NULLs in an average, duplicate events, a UTC vs local day, or a late refund | Single-turn text-to-SQL | None yet |

## Results: xmage-poc against `scripted_v1`

Each model piloted the same 100 games against `scripted_v1`, a simple scripted opponent, with two fixture decks, balanced over deck and play order. Every game finished and passed the recording audit.

| | Haiku 4.5 | Sonnet 4.5 | Haiku 5.5 | Sonnet 5.5 |
| --- | --- | --- | --- | --- |
| Win rate (95% Wilson CI) | 73% (64–81%) | 80% (71–87%) | 90% (83–94%) | 96% (90–98%) |
| Cost per game at list prices | $0.24 | $0.75 | $0.026 | $0.56 |

What these numbers do and don't show:

- **Each 5.5 model beat its 4.5 predecessor** on the paired games (exact McNemar p = 0.002 for Haiku, 0.0009 for Sonnet). **Sonnet's lead over Haiku is not significant in either generation** (p = 0.26 and 0.07).
- **Thinking was off.** Neither generation used extended thinking. The 5.5 models ran at their lowest thinking setting and without temperature control, which is not their default configuration, so the 4.5-to-5.5 comparison includes those setting changes.
- **The runs used older code.** All four ran on runtime `xmage-runtime-v3`, the 5.5 runs at commit `bd0ea88`. `main` pins `xmage-runtime-v5`. The changes since are not meant to affect play against `scripted_v1`, but the results have not been reproduced on `main`.
- **The opponent is weak and the sample is small.** 100 games per model against a scripted baseline, on two simple decks. These numbers describe this setup only.

Every number can be recomputed from the per-game [`results CSV`](environments/xmage_poc/examples/scripted-v1-100-game-results.csv). The [xmage-poc README](environments/xmage_poc/README.md#results-claude-vs-scripted_v1-100-games-each) has the full tables, settings, costs, and reproduction commands.

## Data and status of the other evals

- **dbt-debugger** ships 10 reviewed incident scenarios, including false-alarm cases, plus 4 training scenarios kept apart from them, with deterministic rubric scoring and no LLM judge. Gold and noop checks pass on every scenario. No model results are published yet.
- **sql-traps** generates its warehouses from seeds, so it ships no data. Each of its 5 traps has a gold query and the naive query a careless analyst writes, and the reward requires matching gold on two warehouses, so a hard-coded number fails. Gold and noop checks pass on every task. No model results are published yet.
- **menu-taste** is built for a corpus of real catering menus that is private, shared under an NDA, and not in this repository. Only a sample of 13 synthetic menus (93 questions) is public, so the eval and its tooling run end to end, but scores on that sample mean nothing, and no scores on the real corpus are published.

## Quickstart

You need [uv](https://docs.astral.sh/uv/), Python 3.12, and git. xmage-poc also needs Java 21 to play games.

```bash
git clone https://github.com/jdblackstar/lab.git
cd lab
uv venv --python 3.12 && source .venv/bin/activate
uv tool install 'prime==0.14.0'    # the Prime CLI pinned to CI's verifiers-v0.4-era version, if not installed yet

prime env install menu-taste       # or dbt-debugger, sql-traps, xmage-poc
menu-taste-validate                # model-free check of the bundled answer keys
```

Run `prime env install` from the repository root: it resolves each bare name to its directory under `environments/` and installs into the active virtual environment. Each environment's README covers its own validation commands, arguments, and data rules.

To evaluate a model, use [`scripts/prime_rl_eval.sh`](scripts/prime_rl_eval.sh). It runs prime-rl's `uv run eval` at a pinned commit, serving the model through Prime Inference with `PRIME_API_KEY`:

```bash
export PRIME_API_KEY=...
scripts/prime_rl_eval.sh environments/menu_taste menu-taste \
  -m deepseek/deepseek-v4-flash -n 3 -r 1 -c 3 --output-dir outputs/menu-taste --run.name smoke
```

The eval exits 0 even when rollouts fail, so check each run's trace index as the environment README describes.

## Repository layout

| Path | Contents |
| --- | --- |
| [`environments/`](environments) | One project per eval, each with its own `pyproject.toml`, `uv.lock`, README, and tests |
| [`packages/ratings/`](packages/ratings) | `lab-ratings`, a tool that fits Elo ratings from the match records the evals write to their traces |
| [`configs/`](configs) | Eval configs for xmage-poc; GEPA config for menu-taste; RL configs for menu-taste and xmage-poc |
| [`scripts/`](scripts) | The pinned prime-rl eval runner, an OpenAI-compatible proxy to Anthropic's Message Batches API, the XMage runtime build, and CI smoke tests |
| [`.github/workflows/`](.github/workflows) | Tests for every project, Prime install and validation smoke tests, and the XMage runtime release |
| [`.prime/skills/`](.prime/skills) | Agent skills for building and evaluating environments, copied unchanged from verifiers v0.4.0 |
| [`AGENTS.md`](AGENTS.md) | Conventions for coding agents working in this repository |

## Development

```bash
scripts/ci/run_environment_pytests.sh    # each project's tests in its own environment, as CI runs them
uv run ruff check .                      # lint
scripts/smoke_prime_lifecycle.sh         # prime env install + vf-validate for every eval
```

## License

[MIT](LICENSE). The skills in [`.prime/skills/`](.prime/skills) are copied from verifiers under its MIT license ([notice](.prime/skills/LICENSE)). The XMage runtime that xmage-poc downloads bundles third-party libraries under their own licenses, listed in [`THIRD-PARTY-NOTICES.txt`](environments/xmage_poc/xmage_poc/runtime/THIRD-PARTY-NOTICES.txt). This project is not affiliated with, endorsed, sponsored, or approved by Wizards of the Coast. Magic: The Gathering and its card names and text are property of Wizards of the Coast LLC.
