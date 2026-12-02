# lab

My eval and RL workspace: three [Verifiers](https://github.com/PrimeIntellect-ai/verifiers) environments that test language models on long, messy, real-world tasks. Each environment is its own package with tests and a detailed README, and each README says what its numbers do and don't mean.

| Environment | What it tests | Format | Status |
| --- | --- | --- | --- |
| [xmage-poc](environments/xmage_poc) | Whether a model can play a full game of Magic: The Gathering in a real rules engine, seeing only what its seat is allowed to see | Multi-turn, about 50 to 70 model calls per game | 100-game results for four Claude models |
| [dbt-debugger](environments/dbt_debugger) | Whether an agent can debug an analytics warehouse from a vague stakeholder report, and say so when there is no bug | Multi-turn tool use in a fresh dbt + DuckDB project, 10 scenarios | Gold and noop checks pass on all 10; no benchmark results yet |
| [menu-taste](environments/menu_taste) | Whether a model can tell how a real catering menu was composed, by picking which of four same-course dishes was taken out | Single turn, multiple choice | Works end to end; the real menus are private and no scores are published |

All three are built on verifiers 0.4 (the v1 API) in a Prime Lab workspace.

## Results so far: xmage-poc

Four Claude models each piloted the same 100 games against `scripted_v1`, a simple scripted opponent, using two fixture decks. Every game finished and passed the recording audit. A win only counts after the audit passes.

| | Haiku 4.5 | Sonnet 4.5 | Haiku 5.5 | Sonnet 5.5 |
| --- | --- | --- | --- | --- |
| Win rate (95% Wilson CI) | 73% (64–81%) | 80% (71–87%) | 90% (83–94%) | 96% (90–98%) |
| Invalid replies (all fixed on retry) | 10 | 0 | 4 | 1 |
| Model calls per game | 52.8 | 58.9 | 62.1 | 68.6 |
| Cost per game at list prices | $0.24 | $0.75 | $0.026 | $0.56 |

Paired on the same 100 games, with an exact McNemar test:

- **Sonnet's lead over Haiku isn't significant in either generation** (p = 0.26 for 4.5, p = 0.07 for 5.5).
- **Each 5.5 model beats its 4.5 predecessor** (p = 0.002 for Haiku, p = 0.0009 for Sonnet). The 5.5 runs also changed settings: default temperature, thinking at its lowest setting, and batch inference.

These numbers describe two fixture decks against a weak opponent, not Magic skill in general. Every figure can be recomputed from the [per-game CSV](environments/xmage_poc/examples/scripted-v1-100-game-results.csv). The exact commands, setting differences and resumed runs are in the [xmage-poc README](environments/xmage_poc/README.md).

## How each environment works

### xmage-poc

- Each game runs in its own JVM through a small Java bridge to the [XMage](https://github.com/magefree/mage) engine. The engine revision is pinned, and the install verifies the runtime's SHA-256 checksums.
- A pilot sees only its own hand and public information. Every game is recorded, and an audit checks that each model prompt matches what that seat was allowed to see.
- The opponent can be a second model seat, or an in-engine random, scripted or XMage AI player.

### dbt-debugger

- Each rollout gets its own temporary dbt project on DuckDB. The agent reads files, runs bounded dbt commands, cites evidence (file spans, sample rows, run history) with dedicated tools, and submits a diagnosis.
- 4 of the 10 scenarios have no dbt bug, so an agent that rewrites a healthy model fails.
- Scoring is deterministic against each scenario's rubric, with no LLM judge. Harnesses that execute code are refused, because a shell could read the bundled answer keys.
- New scenarios pass their own validation gate: JSON Schema, evidence that resolves, and a check that the written ground truth matches the scored rubric.

### menu-taste

- Each question shows a real catering menu with one dish removed. The three wrong options are same-course dishes from the same caterer's other menus, matched on surface features, so wording alone shouldn't give the answer away.
- A score only means something next to no-taste baselines computed on the same questions: shared words, length, style, dish popularity, season, co-occurrence, and a model that combines them.
- A train and eval split holds out whole menu families, to test whether training transfers beyond one caterer's habits. The RL config is written but hasn't been trained.
- The answer key is the dish the caterer served, which isn't always the best fit. The human ceiling hasn't been measured yet.
- By default it runs on a bundled sample of 13 synthetic menus. The real corpus is git-ignored and not in this repo.

## Running it

You need [uv](https://docs.astral.sh/uv/) and Python 3.12. xmage-poc also needs Java 21. Model evals need `PRIME_API_KEY` for Prime Inference, or another OpenAI-compatible endpoint.

Each environment is its own project, so work from its directory:

```bash
git clone https://github.com/jdblackstar/lab && cd lab
cd environments/dbt_debugger        # or menu_taste, xmage_poc
uv sync --extra dev
uv run pytest tests/
```

For xmage-poc unit tests without Java, run `XMAGE_POC_SKIP_DOWNLOAD=1 uv sync --extra dev` to skip the runtime download. `scripts/ci/run_environment_pytests.sh` runs every environment's tests the way CI does.

Check an environment without a model:

```bash
cd environments/dbt_debugger
uv run vf-validate dbt-debugger --runtime.type subprocess   # gold and noop checks, all 10 scenarios
```

```bash
cd environments/menu_taste
uv run menu-taste-validate                                  # answer keys on the synthetic sample
```

Both exit 0 even when checks fail, so read `valid_rate` in the run's `summary.json`.

Model evals go through a pinned prime-rl checkout. From the repo root:

```bash
scripts/prime_rl_eval.sh environments/dbt_debugger dbt-debugger \
  -m deepseek/deepseek-v4-flash -n 2 -r 1 -c 2
```

The eval also exits 0 when rollouts fail. Each environment's README says where errors show up and which flags are safe for its data.

## Layout

```text
environments/   one package per environment: code, tests, README, uv.lock
configs/        eval, RL and prompt-optimization configs; configs/rl/menu-taste.toml is this repo's,
                the other RL configs are examples for stock Verifiers environments
scripts/        prime-rl eval runner, smoke tests, CI helpers
.github/        CI: per-environment pytest, install and validation smoke, xmage runtime release
```

## Not done yet

- No environment is on the Environments Hub yet.
- No environment has been trained with RL.
- dbt-debugger has 10 scenarios and no model results beyond a three-scenario smoke run.
- menu-taste has no published scores and no measured human ceiling.
- xmage-poc has only been scored against `scripted_v1`, with two fixture decks.
