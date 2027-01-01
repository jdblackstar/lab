# Deferred hosted measurement

This documents [the original priced design](MODEL_DESIGN.md). It is an unrun alternative to the offline panel. Automatic approval review blocked the first paid launch because sending potentially sensitive game observations and prompts to OpenAI lacked specific approval. No hosted inference or payment occurred. The alternative in this session was local inference. No program below grants permission or overrides review.

## Preflight without an inference service

From the study directory, after the environment setup in [README.md](README.md), run the local checks. `mock` reserves simulated charges only in a separate disposable database. It runs four actual XMage games with fabricated API replies on both seats. On this checkout those outputs already exist, so use `hosted.py mock` to inspect them or collect the mock in a clean replica.

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
.venv/bin/python -m pytest -q tests/test_budget.py
.venv/bin/python budget.py
./local.sh collect.py mock
.venv/bin/python hosted.py mock
```

The estimates in [cost_designs.csv](results/cost_designs.csv) assume uncached service, the rates in [MODEL_DESIGN.md](MODEL_DESIGN.md) and **per-seat per-game** token scenarios. The largest planned allocation in this study (48+32) would be 384 script games and 128 direct games, about $20.64 at 180,000 input and 6,000 generated tokens per seat. At 220,000 input and 16,000 generated tokens the same schedule is $30.08. A game can consume far more than its expectation. The guarantee comes from the [request-level ledger](budget.py). The code uses nanodollars, reserves a full-context maximum for every outbound attempt, retains unresolved reservations and prohibits subsequent phases while receipts remain outstanding. A shortage stops the run. A partial schedule may fail the scientific coverage requirements.

## Conditional procedure for a separately authorized study

Do not use live stages without explicit authorization covering transmission of **both seats' game prompts, public boards, private seat-visible cards and reply histories** to the OpenAI Chat Completions endpoint and paid use on this account. Neither the original spending allowance nor a mock run supplies that approval. Keep internal state files and the opponent's hidden information out of every request. Check current model availability, usage-report semantics, tier, cache writes, token bounds, all effective rates and existing account caps before enabling paid work. Stop if any maximum or authorization is unclear. Prices and model IDs age. The nano model in this particular protocol has a [scheduled retirement](https://developers.openai.com/api/docs/deprecations). A replacement would require a new design.

For an authorized operator in such a future study, these are the stage commands. Use an approved project key through the configured environment. Check receipts and traces between stages. Keep the shared account ledger intact, including unrelated charges and unresolved reservations. Retain failed attempts. The first two paid stages are separate one-block pilot arms at concurrency one. Only go on if the budget and receipt checks succeed and both pilots finish without frequent forfeits.

```bash
set -e
./local.sh collect.py pilot-l --live
.venv/bin/python budget.py
./local.sh collect.py pilot-n --live
.venv/bin/python hosted.py plan
```

The last command checks the pilots against receipts by model, request count and tokens and selects the registered affordable grid point. It includes the pilots in training. No plan means stop. For the next stage freeze the resulting probabilities in a local timestamped commit and examine the ledger before direct play.

```bash
./local.sh collect.py cal-l --live
./local.sh collect.py cal-n --live
.venv/bin/python hosted.py freeze
.venv/bin/python budget.py
```

Only after the freeze and with sufficient remaining headroom for the projected direct cost and concurrent maximum reservations, the measurement and scoring commands would be

```bash
./local.sh collect.py direct --live
.venv/bin/python hosted.py score
.venv/bin/python budget.py
```

An episode-level failure can leave receipt data without a matching game. A missing receipt can leave a full reservation. Preserve both. The offline postprocessor refuses to score a partial grid as complete. The underlying provider response contract, real service behavior and final invoices have **not** been validated by the mock. The analysis uses the original comparison and decision rules and cannot answer a historical Claude head-to-head question.
