# sql-traps

`sql-traps` is a single-turn text-to-SQL environment (verifiers v1) about the mistakes that make an analytics query run cleanly and still return the wrong number. Each task gives the model a small DuckDB warehouse's schema, a few sample rows, and a plain-English question built around one trap. The model answers with one query in a ```` ```sql ```` block.

## What it tests

Whether a model reads the schema and the question closely enough to avoid the query a careless analyst writes. Every task ships a gold query and that naive query. Both run without errors, and they return different answers on the task's warehouse.

## Traps

| Trap | Question | Naive query's mistake |
| --- | --- | --- |
| `fanout_revenue` | October revenue of completed orders with at least one hardware line | Joins `line_items` and sums `orders.amount`, so an order with two hardware lines counts twice |
| `null_average` | Average discount per completed October order | `avg(discount)` skips the NULL rows (orders with no discount) instead of counting them as 0 |
| `duplicate_events` | Checkout events in November | `count(*)` counts redelivered rows; `event_id` identifies an event |
| `utc_day_boundary` | Completed orders per New York day, Nov 1–7 | Casts the UTC `ordered_at` to a date, so late-evening New York orders land on the next day. Nov 1 is also the DST change, and every warehouse has orders that put a fixed UTC−4 or UTC−5 offset on the wrong day |
| `late_refund` | Net revenue of October orders after their refunds | Joins refunds to October orders but keeps only refunds issued by Oct 31, so a refund that lands in November is dropped |

## Warehouses

`sql_traps/warehouse.py` generates every warehouse from a seed with Python's `random`: 40 customers, 600 orders (Sep–Nov 2026, timestamps in UTC), about 1,300 line items, refunds on about 15% of completed orders (1–40 days after the order), and 1,500 events with about 15% redelivered. The schema is the same for every seed. Only the rows change.

A task is one trap on one seed (`<trap>-<seed>`). Its prompt shows that seed's schema with column descriptions, the first 4 rows of each table, and the question.

## Reward and metrics

| Name | Kind | Meaning |
| --- | --- | --- |
| `execution_match` | reward (weight 1) | 1 if the answer's rows match the gold rows on **both** the task's warehouse and a check warehouse, else 0 |
| `sql_error` | metric | 1 if the reply has no ```` ```sql ```` block, the query fails, or it returns more than 10,000 rows |
| `timeout` | metric | 1 if the query hit the 10 s timeout |
| `trap_hit` | metric | 1 if the answer matches the naive query's answer on both warehouses |
| `trivial` | metric | 1 if the answer returns no rows or a single 0, 1 or NULL on the task warehouse |

Metrics are logged and do not count toward the reward.

The check warehouse is the first seed from `seed + 1,000,000` up (at most 20 candidates) whose gold answer differs from the task warehouse's; when none does, the reply is scored `sql_error` instead of crashing the rollout. A number read off the sample rows, or the right answer hard-coded as a literal, therefore fails on one of the two. Rows compare as sets: row order and duplicate rows are ignored, column names are ignored, and column order counts. Numbers compare as floats within half a cent, so `7` equals `7.0` and a value rounded to 2 decimals matches the unrounded one. A timestamp at midnight equals its date; a tz-aware one is converted to UTC wall clock first, so it equals its UTC date.

Each query runs on its own read-only connection to the task's warehouse database file. File access, extensions and settings changes are disabled, memory is capped at 512 MB, the session time zone is UTC, and a query is interrupted after 10 s. An answer must be exactly one statement.

## Results

No model results are published yet.

## Install

Install from a clone of this repository, from its root:

```bash
git clone https://github.com/jdblackstar/lab.git
cd lab
uv venv --python 3.12 && source .venv/bin/activate
uv tool install prime    # if the Prime CLI is not installed yet
prime env install sql-traps
```

`prime env install` resolves the bare name `sql-traps` to `environments/sql_traps`, so run it from the repository root, and installs into the active virtual environment. To work on the environment itself, `cd environments/sql_traps && uv sync --extra dev` instead.

## Run it locally

`SqlTrapsEnv` pins the `null` harness (plain chat, no tools) on the local `subprocess` runtime, with one reply per task. It refuses harnesses that execute code, because a shell on the evaluator host could read the gold queries in this package.

```bash
cd environments/sql_traps
uv sync --extra dev
uv run pytest tests/ -q                                   # gold, naive, literal, errors, determinism
uv run python -m sql_traps.validate 30                    # schema + trap checks on 30 seeds per trap
uv run vf-validate sql-traps --runtime.type subprocess    # gold and noop check per task; check valid_rate in summary.json
```

The validator checks that the naive query, and for two traps other plausible wrong answers (a fixed New York offset, refunds issued in October), all miss gold. The `vf-validate` gold check runs each task's spec through the validator, then grades the gold query (it must score 1) and the naive query (it must score 0 with `trap_hit`). The noop check scores an empty reply, which must not pass.

For evals, use `scripts/prime_rl_eval.sh environments/sql_traps sql-traps ...` from the repo root, as described in the root `AGENTS.md`.

| Knob | Description |
| --- | --- |
| `--env.taskset.seeds-per-trap N` | Tasks per trap, one per seed (default 4, so 20 tasks) |
| `--env.taskset.base-seed S` | First seed (default 0); use fresh ranges for new tasks |

The 20 default tasks are 5 questions, each asked on 4 data seeds. A trap's 4 prompts differ only in their sample rows, so a model's results within a trap move together and are not 20 independent items. Report pass rates per trap (task ids are `<trap>-<seed>`), and measure variance with more rollouts per task (`-r`) rather than more seeds.

## Layout

| Path | Purpose |
| --- | --- |
| `sql_traps/warehouse.py` | Seeded generator, typed DuckDB loader, the traps, task specs, prompt |
| `sql_traps/scoring.py` | SQL extraction, read-only execution with a timeout, result comparison, grading |
| `sql_traps/taskset.py` | Task (finalize, reward, metrics, gold check), taskset, env defaults |
| `sql_traps/task.schema.json`, `sql_traps/validate.py` | Task spec JSON Schema and validator |
| `tests/` | Pytest suite |

## Credits

The design follows [hdawy/bird-sql](https://app.primeintellect.ai/dashboard/environments/hdawy/bird-sql) on the Prime Environments Hub: one query in a ```` ```sql ```` block, the `null` harness on the subprocess runtime, a read-only database with a per-query timeout, a binary reward for a set-equal result, and the `trivial` metric. No code is copied from it; its package ships no license. The typed DuckDB loader, the JSON Schema plus validator pattern, and the `vf-validate` gold check are adapted from `environments/dbt_debugger` in this repository.
