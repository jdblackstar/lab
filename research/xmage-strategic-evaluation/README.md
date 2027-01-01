# XMage strategic evaluation

Start with the [technical report](REPORT.md), the [worked tutorial](TEACH_ME.md) or the [next experiment](NEXT_EXPERIMENT.md). [EXPERIMENTS.md](EXPERIMENTS.md) records forecast freezes, outcomes, failures and spending. [PROTOCOL.md](PROTOCOL.md) and its linked addenda specify the tests. All study files live here. The analysis imports the environment and ratings source from this checkout. No changes to either package are required.

## Reproduce the analysis

Run the following from this repository's root. Only the first step needs a Python installation or package downloads. The analysis uses Python 3.12, the workspace source and the compact data in this branch. Assert statements check coverage, provenance and numerical consistency. Keep them enabled.

```bash
cd research/xmage-strategic-evaluation
uv sync --frozen
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
.venv/bin/python -m pytest -q tests
.venv/bin/python reproduce.py
```

`reproduce.py` rebuilds the tables and figures in a temporary directory, compares them with the recorded files and leaves the original forecasts untouched. Use `--save-to private/rebuild-1` to retain a new copy. Use `--baseline` for just the public historical analysis, pilots, decision study and power calculations. No paid API, model downloads, JVM, GPU, access token or private recordings are needed for these steps. A different BLAS implementation, architecture or font renderer can change last digits or PNG bytes. Inspect differences before drawing any substantive conclusion.

Two aggregate audit records, [archive reconciliation](results/archives.json) and [historical opening check](results/opening_archive_check.json), require the separate original private inputs for re-extraction. They are carried through unchanged by the portable rebuild. [The archive tests](tests/test_archive.py) independently recompute the documented forecasts, losses, exact block resampling and receipt costs from the aggregate counts. No private transcripts or receipts are bundled. On the original workstation the optional checks are `.venv/bin/python archives.py` and, with the retained history mirror examples, `.venv/bin/python openings.py --extract --compare-private`. They read the separate sibling archives named in [the log](EXPERIMENTS.md). They do not send anything to a provider.

### What to inspect

| Question | Source and main tables |
|---|---|
| Can I match the original Claude numbers? | [400 public rows](../../environments/xmage_poc/examples/scripted-v1-100-game-results.csv), [historical.py](historical.py), [per-seed omissions](results/historical_loo.csv), [predictions](results/historical_predictions.csv) |
| What changes when the reference moves? | [Package refits with different anchors](results/historical_anchors.csv) and [complete omission grid](results/historical_anchor_loo.csv) |
| Did prompts change actions? | [Probe protocol](PROBE.md), [source manifest](data/probe_sources.csv), [responses](data/probe4.csv) and [contrasts](results/probe_results.csv) |
| Did output format affect cancellations? | [Sample rule](CANCEL.md), [case coverage](data/cancel_cases.csv), [four decision conditions](data/cancel_probe.csv), [contrasts](results/cancel.json) |
| How sensitive is the opening to the question and order? | [Fixed hands](KEEP.md), [mulligan counts](results/keep_counts.csv) and [effects](results/keep_effects.csv) |
| Does the example number in the system prompt matter? | [All eight conditions](results/keep_order_counts.csv) and [paired effects on fresh hands](results/keep_order_effects.csv) |
| Does target choice affect White and Red differently? | [Menu change](results/format_extension.json), [prospective deck contrast](MENU_DECK.md), [predictions](results/menu_deck_forecasts.json), [test](results/menu_deck.json) and [all omissions](results/menu_deck_loo.csv) |
| Where did damage spells go? | [Counts per game](data/aim_games.csv), [paired responses on fixed menus](data/aim_probe.csv) and [paired analysis](results/aim.json) |
| Does the benefit of keeping differ by deck? | [Exploratory design](OPENING_SHIFT.md), [forecasts for Phi](results/opening_shift_forecast.json) and [scores](results/opening_shift.json) |
| Could a first-seat bias explain the misses? | [Seat-swap protocol](ORIENTATION.md), [frozen forecasts](results/seat_forecasts.json), [swaps](results/seat_results.json), [repeats](results/seat_repeats.csv) and [player choices](results/seat_targets.csv) |
| Can the actor's displayed name affect a target choice? | [Factorial design](SEAT_NAMES.md), [eligible Red games](data/name_cases.csv), [eight conditions](results/name_cells.csv), [contrasts](results/name_effects.csv) and [omissions](results/name_loo.csv) |
| Did the damage resolve? Could the winner change? | [Public life transitions](data/damage.csv), [confirmed counts](results/damage.csv), [controlled replay design](REDIRECT.md), [first pass](results/redirect.json), [mismatch diagnosis](data/redirect_labels.csv) and [second pass](results/redirect_normalized.json) |
| Does the script's top model lose to a rival on the same schedule? | [Seat-balanced choice against Phi](RIVAL.md), [predictions from the first tournament](results/rival_forecasts.json), [retest](results/rival.json) and [omissions](results/rival_loo.csv) |
| How do the scalar forecasts perform? | [Primary endpoints](results/primary.json), [local forecasts](results/local_forecasts.json), [local errors](results/local_transfer.csv), [heuristic forecasts](results/bot_forecasts.csv), [heuristic errors](results/bot_transfer.csv) |
| What score range could the fitted scalar predict? | [Hypothetical future samples](results/local_future.csv) and [power scenarios using the local calibration](results/local_power.csv) |
| Do the players respond to a change of attacker? | [Roster sensitivity](results/local_rosters.csv), [paired combat design](TACTIC.md), [engine checks](data/tactic_branches.csv), [responses by condition](results/tactic.csv) and [omissions](results/tactic_loo.csv) |
| Could a losing controller have won immediately? | [Eligibility and proof](FINISH.md), [Red decisions](data/finish_cases.csv), [replays](data/finish_replays.csv) and [counts](results/finish.csv) |
| What scores are possible using only the menu? | [Control design](MENU_ONLY.md), [frequency tables](data/action_counts.csv), [audited play](data/menu_games.csv), [unresolved games](data/menu_stalls.csv), [score differences](results/menu_comparisons.csv) and [action agreement](results/menu_agreement.csv) |
| Do the tables identify the hard deals? | [Repeated games](DEAL_MATCH.md), [corrected estimates](results/deal_match.csv), [predictive checks](results/deal_losses.csv), [sources of error](results/deal_components.csv), [ideal losses](results/deal_risks.csv) and [bounds](results/deal_checks.json) |
| Does the imitation preserve a strong hand-coded policy's results? | [Design](POSITIVE.md), [training frequencies](data/raid_counts.csv), [gaps](results/raid_comparisons.csv) and [coverage](results/raid_summary.json) |
| Could a learned ordering stop helping in the other seat? | [Design](LAYOUT.md), [training choice](results/layout_choice.json), [target counts](results/layout_counts.csv), [seat differences](results/layout_contrasts.csv), [changed winners](results/layout_changes.csv) and [swaps](results/layout_swaps.csv) |
| Does a change in life change the target? | [Design](ONE_LIFE.md), [answer key](data/life_branches.csv), [tracking](results/life_primary.csv) and [effects of prompts and order](results/life_effects.csv) |
| Does knowing when to cast help an imitation? | [Design](TIMING.md), [paired decision](results/timing_primary.json), [action accuracy](results/timing_agreement.csv), [scores](results/timing_scores.csv) and [changes](results/timing_changes.csv) |
| Does the primary agreement decision survive individual shuffles? | [Empirical joint distribution by convolution](primary_sensitivity.py), [all intervals and deletions](results/primary_sensitivity.csv) |
| Which measurements survive alternative specifications? | [Model losses](results/local_metrics.csv), [heuristic losses](results/bot_metrics.csv), [score dependence](results/seed_variance.csv), [same-seed controls](results/difficulty.json), [acquisition comparison](results/allocation.csv) |
| Is there a consistent order? | [Model payoffs](results/local_payoffs.csv), [bot payoffs](results/bot_payoffs.csv), [uniform error](results/ordering.csv), [reference mixtures](results/population.json) |
| How strong a cycle could be hiding in these data? | [All lengths on balanced and role graphs](results/cycle_strength.csv), [simultaneous bounds with and without the script](results/cycle_upper.csv), [algorithm](cycle_strength.py) |
| Does the script help choose a controller against the same peer? | [All 12 common-rival contrasts](results/local_common_rivals.csv), including actual seats, bounds and seed omissions |
| Can one densely measured rating vector predict all rematches? | [Design](REMATCH.md), [package ratings](results/rematch_forecasts.json), [fresh rematches](results/rematch_edges.csv), [tests on two fixed orders](results/rematch.json) |
| Do the strongest heuristic departures repeat? | [Selection rule](CONFIRM.md), [chosen fixtures](results/confirm_forecast.json), [both seat assignments](results/confirm.json) |
| Does role or physical seat explain a discrepancy? | [Fixed assignments](FIXED_ROLES.md), [eight contrasts](results/fixed_roles.csv) and [all seed omissions](results/fixed_roles_loo.csv) |
| Does a second reference help at equal cost? | [Design](SPLIT.md), [heuristic forecasts](results/split_forecasts.json), [fresh scores](results/split.json) |
| What changed under selection? | [Every candidate](results/checkpoints.json), [trajectory](results/trajectory.csv), [prior checkpoints](results/checkpoint_previous.csv), [alternate selectors](results/menu_observed.csv) |
| Which deck improved, and would a common odds shift explain the gains? | [Paired changes by deck](results/checkpoint_decks.csv), [shift diagnostic](results/checkpoint_shift.csv) |
| Can we forecast the effect of changing the controller? | [Fresh intervention](CHANGE.md), [script decision](results/target_choice.json), [forecast](results/target_forecasts.json), [pilot results](results/target_transfer.json) and [omissions](results/target_loo.csv) |
| Could one rule change hurt other matchups? | [Design](UPGRADES.md), [strict training comparisons](results/upgrade_screen.csv), [selected pair](results/upgrade_choice.json), [new shuffles](results/upgrade_retest.json) |
| How much information can a budget buy? | [Simulated power](results/power_transfer.csv), [cycle power](results/power_cycles.csv), [agreement](results/precision.csv), [price scenarios](results/cost_designs.csv) |
| Which trials were counted? | [Integrity checks](integrity.py), [phase counts](results/games.csv), [technical retries](data/attempts.csv) and [pilot summaries](results/pilots_summary.csv) |
| Which local requests were counted? | [Successful responses, tokens and prompts without replies](results/local_usage.csv), with separate counts for technical restarts and decision probes |
| What can be verified in a stopped game? | [Nonterminal observations, actions and emitted prompts](data/prefix_audits.csv), [audit procedure](prefix_audit.py) |
| What made single requests so long? | [Per-phase counts](data/menu_load.csv), [oversized or interrupted decisions](data/menu_tail.csv), [server context errors](data/context_limits.csv), [join](menu_audit.py) and [offline size check](data/allocation_sizes.csv) |
| Can a game stall without any model calls? | [Decision indices and digest](data/script_loop.json), [bounded JVM replay](script_loop.py), [retry sensitivity](results/local_retry_sensitivity.csv) |
| What if every stopped game could go either way? | [Assumptions](CAP.md) and [bounds on the local payoff table](results/completion_bounds.json) |
| Does accounting for matched shuffles help? | [Conditional model](MATCHED.md), [historical predictions](results/matched_history_forecasts.json), [heuristic](results/matched_bot.json) and [local](results/matched_local.json) tests |

[All new schedules](results/schedule.csv) combine the original tournament counts with the later menu experiments. `ordinary` is an audited finish under the intended rules before reaching any limit. `limit_with_prefix` counts operational losses with only a verified prefix. `limit_with_terminal` counts operational losses whose subsequent continuation was audited. `unresolved` has neither a limit nor a terminal score. These four columns sum to `scheduled`. The `terminal_audit` count overlaps the first and third columns. The decision count includes post-limit actions used for auditing. Distinct seed counts use the union across schedules. They describe reuse, without a claim that all shuffles are exchangeable or representative. The table excludes historical imports, retries of interrupted games, replay checks, paired decision probes and engineering checks outside the listed pilot panels.

### Record format

The experimental unit for uncertainty is a **seed block**. The game key within a phase is (seed, left, right, role, seat). Role 0, 1, 2, 3 means the left player uses White/play, White/draw, Red/play, Red/draw. Seat is that player's physical seat. The score is always the left player's. The other player's role is 3 minus the recorded role. A zero score includes a single-seat forfeit by the left player when `forfeit=1`. A score of one then means the right player forfeited. Check `audit` and both stop conditions before interpreting strategy. The `a_` and `b_` columns in model files refer to physical seats. Model calls and probe requests are individual decisions, never independent games.

The [data directory](data/) contains one scored row per new cell. Model-free manifests pin the runtime digests, policy settings and roles. [trace_data.py](trace_data.py) joins private prime-rl records, per-seat tokens, local request digests, engine selections and audit results into the model ledgers. The original benchmark recording may contain a terminal prompt that was never dispatched after a cap. Its count is recorded separately. [panels.py](panels.py) refuses an incomplete, duplicated or unrateable panel. [integrity.py](integrity.py) reconciles recorded game counts independently. All [figures](figures/) derive from the study tables.

In interrupted recordings, `unmatched` counts logged prompts with no successful local reply. A technical rejection and a cap can both leave a prompt unanswered. Token totals include successful local replies only. The small [capacity check](data/context_probe.csv) records RNG seeds and usage for two discarded replies to one long prompt. No paid inference was used. See the [log](EXPERIMENTS.md) for the transition from separate 8,192-token slots to a shared 16,384-token cache.

The portable analysis verifies that the prefix audit covers all unfinished games and that action counts, pending questions and model call counts reconcile. With the original private recordings, run `.venv/bin/python prefix_audit.py` after extracting **all** phases, including any time-based extension, to repeat the underlying projection and prompt checks. Counts include only complete actions. Launches interrupted before the first state have separate controller and deck checks and zero actions. For the incomplete record of a forced pass on 12006, we compare the surviving bytes against the header and complete seat transcript, verify the observation and count no answer. No terminal result or extra action is created.

With the original private runner streams and recordings, a further read-only check reruns XMage's benchmark verifier on every finished local model game, checks its results against the stored audit, reconstructs the rows and compares each compact game and retry ledger byte for byte. The following uses four independent processes. Reduce the worker count on a smaller machine. The five fields after `verified` are the phase, rated game count, finished count, cap count and extra attempt count. The original captures are needed at the paths recorded in the traces.

This took 57 minutes 30 seconds on an i7-13700K while other CPU experiments ran. The final run verified 4,752 finished games, 404 input stops and 21 extra attempts across 33 phases. The portable analysis uses the resulting tables.

```bash
set -euo pipefail
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
.venv/bin/python -c 'from common import OUT, csv_rows
for r in csv_rows(OUT / "games.csv"):
    if int(r["model_seats"]):
        print(r["stage"])' | xargs -r -P 4 -n 1 .venv/bin/python trace_data.py --recheck
```

With those recordings, run `.venv/bin/python menu_audit.py` after the prefix audit to join each model question to its receipt by message digest. This covers all local game attempts including technical interruptions, excluding separate probes. The tail table includes successful requests with at least 8,192 input tokens and questions left pending by an interruption. Blank input means no successful receipt. Seat 0 means A. Character counts cover the user text and the action list within it. Server logs identify an actor and context demand, without a game key. Keep context errors grouped by phase and seat. The portable check reconciles counts, known input totals, interrupted cells and the number of questions available to explain those errors.

The optional `.venv/bin/python allocation_size.py` additionally needs the original GGUFs and pinned `llama-tokenize` binary. It does no inference. This is specific to the eight unanswered Qwen allocation questions and the two-message prompt format in this study. The [size audit](data/allocation_sizes.csv) checks an earlier question against its successful receipt in each game and the **full multiset** of unanswered sizes against server errors for that phase and seat. The shortened notation keeps all labels as ordered columns and shows each index with its values. Expanding it must recover every character of the original list. `fits` includes 96 tokens of reply capacity. No player saw that notation. These diagnostic counts are separate from [actual usage](results/local_usage.csv).

One interruption was in the script's own turn with no missing model answer. The final script transcript entry was truncated. With the environment installed as below and the checked-in data in place, `./local.sh script_loop.py` starts two fresh JVMs, verifies the first 437 menus from a digest and checks the unmodified script on every opponent action. It exercises the repeated sequence zero or 64 times and then passes, checking that control returns to the other seat. This bounded replay needs no private history, GPU or model calls. It never tries to finish the game. The script loop and context failure are technical events in the original data. A new sample need not encounter either of them.

For a model seat, `cast_cancel` counts adjacent cast then cancel decisions on one engine turn, considering that seat's dispatched choices alone. `longest_repeat` counts consecutive such pairs on the same card UUID in the same turn. The IDs stay private. `would_force` counts decisions with exactly one survivor after removing combat deselection. In the pilot and full summaries `always_forced` counts the subset subject to this constraint and adds the one forced keep per Q1K game. `to_zero` counts games with seven accepted mulligans. Pass counts use the reached decision menus, so comparing frequencies across agents need not compare identical positions.

## Collect a new sample

This section is **optional**. Collection takes many hours and regenerates stochastic actions, so expect different scores. The checked-in data are the observed evidence. To replicate, use a separate disposable checkout of the study branch. Keep the recorded outputs there under different names and use empty `data` and `results` directories. A safe preparation on that fresh copy is

```bash
cd research/xmage-strategic-evaluation
uv sync --frozen
(cd ../../environments/xmage_poc && uv sync --frozen --extra dev)
mkdir -p private
mv data private/recorded-data
mv results private/recorded-results
mkdir data results
# Start empty logs for optional model-free retries and the context diagnostic.
for log in attempts context_probe
do
  head -n 1 "private/recorded-data/$log.csv" > "data/$log.csv"
done
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
```

Follow the [environment requirements](../../environments/xmage_poc/README.md), including a supported Java release on PATH or `XMAGE_JAVA_BIN`. This study used Java 21.0.13.1, the v5 release JAR and prime-rl `d61df5690af1ccc2019c844403f8d2f2c5ed3273`. [local.sh](local.sh) runs the environment's Python in its own project and uses the study's scripts. The model-free runner uses the native taskset, bridge, controllers and recording verification. It discards bulk successful recordings after audit except selected examples. Model records stay under `private/`. Keep them there and use no external monitors. Model-free stages can resume the same manifest. Keep diagnostics in `private/failures.jsonl` and record retries in `data/attempts.csv`. Stop if any key, policy, role, audit or budget check fails.

The study wrapper disables HotSpot performance data after a VM lock warning appeared on the bridge's JSON stream. Existing Java tool options override the wrapper's defaults. For a model-free stage with a recorded technical failure, inspect the retained diagnostics, wait for other tasks in that stage to close, then repeat the command with the same manifest. It will retry only missing cells. An engine failure is never a game score.

### Model-free stages

Run from this directory. The worker counts are examples for the study machine. Lower them if needed. Use the forecast steps before direct play, even in a fresh replication. For a new scientific test, timestamp the choices and save the prediction files immutably before proceeding.

```bash
set -e
./local.sh arena.py smoke --workers 2
./local.sh arena.py train --workers 8
./local.sh mirror.py --panel heuristic --workers 2
./local.sh mirror.py --panel history --workers 2
./local.sh mirror.py --panel local --workers 2
./local.sh mirror.py --panel direct --workers 2
.venv/bin/python openings.py --extract
.venv/bin/python botfit.py
.venv/bin/python population.py
.venv/bin/python difficulty.py bot
.venv/bin/python pooled.py bot --freeze
.venv/bin/python matched.py bot --freeze
# Freeze the calibration outputs here.
./local.sh arena.py test --workers 8
./local.sh arena.py seats --workers 8
./local.sh arena.py repeat_a --workers 8
./local.sh arena.py repeat_b --workers 8
.venv/bin/python bot_results.py
.venv/bin/python pooled.py bot
.venv/bin/python matched.py bot
.venv/bin/python repeats.py
.venv/bin/python confirm.py freeze
.venv/bin/python split.py freeze
.venv/bin/python rematch.py freeze
# Save the three selected hypotheses and the fixed-budget forecasts before the new games.
./local.sh confirm.py a --workers 8
./local.sh confirm.py b --workers 8
./local.sh split.py play --workers 2
./local.sh rematch.py script --workers 8
./local.sh rematch.py peers --workers 8
.venv/bin/python confirm.py results
.venv/bin/python split.py results

./local.sh optimize.py train --workers 4
./local.sh optimize.py check
.venv/bin/python selection.py freeze --seeds 64
# Save the trajectory and menu before these fresh games.
./local.sh optimize.py test --workers 8
./local.sh selection.py play --workers 8
.venv/bin/python opt_results.py
.venv/bin/python selection.py results
cp private/recorded-data/upgrade_time.json data/
.venv/bin/python upgrades.py freeze
# Freeze the screen winner before opening any fresh 11000-series outcomes.
./local.sh upgrades.py play
.venv/bin/python upgrades.py results
```

### Offline models

The local study used an existing 12 GB NVIDIA GPU, a Linux x86-64 CUDA 12.8 build of llama.cpp and three public GGUF files. [fetch-local.sh](fetch-local.sh) downloads only pinned software and public weights and verifies SHA-256 values. The guarded mock primes the runner cache. During actual local play the runner uses offline dependency resolution, credential-isolated subprocesses, authenticated loopback, disabled dashboards and locally recorded sampling seeds. There is no paid fallback. The runner's dependency checkout needs to have been installed before offline evaluation. Allow substantial private storage for JVM recordings. The lengthy game runs are the main resource cost.

The optional [two-seat smoke](tests/dual_stop.py) uses two scripts, synthetic usage counts and a real JVM. It checks both possible seats as the only source of an input-cap stop, independent of any model or expense. Keep the calibration outcomes closed until the predeclared controller decision is written. Inspect the plan and error counts after each stage.

```bash
set -e
./local.sh collect.py mock
.venv/bin/python hosted.py mock
./local.sh tests/dual_stop.py run
.venv/bin/python tests/dual_stop.py check
./fetch-local.sh
./local.sh probe_sources.py
./local.sh probe.py both
.venv/bin/python probe_results.py
for phase in smoke4 smoke1 label4 label1 commit4 commit1 commitk commitp cal4 cal1 calp calk
do
  ./local.sh local_models.py "$phase"
  .venv/bin/python trace_data.py "$phase" > "private/trace-$phase.log"
done
.venv/bin/python model_choice.py freeze
# Save the split-sample decision before inspecting either controller's held-out score.
.venv/bin/python prefix_audit.py
.venv/bin/python cancel_probe.py extract
./local.sh cancel_probe.py run
.venv/bin/python cancel_results.py
.venv/bin/python localfit.py
.venv/bin/python opening_shift.py freeze
.venv/bin/python difficulty.py local
.venv/bin/python pooled.py local --freeze
.venv/bin/python matched.py local --freeze
# Freeze all direct probabilities before the first direct game.
./local.sh local_models.py target4
.venv/bin/python trace_data.py target4
.venv/bin/python formats.py results
./local.sh local_models.py direct41
./local.sh keep_probe.py run
.venv/bin/python keep_probe.py results
secondary=(direct4k direct4p directp1 directpk directk1)
for phase in "${secondary[@]}"
do
  ./local.sh local_models.py "$phase"
done
# For replication, reuse the size already chosen in the original experiment.
cp private/recorded-data/direct_coverage.json data/
blocks="$(.venv/bin/python -c 'from local_models import locked_blocks; print(locked_blocks())')"
if (( blocks > 32 ))
then
  for phase in "${secondary[@]}"
  do
    ./local.sh local_models.py "$phase" --extend
  done
fi
for phase in direct41 "${secondary[@]}"
do
  .venv/bin/python trace_data.py "$phase"
done
.venv/bin/python local_results.py
.venv/bin/python primary_sensitivity.py
.venv/bin/python pooled.py local
.venv/bin/python matched.py local
.venv/bin/python model_choice.py results
.venv/bin/python opening_shift.py results
.venv/bin/python orientation.py freeze
.venv/bin/python rival.py freeze
.venv/bin/python difficulty.py results
.venv/bin/python fixed_roles.py
.venv/bin/python allocation.py
.venv/bin/python ordering.py
.venv/bin/python cycle_strength.py
.venv/bin/python rematch.py results
.venv/bin/python combined.py
```

The [coverage rule](COVERAGE.md) protects the 64-block primary. After the first 32 blocks on each secondary edge a single duration decision fixes their common sample. [The lock](data/direct_coverage.json) contains the two elapsed-time inputs to `local_models.sample_size`. Paired comparisons across edges use common blocks. The payoff, omission and transfer tables keep each individual edge's entire sample. In the omission table an empty entry means the indicated seed was never in that particular sample.

### Controller change and order retest

The [target-menu intervention](TARGET.md) uses a disjoint technical pilot and two paired script arms. The [additional pilot](CHANGE.md) uses those script arms and two peers on unrelated shuffles. In the disposable checkout, copy the two original size decisions as below. For a brand new design, `formats.py freeze --blocks N` sets the script size. The original `change.py lock` uses this study's dated wall-clock and storage rule. Reuse the saved size for replication on later dates.

```bash
set -e
cp private/recorded-data/format_blocks.json data/
./local.sh formats.py run
.venv/bin/python formats.py extract > private/trace-format.log
.venv/bin/python change.py decide > private/decision-format.log
# Save the first-half choice before inspecting held-out scores.
.venv/bin/python formats.py results
.venv/bin/python prefix_audit.py
./local.sh keep_probe.py run --retest
.venv/bin/python keep_probe.py results --retest
cp private/recorded-data/change_time.json data/
for phase in targetBaseK targetBaseP
do
  ./local.sh change.py play "$phase"
  .venv/bin/python change.py extract "$phase" > "private/trace-$phase.log"
done
.venv/bin/python change.py freeze
.venv/bin/python menu_deck.py freeze
# Save both forecasts without reading them before playing the two new pairings.
for phase in targetNewK targetNewP
do
  ./local.sh change.py play "$phase"
  .venv/bin/python change.py extract "$phase" > "private/trace-$phase.log"
done
cp private/recorded-data/seat_time.json data/
.venv/bin/python change.py score
.venv/bin/python menu_deck.py score
phases="$(.venv/bin/python -c 'import orientation as o; print(*o.register())')"
for phase in $phases
do
  ./local.sh orientation.py play "$phase"
  .venv/bin/python orientation.py extract "$phase"
done
.venv/bin/python orientation.py results
cp private/recorded-data/rival_time.json data/
phases="$(.venv/bin/python -c 'import rival as r; print(*r.register())')"
for phase in $phases
do
  ./local.sh rival.py play "$phase"
  .venv/bin/python rival.py extract "$phase"
done
.venv/bin/python rival.py results
.venv/bin/python prefix_audit.py
.venv/bin/python menu_audit.py
.venv/bin/python integrity.py
```

The study's optional context diagnostic replayed a specific failed request from the original run. Leave its new log empty unless you run and document a separate check. In a new collection, a different position can be missing or a different policy can win the optimization. Numerical assertions in the manuscript tests and the figure captions apply to the recorded sample. Use the new tables for any fresh interpretation. For the original sample, the two figure programs are run in the correct order by `reproduce.py`.

The [Q4 order follow-up](KEEP.md) uses Q4's first decision on 64 other shuffles from Q4–Q1. Neither probe changes a recorded game. The [seat study](ORIENTATION.md) freezes its predictions before either 12000-series baseline. Its original enrollment command was `.venv/bin/python orientation.py lock --deadline <UTC-deadline-in-ISO-8601>`, after the full pilot game collection. Like the other timing rules, its dates are specific to this study. The [larger next experiment](NEXT_EXPERIMENT.md) uses separate files and entirely new seeds.

Model phases use fresh private directories and refuse to overwrite existing runs. The runner's exit code alone cannot verify the sample. Inspect its plan and index, resolve any technical failures without replacing valid games and retain attributable forfeits. The offline forecasts are specific to these small, constrained controllers. A GPU implementation, batching or context change can alter the sampled decisions even at a fixed request seed.

If a local run stops mid-phase, confirm that the previous processes have stopped and inspect the saved diagnostics. For example, `./local.sh local_models.py cal4 --resume` uses prime-rl's native resume with its compatibility checks and original loopback address. It retains the first valid games, including cap stops, appends request receipts and reruns the missing cells. Then run `.venv/bin/python trace_data.py cal4`. It requires exactly one retained trace per cell, reconciles prompt digests and reports interrupted recording counts and usage separately in `data/cal4_interrupted.csv` if applicable. Unexpected or ambiguous records require manual review. Do not enable resume for a deliberate change in settings.

The optional `.venv/bin/python aim.py --extract` uses the original retained Q4 calibration, Q4/Q4T scripted and peer recordings plus the fixed cancellation probe. The compact analysis `.venv/bin/python aim.py` uses only counts and target categories. It identifies the spell from the previous dispatched cast on the same turn and checks targets against the two players and their battlefield objects. It distinguishes a player from a permanent on that player's side. This diagnostic is specific to the original case set and panel sizes.

The [name probe](SEAT_NAMES.md) is also specific to the original positions. On the original game recordings, in a private replica with empty probe paths, run `.venv/bin/python name_probe.py extract` and `.venv/bin/python name_probe.py check`. The extractor requires the original counts, verifies the same-turn cast, writes a private file of messages and saves only numeric metadata and digests in the compact ledger. The local sampling command is `./local.sh name_probe.py run`. The two offline commands are `.venv/bin/python name_probe.py games` and `.venv/bin/python name_probe.py results`. They use the compact ledgers alone. If applying the design to a new collection, register its own eligibility counts before sampling.

To check whether the chosen player lost life, `.venv/bin/python damage.py --extract` reads the four private Q1K–Q4 passes on 12001–12040. In the compact target ledger, roles and life totals are always from Q1K's perspective. `own` says it selected itself and `both` says both players were offered. `single` requires one matching spell or ability on the stack. `stable` requires an unchanged stack, turn and life totals through mana payment and the two passes. `cleared` requires the next recorded stack to be empty. Blank life totals mean no qualifying follow-up state. The offline command `.venv/bin/python damage.py` reconciles all selections with both seat ledgers per draw and counts exact losses of life after that sequence.

[The hosted design](MODEL_DESIGN.md) documents the blocked feasibility test and [its operator notes](HOSTED.md) describe conditional replication. The default collector is entirely local. No hosted inference is required by any command above. The [budget guard](budget.py) and [offline planner](hosted.py) remain available for a separately authorized study.

To repeat the [single-target intervention](REDIRECT.md) after the life check, run `./local.sh redirect.py --replay`. This needs the original private histories and Java 21. It starts a fresh XMage process for each control and each modified path. The default concurrency is four. A decision of zero in the compact replay table is the unmodified control. Other rows each change just the indicated decision. `sent` counts all actions sent to the new engine, including automatic choices. `score` belongs to Q1K and remains empty if the altered path is unresolved. `opponent_forced` refers only to the opponent's pass between selecting a player and applying damage, with 1 meaning it was the only legal option. `.venv/bin/python redirect.py` reconciles the recorded controls and alternatives with the eligible hits and produces the counts in the portable analysis. A game can have different replay outcomes at different decisions.

The [first pass](data/redirect.csv) compared the full text of allocation labels. Follow it with `./local.sh redirect.py --replay --normalize --workers 3` to diagnose each original projection mismatch and produce the [separate second pass](data/redirect_normalized.csv) on every original case. This treats a verified temporary ID and its prefix as a reference to a visible card, retaining the original order, public attributes, amounts and distinction between copies. Do not replace one result set with the other. `.venv/bin/python redirect.py --normalize` compares them without running new games.

For the [tactical test](TACTIC.md), `./local.sh tactic_sources.py` reproduces paired positions and all eight continuations per eligible seed on the pinned engine. Use a fresh private directory for these inputs. For each pair the system message is identical. The rendered observations differ on exactly three lines, the two tap states and the combat group. Aliases are replaced consistently from a seed-specific sequence. The survival test ends at the next turn. An artificial continuation with passes and one more attack exists solely to permit the full terminal audit. These games do not enter the arena. Check `.venv/bin/python tactic.py check` and save the hashes of both answer-key tables **before** `./local.sh tactic.py run`. The data-only command is `.venv/bin/python tactic.py results`. Column `attacker` is the correct index on the five-option menu. The two creature indices are 0 and 1, the two players 2 and 3, then cancel. In the results, `track` counts shuffles correct on both branches, `reverse` the opposite pair of choices, `unchanged` repeated indices and `neither` no correct choices. The last can overlap the preceding counts.

### A comparison using action kinds alone

The [policy](MENU_ONLY.md) learns a distribution of indices for each list of action kinds and a bit indicating a mulligan. The [count table](data/action_counts.csv) uses 5001–5064 alone. It contains no card or player identifiers. The deterministic priority rule uses only kinds. Run these commands here with the same Java and Python setup as above. Work in a new checkout with empty output paths for `menu_games.csv`, `menu_games.json` and `menu_stalls.csv` when repeating a collection. The supplied frequency table is sufficient. Optional `.venv/bin/python menu_policy.py --extract` needs the private original calibration recordings.

```bash
.venv/bin/python menu_policy.py
./local.sh menu_matches.py --smoke --workers 4
./local.sh menu_matches.py --workers 8
# If collection reports a stall, inspect and verify it as described below.
.venv/bin/python menu_scores.py
```

The collector stops a game before executing decision 8,001, retains its private partial record, processes the rest of the plan and exits with a failure if **any** game lacked a result. Read the progress log and `private/menu_failures.jsonl`. A reproducible script loop remains unresolved. Do not resume that cell as a technical retry. For the recorded blocker loops, `.venv/bin/python menu_stalls.py` checks every decision, projection, transcript and both policies including random draws from the fixed streams, then the last observation with no response. It writes a [separate failure ledger](data/menu_stalls.csv) with no scores. The scorer requires every scheduled job exactly once across the two ledgers. Other failure types require investigation.

Where a cell is unresolved, two rows in the comparison table assign either endpoint **only for sensitivity analysis**. `control_loss` and `control_win` refer to the left control. `control_games` counts the completed games, while the endpoint scenarios have the planned denominator. The [complete-deal analysis](results/menu_complete_deals.csv) drops all other games from each affected shuffle in that comparison, including those of the live model. Cross-validation uses shuffles complete on all six table pairings. Those tests concern different deals from the script comparison.

The controls produced 7,160 audited finishes and eight stalled histories. In three of these the table in B exhausted its 256 choices before the diagnostic continuation stalled. They were Q1 on 6006 and Q1K on 6020 and 6032. The [secondary calculation](results/menu_operational.csv) uses the three earlier budget forfeits for the control scores and repeats cross-validation on all 48 shuffles. The first calculation drops those shuffles on every pairing. Both keep the incomplete games exclusively in the failure ledger. The remaining five cases concern the script on the independent 8100 series. The `tables` totals for calls and stops in [the summary](results/menu_controls.json) count only games with terminal audits. Incomplete games have their own call and stop columns.

The script comparison and the six table pairings share [one ledger](data/menu_games.csv). Here `draw` is a replicate number starting at zero. The ordinary play/draw distinction is in `role`. An actor's `fallback` count is the number of unseen lists with multiple actions. Every nonautomatic choice of the priority baseline goes through that code. A nonempty `stop` records which table exhausted 256 choices before a requested decision. Its operational loss determines `score`. The priority continuation used for an engine audit after such a stop can have a different `terminal_score`. No model ran in these games. The original actors and their tables are distinct policies even though the labels indicate which actor supplied the counts. The study's main tables do not include control games.

[Estimates](results/menu_comparisons.csv) subtract the control score from the actual controller's score, including in the priority row where the comparator is the real Q4. [Deletions](results/menu_loo.csv) omit one whole deal in each comparison, retaining all draws of every other deal. [Predictive losses](results/menu_brier.csv) use the original script BT forecast and the mean of all *other* shuffles for each table matchup, with one virtual draw. [Counts and diagnostic gains](results/menu_controls.json) include paired jackknife intervals for the Brier differences. Each deletion recalculates the cross-validation probabilities. All calculations condition on the original frequency tables and frozen rating predictions.

For the separate action comparison, `.venv/bin/python menu_agreement.py` uses [aggregated held-out counts](data/action_counts_test.csv) and the same training frequencies. Run with `--extract` and a fresh output path to recover the held-out counts from the private original model games. No game outcome or table games enter the calculation. `seen` is the share of calls with a trained signature, `unsupported` the share with zero probability on the observed action after fallback. `draw` gives the probability of matching a recorded index on one fresh draw. `mode` selects the most frequent training index with ties broken downward. `hindsight` is the highest possible fraction matched by any fixed rule on those signatures in that test sample. `skip_forced` removes decisions with one option left after the decoder restrictions. The [separate exploratory slice](results/menu_multiple_targets.csv) retains all lists with two or more target options. These can include cards put back after a mulligan.

### Repeated games and the hand-coded policy check

These stages use the same engine and action sampler. For a fresh measurement, keep the original `action_counts.csv`, local results and menu controls. Use a disposable copy with fresh paths in `data/` for files beginning `matched.`, `matched_stalls` or `raid_`. They use the same setup as the earlier controls. The new collector keeps one result per scheduled job. Before accepting a stalled prefix, it checks all its decisions under the original policies, checks the last pending prompt, and verifies a repeated blocker selection and cancellation. A different failure type stops the check. Completed audits and stalled histories have separate ledgers. An earlier budget stop determines the operational result even if a later audit continuation stalls. The stalled row itself has no final score.

```bash
set -e
for stage in raid_fit raid_test matched
do
  ./local.sh imitation.py "$stage" --smoke --workers 4
done
./local.sh imitation.py raid_fit --workers 8
sha256sum data/raid_counts.csv
# Save these frequencies before starting the independent games.
./local.sh imitation.py raid_test --workers 8
.venv/bin/python positive.py
./local.sh imitation.py matched --workers 8
.venv/bin/python deal_match.py
```

The [Raid training](data/raid_fit.csv) and [test](data/raid_test.csv) ledgers use `choices` for the frequency counts of the original heuristic, empty for its table. Each item gives the mulligan flag, action names, chosen index and count. Earlier caps exclude choices made solely to finish an audit. The analysis reconstructs the training table and produces [test frequencies](results/raid_choices.csv) independently. For the [comparison](results/raid_comparisons.csv), `low` and `high` minimize or maximize the indicated gap over unresolved scores. `complete` keeps only deals with every required operational result. In the first two groups `first` and `second` are the original and imitation win rates. In the difference group they are the Raid and Q4 gaps. [Single omissions](results/raid_omissions.csv) remove one entire deal.

In [the repeated controls](data/matched.csv) the left player occupies A. Scores, decks and initiative in the analysis always refer to Q4. `within_model`, `within_table` and `across` in [the repeated-game comparison](results/deal_match.csv) are mean squared differences of distinct draws, equal to disagreement rates for binary results. `square` subtracts half the sum of the first two from the third. Each estimate averages independently within a complete deal and then across deals. [Deletions](results/deal_omissions.csv) are joint over seats, opponents and roles. In [the loss estimates](results/deal_losses.csv) a positive `gain` means the matched eight-draw forecast had lower Brier loss. The jackknife [refits](results/deal_losses_loo.csv) each cross-validation forecast after dropping one whole shuffle.

[Action agreement](results/raid_agreement.csv) uses each original controller's own held-out calls against the script. For `common_mode` and `common_draw` restrict to signatures with calls by both originals. Compute the relative frequency of each menu within each restricted sample. Weight each menu by the mean of its two frequencies, then apply those common weights to each controller's mode accuracy and expected sampled accuracy. Neither measure uses the result of a game.

The [exploratory decomposition](results/deal_components.csv) uses products over different shuffles holding rival, seat and role fixed. The squared group differences (`group_means`) plus the variance of the difference within groups (`within`) reproduce the corrected square in the full and no-retry samples. The latter variance also equals `model_variance + table_variance - 2 * covariance`. For the original `within_role_variance` diagnostic in `deal_losses.csv`, the different-shuffle products pair the first model pass with the second. The decomposition uses all four pairings across distinct shuffles, so the two model variance estimates can differ slightly. [Each deletion](results/deal_components_loo.csv) refits the entire decomposition.

[Ideal Brier losses](results/deal_risks.csv) depend only on the repeated model games and two frozen forecasts. `constant` pools the whole Q4 schedule, `rival` holds just the opponent fixed, `group` also holds seat, deck and play order fixed, and `fixture` conditions on the exact deal. The first three use products over different shuffles, the last uses different plays of the same game. Gains are reductions moving down those levels. `star_excess` and `rematch_excess` subtract `rival` from the respective frozen losses. [All deletions](results/deal_risks_loo.csv) preserve both passes per fixture.

### Two ways of ordering player targets

[This stress test](LAYOUT.md) uses the Q1K action table. The candidate never receives the player's name. A separate wrapper uses the public player IDs to present the two player targets in a specified order. For new games keep `data/action_counts.csv` and the setup above. As elsewhere, use a fresh copy without the previous phase ledgers (`data/layout_*`) or training choice (`results/layout_choice.json`). The test checks the frozen choice before playing.

```bash
set -e
./local.sh layout.py fit --smoke
./local.sh layout.py test --smoke
./local.sh layout.py fit --workers 8
.venv/bin/python layout.py freeze
sha256sum results/layout_choice.json
# Preserve that file and the fit ledger before testing.
./local.sh layout.py test --workers 8
.venv/bin/python layout_scores.py
```

The [fit](data/layout_fit.csv) and [test](data/layout_test.csv) record A on the left and B on the right. In these two files `Q1K` identifies its imitation. `draw` specifies which player to put earlier, 0 for A and 1 for B. The `choices` counts include only active, pre-limit moves in the table seat. `offered` counts chances to choose either player. `b_earlier` counts menus with B before A in the engine's own ordering. `earlier` and `later` count chosen positions after the reorder, `own` and `opponent` their meanings. The two sums must agree. The same rules as the other menu controls apply to stalls. Only the table is capped.

The [estimates](results/layout_contrasts.csv) use the imitation's perspective and even weighting of shuffles, roles, seats and rivals within each included group. `absolute` is B first minus A first. `relative` is opponent first minus self first. `opponent_minus_A` and `opponent_minus_B` compare opponent first with the indicated absolute convention. `low` and `high` allow any outcome for unresolved games. The `stop_` columns additionally allow any outcome on a cap. `adj_` gives the Bonferroni intervals on the four specified secondary comparisons. Blanks indicate inapplicable or undefined intervals. [Omissions](results/layout_loo.csv) drop a shuffle in all inputs. The [seat check](results/layout_swaps.csv) holds the same **relative** order on opposite seats, matching the stream and the pilot's deck and initiative. `length_diff` flags a change in turns, decisions or snapshot count. There is no separate game for a relabeling that has to give the same answer on every prompt.

[Paired target opportunities](results/layout_exposure.csv) give one entry per group, seat, color and combination of exposure categories under the two orders. `no_offer` means the imitation never received both player targets, `other_action` that it always chose another action on these menus, `chose_player` that it selected either player at least once while both were available. `gained` and `lost` here are effects of **opponent first minus self first**. In [the absolute comparisons](results/layout_changes.csv) the sign convention is B first minus A first, which reverses that effect in B.

### A single public feature and the most frequent action

For a repeat of [the time-of-casting comparison](TIMING.md), start from the original tables, imitation games, [Raid fit](data/raid_fit.csv) and [test](data/raid_test.csv), with the original `results/raid_choices.csv` present. Only a new Q4 extraction needs the private Q4 recordings. The other steps can use the compact Q4 counts. Use an independent copy without prior `data/timing_games*` to collect new games. Existing `data/casting_*` counts are checked if present.

```bash
set -e
# Optional on the original workstation only
.venv/bin/python casting.py Q4 --workers 1
# Recreate the Raid feature, checking each recovered game against its recorded fields
./local.sh casting.py Raid --smoke --workers 4
./local.sh casting.py Raid --workers 8
./local.sh timing_games.py smoke --workers 8
.venv/bin/python timing_games.py freeze
sha256sum data/timing_games.json
./local.sh timing_games.py play --workers 8
.venv/bin/python timing_scores.py
# Verify capped histories only after the complete comparison
./local.sh timing_stops.py --replay --workers 10
.venv/bin/python schedule.py
.venv/bin/python panel_figures.py timing
```

[Q4 fit](data/casting_Q4_fit.csv) and [Raid fit](data/casting_Raid_fit.csv) give the split counts for multi-action menus offering a cast. `main` is one during the candidate's main phases with an empty stack. [Q4 test](data/casting_Q4_test.csv) and [Raid test](data/casting_Raid_test.csv) support the check of action prediction. Collapsing over the bit must reproduce the corresponding unsplit counts. [The simulator](timing_games.py) only reads the training files. The timing feature reuses the original distribution on all other menus and as a first fallback when a split has no training examples.

[New games](data/timing_games.csv) put the candidate in A against the same script. `mode` plays the most frequent index and `timed` samples the distribution split on the new bit. `timed_mode` does both. The fourth arm, `sampled`, comes from the original control ledgers. All four use a lower-index tie break for any modal decisions. `draw` starts at zero. The [summary](results/timing_scores.csv) counts the choice to start casting, including cases later canceled. Its mean excludes stops and unresolved histories. The [contrasts](results/timing_changes.csv) subtract no timing from timing, or sampling from the mode, holding the other factor fixed. [All deletions](results/timing_loo.csv) and paired resampling use the original shuffles. Cells with an operational limit loss are preserved. The `stop_` columns include extreme assignments of any such loss to either side as an additional sensitivity.

The [cap replay](timing_stops.py) is a diagnostic added after seeing the results. To reproduce the [summary](results/timing_stops.csv) using only the compact [counts](data/timing_stops.csv), run `.venv/bin/python timing_stops.py`. A full engine replay requires equality of each field in the original game record. It preserves every original score. Count only choices made by the imitation before the cap, skipping automatic moves. `pairs` counts a cast followed by a cancellation on the same turn, `longest` counts consecutive such pairs with the same card on one turn, and `run_5` counts histories reaching a streak of at least five. `last_turn` is the turn of the 256th charged choice. `unique_turns` counts turns with a charged choice. `passed` counts all charged passes, including those with no cast available. The engine can continue past that point for the terminal audit. Replays are excluded from [the schedule](results/schedule.csv).

### Winning opportunities in recorded losses

On the original private recordings, `.venv/bin/python finish.py --extract` screens one Red player per nonpilot game using the rules in [FINISH.md](FINISH.md). `./local.sh finish_replay.py --smoke` checks a known targeted win in a separate game on 12020. `./local.sh finish_replay.py` checks the audited losses found by the screen. Use a checkout with both output ledgers absent for a new run. The analysis `.venv/bin/python finish.py` uses only the compact ledgers. As elsewhere, `role` is the **first** actor's role. The Red actor can be either seat. In the case ledger `offered` counts target menus after a matching damage source with no other stack item, `in_range` counts the subset with White at or below the damage amount, and the other decision fields describe the first such choice. `red_score` is the original Red actor's operational score. No change was ever made to a recorded match.

Two supplemental checks use the original screen. The [comparison outside damage range](reach.py) extracts the first Q4 Shock or Lightning Strike at one to three life above the damage and the first at least four above, in every Q4 Red game. A first in-range Pyromancer excludes a later in-range spell from the original case count. In the compact [case and comparison data](data/reach.csv), `white` and `red` are menu indices and `index` the response index. A case-level [match](results/reach_pairs.csv) records other-shuffle counts and White choices for each comparison group. A zero count means the case lacks support. [Aggregate differences](results/reach.csv) average only across matched cases. `table_rate` uses the calibration action frequencies on all case menus. Use `.venv/bin/python reach.py --extract` in a replica with private original histories. The default invocation only needs compact counts.

Run `./local.sh finish_replay.py --wins --workers 3` on the original histories to apply exactly the same winning-line test to games that Red already won. [The ledger](data/finish_wins.csv) is disjoint from the loss check. The new event is an earlier audited win on the same turn with White forced to pass. Run `.venv/bin/python finish.py` to include the [additional summary](results/finish_wins.csv). Both summaries count the same full set of decisions, with their replay fields referring to the respective cohorts.

The [trigger check](finish_triggers.py) uses just the `resolution` stops from both original checks. Run `./local.sh finish_triggers.py --replay --workers 3` after both. It repeats each control and the same original target change, allowing a pair of passes for each verified Monastery Swiftspear prowess trigger before the last pair of passes for the damage. In [the separate ledger](data/finish_triggers.csv), `triggers` counts the additional stack items and `actions` is the number of moves sent in the entire modified game. The [summary](results/finish_triggers.csv) uses `.venv/bin/python finish_triggers.py`. In every replay the `forced` flag by itself is insufficient for verification. A proof requires `status=forced` and a terminal audit. Retain all initial checks and report the supplemental results separately.

The [forecast sensitivity](finish_effect.py) takes only the compact files. After the replay summaries and the original `localfit.py` fit, run `.venv/bin/python finish_effect.py`. The [aggregate](results/finish_effect.csv) and [matchup](results/finish_effect_pairs.csv) rows distinguish original outcomes, the strict proof and the additional trigger check. The code makes a copy of each panel in memory, then awards the verified wins to the Red actor, which may be either player in the game ledger. It counts all proven changes but uses just the original calibration deals and the 48 deals common to all six pairs when refitting and scoring. `saved` counts the decisions avoided in games with the **same** winner.

### Are the player options reachable?

[Aggregated comparisons](data/target_scope.csv) use the same rule as the first-opportunity screen, additionally counting choices at **any** life. The phase names H55 and S55 here denote separate v5, medium-effort recordings on four shuffles. They cannot extend the original samples. Run `.venv/bin/python target_scope.py` for the reconciliation. Run `.venv/bin/python target_scope.py --extract` only with the private recordings of the six script phases, [archived medium-effort pilots](archives.py), repository history including the historical system message and a fresh destination. Each group counts all games, games with a decision of this type, actions and distinct games choosing each target category. A first opportunity is selected before restricting the menu.

[The index analysis](aim_index.py) uses the separate [immediately preceding cast](aim.py) rule on Shock and Lightning Strike. No single-stack restriction. Use `./local.sh aim_index.py --positions --extract` in the replica with the six controller phases, game recordings, local request logs and private cancellation probe prompts. This includes the environment's `completion_action` on each alternative. [Positions](data/aim_positions.csv) are keyed to the first eligible cancellation probe in each game by seed and role. [Decision rows](data/aim_indices.csv) list target categories in order, followed by the cancel action. `answers` is the number of legal literal replies checked, `index` the original selection. The portable `.venv/bin/python aim_index.py` checks each group's outcomes against the previous counts and recomputes [the probe splits](results/aim_fixed.csv) and [index summaries](results/aim_indices.csv). `white_here_only` counts opposing-player choices unique to this response format at the same order. `white_order_only` counts such choices unique to this order at the same format.

### Change one life point or two menu entries

The [single-digit study](ONE_LIFE.md) uses fresh engine shuffles. Run this optional collection from the study directory in the same disposable checkout with fresh output paths. It shares the pinned JVM, GPU and sampling setup of the paired attacker study. The portable analysis uses the included numeric tables in `data/`.

```bash
set -euo pipefail
./local.sh life_sources.py --check 99101
./local.sh life_sources.py
.venv/bin/python one_life.py check
sha256sum data/life_cases.csv data/life_branches.csv
# Record the answer key before collecting any replies.
for actor in Q4 Q1K Phi Q4T
do
  ./local.sh one_life.py run "$actor"
done
.venv/bin/python one_life.py results
.venv/bin/python integrity.py
```

The builder keeps complete paired prompts only in `private/life_sources/`. For each attempted deal the [public inventory](data/life_cases.csv) records seat and initiative (cell 0–3 for A/play, A/draw, B/play and B/draw), eligibility, identical decision numbers and indices, and normalized message digests. In the [eight continuations](data/life_branches.csv), `life` is White's starting life at the choice, `choice` the original target index. `win_now` records an immediate win. `survived` indicates play continued to the next turn. `red_win` covers either outcome since we attack with Fire Elemental on the extra turn. Response flags cover resolution and combat in the turn of the decision. The no-response group requires no further choice of a response besides passing for either player on **any** of the eight lines. The later attack exists for a terminal audit. These are constrained continuations.

Each `life_<actor>.csv` records one answer per controller, deal, starting life, cue and menu order. `repeat` is a second copy of the ordinary prompt with the original order and sampling seed. `index` uses the option numbers **as presented**. When `swap=1` reverse the exchange of indices 0 and 4 to recover the original action. An invalid index earns zero in the first count and enters the upper bound on correctness. [Original-order totals and tests](results/life_primary.csv) use ordinary prompts only. [All conditions](results/life_counts.csv) and [single deletions](results/life_loo.csv) count pairs and individual answers separately. [Paired effects](results/life_effects.csv) use within-deal semantic switches. A blank bootstrap interval means no empirical variation. The same underlying deals supply each experimental condition.

The later breakdown `.venv/bin/python life_targets.py` joins each commitment to the engine's verified line in `life_branches.csv`. In [the counts](results/life_targets.csv) `red` means the acting player, `own_creature` means Fire Elemental, and `upper` credits every unresolved choice as if it won. [For transitions](results/life_transitions.csv) `level` gives the layout (0 or 1) when changing life and the opponent's life (2 or 3) when changing layout or repeating. Transitions run from two to three, from ordinary layout to swapped, or from first scheduled replicate label to repeat. Dispatch order was randomized.
