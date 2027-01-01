# dbt-debugger

`dbt-debugger` is a verifiers v1 environment that evaluates models on **data-engineering debugging tasks**: triaging ambiguous stakeholder symptoms, investigating dbt models and sources, collecting grounded evidence, and producing correct diagnoses, including the discipline to recognize false alarms.

## Why

Most data-quality incidents are not syntax errors. They are ambiguous stakeholder reports: "revenue doubled", "bookings are missing", "finance and ops disagree", or "historical spend moved". A useful agent has to inspect the project, reason through dbt model lineage, ground claims in source rows and run history, and know when **not** to rewrite a healthy warehouse model.

`dbt-debugger` packages that workflow as a reproducible Verifiers environment:

- each rollout gets an isolated dbt project backed by DuckDB
- the model can inspect files, run bounded dbt commands, and read debug artifacts
- diagnoses are scored deterministically against scenario-specific rubrics
- evidence is collected interactively, so agents cite project files, sample rows, and run history before submitting a final answer

The goal is not to ask "can the model write SQL from a prompt?" It is to evaluate whether an agent can do the actual analytics-engineering loop: inspect the system, form hypotheses, ground claims, avoid overfitting to noisy symptoms, and submit a reviewable diagnosis.

## What It Measures

- **Investigation behavior**: whether the model explores the dbt project and supporting artifacts instead of guessing from the symptom.
- **Data-engineering diagnosis**: whether it identifies the actual model, join, macro, incremental predicate, source change, or business-definition issue.
- **False-positive control**: whether it can say "no dbt bug" when the warehouse is correct and the discrepancy comes from source restatement, BI filters, or metric semantics.
- **Grounded evidence use**: whether it cites file spans, sample rows, and run history facts that support the diagnosis.
- **Operational robustness**: whether the model can use tools, recover from validation errors, and submit a structured answer.

## Eval Design Principles

This environment is intentionally opinionated about what a good agentic eval should measure.

- **Grounded investigation over answer guessing**: scenarios expose symptoms, project files, sample rows, and run history, but not the answer key. Correctness requires cited evidence, not just plausible prose.
- **False positives are failures**: several scenarios have `has_bug: false`; an agent that always rewrites a dbt model should lose even if its explanation sounds confident.
- **Deterministic scoring first**: there is no LLM judge. Rubrics use explicit accepted-diagnosis variants, model-set checks, evidence satisfiability, and forbidden-claim patterns.
- **Runtime feedback should teach the protocol**: evidence is collected with dedicated tools instead of a brittle string format, so invalid citations fail early and recoverably.
- **Authoring gates protect benchmark quality**: validation checks JSON Schema shape, resolvable evidence anchors, corpus balance, and alignment between human-readable ground truth and the scored rubric contract.

## Implementation Notes

`dbt-debugger` is a native verifiers v1 package (`verifiers>=0.4.0`). The important implementation pieces are:

- `dbt_debugger/taskset.py`: `DbtDebuggerTaskset` (one task per scenario in the selected split), the task's stop condition, deterministic reward/metrics, the `vf-validate` gold check, and `DbtDebuggerEnv`, which pins the run defaults.
- `dbt_debugger/toolset.py`: `DbtDebuggerToolset`, the per-rollout MCP tool server that materializes the dbt workspace and implements the scoped filesystem/dbt tools and interactive evidence collection, plus the shared `DbtDebuggerState`, gold scenario loading, and manifest glob matching.
- `dbt_debugger/scoring.py`: deterministic root-cause/fix/model/evidence scoring and no-bug guardrails, producing an `Audit`; its claim matching, `variant_scores`, `evidence_matches` resolver, run-history filter, and `match_json` parser are shared with the tool server and the validator.
- `validation/validate_scenarios.py`: schema validation plus custom checks that catch impossible evidence and gold/rubric drift.
- `dbt_debugger/scenarios/gold/*.json`: compact incident corpus spanning joins, incremental drift, source schema issues, macros/config, business-definition gaps, and no-bug cases.
- `dbt_debugger/scenarios/train/*.json`: four more public scenarios kept apart from gold for practice or training (`--env.taskset.split train`).

See [`spec/runtime_mapping.md`](spec/runtime_mapping.md) for how a scenario runs: which object owns each piece of it, what the model can see, and how the diagnosis is scored.

## Status

- **Scenario corpus**: Gold JSON scenarios under `dbt_debugger/scenarios/gold/` with schema in `spec/scenario_schema.md`.
- **Runtime**: each rollout gets a per-rollout tool server that materializes a **temporary dbt + DuckDB workspace**, exposes filesystem + bounded `dbt` tools, and accepts **`submit_diagnosis`**. The diagnosis is scored deterministically against explicit `rubric_hints.accepted_diagnoses` plus grounded evidence requirements (no LLM judge).
- **Run defaults** (`DbtDebuggerEnv`): the tools-only `null` harness on the local `subprocess` runtime, capped at 20 model turns. The tool calls in the 20th (final allowed) reply still execute before the cap ends the rollout, so a diagnosis submitted there is stored and scored (stop condition `max_turns`). Harnesses that execute code (such as `bash`) are refused, because a shell on the evaluator host could read the bundled answer keys.

Local execution uses **`dbt-duckdb`** and bundled `sample_data` loaded into DuckDB to match `sources.yml`. No external warehouse is needed.

## Results

Scores are tied to the package version: compare runs only within one version. 0.3.0 changed the scenario content and scoring of 8 gold scenarios ([#63](https://github.com/jdblackstar/lab/pull/63) lists them), so 0.2.0 and 0.3.0 results can't be pooled.

No model results are published yet. The environment, its 10 scenarios, and its scoring are ready to run; a multi-model run over all 10 scenarios is the next step.

## Install

Install from a clone of this repository, from its root:

```bash
git clone https://github.com/jdblackstar/lab.git
cd lab
uv venv --python 3.12 && source .venv/bin/activate
uv tool install prime    # if the Prime CLI is not installed yet
prime env install dbt-debugger
```

`prime env install` resolves the bare name `dbt-debugger` to `environments/dbt_debugger`, so run it from the repository root, and installs into the active virtual environment. To work on the environment itself, `cd environments/dbt_debugger && uv sync --extra dev` instead.

## Layout


| Path                                  | Purpose                                                                    |
| ------------------------------------- | -------------------------------------------------------------------------- |
| `pyproject.toml`                      | Package metadata and dependencies (verifiers, dbt, duckdb, pyyaml)         |
| `dbt_debugger/__init__.py`            | Exports `DbtDebuggerTaskset` and `DbtDebuggerEnv` via `__all__`            |
| `dbt_debugger/taskset.py`             | Task data, task (stop, scoring, gold check), taskset, env defaults         |
| `dbt_debugger/toolset.py`             | Per-rollout MCP tool server: workspace, tools, and shared rollout state    |
| `dbt_debugger/scoring.py`             | Audit of a submission; claim matching; shared evidence resolver            |
| `dbt_debugger/scenarios/gold/*.json`  | Reviewed scenarios (shipped in the wheel)                                  |
| `dbt_debugger/scenarios/train/*.json` | Train split, kept apart from gold (shipped in the wheel)                   |
| `spec/scenario_schema.md`             | Canonical JSON field definitions                                           |
| `spec/authoring_guide.md`             | How to write new scenarios                                                 |
| `spec/runtime_mapping.md`             | How a scenario runs: taskset, tool server, evidence, scoring               |
| `validation/`                         | JSON Schema + `validate_scenarios.py`                                      |
| `tests/`                              | Pytest smoke for workspace, dbt compile, tools, scoring, taskset wiring    |
| `outputs/`                            | Local eval / `vf-validate` runs (ignored by git from repo root `.gitignore`) |


## Validate scenarios

```bash
cd environments/dbt_debugger
uv run python validation/validate_scenarios.py
```

It prints `OK: 10 gold and 4 train scenario(s)` for this release's corpus.

## Unit tests

```bash
cd environments/dbt_debugger
uv sync --extra dev
uv run --extra dev pytest tests/ -v
```

Tests run `dbt compile` per scenario with the dbt installed alongside the running interpreter, so run them through `uv run`.

## Model-free validation

`vf-validate` runs a gold check per task (collect the required evidence and submit the documented ground truth through the real tools; it must strictly pass) and a noop check (an untouched rollout must score 0):

```bash
cd environments/dbt_debugger
uv run vf-validate dbt-debugger --runtime.type subprocess
uv run vf-validate dbt-debugger --runtime.type subprocess --taskset.split train
```

On this release, every scenario passes both checks (`valid_rate` 1.0 in the run's `summary.json`: 10/10 gold, 10/10 noop; on the train split, 4/4 and 4/4). Like every `vf-validate`, it exits 0 even when checks fail, so read `valid_rate`. CI runs it on every pull request through `scripts/smoke_prime_lifecycle.sh`.

## Eval

Evals run through prime-rl's `uv run eval` (verifiers 0.4's `vf-eval` is deprecated in its favor). prime-rl is not on PyPI, so [`scripts/prime_rl_eval.sh`](../../scripts/prime_rl_eval.sh) checks out a pinned prime-rl commit into `~/.cache/prime-rl/`, syncs its Python 3.12 venv, installs this package into it, and forwards the remaining arguments to `uv run eval`. From the repo root:

```bash
scripts/prime_rl_eval.sh environments/dbt_debugger dbt-debugger \
  -m deepseek/deepseek-v4-flash -n 2 -r 1 -c 2
```

The model is served by Prime Inference with `PRIME_API_KEY`. `-c N` pins the concurrency (an API exposes no load metrics to adapt to). Each run writes `outputs/<run.name>/` (`configs/`, `logs/`, and the file monitor's metrics and trace stream under `monitors/file/`). Add `--monitors.prime` to upload the run as a Prime evaluation, and `--output-dir` / `--run.name` to place it. The eval exits 0 even when rollouts error; check `monitors/file/traces/stream.index.jsonl` (`ok`, `num_errors`) or the `Error` share in the `Evaluated dbt-debugger ...` line of `logs/latest/eval.log`.

Filter one scenario:

```bash
scripts/prime_rl_eval.sh environments/dbt_debugger dbt-debugger \
  -m deepseek/deepseek-v4-flash -n 1 -r 1 -c 1 \
  --select.include.ids '["join_fanout_exec_revenue"]'
```

Raise the turn budget:

```bash
scripts/prime_rl_eval.sh environments/dbt_debugger dbt-debugger \
  -m deepseek/deepseek-v4-flash -n 1 -r 1 -c 1 \
  --select.include.ids '["join_fanout_exec_revenue"]' --env.agent.max-turns 25
```

## Configuration


| Knob                               | Description                                                       |
| ---------------------------------- | ----------------------------------------------------------------- |
| `--env.taskset.split train`        | Load the 4 train scenarios instead of the 10 gold ones            |
| `--select.include.ids <id>`        | Keep only the named scenario(s) (file stems under `scenarios/`)   |
| `--env.taskset.difficulty-tier N`  | Keep scenarios of difficulty tier `1`–`4`                         |
| `-n N`                             | Cap the number of tasks                                           |
| `--env.agent.max-turns N`          | Max model turns per rollout (default `20`); tools in the last reply run |


## Tools (model-visible)

- `list_files`, `read_file`, `search_project`: scoped to the temp project and `artifact_manifest.tool_visible_globs` (plus `debug_context/**`, `target/**`, `logs/**` for reads).
- `run_dbt_command`: structured subcommand interface (`parse`, `compile`, `ls`, `run`, `test`, `build`) with explicit selector/resource filters; prompt-controlled flags like `--vars` are rejected. Uses rollout-local `DBT_PROFILES_DIR` and the dbt installed with the tool server's interpreter, with dbt's anonymous usage stats off. Each command runs in a fresh process; the server starts the next one, which spends about 1.5 s importing dbt, while the model works, so a command takes about 1 s once the first one has parsed the project.
- `read_artifact`: same read rules as `read_file` for logs / `target/`.
- `add_file_evidence`: store one `file_span` citation from a project file. Rejects `debug_context/`, `target/`, and `logs/` paths with guidance toward the correct evidence tool.
- `add_sample_rows_evidence`: store one `sample_rows` citation from `debug_context/sample_data.json`.
- `add_run_history_evidence`: store one `run_history` citation from `debug_context/run_history.json`.
- `list_collected_evidence`: inspect the evidence currently stored for the rollout.
- `submit_diagnosis`: `has_bug`, `root_cause`, `buggy_models` (models that must change for a real bug; **must be `[]` when `has_bug` is false**), and `fix`. It uses the evidence already collected with the evidence tools and ends the rollout when accepted. If validation fails, the model can correct the payload and retry. Eval summaries also report audit metrics (e.g. model-list match, evidence coverage, forbidden-claim status) in addition to the primary `diagnosis_reward` (`strict_pass`).

Tools are advertised under these bare names (`TOOL_PREFIX = None`). Workspace paths (`profiles.yml`, the DuckDB file, the project root) live only in the tool server process and never appear in tool schemas.

## Required environment variables

None for the taskset itself. The eval needs the inference key for its client (`PRIME_API_KEY` for the default Prime Inference endpoint).
