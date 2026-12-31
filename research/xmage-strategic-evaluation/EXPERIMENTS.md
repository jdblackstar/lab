# Experimental log

All times UTC. [Protocol 1](PROTOCOL.md) is the initial frozen design. Subsequent entries distinguish exploratory analyses, prospective tests and deviations.

### Where to check the timing

These checkpoints refer to the local research branch. The right column identifies a commit containing the relevant data. Some analyses were locked after play had started but before the held-out outcomes were opened. The chronological entries distinguish these cases. Times are in December 2026.

| Question or decision | Recorded UTC | Local checkpoint | Where the outcomes appear |
|---|---|---|---|
| [Heuristic estimates](results/bot_forecasts.csv) and [population tests](results/population_forecasts.json) | 29, 09:40:26 | `873e6cc` | `d2dbc46` on 2001–2128 |
| [Heuristic optimizer trajectory](results/checkpoints.json) | 29, 10:44:40 | `a308677` | `c17971d` on 4001–4128 |
| [Specific misses and reversals to retest](results/confirm_forecast.json) | 29, 14:27:53 | `d2dbc46` | `220fc4f` |
| [Decision about forced opening keeps](results/model_choice_forecast.json) | 29, 15:11:55 | `4c67a93` | Peer data in `1c12cb3` |
| [All six direct model matchups](results/local_forecasts.json) | 29, 15:12:38 | `ff8bfa3` | `f9ac6d8` and `1c12cb3` |
| [Heuristic upgrade chosen for harm retest](results/upgrade_choice.json) | 29, 23:26:38 | `c17971d` | `7618b62` |
| [Seat exchange predictions](results/seat_forecasts.json) | 30, 04:46:39 | `a533039` | First exchanged seats in `ff96fdf` |
| [Effect of a decoder change](results/target_forecasts.json) and [alternative by deck](results/menu_deck_forecasts.json) | 30, 13:25:17 | `3436e1b` | Q4T against peers in `9d62c34` |
| [Other two orientations against Phi](results/rival_forecasts.json) | 30, 15:33:39 | `515165b` | `50d30bb` |
| [Paired attacker decisions](data/tactic_cases.csv) and [answer key](data/tactic_branches.csv) | 31, 04:26:54 | `46cd86a` | `87687ab` |
| [Frozen action frequencies](data/action_counts.csv) for the [menu control](MENU_ONLY.md) | 31, 04:38:33 | `87687ab` | `6b8400f` |
| [Paired life choices](ONE_LIFE.md) and [answer key](data/life_branches.csv) | 31, 06:37:04 | `882e050` | `5687aa5` |
| [Raid vs its imitation](POSITIVE.md) and [menu frequencies](data/raid_counts.csv) | 31, 07:48:42 and 08:15:49 | `16b93b3` and `22d43a8` | `2eaf3ac` |
| [Two model and eight imitation plays per fixture](DEAL_MATCH.md) | 31, 07:48:42 | `16b93b3` | `3d51c08` on 12001–12040 |
| [Orders of player targets](LAYOUT.md) and [training selection](results/layout_choice.json) | 31, 08:19:18 and 11:18:47 | `a2dc685` and `ac5128a` | `7321d60` on 42001–42128 |
| [Casting feature and modal play](TIMING.md) and [training manifest](data/timing_games.json) | 31, 09:11:01 and 14:50:09 | `d4e9363` and `4ff4742` | `5df0c39` on 8101–8228 |

For example, from this directory in the original Git checkout, `git diff --exit-code ff8bfa3 HEAD -- results/local_forecasts.json` checks whether the six saved forecasts changed. The portable analysis independently refits the predictions from the calibration panels. It does not need Git history.

### 2026-12-29 07:13–07:19 · Inventory and design

Created isolated branch research/xmage-strategic-evaluation-20261229 from clean main ef6285b. Read workspace instructions, environment and ratings source, model pilot and proxy. Checked live PRs #73–76 by GitHub CLI after the connector failed to find even known PRs. Local remote-tracking tips were stale. Did not apply or edit them. SHA-256 of the v5 JAR starts 01807a4d, build metadata 430edda4. Java 21.0.13.1 available outside PATH. Pinned prime-rl checkout exists. The only workspace eval is an OpenAI dry run. See protocol for additional local archive inventory. Inspected filenames, run settings and controller metadata only for possible holdouts. No inspection of their winners, summaries, stream status, lengths of play or ratings.

The default script is a weak single opponent with answer-order and timing biases. The game pairs repeat shuffles across seats and agents. Models may differ in settings, context, attempts and provider failures. The star cannot test additive odds. A fixed ordering of physical seats could matter, an easy opponent compresses differences, and selection on a small fixed sample can mimic improvement. These threats motivated the separate tests, independent seed sets, mirror and sensitivity analyses.

Read official pricing and model documentation. A metadata-only GET of the configured OpenAI model list confirmed access to both named candidates. No inference or new paid compute. No existing batch ledger present at inventory. Initial cumulative incremental spend $0, outstanding $0, nominal remaining $50. No Anthropic key in this project's environment. No external credentials imported.

### 07:20–07:24 · Reproduction and archive predictions

Initial protocol recorded at 07:20:33 UTC, commit a53ad0f. Offline uv could not lock its read-only cache, then could not resolve the cached matplotlib wheel. Installed isolated Python 3.12 dependencies via PyPI and locked them. First sandboxed vf-validate failed creating its runtime cache. Rerun with cache access yielded one unchecked gold and noop each, no errors, valid_rate null. This revision has no task-level checks. This is not validation of gameplay. Instead, played a v5 scripted benchmark smoke on 99001 (341 decisions, 343 snapshots, Python audit passed), then ran scripts/smoke_xmage_poc_eval.py with the pinned prime-rl runner on 99002, benchmark self_play with injected invalid replies. Its 72 local endpoint requests passed history, deck, HTTP-vs-prompt, fallback and audit assertions.

Regenerated the four published scores, one-draw anchored ratings and six direct forecasts from the CSV (historical.py, 50,000 joint resamples). One additional calibration panel was opened as planned, random vs scripted first 200 only. Scripted won 183 with no draws. Before test inspection, the scripted forecast for the next 800 is 183.5/201 = .912935, alongside the original .90. Using only the 84 games on seeds 11–31, the supplementary Haiku 5.5 and Sonnet 5.5 medium forecasts are 76.5/85 = .900000 and 80.5/85 = .947059. The 100-row 5.5 summary files have fields for auditing historical completion. They are not independent extra games.

### 07:24–07:29 · Archive reveal and model-free readiness

Opened after commit 36b5170. In the next 800 games scripted won 682, with a large color split. Haiku medium scored 15/16. Sonnet medium originally had 13 wins and three failed episodes, all with an invalid model-history reply audit error. Compared d6c0b9b with main. Only the system wording and allowance for an empty assistant message changed in the relevant Python package. Re-applied the current verifier with the historical string read by AST, without changing a game or weakening any other check. All 32 passed, Sonnet now 15/16. This is a post hoc recovery sensitivity. All 400 duplicate winners matched, plus the 200 separate 5.5 summary rows including token counts, attempts and audit statuses. See results/archives.json. No private trace committed.

The first blocked-cache validation process kept retrying and was stopped after the separate successful launch. The sandbox blocked 32 unit-test loopback fixtures. Ratings unit tests passed (10). The full engine test rerun has loopback access. The first process pool could not make a forkserver socket. Retrying with local socket access gave 28/28 audited engineering games on 99011, 1.54 wall seconds/game with six workers. Switched to spawn to avoid the extra local socket. No research seeds used. See DESIGN.md for the frozen heuristic panel and optimizer.

### 07:30–07:36 · Calibration launch, power and spending gate

Heuristic forecasts and optimization rules in 18a678a. Launched 5,632 calibration games with eight low-priority workers, disjoint from evaluation. Integration rerun with XMAGE_INTEGRATION=1 completed 122/122, including restoration checks. No change to the environment. Ran power.py (20,000 draws per setting), verified provider price schedules and contexts, and tested the durable account guard on disposable ledgers. The integrated mock yielded four clean episodes and matched all 228 requests across both seats. See MODEL_DESIGN.md for the justification, assumptions, prices and exact exposure bounds. Genuine spend and open reservations are still $0.

### 07:37–07:42 · Hosted attempt rejected. Offline replacement

The system's automatic approval review rejected the command to run pilot-l before execution, citing transfer of potentially sensitive in-game observations and prompts to OpenAI without specific payload approval. No outbound inference, no charges, no reservations, no batch ledger created. No retry to any hosted destination. The four predeclared hosted stages and direct test remain unrun. Local metadata showed an existing consumer GPU. Downloaded two public quantized weights and a CUDA runtime into ignored private/runtime, verified all four SHA-256 digests, and kept all game observations on the same machine. See LOCAL_DESIGN.md. Factored the pinned runner arguments into prime_config.py. Eight guard tests still passed.

### 07:41–07:49 UTC · Local timing pilots and decision probe

The fallback [offline comparison](LOCAL_DESIGN.md) was frozen at 0bd50f1 before the first game. Two separate four-game feasibility panels on seed 99031 ran through prime-rl. Q4 completed 617 valid calls in 116 s, with three input-limit stops. Q1 completed 355 valid calls in 64 s, with two input-limit stops. The runner reported success even on these stops. The first pilot had 558 index-zero replies, 266 combat removals. This prompted [a paired mechanism test](PROBE.md), frozen at fd53d17 before gathering probe examples. Evaluate the same label-first grammar in two further feasibility panels, same seed, 96-token reply cap, original unchanged prompt. Use the action verb and label before object references, truncate at 52 characters, and force the corresponding index. All choices remain legal. Check whether this resolves cycling before freezing the primary controller. These pilot games are excluded from calibration and testing.

### 07:50–07:53 · Search launch and additional timing check

The 64 audited script mirrors for the paired probe yielded 64 development cases (18 land, 46 cast) and 62 removals (all attackers). Two positions missing, retained empty, no substitutions. Launched the scripted-only search with two workers on 3001–3032. Launched both paired probes after the source data. The label4 pilot showed 70 selections and 70 removals on one game before completion. Before further pilots with seed 99031, add a commitment constraint to label-first decoding for both models. After choosing an attacker or blocker it cannot be removed. Every other action remains selectable, including passing and cancelling. Measure the resulting number of forced decisions. This intervention materially changes the controller and can lock in mistakes. Do not interpret it as direct evidence about unconstrained play. Directional expectation is fewer cap stops for both models. All pilot outcomes will be reported separately.

### 07:54–07:55 · Historical sensitivity and trace checks

Restored the bootstrap's exact half-win counts before comparing ties across players. Floating summation had been breaking some genuine ties. For S55 vs H55 the strict fraction above .5 becomes .92416 and ties .04354. No plug-in probability changed and interval differences were below 1e−14. In an exploratory sensitivity reran the coincidence null with each historical seed removed in turn (20,000 permutations per omission). The largest upper-tail estimate was .000450, omitting seed 30. This is evidence of common difficult positions, distinct from relative edge effects. Matched request digests, selections, per-seat usage, plan/index and trace counts in the local pilots. Each completed game required the actual benchmark audit. Single cap stops produced one final recorded but undispatched prompt.

### 07:56–07:58 · Secondary role controls and pilot scoring

With no calibration scores read, added [a common-offset competitor and conditional graph checks](CONTEXT.md) in 3e0df55. A successful per-game role correction need not require player-by-role effects. The implementation drops every observation of a missing edge before fitting the dense predictor. In a synthetic regression test, replacing an entire edge leaves every extrapolated forecast for it unchanged. All 16 current study tests pass.

Both label-only pilots had two forfeits and two completed losses. Q1 chose yes on all seven mulligans in every game with either decoding method, with 28 put-back actions across mulligans (27 model choices and one automatic final card). Check this pattern explicitly in the primary games before attributing transfer to later strategy. The same seed and deterministic-looking choices across settings preclude treating these as independent trials.

### 07:59–08:04 · Irreversible combat pilots

Q4 finished all four games (119 calls, two Red wins). Q1 also finished all four (259 calls, four losses and seven mulligans in each). The timing captures GPU contention with the counterbalanced probe. Used no outcome to discard an agent. At ff812d8 added two further pilot actors, a same-weights opening intervention Q1K and a different family Phi-4-mini-instruct. See [the proposed panel](MODEL_PANEL.md) for their predictions, settings, primary and secondary families and decision rules. The pilot uses its own data and no direct pair. No calibration or direct model games yet. Inference cost remains $0.

### 08:04–08:05 · Decision probe reveal

Both servers completed 1,764/1,764 valid probe requests. Q4 P(index 0) increased .1250 with example 0 vs 1, paired seed bootstrap [.104,.146]. Q1 increased .6895 [.662,.717]. Both six-test Holm p < 1e−15. Giving the non-pass action index 0 had negligible marginal effect on Q4 (−.0039), +.2344 on Q1. Moving the unchanged non-pass action first, instead of last, reduced selection for both (−.267 and −.245), against the expected first-line direction. On the development decisions Q4's example effect was exactly zero in the sample. Its effect came from undo. See results/probe_cells.csv and results/probe_results.csv. No invalid replies. Reordering can create non-ascending lists. The example occurs inside an imperative sentence, so literal compliance is a competing explanation for copying the digit. Paired RNGs reduce variance but do not make these estimates universal properties of a model.

### 08:06 · Enrollment decision

The 99031 Q1K and Phi pilots finished all eight games (two and one wins respectively). The server warned that Phi sliding window attention was disabled in this build. Scope all estimates to this exact stack. Adopted the full [model panel](MODEL_PANEL.md), 64 calibration blocks, 64 test blocks per edge, four local controllers, 10 edges plus a mirror. The data-selected opening hypothesis has its own secondary analyses. No direct model games before the calibration freeze. No incremental charges.

### 08:06–08:14 · Launch and review of analyses

Full model calibration began after f65284c, pinned local inference. The first Q4 cap in calibration was an extended cast/cancel sequence. The anti-undo control does not prevent this. Do not change its grammar or silently rerun forfeits. The scripted mirror began separately. In d69b7ea froze the [reversal selection rule](POPULATION.md) before reading any calibration results from the heuristic panel. Played no direct model games and opened no heuristic validation data. A review of the 99011 implementation traces confirmed early tricks in upkeep for Race and play after blocks for Guard and Raid. The full heuristic analysis passed an end-to-end test on temporary synthetic scores, alongside counterexamples, leakage tests, equality against the D simulation and known equilibrium tests. 27/27 study tests.

### 08:16–08:21 · Independent position proxy

Reviewed the deck-dependent canonical shuffle and compared bridge code and deck files to bd0ea88. The additional secondary study in [DIFFICULTY.md](DIFFICULTY.md) was committed at 6f2e238 before launching fresh scripted mirrors on the three extra panels. The arena change only extends retention of scripted opening examples for this assessment. The question is whether a separate game on the same shuffle adds predictive information beyond knowing the roles. The position proxy is unavailable to the players. Wrote the opening, model and optimization analyses. Ran 31 tests including synthetic balanced panels in temporary directories, with leave-one-out logic, strict audit handling and structural repeats.

### 08:26–08:31 · Selection rule, figures and a technical stop

Recorded [a second optimization question](SELECTION.md) in d6f0e9b before the first search stage completed. That rule only compares members of the menu produced by search. Wrote and visually checked the historical, failure-map, decision and power figures. Aligned all dense calibration models on one virtual draw per spoke, split equally among its four roles. An earlier draft only applied the virtual draw to scalar dense models. No heuristic calibration scores had been examined, and no validation fit had been computed.

The two-worker scripted mirror process exited 143 at 08:29:42 with 108 valid games and one incomplete JSON message on seed 2028 White/play. Cause of the termination is unknown. Preserved the recorded error, private directory and all valid rows. Resumed the same manifest at 08:30:22. The previously missing cell passed the audit on retry, with no changes to the policies or seed. See data/attempts.csv. Check for any new errors at panel completion. No inference was used by this control.

### 08:33–08:38 · Historical usage and hosted feasibility

Reconciled the archived 5.5 proxy data with the two completed-game summaries. Recorded receipts number 7,548 S55 and 6,468 H55, compared with 6,860 and 6,206 completed-game calls. Recorded charges $30.496850 and $1.322732 exceed the retained runs' $28.176379 and $1.2753277 by $2.3678753 in total, consistent with the README's rounded $2.37. Two additional failed S55 batches covering 16 requests had no cost receipts. Whether they were billed is unknown. Receipt keys alone do not reconstruct each game's exact replay path. The archive is historical and outside this session's cost.

Implemented the projected-cost grid and post-processing of the optional hosted triangle. Offline recheck of four mock games succeeded. Added tests for legacy account state, outstanding reservations across restarts, allocation and forecast immutability. A test initially failed on importing the HTTP client in the analysis-only environment. Moved that import below the early stop for unsettled requests. All 36 study tests now pass. No additional inference endpoint contacted. Read-only ledger check yields $0 settled, $0 outstanding, $50 nominal remaining and $31 maximum study headroom.

### 08:39–08:42 · Allocation diagnostic

While model calibration is collecting, froze a secondary [equal-seat comparison](ALLOCATION.md). It is a marginal prediction problem for one target pair, using the same scheduled data with additional seed separation. Direct-repeat loss is the cost-of-opportunity comparison. It cannot count as edge transfer. Unit tests invert entire held-out edges, perturb test outcomes, hand-calculate the pooled predictions and check the number of seats. Synthetic end-to-end test at the full size yielded 240, 240, 1,200, 240 and zero model seat-games for the five designs as expected. No new games or charges.

### 08:43–08:46 · Replay and link sensitivity

A skeptical review of the replays prompted a conditional missing-outcome stress test. If all 49 reported S55 replays replace distinct cells, 47–51 wins must be among the 51 uninterrupted cells. Allowing every interrupted game either potential result gives .47 to 1 for the hypothetical full first-draw score. The corresponding H55 range is .83 to .97. These are worst cases conditional on counts from the README. They neither identify the missing results nor invalidate the retained-game estimand. All seven-game combinatorial test cases passed.

The [ordering analysis](ORDER.md) addresses the possibility that one weak reference or a bad link explains apparent failure of a scalar. Locked before new validation or direct play, with no calibration winners inspected. The minimum feasible logistic error passed independent linear programming checks on three synthetic graphs. Nested-interval constraints, simultaneous-region bounds and a constant-edge case passed additional checks.

### 08:46–08:52 · Precision versus rejection

Added low-rate scenarios and independent agreement simulations at ICC .2 (20,000 draws per condition, distinct RNG). The 95% delta interval criterion is a planning approximation to the empirical joint block analysis. In a true .65/.50 transfer problem with 64 blocks per phase, probability of the whole interval lying inside ±10 pp was below .001. At 269/216 calibrated for equal seat cost it was .7973. At .96/.90 it took about 739/294 to reach .7972. This changes the interpretation of a possible negative result. It does not change the sample size or decision thresholds. Checked the analytic covariance against the exact 25-cell distribution. Added numerical manuscript tests after finding and correcting two transcription errors in the new floor-power rows. The published results and public forecasts remain unchanged.

### 08:53–08:59 · Reproducibility and uncertainty review

Ran both tutorial calculations. The hand-derived .7133 forecast and 10/32 block sign test agreed with the package and analysis. For the private random-opponent check the original bootstrap called a default RNG seed twice on different block counts. Replaced it with the independent product of two exact empirical bootstrap laws, computed by convolution of the 25- and 100-block histograms. The gap interval changes from [−.12514, .00689] to [−.12404, .00692], with no change to interpretation. Added the anonymous histograms and receipt input/output totals, so these calculations and pilot losses can be verified without raw private logs. Both aggregate tests passed. The archive extraction rerun matched the budgets and validity checks.

Another JSON parsing error occurred in the 5001–5064 scripted control on 5057 Red/play. The same exception location as the earlier interrupted panel appeared before decision records were present. The other cells continued. This makes a general bridge startup or transport issue plausible, even for the earlier failure. The malformed lines themselves were unavailable. Added private failure-line retention for subsequent model-free jobs, without changing game code or policies.

### 09:00 · First regeneration and model mirror

The original calibration mirror stopped with one reported failure after the planned 256 attempts. Confirmed 255 distinct cells and 5057 Red/play as the sole missing cell. Resumed exactly that cell at 09:00:24, with an audited result at 09:00:34. All 256 cells now pass. See data/attempts.csv. The first portable baseline rebuild from scratch (reproduce.py --baseline) matched all 24 generated artifacts byte for byte. No model inference was involved in the rebuild or mirror.

### 09:01–09:08 · Scoring and graphics checks

Added the primary Holm calculation, measured seed variance ratios and reconciliation of model and model-free game counts. Synthetic panel tests and trial renders in the ignored private directory use arbitrary outcomes. They supply no empirical results. The 256-game calibration mirror and operational pilot records pass the new checker. Lint passes. All 56 study tests pass. Wrote the replication guide and reviewed the provisional figures ahead of the test panels. No new change to the design.

### 09:09–09:11 · Controller choice and receipt matching

The optional hosted postprocessor now requires matching call counts and input and output totals by model and phase, checked on the existing mock and a synthetic cross-seat discrepancy. Passed 13/13 guard and related tests. No real API requests.

Added a [one-step model selection experiment](MODEL_CHOICE.md) using the scheduled Q1 and Q1K games. At this point only Q4 calibration is underway, monitored for runtime and errors. No calibration winners opened. The comparison is feasible without additional requests. The menu, two peer opponents, physical seat in each arm, selection split and two directional tests are fixed. Tested with synthetic ties, a one-seed decision, a harmful choice and cap sensitivity.

### 09:12–09:15 · Historical behavior and second control

Added [conditional hosted operator notes](HOSTED.md). No paid command was executed. The 128-seed heuristic test mirror finished at 09:13:57 with 512 distinct audited cells and 266,558 engine decisions, including the previously recorded retry. The 25-seed historical reconstruction began separately. No heuristic validation games have run.

As a post hoc countercheck to the small-model pilots, extracted aggregate behavior from all 32 re-audited medium-effort archive games. Measured each actual model-addressed decision once despite retries. Of 138 and 130 options to undo a combat selection H55 chose undo twice and S55 never. There were only six and four mulligans in 16 games each. Frequencies of selecting index zero were 270/1,039 and 227/1,143. Agreement with the current script on reached observations was 457/1,039 and 410/1,143. The differing states, presentation, sampling and controllers prevent an attribution to any one factor. See results/archives.json. Only aggregate counts left private storage.

### 09:16–09:27 · CI, first control result and a worker interruption

Ran `scripts/ci/run_environment_pytests.sh` in a disposable copy of the tracked environment, packages, scripts and configurations with the verified runtime. This avoided reinstalling into the project running the games. An offline attempt lacked a cached DuckDB wheel. A second run with an extra UV_LOCKED=1 setting broke two stateful-runtime tests that start their own scripts. With that setting removed the standard CI command passed 132 dbt, 139 menu, 34 SQL, 112 XMage and 10 ratings tests, 427 total with 10 optional XMage skips. A separate XMage run with integration enabled passed 122/122. No model keys, uploads or use of private menu data in CI. Root Ruff passed.

At 09:24:09 all 100 v5 controls on the historical seeds had audited results, 50,036 decisions. Contrary to forecast White averaged .42. The same-role script losing was associated with a rise from 13 to 48 losses per 200 model observations, 18.9 pp [10.2, 27.8] within role, permutation p = .00020. Both first hands matched in 32/32 separate medium recordings. The 400 historical openings are inferred. Coarse land class changes each had intervals spanning zero. This analysis follows the prior inspection of shared losses. See [results](results/historical_difficulty.csv) and [all seed omissions](results/historical_difficulty_loo.csv). The `mirror_direct` control began next, before any local direct play.

The heuristic calibration command exited 143 around 09:24 during seed 1057. The mechanism is unknown. It left 5,008 flushed records and no logged game-level failures. Six temporary recording manifests on 1057 were still present from around the interruption, including one with an engine result. An engine result file alone is insufficient for an audited labeled game. No outcomes consulted. Kept all 5,008 records and resumed the exact manifest's 624 missing keys at 09:26, including any in-flight or unflushed work, using the same 8 workers. Extra attempts at the process boundary cannot be enumerated from this log. No changes to the statistical sample or spending.

### 09:28–09:31 · Local interruption safeguards

The worker interruption motivated checking the pinned prime-rl recovery code. Added an offline-only `--resume` option reusing the stored authenticated loopback port, with the runner's full configuration checks and separate reporting of interrupted recordings. Default mode still refuses existing folders. Two synthetic tests checked addresses, ledger presence and reconciliation of interrupted requests. Reprocessed all 32 pilot games from the private logs, byte-identical to the recorded rows. No pilot was replayed. No live resume needed so far. A manuscript test first detected a second historical table with the same model labels. Split its rows by their numerical fields and checked the new table independently. All 61 study tests passed.

### 09:32–09:33 · Replication control

Added [a control for seat comparisons](SEATS.md) before opening calibration results. A swap can disagree because of engine ordering or ties even without a systematic seat effect. Repeat both orientations on the same 16 validation blocks to identify the baseline disagreement and a repeated estimate of the squared seat effect. Two synthetic tests check all 16 binary outcome combinations, expected values under independent repetitions, draw scores and the conservative treatment of a constant sample. No additional model inference.

### 09:39–09:40 · Heuristic forecast freeze

Calibration closed 09:39:56 with 5,632 distinct audited games, including all 624 pending keys. First access to the research calibration scores at 09:40:06 after checking for absence of validation files. Against the script the heuristic scores were .6484 Race, .8594 Raid, .6484 Guard, .8008 Trade, .7969 Tempo and .5977 Swarm. Raid and Tempo both beat the script as forecast. Race and Guard each had 166 points out of 256 despite their different rules.

Froze [all 60 edge-by-role rows](results/bot_forecasts.csv), SHA-256 `11bbaeeaa9a2b09d32c1c7c222cdde0c409e86e2cbb4679d8f29360379ecd915`. For example, the scalar predicts Race over Guard .500 [.421, .577], Raid over Swarm .803 [.747, .857], Trade over Tempo .506 [.419, .593] and Raid over Tempo .608 [.530, .692] on a balanced game. Brackets are joint 20,000-block-bootstrap calibration intervals. The denser scalar with the entire predicted edge omitted gives .461, .736, .400 and .526 respectively. The [difficulty slope](results/difficulty_bot_forecasts.json) is +1.4434 on the logit scale, with 7,680 probabilities for non-script validation cells.

The [locked selection](results/population_forecasts.json) chooses Trade vs Tempo against the script and the other four, and Raid vs Tempo against the script and Trade. The script edge in the first is only +.39 pp and the Trade margin in the second 4.69 pp. The closest cycle Race → Swarm → Guard → Race has a negative minimum margin of −.78 pp. Thus the 64-block calibration means provide no strict three-cycle. Both the scripted champion and the restricted maximin fit choose pure Raid. Keep all three conjunctions as specified. No search, model calibration, validation or seat scores seen. Incremental spend and reservations unchanged at $0.

### 09:40–09:42 · Validation launch and a tougher baseline

Commit 873e6cc at 09:40:26 precedes `./local.sh arena.py test --workers 8`. First eight returned at 09:40:45. Inspection limited to counts and errors. Opening only the **training** matrix showed a White advantage among the six policies, with a White win rate .5625 for the script mirror. For instance, Race and Guard tied against the script. Against one another Race scored .496 overall, .727 on White, .266 on Red. Trade vs Tempo was .375 on the training panel despite similar anchor scores. These observations are available to the dense and repeat comparators as defined, never the withheld pair in its own missing-edge prediction.

Recorded [a stronger scalar baseline](POOLED.md) before the first 50 validation games had returned. On the same anchor data, estimating shared role effects from all calibration players might be more efficient than relying on mirror games alone. Exclude the entire first 16 validation blocks from this extra comparison only. Preserve the original plan for all tests. No additional games.

### 09:43 · Pooled role forecast

[Plan](POOLED.md) in 55946f5. Fit 6 strengths and 2 offsets to 64 calibration blocks. White play and White draw offsets +.7986 and +.6749 logits, compared with +.2493 for each in the symmetrized calibration mirror. Equal-strength agents therefore have about .690 or .663 for White. [Lock file](results/pooled_bot_forecasts.json) SHA-256 `deb0d1aed8679fae7db2d07e16f50fb1a9b1d8b01b9d7efb7607371c0cb73820`. At the freeze 101/10,752 validation records had landed, well before seed 2017 (record 1,345). No outcomes read. The estimator matched an independent optimizer and symmetric cases in synthetic tests. The 20,000 joint calibration refits converged. No change to primary predictions.

### 09:44–09:45 · Teaching example and calculation checks

Ran the extra pooled comparison on synthetic data at both planned sizes. Verified the unused prefix and the 112- and 64-block scoring slices. Used the real calibration counts for Race and Guard to derive the odds of 8.563 in White/play by hand in [the tutorial](TEACH_ME.md). Checked all twelve probabilities and three means against the frozen file. Corrected two instances of intermediate rounding (White/draw .718477 and the mirror logit .249346). All 66 study tests pass.

### 09:51–09:54 · Sampling sensitivity and swapped seats

At 09:51:57 completed 256/256 script controls for the 6001–6064 local test panel, 147,030 decisions, all audits passed, no retries. No local cross-play games yet. Started the 1,344-game heuristic physical-seat reversal on 2001–2016 with two workers at 09:52:04, concurrent with the original validation. No validation winners inspected.

Post hoc comparison after seeing .42 White in the historical reconstruction. All 345 script-only seed blocks across five panels agreed on winners when exchanging physical seats. On the 320 new seeds White scored .596875 overall, with 87 double losses, 84 splits and 149 double wins over initiative. An exact convolution over draws of 25 seed blocks from those 320 gives .02455 probability of .42 or less and SD .08366. This is a descriptive reference distribution. Verified the convolution against full enumeration on a small artificial example. Eight focused tests passed.

### 09:57–10:00 · Q4 calibration and a loop diagnostic

Q4 finished 256/256 with 13,553 model replies over 6,618 runner seconds, 29,838,504 input and 294,915 generated tokens. The adapter recorded no invalid response, the index no runner errors. Reconciled each request to the actual observation digest, move, actor, usage and runner trace. The 243 finished games passed the benchmark recording audit. For each of the 13 input-cap stops the harness recorded a final prompt it never sent. Operational wins by role were 42, 41, 18 and 19 (120/256 = .46875, paired calibration bootstrap [.4180, .5195]). Finished only 120/243 = .49383. My original .65 intuition was too optimistic. No mulligans, 1,493 choices with a single legal survivor after combat filtering. There were 688 cancels in 1,759 decisions on capped games. The other games had 995 cancels in 11,794 decisions.

Exploration on the Q4 cap recordings found 12/13 with the same cast action value appearing 36 or more times and one where no cast value repeated. The [bridge](../../environments/xmage_poc/bridge/src/main/java/lab/xmage/Channel.java) uses the card UUID as value. To distinguish repeated targeting from recasting a card of the same name, summarize the longest run of consecutive cast/cancel pairs for the same UUID and engine turn in each model seat's own model-addressed decisions. Ignore intervening host or opponent decisions. Also count adjacent same-turn pairs, their share of requests, games with runs of ≥5 and ≥20, and cap stops in the former. This descriptive definition is post hoc for Q4 and pilots, set before checking Q1, Q1K or Phi calibration outcomes or running any direct game. Expect concentration of long runs among caps. A cancel can be a legitimate choice, even a forced one. Count patterns without labeling intent or the value of a different action. No intervention or change to the actors. Q1 calibration is running, with timing counters only.

### 10:00–10:02 · Q4 repetition result

Re-extracted the 32 pilots and 256 Q4 calibration games with per-seat `cast_cancel` and `longest_repeat` counts. Checked every previously recorded column of all nine ledgers and both pilot aggregates against commit 83eb596. All identical. Synthetic tests cover a change of UUID, a changed turn, an intervening pass and an unpaired final cast. [Q4 rows](data/cal4.csv) had 1,652 adjacent pairs, 3,304/13,553 requests (24.4%). Among 13 forfeits the pairs accounted for 1,376/1,759 calls (78.2%), against 1,928/11,794 (16.3%) among completions. Twelve cap games had ≥20 consecutive same-card pairs (range 30–81). The thirteenth had none. Three finished games also reached 20, and 39 reached five. A run is thus neither necessary nor sufficient for a cap. All action IDs remain local.

### 10:05–10:07 · Cancellation contrast frozen

Recorded [CANCEL.md](CANCEL.md) at fc44e5d after observing Q4 calibration and before extracting the decision sample or querying a model on it. Matching the first qualifying target-or-cancel menu from each completed recording to the actual dispatched request gave 240 cases on 64 shuffles. No eligible choice in three completed recordings. Thirteen cap stops lack a completed recording audit and are excluded from prompt replay only. The [case index](data/cancel_cases.csv) retains all 256. There are 83 menus with two choices, 61 with three, 64 with four and 32 with more. No repeated sampling of later cancels on a single trajectory. All 960 counterfactual menus passed parsing checks and the four-cell and ratio estimators passed synthetic tests. The first pilot probe and new test use the same authenticated local client. No external inference or new GPU rental.

### 10:07–10:17 · Fresh decisions and regeneration

After verifying 7,040 MiB available GPU memory, ran `./local.sh cancel_probe.py run` on the existing GPU concurrently with Q1 calibration. This used a separate authenticated offline engine, at most two probe calls in progress and no game runner. It changed calibration throughput. All 960/960 requests succeeded, 1,511,984 input and 15,187 output tokens. Read [paired results](results/cancel.json) at 10:14:24. Among 240 menus, original game cancellations were 91. Fresh cancellation counts were 0 and 0 for the index-only grammar (cancel last and first), 94 and 36 respectively for labels. Label effect in original order +39.17 pp [33.20, 45.27], all deletions 38.14–39.83 pp, Holm p = 1.26e−18. Position interaction +24.17 pp [17.74, 30.64], all deletions 23.21–25.42 pp, Holm p = 5.54e−10. The predicted sign holds, driven by fewer label-mode cancellations when moved first. There was no observed increase under index-only. Both were at least the specified 10 pp.

Post hoc concern about a zero row prompted checking reindexed choices. In all 83 two-option cases index-only chose the target in both orders. On 157 larger menus it retained the original target in only 41, so absence of cancellations is weak evidence about target quality. Label-first preserved the same semantic action in 117/240. The menu order intervention combines numbering and location. It cannot isolate a particular token as the cause. The paired grammar intervention changes the response prefix, semantics and maximum length together. No inference about a win effect from replay.

All 70 study tests passed, including an invalid-response bounds check. The offline baseline regeneration matched all 25 outputs byte for byte in a clean scratch directory. No new provider charges.

### 10:18–10:23 · Isolating a VM startup issue and preparing the intervention

During heuristic validation the first attempt at Guard vs scripted, 2019 White/draw, produced a JSONDecodeError on line 1 column 7. This time the retained malformed line showed a HotSpot `perf,memops` warning about a locked shared performance-data file at JVM startup. No decisions present. The bridge reads JSON from stdout. Earlier cases had the same parse location but the offending lines were unavailable. The failed validation cell remains queued for exact retry after all other scheduled cells finish. No game outcome was assigned. When checking which search stage was running at 10:18:54 a log tail exposed a fragment of two stage-four training values. The automated selection rule, every search stage and evaluation design were already fixed. No optimization evaluation results or validation winners were viewed.

Changed only the study wrapper to disable JVM performance counters on new launches starting around 10:19. Processes already running keep their launch flags. This removes the reason to create a shared VM statistics file. No policy or engine changes. Tested all 28 smoke cases at 99011 afresh. All audits passed. Each outcome and recorded length and action count matched the original smoke, although the earlier smoke predates the policy source freeze and its source hash differs. The wrapper and [target intervention plan](TARGET.md) are in 876f586.

Q4T's integer rule activates on all 240 original probe menus. Unit tests confirm the other menus retain Q4's grammar. Added target-menu counts to all eight pilots and the Q4 calibration rows. Another re-extraction from the raw local recordings gave every prior column unchanged. Q4 calibration had 2,619 target-or-cancel menus including all 1,683 cancels. These are on-policy counts, with repeat exposure. The smaller decision replay sample uses at most one menu per audited game. No new inference on the proposed controller yet.

### 10:43–10:44 · Search trajectory and menu freeze

Closed the last optimization stage at 10:43:52. On 3001–3032 all 1,792 games audited, no failed search cells. Reconstructed the six selections exactly at 10:44:14 from the per-game rows before any optimization or alternative validation files existed. The 14 distinct candidates contain four successive incumbents. Each score below is on the **same 128 training games per policy**, with fresh JVMs for each distinct policy and identical engine seeds. A retained checkpoint reuses that policy's recorded results.

| Decision | Chosen | Points / 128 | Policy change |
|---|---|---:|---|
| Start | P00 | 84 | Starting policy |
| Keep | P00 | 84 | Tie with P01, stay |
| Attack | P00 | 84 | Stay |
| Burn | P08 | 99 | Hold for kills |
| Block | P09 | 103 | Trade |
| Timing | P12 | 106 | Combat |
| Curve | P12 | 106 | Stay |

The training gain was 17.19 pp. This is selected on target noise and strategy together. Locked [the whole trajectory](results/checkpoints.json) with SHA-256 `c4c1114200c5dd1eab9d72cb025205de265ed2614c7419fbc71ad2e5a0bf8b28`. None of the four incumbents is a reference policy. Primary evaluation has 26 distinct edges on 128 fresh blocks, 13,312 games. Locked [the full menu](results/menu.json), 10 other candidates × 5 opponents × 64 seeds × 4 roles = 12,800 extra games, with the specified 32/32 split. Both panels are feasible at the measured CPU throughput. No evaluation of the optimizer yet.

### 10:44–10:51 · Held-out optimization and a failed local request

Started `./local.sh optimize.py test --workers 4` at 10:44:44 after a308677 (10:44:40). The first results landed at 10:45:08. Checked only the progress log. The target, references, incumbents and scores for the training menu all predate the first test cell.

In Q1 calibration the local inference engine rejected a long request with HTTP 400. The adapter returned 424. The pinned runner marked the episode as a provider error. The failed cell was 5049 Red/draw, after 61 replies (96,557 input and 1,193 generated tokens) and before an engine result. The next request at decision 515 had 109 legal allocations and 10,905 input tokens, more than the 8,192 tokens available per slot. No truncated prompt was scored. The valid prior games, including any cap stops, stand. Schedule an exact cell retry with native resume after the first batch closes.

Kept the 16,384-token cache and two slots, enabling `--kv-unified --kv-unified-per-slot 16384 --kv-unified-preempt --no-cache-idle-slots`, so a slot can borrow space. Tested the exact long request concurrently twice on Q1, with sampling seeds 2019 and 2020, on authenticated loopback. Both finished normally (10:48:31). [Two diagnostic receipts](data/context_probe.csv) sum to 21,810 input and 43 generated tokens. Discard both answers for scoring. Use this configuration for newly launched local games, including the retry. Prompts, choices and per-game token limits are unchanged. Batching can change stochastic draws. Count receipts from interrupted games separately. No hosted calls or charges. Q1 and Q1K scores still unopened.

### 10:52–10:54 · Seat check and error decomposition

On the existing four local mock games, reconstructed the deterministic mock replies and artificial token counts for all 228 requests and ran the same per-seat extraction and integrity checks as for real models. All four records listed B first. Using the seat field correctly recovered every action and reward. No new requests. All 72 study tests passed at d098b6a.

A skeptical check before opening heuristic validation winners or playing any local direct games. With finite samples, a perfect prediction of the true probability will still miss the observed win rate. Add a **descriptive** correction to the error tables. For a frozen forecast of an edge mean q, with independent seed averages X over its four roles, report `(mean(X) − q)² − var(X)/B` with the usual sample variance over B seeds. Average over edges. It can be negative. Keep it signed. This estimates the squared error against the *underlying* edge probability, conditional on the fitted forecasts. Leave any calibration error in the score. Verify against products of residuals on distinct seeds. Split each Brier gain versus the marginal star exactly into the gain on role-averaged forecasts and the remaining within-edge gain due to role variation. Use the same pairs and blocks and paired t intervals for differences, with no new rejection claims. Expect most of the heuristic role gain in the second component. The primary procedures are unchanged.

### 10:55–11:01 · Q1 resumed with a complete audit

The test against synthetic products of residuals on all distinct seed pairs passed. Added checks that a zero-variance comparison has no estimated t limits and that even truncated valid episodes retain identical trace IDs, rewards, stop conditions and token counts after a restart. The conservative p-value for unavailable tests is 1 when included in a multiplicity family. All 74 study tests passed.

At 10:58:53 the Q1 calibration guard stopped the queue as intended (256 traces, one error, 12,656 successful replies, 3,693 seconds). At 10:59 used `./local.sh local_models.py cal1 --resume`. Native compatibility checks passed. It preserved all 255 prior valid episodes and added one episode with 76 replies in 57 runner seconds. Checked retained IDs and values both against the prior archive and in the extraction. The [interrupted record](data/cal1_interrupted.csv) exactly matches the diagnosed 5049 case. Count all 12,732 replies including the 61 in that unscored record.

The [retained 256 games](data/cal1.csv), SHA-256 `94b5b0f4eec37b38fa0d17062d0c07d7a74461197529c020c49ef15c1819277e`, had 253 audited finishes, three attributable input-cap stops, no invalid replies or fallbacks, 12,671 responses, 19,451,731 input and 250,415 generated tokens. Winners remain unopened pending the Q1K selection freeze. Phi launched after Q1 at 11:00:09. No direct games. Ledger still at $0 spent, $0 reserved and $50 nominal remaining.

### 11:03–11:06 · Conditional difficulty check

Froze [the conditional logistic diagnostic](MATCHED.md) at 68119c6. In historical calibration the first implementation transposed the controller and role axes, both length four. A check against the original scalar forecasts immediately failed. Corrected the indexing, asserted 73/80/90/96 and verified all six rates and the 1/3/13/22/61 histogram against independent earlier results. Retained the erroneous file privately as a diagnostic, with no use in scoring. This change only affects the historical path. Compared the conditional fit with direct likelihood optimization on synthetic subsets, checked ties and draws, and ran 78 study tests successfully.

Of 100 historical cells, 38 were informative. Five of the six estimated gaps grew. The exception was S55 vs H55, .709 [.457, .869]. In the [heuristic forecast](results/matched_bot_forecasts.json), 117/256 cells contributed information. For example, Raid over Swarm changes from .803 to .948. The Race–Guard tie remains. Predictions fixed at 11:05:12 after 3,365 validation returns, highest seed 2041. No validation scores read. Score this check only on 2065–2128. Forecast SHA-256 `248a29c4d00441c2e2af20aa11b5560dc8bf6252a5c38c817cbf7138e25cf6c6`. [Corrected historical file](results/matched_history_forecasts.json) `635f90c4bf563db865b636430840cea35aa6b9f269fcc23cdeeb9b0656474f5f`. No new games for this comparison.

### 11:07–11:12 · Follow-up sizing and reproducibility

Prepared the [paired controller-change test](NEXT_EXPERIMENT.md), [offline launch and scoring](followup.py) and [power study](next_power.py). This is a **future** study. It occupies no current game or budget. It asks how much the logit change from one fixed intervention carries from the script to two peers after accounting for how Q4 plays each already. The 384 / 192 recommendation targets both a material miss and useful agreement. In 20,000 trials per scenario at within-seed correlation .2, a ten-point negative discrepancy is detected in .945 of simulations with independent peer panels and .837 when both peer results are identical. That is a difference in response dependence, holding seed count fixed. No assumption that matching shuffles causes identical results. At .5 within-seed correlation with identical peers, power falls to .742.

Checked the variance against numerical perturbation of every paired input and the cap bounds against all 64 completions of six synthetic capped games. The launcher accepts the new phases locally and refuses a second freeze or a freeze after seeing test files. The whole study passed 81 tests and an additional manuscript test checks the table against the simulation rows. The portable baseline regeneration now reproduced 27 artifacts byte for byte, with the same two private summary exceptions. GPU and CPU panels continue. No paid requests.

### 11:14–11:18 · Protecting power and checking unequal samples

At 11:14 Phi had 17 returns with 69.1 calls per completed game. Its pilot had 42.25. The two-model rate and game length remain unknown. [Coverage rule](COVERAGE.md) frozen at f61b139 before any model head-to-head game. Keep all 64 blocks for the primary comparison, then collect at least 32 on each of the other five edges. Decide on a single extension from elapsed time only with all direct scores closed.

Checked all three allowed schedules with synthetic data, verifying the unchanged 64-block primary, every per-edge count and omission, and the paired common prefix. Separate batches are joined only after every scheduled seed and role and every local receipt passes the normal checks. Marginal intervals for majority directions use each edge's own sample. The direction tests have no need to pair independent panels. The updated implementation also passed checks on simultaneous bounds for a constructed unequal-size cycle. All 89 study tests passed. No research winners opened in these checks.

### 11:42–11:44 · Additional check on incomplete recordings

Phi had seven truncated episodes among its first 58 returns. After the Q4 cap analysis I wanted a stronger check on what all these players actually saw. On one private Q4 cap recording I invoked the native verifier with `require_finished=False`. It raised `Player transcript differs from delivered input`. That recording has 333 accepted actions, 335 states, 334 delivered observations and 124 logged prompts for 123 successful calls. The final checkpoint and transcript include decision 334. The last logged prompt has no answer. The normal verifier expects observations with corresponding accepted actions. No file edits to make this pass.

Post hoc plan before checking every incomplete record. Use the native observation, state, decision and prompt checks on the original streams, retaining the final unanswered observation and prompt. Verify there is exactly one such item and that it is at the end. No invented response, no claim of an audited terminal result. Expect the completed moves and pending question to pass. Investigate any mismatch and leave the predeclared treatment of stops unchanged. Keep the 240-menu cancellation sample fixed.

### 11:45–11:47 · Unanswered questions reconciled

[Audit code](prefix_audit.py) checked the 25 caps in the completed model pilots, Q4 and Q1 calibration and the single interrupted Q1 attempt. On the capped games it checked 13,105 actions, 13,155 projected states and 3,738 logged prompts. On the interruption, 514 actions, 516 states and 62 logged prompts. Each had one pending observation, with its rendered prompt also checked. Completed commands matched their player transcripts. No change to any outcome, sample membership, initial diagnosis or terminal audit flag.

For negative controls, copied only the relevant transcript into each of two temporary private views of the same recording, sharing the untouched remaining files read-only. On the last delivered observation at decision 334, set `view.opponentHands` to a list containing a synthetic marker. The native observation check rejected it. On the other view appended a question mark to the last user message, leaving the observation alone. The native prompt history check rejected it. Then repeated the positive check on the original, which passed. Added coverage and consistency checks against the numeric ledgers, including tests for deletion, duplication and mismatched counts. All 90 study tests passed. Repeat the audit after the remaining games.

### 12:11 · Physical-seat reversal complete

The second orientation of the heuristic validation panel finished at 12:11:30. Verified 1,344 audited games, 642,374 decisions, 21 pairings on the same 16 seeds and four roles, no technical errors or retries. [Ledger](data/seats.csv) SHA-256 `c2e38d604b72741a698a1acebae81dec996089a5c274215b8913de00ab0fec1d`. Original orientation validation is still running. Started `./local.sh arena.py repeat_a --workers 2` at 12:11:38. No validation scores inspected.

### 12:12–12:13 · Integration check with unequal coverage

In a separate scratch directory, exercised the scoring pipeline on **synthetic** heuristic and model panels with 64 calibration blocks, 64 primary direct blocks and 48 secondary ones. Checked the conditional fit, pooled role fit, seed controls, split-sample acquisition, controller choice, ordering audit and joint endpoints together. The 87 files in that sandbox are diagnostics only. For example, the acquisition comparison used exactly 20 fit and 28 test blocks, the mirror sensitivity had 48 direct omissions, and the primary dependence estimate kept all 64 seeds. No simulated rows entered the study games.

### 12:55–12:58 · Is the package's reference player just a choice of zero?

Post hoc numerical sensitivity, motivated by the anchor prior in the package. Held all the original 400 observations fixed and tried every **observed** anchor at each of the already used prior weights 1, 4 and 10. The ordinary CLI's default random player is absent on this graph. No extra random-vs-script data were needed or combined. The original script-anchored forecast file remains the one nominated before checking results.

Using one draw, the S55–H55 forecast varied from .661454 to .728583. The endpoints anchor S55 and H55 respectively. The corresponding ranges across the 25 individual omissions were .539786–.704269 and .630619–.776852. At a deliberately heavy ten draws, S55 as reference gave .473990, below .5 even after **every** individual deletion. The script reference gave .639241. This is sensitivity to the placement of the virtual draws. No game result or unregularized observation changed. Verified the score equations for all 390 fits (15 full and 375 omissions) to absolute tolerance 1e−5 and independently minimized the penalized logistic loss with the script origin fixed for all 15 full-data settings. The pair probabilities agreed within 3e−6. All four archive tests passed, including the new optimizer comparison. The baseline regeneration now matched 29 files byte for byte, with the same two private summary exceptions.

### 13:54 · New-seed replication rule

At 8c83a73 fixed [three selection rules](CONFIRM.md) for heuristic checks on independent shuffles. No scores inspected on 2001–2128. In the original protocol the fall-back after seeing a striking result was a new-seed test. At the current throughput it looks feasible to test all three questions on 256 additional blocks in both seat orientations. No extra model requests needed.

### 13:54–13:56 · Phi calibration and the cap threshold

The [Phi arm](data/calp.csv) completed after 10,460 seconds with 18,897 replies (40,675,804 input and 430,292 generated tokens). Verified 222 finishes, 34 single-seat input stops, no invalid replies or fallback. Phi scored 41/256 or .160, well short of my .40 prediction. A paired-seed bootstrap of the balanced score gives [.121, .203]. Wins in role order 10, 18, 7, 6. Stops 17, 11, 1, 5. A .185 finished-only score conditions on a selected sample. Extreme reassignment of capped games gives [.160, .293], still below Q4's operational .469. The 13.3% cap rate exceeds the predeclared 10% qualifier. The measured controller is cap limited.

There were 3,441 adjacent cast/cancel pairs (36.4% of requests belonged to such a pair), 149 games with a same-card run of at least five and 17 with a run of at least 20. Of the 34 stops, 32 had a run of five and just four reached 20. Their median longest run was nine pairs. Only two games had seven mulligans. Retain Phi. The Q1K calibration has started. Q1 and Q1K scores remain closed through the split decision. No direct games or paid requests.

### 13:58–14:00 · Checks before any direct model play

All 96 study tests passed including controls that recover a planted reversal, check the two seat orientations on complementary roles, veto a result when one orientation goes the other way, and reproduce cancellation of the variance contributions of two identical scripted score vectors.

At 4ef9f25 added [bounds for arbitrary continuation](CAP.md) after the Phi finding. This lets us ask how much the restricted-game shape depends on scoring an unfinished game. No effect on the spend, original endpoints or sampling. On a synthetic three-player example checked the result against explicit enumeration of all 64 combinations of six stop outcomes, including the extreme errors against the scripted prediction. An all-capped example yields a vacuous [−1,1] error interval as required. Seven structural tests passed.

### 14:02–14:04 · Force a stop in each physical seat

Because the attribution rule matters for direct play, ran eight disjoint two-seat games with [two scripted mock endpoints](tests/dual_stop.py) through the real pinned runner, local adapter and JVM. On 99041, set only the pilot's input limit to 8,000 synthetic tokens. On 99042 did the same for the rival. Counted each fake reply as 1,000 input tokens. In all four roles on each side there was one unanswered question, each prefix passed the state, transcript and prompt checks, both environment rewards were zero and the ratings package charged the forfeit to the intended seat. The adapter recorded 70 and 64 replies respectively against 74 and 68 emitted prompts. No actual model used, no expenses. The smoke is separate from all model phases.

### 14:27 · Validation complete and independent test locked

The original 8-worker run finished with 10,751 audited rows and the known HotSpot stdout failure. Repeated `./local.sh arena.py test --workers 2` on the same manifest, which collected only Guard vs scripted_v1 at 2019 in White/draw. First valid result retained. [Attempts](data/attempts.csv) reconciled. The [test ledger](data/test.csv), SHA-256 `619d0d2333af2c80fbf1df07db0cd698b030529168b0b9c6b12d1fa1ceb40be9`, contains all 10,752 audited results and 5,189,363 decisions. Started `./local.sh selection.py play --workers 8` on the frozen 64-block policy menu.

First opening of the validation outcomes was `.venv/bin/python confirm.py freeze`, following [the 13:54 rule](CONFIRM.md). [Chosen directions](results/confirm_forecast.json) SHA-256 `ba32a3b722b1ac19d7fdaa6888e3ae70a2510704abb55c079a2cff2c6f684f6a`. Trade against Swarm fell .141 below its .729 frozen star forecast. Replication predicts a negative error. Race over Guard against Swarm (+.0547), Guard over Race against Raid (+.1230) are the selected ordering contrasts. The best attempted majority cycle is Race over Swarm over Guard over Race (+.0684, −.0137, +.0449 on top of half). One negative margin already prevents a strict cycle here. The new-seed test keeps all three directions. Eight distinct fixture pairs imply 16,384 additional model-free games on 9001–9256. No such games yet.

### 14:28–14:30 · First independent heuristic outcomes

Ran `bot_results.py`, `pooled.py bot` and `matched.py bot`. The primary out-of-pair Brier gain on 128 blocks was .047104 [.023185, .071023] by seed t, p = .00015684 before adjustment with the still-unplayed primary model test. Double resampling gave [.013291, .066923]. Recomputed the gain and t interval from the two tidy CSV files with plain arithmetic and SciPy's independent implementation of the one-sample test, equal within 1e−10. Role information contributed .04451 of the gain. On 2017–2128 the pooled common-role scalar scored .19206, compared to .19012 for individual role profiles, difference .00193 with joint interval spanning zero. On 2065–2128 the matched-difficulty scalar fared substantially worse than the star, .26442 vs .23524. [Metric table](results/bot_metrics.csv) · [Pooled](results/pooled_bot.csv) · [Matched](results/matched_bot.json).

The [original 15 forecasts](results/bot_transfer.csv) averaged 6.15 pp absolute error. Trade–Swarm had the sole Holm p below .05 (.04890). Four point misses exceeded 10 pp, four pointwise joint intervals were entirely inside ±10 pp. Re-estimating on the full validation graph gave evidence against additive logits in both marginal and conditional forms. No observed majority or role-rectangle cycles. None of the [three patterns selected on calibration](results/population.json) repeated with support. Raid was both the pure script champion and the restricted maximin solution. The original physical swap changed no scores in 1,344 games. Check fresh same-seat repeats before interpreting this.

The denser scalar got 15/15 directions and reduced average absolute error to 3.40 pp, but had more training games. That motivated the [fixed-budget test](SPLIT.md). This design is post hoc relative to the first two panels and prospective on the third. No 9000s games yet.

### 14:31 · Equal-cost forecast freeze

After all three tests on synthetic panels passed, ran `.venv/bin/python split.py freeze`. Verified absence of all three 9000s data files before fitting. [Predictions](results/split_forecasts.json) SHA-256 `896ebae0f26242562b0e0c87070838afe67fa5fb72441d0a0e617c07ab74e8f4`. The single-script forecast for Trade over Swarm is the original .729. Using only Race, Raid, Guard or Tempo gives .637, .677, .558 or .647. Splitting the same game count between script and one alternative gives .616 to .729 across schedules and opponents. All original star probabilities are reproduced to 1e−12. Every candidate pairing has four eligible alternative references. Neither the original validation observations nor the new ones enter the calculations. The design itself was motivated by the validation results.

### 14:32–14:34 · Check the source of predictive gain

Post hoc [six nested and adjacent forecast comparisons](results/bot_increments.csv) using Bonferroni intervals across these six. Introducing common offsets to the dense scalar helps .04628 Brier, individual offsets help .00290 more and adding the fixed attack, block, timing and burn interactions another .00007. The simple incremental contrasts describe the committed fits. Deleting every individual training or validation seed in turn left the primary gain between .04441 and .04987. In the 7,680 test games across the 15 non-script pairs, White scored .71693 and the starting player .51276. The [worked example](TEACH_ME.md) uses the subset eligible for the pooled comparison. Eight manuscript tests passed, including independent reconstruction of the primary gain, t interval, exact role counts and reported loss tables.

### 14:35 · First seat repeated

[Repeat A](data/repeat_a.csv) finished 14:35:21, 1,344 audited games with 642,374 decisions. No differences from the first 16 validation blocks in any retained field. This does not establish identical actions in every position. Started the second swapped run at 14:35:29 with `./local.sh arena.py repeat_b --workers 2`.

### 14:36 · Prospective score ranges

The generic power scenarios need not match the actual local players. Q4 and Phi scored .469 and .160 against the script. Q1 and Q1K winners are still closed. Before direct play add a **planning sensitivity** using the four one-draw smoothed script scores as scenario parameters. Apply the original transfer simulation to the primary pair at 64 blocks each with within-block correlations 0, .2 and .5, 20,000 draws per condition. Report simulated rejection rates, including when no effect exists and how often the statistic cannot be formed. This is design information under a working model. It cannot infer an effect from observed test power. Neither hypotheses nor sample choices change.

Also predict the 2.5% and 97.5% quantiles for each future balanced score under those working models. Draw the direct probability from the 50,000 joint calibration bootstraps, then simulate the fresh game noise separately, using the common-shock block model from [the power code](power.py). These are marginal scenarios at all planned sizes, forecast before direct sampling, with no estimated inter-edge dependence. They assume the star link, ignore structural and protocol drift, and the bootstrap can understate uncertainty if a score is near a boundary. Include a separate pairwise 95% range for the underlying BT probability from bounded seed means, without pseudo-games or future noise. All operational checks and decision criteria remain those of the original protocols.

### 15:07–15:09 · A technical failure inside the scoring opponent

With 255 indexed Q1K games, the last model request stopped changing but a JVM was still recording. Seed 5058, Q1K as Red on play, unmodified scripted_v1 as White. The opponent on turn 17 repeatedly chose a new blocker, reached a menu that offered **only cancel**, canceled and chose the same blocker. Neither choice went to a language model. The model-input and attempt limits could never charge this loop. At 15:08:29, with over 33,000 decisions and roughly 6 GiB in that one game, checked the exact JVM recording path, seed, jar, role, turn and last 128 complete menu responses. Sent SIGTERM to that one JVM. Kept the entire original recording. Exit 143 is my interruption. The native result was an environment error with no winner.

At 15:08:52 used `./local.sh local_models.py calk --resume` after checking the one failure. No rule or actor changes. Per Protocol 1 the first valid game stands. The retry will draw fresh model randomness. The failed game had 44 model prompts and all were answered before the script stalled. Preserve the failed usage. Check results both omitting the entire block and bounding the missing cell by either outcome. Q1 and Q1K scores remain closed. This is a test of reproducibility conditional on technical completion. Do not assign a strategic loss to either player or count two tries as two games.

Post hoc mechanism check proposed before opening scores. Verify the two-menu alternation and script choices on the recording. Account for any torn final transcript explicitly. Try an independent v5 replay from the same shuffle using recorded decision indices up to the incident, first with the original script then passing in place of the repeated block. Verify public menus on the prefix. Stop after testing whether control leaves the loop. No prediction of the counterfactual winner. Keep private all recording views and reply histories.

### 15:10–15:11 · Q1K recovery and split decision freeze

The first Q1K run took 4,430 seconds including the loop, then 85 seconds for a one-cell resume. All 255 successful index rows were retained, including every trace ID, stop, outcome, token count and two capped episodes. The [interrupted recording](data/calk_interrupted.csv) contributed 44 successful replies (95,783 input and 935 generated tokens), zero unanswered model prompts and no terminal result. The 256 retained games had 254 audited finishes and two input stops, with 11,959 responses, 28,410,205 input and 251,686 generated tokens. No invalid answer or fallback. [Ledger](data/calk.csv) SHA-256 `ade2bfa707ee2a41b303c752292094ecebe455cecf89c733b173fda1c2e61702`.

After verifying counts in all four calibration arms and both mirrors, ran `.venv/bin/python model_choice.py freeze` at 15:11:39. The first 32 blocks gave Q1 5/128, Q1K 52/128. **Adopt Q1K**. No single deleted selection block changes the choice. [Decision](results/model_choice_forecast.json) SHA-256 `cf405eaf04205dcf42a2a40adfac7a11cf40d3fafcb6593fed3f68f47b463a10`. Q1 and Q1K evaluation scores remain unopened. There are no direct games or direct predictions yet.

### 15:12 · Freeze all six model predictions

Opened the remaining calibration results only after 4c67a93. Q1 scored 14/256 (.055), Q1K 102/256 (.398). Thus on the held-out half the adopted controller won 50 games against the script, compared to nine. Ran `localfit.py`, `difficulty.py local`, `pooled.py local --freeze` and `matched.py local --freeze`. Verified absence of every direct stage directory and CSV. The following are probabilities for the first named player on an equal role mixture. The 95% column resamples all four calibration arms on each draw, conditional on the star model.

| First | Opponent | Script star | Fit 95% | Role average | Common mirror offsets |
|---|---|---:|---:|---:|---:|
| Q4 | Q1 | .93656 | .89482–.96900 | .93068 | .93625 |
| Q4 | Q1K | .57093 | .50397–.63591 | .56205 | .57088 |
| Q4 | Phi | .82092 | .76546–.87006 | .80044 | .82048 |
| Phi | Q1 | .76307 | .67027–.85799 | .73337 | .75695 |
| Phi | Q1K | .22497 | .16537–.29083 | .23080 | .22642 |
| Q1K | Q1 | .91732 | .87001–.95771 | .90923 | .91608 |

[Main freeze](results/local_forecasts.json) SHA-256 `6ed43ba3afdfa2fc6c766c4da7ad8d95c5188da6d7a7df9c1f075a6811c2ec4e`. Also locked [deletions](results/local_forecasts_loo.csv), [difficulty adjustment](results/difficulty_local_forecasts.json), [pooled offsets](results/pooled_local_forecasts.json), [matched outcomes](results/matched_local_forecasts.json), [future score scenarios](results/local_future.csv) and [simulated power](results/local_power.csv). With correlation .2 the illustrative Q4–Q1 future score range under transfer is .8750–.9805. The bounded interval for the underlying probability is .6552–.9964. In 20,000 simulations per condition using the smoothed local anchor rates, the joint test at .025 rejected a correct model .0283 of the time, a −10 pp error .6105 and a −20 pp error .9804. A +10 pp shift is impossible at this baseline. No change to the protocol, sample or decision rules. No direct or paid inference yet.

### 15:12–15:16 · Start of model tournament, technical pilot and a new question

After the ff8bfa3 forecast lock started `./local.sh local_models.py target4` followed by `./local.sh local_models.py direct41`. The 99031 four-game [target pilot](results/format_pilot.json) took 66 seconds. Q4T and the original Q4 each won two. Q4T canceled 0/11 target menus compared with 7/19, had no adjacent cast/cancel pair compared with six, and used 90 requests compared with 119. This one reused shuffle with fresh sampling is a technical check only. Primary direct games began at 15:13:58 with both seats running local weights. Score identities stay closed.

Q1 selected seven mulligans in all 256 calibration games. The two choices in the starting prompt are both present in its grammar. Q4 never took a mulligan. Defined a [fixed-hand test](KEEP.md) of question wording and order before any perturbed mulligan responses. For reference, 104 study tests passed before the newly discovered script failure.

### 15:19–15:25 · Held hands, retry leverage and verification

Checked all 64 planned Q4 opening prompts in the [new test](keep_probe.py). The first model query is decision 1 or 2 depending on initiative. Five hands come from audited nonterminal prefixes. The 384 tasks per actor rendered with two possible legal choices throughout. No intervention replies have been sampled. The first upkeep in all 257 Q1 recordings, including the interrupted one, showed a zero-card hand. All 256 Q4 and 257 Q1K openings showed seven. Phi had two empty hands. The ledger counts model-addressed choices, 27 per seven-mulligan game, plus one automatic singleton choice to put back the final card. Added a consistency check to [trace extraction](trace_data.py).

[Retry sensitivity](results/local_retry_sensitivity.csv) uses only the completed calibration arms. The two retained replacements gave Q1 a win (5049 Red/draw) and Q1K a loss (5058 Red/play). Replacing each with either possible result gives 32.03–33.59 pp for the held-out script gain, and .93656–.94091 for Q4–Q1. Omitting only 5058 gives 33.87 pp and .93987. Omitting both whole blocks from all arms gives 34.17 pp and .94330. Across all six marginal forecasts, the biggest change under the four assignments is 1.34 pp (Phi–Q1). These are leverage checks with cap scoring unchanged. None replaces a locked prediction. No direct outcomes viewed. Study tests 112 passed including the paired interventions, calibration table and retry bounds.

### 15:26–15:27 · Bounded replay, and an additional harm question

The first script-specific prefix audit stopped because the pre-game view has no `step`. Treat that absence as part of the digest. The corrected audit of the pilots and all four calibration arms covered 61 caps (44,197 actions, 44,319 states and 8,081 prompts including 61 pending), Q1's technical failure (514 actions, 516 states, 62 prompts including one pending), and Q1K's script loop (33,245 actions, 33,247 states and 44 answered prompts). There was a 40,960-byte partial entry on the final script transcript only. Checked the last complete pairing independently of this entry. The compact [replay recipe](data/script_loop.json) stores only numeric indices, a digest and counts. The last 32,808 decisions are exactly 16,404 repetitions of blocker then cancel.

After a manual four-pair diagnostic, `./local.sh script_loop.py` matched the first 437 menus and all corresponding script decisions in two new JVMs. With zero and 64 pairs respectively it verified the repeated blocker menu, took the alternative pass and recovered a `player_a` decision in DECLARE_BLOCKERS. Stopped at that point, no assignment of a result. No production code or protocol changed. Prefix reconciliation checks include this exceptional termination. Study tests 113 passed.

Also specified [an additional test of a harmful single edit](UPGRADES.md) before any optimization validation scores. One positive trajectory could hide a bad rule choice. All strict same-stage comparisons are determined by training. New 11000-series shuffles will retest the strongest screen candidate. This is separate from the original endpoint and prior split-menu decision.

### 15:28–15:31 · Runtime and analysis preflight

The analysis environment includes SciPy. The collection environment does not. Importing the new opening-hand collector in the latter exposed this during dry setup, before any GPU call. Moved the common statistical imports inside the estimators. Both interpreters now prepare the same 384 legal menus per actor. No package or production changes. The script-choice code reproduced the 14 candidate labels, 12 comparisons and three actual improvements in the training path. Checked signed differences, a constant sample, ties, timing, pairing and every omission on synthetic inputs. The validation panel and direct scores remain closed.

### 15:32–15:34 · Reproduction rehearsal and a fixed-seat design

Exercised the portable analysis and nine plots in a temporary copy, using synthetic fixtures for every unfinished stage and only committed data elsewhere. Checked an unequal direct panel, both optional replications, and the new opening contrast. The integration run reached the end. No synthetic outcomes from this test enter the report, ledgers or archived results. No live scoring files read.

A review of the physical seat assumption motivated [a further diagnostic](FIXED_ROLES.md). A seat effect could invalidate a contrast that infers a missing orientation. The selected six-edge heuristic and four-edge local comparisons cancel independent strengths for each physical seat, holding both deck assignments and initiative fixed. No additional games. The original held-out forecast tests remain primary.

### 15:36 · Fixed-assignment test validation

A synthetic example with a known one-logit error from ignoring physical orientation gives exactly zero for every six-edge contrast when actual positions are used. Checked all recalculated omissions on two unequal independent blocks, including perfect negative covariance within one block set. A constant edge returns no t result. The first unit-test fixture happened to differ by .062 logits under an irrelevant random strength, below its arbitrary .1 test threshold. Set the synthetic difference exactly to one for an analytic test. No change to experimental thresholds. Study tests 121 passed. No observed comparisons yet under this extension.

### 17:02–17:03 · Complete both seat repetitions

[Repeat B](data/repeat_b.csv) finished at 17:02:14. All 1,344 games passed with 642,374 decisions. `repeats.py` matched both repeats on every retained field within their seat assignments. As an additional check, equality of every field also holds across the two physical orientations after dropping only the `seat` column. The four measurements come from the same 16 blocks. Of the 5,376 games, 1,344 already count in the original validation panel. No evidence of a seat difference here. The [bounded interval](results/repeat_summary.csv) for mean cross-seat score disagreement still spans [0, .206]. No estimated standard error from a constant bootstrap.

At 17:02:53 launched `./local.sh split.py play --workers 2` on the 4,608 missing fixtures of the [equal-budget experiment](SPLIT.md). No other 9000-series games yet. The model tournament is still on the primary edge. Counts and timing only.

### 17:15–17:17 · Primary cross-play collected, still blind

The pinned prime-rl runner completed `direct41` in 7,292 seconds. All 256 planned entries on 6001–6064 indexed without runner errors. `trace_data.py direct41` joined the game and request records after the batch ended, with score output redirected to a private file. `integrity.totals` reports 248 completed and audited games, eight single-seat input forfeits, 114,216 actions, 512 model seats, 26,003 replies, 43,696,848 input and 540,796 generated tokens, eight unsent prompts at the limit, no invalid reply or fallback. SHA-256 of the compact ledger `eb6dcbbe6114255bcaf0812246d18e652a4987b78297a31b35e56bfd8ca7ed85`. No winners or individual stop seats viewed. All eight stops stay in the denominator.

At 17:15:51 started `./local.sh keep_probe.py run` using the paired schedule of 384 interventions on each Qwen model. No external requests. This work precedes the timing window for expanding the secondary direct panel.

### 17:17–17:21 · Opening intervention and launch of the other five matchups

Independently checked all eight stopped primary recordings using `prefix_audit.check` and `reconcile`, with 5,665 completed actions, 5,681 state projections and 1,680 logged prompts including eight last unanswered questions. Only counters inspected.

All 768 [probe](KEEP.md) queries returned parseable replies by 17:19:23. Q1 used 418,700 input and 7,760 generated tokens. Q4 used 417,164 and 8,121. No additional game. Q1 answered yes 383 times including every “keep” question. Its question-polarity effect on choosing mulligan was +99.2 pp, position effect +0.8 pp. Q4 in the original menu took 0 mulligans with “no” first and 53/64 with “yes” moved to the first line and index zero. With explicit labels those counts also held, though six of the individual yes-first hands changed answer. Q4's explicit question effect was +22.7 pp and its second-minus-first position effect −60.2 pp. Both estimates depart from my Q4 prediction. [Counts](results/keep_counts.csv) · [Simultaneous bounds and paired bootstrap](results/keep_effects.csv).

The five initial 32-block secondary runs started in the order from [the coverage rule](COVERAGE.md) at **17:19:30 UTC**. Only the timing rule determines whether the second stage runs. No direct outcome viewed. I am adding one last, small line-order versus index test because the Q4 switch is unexpectedly large and the original intervention confounded these two changes. It will use only unused GPU time after the existing enrollment decisions and games.

### 17:30 · Follow-up preflight

The combined audit now covers 71 incomplete recordings from the pilots, calibration and primary comparison. The opening follow-up prepared 512 legal menus from all 64 planned hands. Exactly 64 kept the original example, labels, indices and order. No retest inference yet. The study suite passed 128 tests, including separate controls for following the index, line, template or “yes”. Neither the retest nor these checks opens the primary score.

### 18:38–19:59 · Timing renewal and a prospective change test

The first Q4–Q1K batch took 4,733 seconds for 128 games, 13,199 replies, zero invalid replies, six truncations and no runner errors. The Q4–Phi pairing began successfully. Its incomplete-game counter already exceeded 10%, so the operational versus uncapped distinction will matter.

At 19:55:44 the available wall time was extended to December 30 19:55:44 UTC. No winner inspection. The absolute [07:13:52 cutoff](COVERAGE.md) and decision rule for the original tournament remain fixed. Relative time settings for subsequent new work use the renewed budget. Added a [fresh model intervention study](CHANGE.md) as a feasible precursor of the larger follow-up designed before the extension. This uses the same 8100-series experiment, four entirely new 12000-series pairings, a held-out one-rule choice and an advance freeze before Q4T plays those peers. No extra paid inference or compute. No changes to the original reference mixture.

### 20:05 · Change study preflight

The added tests cover the time and disk enrollment rule, signed changes with Q4 in A, each omitted seed, the held-out half of the script panel, detection of prior peer tests and byte-identical reanalysis. The study suite passed 131 tests. A second full synthetic rehearsal generated 136 result files and nine figures in a separate tree, with generated fixtures for every unfinished arm. This includes a frozen choice, two baseline forecasts, then two fresh test schedules. No simulated gameplay enters the evidence. No direct winners inspected.

### 20:07 · Reviewer check for longer cycles

Exploratory. The heuristic validation table and absence of heuristic majority triangles and four-edge role cycles are known. All direct model outcomes are still closed. A missing direction (tie, absent comparison or uncertain sign) means that ruling out short cycles alone need not rule out longer ones. The [order analysis](ORDER.md) already detects any contradiction in the balanced order. Its upper bound asks for a **single** order that works throughout a confidence box. What is the strongest actual cycle compatible with that box, even if each possible population can have a different order?

For each panel compute the largest minimum directed score around a simple cycle, including all lengths of at least three. Use the balanced graph and each of the two bipartite graphs of complementary roles. In each bipartite graph a vertex is a controller in a role. Exclude unplayed mirror edges and all paths that simply use both directions of the same comparison. Allow the same controller to occur in two different roles along one path. Use every game's recorded edge in its entirety, with the original assumption on missing physical orientations. Compute the statistic also on both endpoint tables from simultaneous two-sided block t intervals and separately KL-Chernoff intervals. Allocate .05 across **155** means, five per pair including the balanced one, across both panels. Use the bounded interval for any zero-variance case in the approximate t table. Endpoints are monotone in the directed scores. No cycle uses both directions of the same pair of vertices, so the adverse endpoints along any one path are mutually consistent in the box. This gives bounds on the strongest cycle and does not require a search penalty over paths.

Expect no resolved cycle. Check which tables could still admit examples where every link reaches .55 or .60, the two scenarios in the power analysis. These are descriptions of the finite panels, with no new primary decisions or games. The post hoc choice of this diagnostic and the model timing constraint are limitations.

### 20:08–20:09 · Longer cycles and portability

On the 2000s heuristic games the strongest weakest links were .486 balanced, .438 White on play and .445 White on draw. Corresponding simultaneous upper t bounds .529, .6003 and .6084. Conservative bounded upper limits .666, .620 and .628. Thus a substantial balanced cycle looks unlikely, though the conservative analysis cannot rule one out. The graph search agreed with full enumeration on synthetic graphs through six vertices, including mutually inconsistent upper limits, and found planted four- and six-edge examples. No new model outcomes examined. The [bound calculation](cycle_strength.py) will run on both panels together.

Separately, a clean Git archive of `9e24557` with its own environment installed offline from the locked cache passed all 131 study tests and reproduced 29 baseline artifacts byte for byte. No private files were present in the extracted tree.

### 20:10–20:12 · Package forecast and fixed orders

[Plan](REMATCH.md) committed at `48b52f6`. The time extension permits finishing an entire 256-block repetition of the 21 heuristic pairings in orientation A, with 12,800 shared games in the already scheduled experiments plus 8,704 new games. No new model requests. The order test uses fresh outcomes only and an order chosen independently of them. We can make a single claim of accuracy on all 21 rematches without claiming simultaneous intervals for selected components.

[Package strengths and probabilities](results/rematch_forecasts.json) computed at 20:11:52 from the 10,752 earlier games. Largest **in-sample** miss 6.39 pp using the full package fit and 14.34 pp using only the script. The outcome data in the 9000s and all direct model outcomes are closed. At the time of implementing these checks 1,800 split games had been collected. The other arms have not begun. Four targeted tests passed, including exact frequentist size checks on a Bernoulli grid, zero scores, simple closed-form alternatives, all omissions and rebuilding a synthetic table with no overlapping cells.

### 20:13–20:15 · Rehearsals and next-study audit

Passed 137 study tests, then checked the worked Guard–Swarm count example in a further test. A scratch fixture with generated scores for unfinished games exercised the merged 256-block table, two model sample sizes and all six cycle searches. Rechecked two completed pilot phases (`smoke4` and `commit4`) against their private raw recordings after exposing the read-only phase audit to [the proposed follow-up](NEXT_EXPERIMENT.md). All three pending prompts and all retained counts matched the existing records. The follow-up now saves its own per-phase audit files. A new test rejects omissions, independently of the current study. Passed 12 focused audit, follow-up and change tests. No new outcomes inspected.

### 20:22 · Alternative choices collected, confirmation started

The 12,800-game `alternatives` arm finished at 20:22:06. All 50 pairings × 64 seeds × four roles passed audit with 6,209,248 decisions. Ledger SHA-256 `bbf2f66ce02f1cef8e7f0182c05da89e0dbd91e72d1f283ce3f139a555d07ee4`. Only integrity counts and timing checked, with scores closed until the separate checkpoint panel finishes. Launched `./local.sh confirm.py a --workers 8` at 20:22:23 on the eight preselected fixtures and 256 fresh blocks. The nine disjoint pairs in the same seed range continue in `split`. No direct model outcomes viewed.

### 20:31–20:38 · Second secondary model arm

Q4–Phi ended at 20:31:49. All 128 games indexed in 6,789 seconds with 16,912 successful queries and zero invalid answers, no runner errors and 24 truncated episodes (18.75%). No stop seats or winner labels inspected. No dropped observations. The Phi–Q1 pairing began. The [pilot timing estimate](CHANGE.md) now has both required inputs, 4,733 and 6,789 seconds.

### 22:19–23:26 · Checkpoint panel complete and independent retest frozen

Phi–Q1 first series 128 games in 6,448 seconds with 19,193 calls, zero invalid replies or runner errors and 19 stops. Phi–Q1K underway. No direct scores viewed.

At 23:26:17 the [checkpoint test](data/optimization.csv) completed all 13,312 games, 6,765,733 audited decisions on 26 pairs. All required games present and verified in both optimization ledgers. At 23:26:22 took time remaining to the extended deadline less an hour (70,162 seconds). The full 128-block [retest](UPGRADES.md) needs 21,120 seconds under the study rule, also within the earlier time budget.

I opened the 4000-series scores by running `.venv/bin/python upgrades.py freeze --seconds 70162`. The [screen](results/upgrade_screen.csv) selected P00 vs P02, always keeping an opening hand vs taking a mulligan outside 2–4 lands. The training difference was only 1/128. Here the decision was to keep the incumbent. Its screen target gain was 1.953 pp, reference decline 1.172 pp, one-sided joint p = .272, Holm 1. The global upper t bound was **5.0049 pp**, just above the 5 pp threshold, with a much larger bounded upper limit .341. No candidate reached 5 pp in both point estimates. [Frozen choice](results/upgrade_choice.json) SHA-256 `1e10d5e50f6d634614d512d55c326a8c79d0b3ab1bd2832e1c95435c20837b29`. No 11000-series games have started.

### 23:26–23:27 · Independent retest launched and original optimization analyzed

After commit `c17971d` started `./local.sh upgrades.py play` with four workers. The second comparison reaching exactly the same screening criterion (.01171875) was P00 vs P06. The predeclared earlier-stage tie break selected P00 vs P02. No retest score read.

`opt_results.py` gave a held-out final gain of .13281 on script and **.19922** on references, gap change −.06641 [−.11035, −.02344]. The larger one-sided p for active harm was 1. Every later distinct checkpoint beat each earlier one, with simultaneous t support. All three selectors in `selection.py results` chose P12. The planned two-reference comparison against Raid and Swarm therefore has a structural zero difference and no useful p-value. Both expectations about a smaller reference gain and a different selector doing better were wrong on this sample.

**Post hoc scale check.** The initial script score was .725 versus only .445 on the mixture. Equal log-odds gains would predict bigger score gains on the latter simply from the shape of the response curve. Use the same algebra as in the planned Q4T transfer check, applying the script log-odds difference to each starting reference rate, with one virtual draw per measured rate. Check both balanced scores and role-specific shifts. Average over references after transforming. Estimate uncertainty by reusing all 128 seeds jointly across every arm, including all forecasts and their checks. This was motivated by the opened results and supplies no new prospective validation.

### 23:27–23:30 · Worker restart, gain scale and negative control

The four-worker retest process exited 143, cause unknown. The ledger had 12 complete, audited games on 11001, no logged game-level failures. Three temporary manifests on that seed with no engine result were present. No scores examined. As with the training interruption, extra attempts at the process boundary are not fully reconstructible. At 23:28:00 repeated `./local.sh upgrades.py play` without changing the frozen setup. The collector validated the manifest and the 12 committed rows, then continued with the 5,108 missing entries. Keep this interruption distinct from a strategic loss. No inference.

The post hoc calculation implied .64125 against the four references from the script shift, versus .64404 measured, +.00279 [−.05156, .05796]. Doing this per role instead leaves +.03685 [−.01430, .08706]. These are paired, independent-seed bootstrap intervals across the whole measurement procedure, conditional on the path. In another exploratory check, Red's P08 rule accounted for the largest script gain. White has neither relevant spell. All 1,280 matched White records agreed on every field but policy ID. On Red 289 scores changed, for gains of 16.4 pp against the script and 19.0 pp on the mixture. [Check against the compact records](tests/test_manuscript.py). The two checkpoint figures were visually checked.

## December 30, 2026 · UTC

### 00:02 · First confirmation orientation

All 8,192 games on the selected eight pairs, 256 blocks and four roles in orientation A completed at 00:02:35 with 3,839,775 verified actions and no failures. At 00:02:59 launched `./local.sh confirm.py b --workers 8` on the same games with the physical seats exchanged. No scores opened. The independent 11000-series comparison is continuing after its restart.

### 00:57 · Lock of all five secondary model sample sizes

The initial Phi–Q1K and Q1K–Q1 series finished in 6,337 and 3,146 seconds respectively, 16,678 and 13,574 replies, zero invalid replies or runner errors. The two series had 24 and one truncated episodes respectively. Verified all five sets of 128 trace index entries with no error or timeout. Every direct winner is still concealed. No extension started.

The [measured window](data/direct_coverage.json) ran from December 29 at 17:19:30 to December 30 at 00:57:52 UTC. D = 27,502 seconds. Using the original 07:13:52 cutoff less 45 minutes gives R = 19,860 seconds. This exceeds .55D = 15,126.1 and falls below 1.1D = 30,252.2. The [rule](COVERAGE.md) therefore fixes **48 blocks** for every secondary pairing. Add 6033–6048 to each in the already specified order, 320 more games. No changes to the 64 primary blocks. Use 6001–6048 for paired comparisons over edges, preserving every additional primary game in that edge's estimates.

### 00:58 · Primary model forecast opened

After `19fbcb2` started the common extension of 16 blocks per secondary pairing. At 00:58:19 I opened the primary results using `transfer_rows`, `censoring` and `combined.family` on the [same protected ledger](data/direct41.csv). Q4 had 231/256 wins (58, 58, 57, 58 in the four roles). All eight stops were Q4 input forfeits. Frozen .93656, measured .90234, error −.03422, bootstrap 95% [−.08500, .00875] conditional on the forecast, [−.09375, .02566] including calibration. Two-test Holm p = .247 for the logit discrepancy and .000314 for the heuristic Brier improvement. The joint interval just meets the practical agreement criterion. The conservative bounds [−.24664, .34277] do not. Q1 took all seven mulligans in all 256 games. Seed 6007 alone contributed three caps and the only 0/4 for Q4. No additional sampling choices based on this result.

A post hoc diagnostic is warranted by the small margin to −.10. Compute the empirical paired-block bootstrap by convolution on the actual two-script win-count distribution and independent direct-win counts. Repeat after **every** one-seed deletion on either side. Compare one, four and ten virtual draws on the complete panel. This avoids Monte Carlo noise without making the empirical bootstrap an exact population interval. The 50,000-draw original rule remains primary.

### 01:00–01:01 · Exact empirical distribution and primary losses

The [convolution](primary_sensitivity.py) gives [−9.4114, +2.5795] pp. Every direct deletion and 62 calibration deletions leave the interval inside tolerance. Deleting either 5012 or 5051 makes it [−10.0559, +1.3674] pp. Both seeds gave Q1 two wins and Q4 one on the spokes. Complete-panel sensitivity with four and ten virtual draws gave [−8.84, +3.14] pp and [−7.77, +4.20] pp. [Results](results/primary_sensitivity.csv). A first development printout mistakenly reported the mean **count** per direct block as the point estimate. Corrected the conversion to per-game probability and ran four tests including exhaustive small draws, half points, all omissions, and independent recomputation from each observed row. The quantiles already used the correct four-game divisor. Primary Brier .08929 versus .09003 with roles, .17953 for the .60 guess and .25 for a coin. No change to original inference.

### 01:22–01:24 · Equal-cost reference design

`split` finished at 01:22:27. Verified all 4,608 games on nine edges and 128 blocks, with 2,179,647 actions and no error. At 01:24 ran `split.py results`, opening their scores along with 3,072 first-orientation non-script games in the 9000s already scheduled for confirmation. No new selection or enrollment decision on those results. The second orientation remains unopened and in progress.

Brier losses .24429 for the script, .24193 for one peer and .24114 for both on half-samples. Neither gain reached .005. Paired one-sided p for the conjunction .05546. Both training-plus-test bootstrap intervals spanned no improvement. Mean absolute error was 7.46, 6.38 and 5.70 pp. This conclusion is conditional on the six choices and the way the odds are pooled. [Table](results/split.json).

### 01:28 · How much is seed pairing worth in the next experiment?

Before collecting the Q4T script comparison, added an exploratory [precision calculation](next_power.py) for the **unchanged** future design of 384 script and 192 peer blocks. Use the independent pilot to estimate the influence covariance at the replication's sample sizes and one-draw smoothing. Compare separate seeds for all six fixtures, the same seeds for the two versions against each opponent, and additional sharing across both peers. Keep the four roles together even under separate scheduling. Expect pairing to help if common difficulties cancel. Correlation between peer residuals can negate some of this benefit. These are plug-in planning estimates under a stationary block law, with no adjustment to the pilot test or the subsequent sample sizes. Verified the derivatives by central differences, identical peer contributions, constant samples and agreement with the original analysis at matching sizes. Eight relevant tests passed.

### 01:29–01:30 · Does the order of averaging change the result?

A post hoc check for the [tutorial](TEACH_ME.md) used exactly the recorded split forecasts and scores. Averaging probabilities across all eligible references and schedules **before** computing Brier gives .239355 for the peer ensemble versus .240081 for the split ensemble, reversing the order of the point estimates. The difference between mean loss and loss at the mean is exactly the within-pair forecast variance. Verified the identity and both calculations against raw outcomes in [the tests](tests/test_split.py). These ensembles would use more observations. The original fixed-budget test remains unchanged.

### 01:33–01:41 · Q4 against the forced keep

The first 16-block extension finished with 6,190 valid local replies in 2,107 seconds. At 01:39 extracted all 192 Q4–Q1K games. The [ledger](data/direct4k.csv) gives 184 audited finishes and eight Q4 input forfeits, 19,389 replies with no invalid replies. The Q4 score of .495 contrasts with a frozen .571 forecast. On the same 48 seeds Q1 scored 21/192 against Q4 and Q1K 97/192. The [opening tests](results/opening.csv) give gains of 34.4 pp on the script and 39.6 pp against Q4, both Holm p < 10⁻¹⁴. The respective worst point bounds are +33.2 and +35.4 pp even allowing all stops to change the winner.

White gained much more. Logged a new [deck prediction](OPENING_SHIFT.md) at 01:41 while Q4–Phi was in its extension. No scores from Phi versus either Q1 version open. The first 32 blocks on each are recorded and the final 16 have yet to run. This is an exploratory analysis with the same shuffles as the Q4 discovery. The original paired decision test and forecast family are unchanged. The 148 tests through the split study passed.

### 01:42 · Freeze Q1K deck forecasts against Phi

The script-only inputs give .73042 White and .82859 Red for a single logit shift and .85001 White and .69236 Red for separate shifts on each deck. Balanced scores .7795 and .7712 barely differ, but the predicted stronger color **reverses**. [Forecast file](results/opening_shift_forecast.json) from `.venv/bin/python opening_shift.py freeze`. All three new tests passed, including a manual calculation using deck totals, independent enumeration of all cap continuations on synthetic data, and a check that no direct data is needed to freeze. Q4–Phi extension still running.

### 02:42–02:43 · Q4 against Phi

The 64 further games took 3,161 seconds and 8,494 calls, nine truncations. The complete [192 games](data/direct4p.csv) used 25,406 successful requests with no invalid answers. Q4 won 144 including 22 Phi forfeits. Q4 forfeited 11 times. All 33 stops were from input limits, to be checked in the prefix audit. The .750 score and .767 conditional on 159 finishes compare with .821 forecast. Allowing any stop to change yields .635–.807 over the measured games. This is a sensitivity to latent winners holding the sample fixed. Calibration has its own sampling error and stops. The two direct Phi pairings with Q1 and Q1K remain unopened.

### 03:24–03:31 · Second seat completed, rematches started

At 03:25 extracted all 192 Phi–Q1 rows without opening scores. Its last 64 games took 2,738 seconds and 8,999 successful calls. The Phi–Q1K extension is underway. No new application of the duration rule.

At 03:30:38 the second physical seat completed all 8,192 trials on eight pairs with no failures. At 03:31:19 the first launch of `./local.sh rematch.py script --workers 8` failed with `KeyError: scripted_v1` constructing the manifest. No game was started or file written. My launcher registered the six variants but omitted the environment script key. Added it with the same built-in handler as the confirmation runner and restarted at 03:31:35 on all 4,096 planned games. The first 50 passed. Added a regression test for both schedule constructors. No change to policies, predictions or enrollment.

### 03:31–03:35 · Three fresh tests and the cost of a ranking reversal

The [folded results](results/confirm.json) used all 256 new blocks and both seats, with zero remaining failures. Both 8,192-game ledgers show identical retained fields after removing the seat, including 3,839,775 decisions per ledger. `confirm.py results` opened at 03:31:24. Trade .558 against Swarm contrasts with .729 frozen and .723 from freshly measured spokes. The signed miss 16.5 pp [12.7, 20.3], Holm p ≈ 7.47 × 10⁻¹⁴, satisfies both criteria. Race led Guard against Swarm by 3.61 pp and Guard led Race against Raid by 11.43 pp (Holm .0125). The smaller effect missed our 5 pp threshold. The candidate cycle had weakest direction .500, Holm .50. The four heuristic [fixed-role checks](FIXED_ROLES.md) all show negative errors before combining with the four local tests. Waiting for Phi–Q1K to complete the multiplicity adjustment.

Added a post hoc [calculation](results/opponent_mix.csv) for Race versus Guard on mixtures of the two selected references. Invert a projected two-dimensional mean ellipse at 1 pp steps in opponent weight. The point crossing is 117/154. A tie remains in the approximate 95% band from 57 to 99% Swarm. Checked all band widths from the covariance of four individual raw series and checked the counts, seat equality and six reported margins from the two ledgers.

### 03:35 · Does the miss depend on delta or bootstrap intervals?

After observing the 16.5 pp result, inverted the [rematch betting tests](REMATCH.md) for the three raw scores on physical seat A with simultaneous 95% coverage under independent shuffles. Checked each of the six limits by evaluating the direct product over all 256 recorded blocks. [Bounds](results/confirm.json) on observed minus frozen expectation are −22.07 to −11.96 pp, and on the corresponding population departure from marginal BT −30.53 to −1.11 pp. These are post hoc sensitivities with no adjustment for adding a new analysis. The registered tests above are unchanged.

### 03:52 · Independent optimizer retest

All 156 tests through the seat and mixture checks passed. The `upgrade` process reached its 5,120th valid game at 03:52:15 after the previously logged restart. All ten fixtures passed audit on 128 fresh shuffles, 2,467,330 actions. At 03:52:20 began `./local.sh rematch.py peers --workers 6` on the 4,608 remaining non-script games. No schedule change. At 03:52:26 opened [the retest](results/upgrade_retest.json) with `upgrades.py results`. Target −0.20 pp, reference −0.68 pp. Conjunction p .548, no joint harm. The upper limit on its smaller component was 3.03 pp by the paired t rule and 23.48 pp by KL. The former remains below 5 pp for all deletions.

A post hoc comparison of opening counts gave the same 116 P02 mulligans per opponent. In the 580 matched cases where P02 mulliganed, P00 won 75 outcomes it would otherwise lose and lost 90 it would otherwise win. The other 1,980 outcomes were unchanged. Checked from the raw rows and verified the signed opponent margins and each sample deletion. These individual games share shuffles and are not independent observations.

### 04:11–04:14 · A local context interruption in cross-play

The Phi–Q1K 16-seed extension reached 64 indexed rows in 3,143 seconds but one was a provider error. In 6046, Phi on White/play in A, a request to the Q1K process had 17,886 tokens, exceeding the shared 16,384-token context. The loopback adapter returned 424, visible at the runner as a provider failure. There was no engine result. I checked the first prefix separately. It covers 545 states, 543 actions and 109 rendered model questions, one unanswered. Both prompt and observation checks passed on this nonterminal prefix.

At 04:12:12 I used `./local.sh local_models.py directpk --extend --resume` **without changing settings**. As before, logger IDs are per attempt. A first attempt to compare every ID across both streams also looked up the failed ID and raised a KeyError. Their intersection contains exactly the 63 valid original games. All 63 retained the same trace IDs, reward, stops, truncation, tokens and turns. The only new ID is the replacement with 106 successful calls. It took 85 runner seconds. Request receipts grew from 8,520 to 8,626. At 04:13:53 launched `./local.sh local_models.py directk1 --extend`, the last 64 games in the tournament. I will vary the failed cell's outcome in both opening tests as a post hoc sensitivity. There were no external requests.

### 04:15–04:17 · Transfer of forcing keep and the fixed-role comparisons

After retaining all 63 successes from the first extension attempt, `trace_data.py directpk` found 108 successful calls in the [failed game](data/directpk_interrupted.csv), with 256,359 input and 2,391 output tokens. The completed [Phi–Q1K ledger](data/directpk.csv) used 25,196 additional calls and gave Phi 37/192 (39 input stops, 36 Phi's). Phi scored 127/192 against Q1 with 25 stops, 23 Phi's. Q1 went to zero 192 times. No invalid replies. At 04:15:15 computed `model_choice.py results`, `opening_shift.py results` and `fixed_roles.py`. No Q1K–Q1 scores opened yet.

The [choice](results/model_choice.json) was a general improvement against these two reference controllers (+43.2 pp [37.0, 49.5] bootstrap). Both target and mixture improved, Holm p = 1.29 × 10⁻⁹. Harm p = 1. Gain against Phi was 20.8 pp larger on White than Red (exploratory Holm p .0109). The matching of shuffles to Q4 remains a selection caveat. [Brier improvement](results/opening_shift.json) .0130, one-sided Holm .055, joint interval [−.0168, .0798]. Inconclusive. All individual omissions preserved the positive gain, seven adjusted p-values were below .05. Giving the replayed game on 6046 to Phi would move .055 to .035. Allowing every stopped game either outcome permits a reversal of both signs. The factual outcome, Q1K win after 106 calls, stands.

In the [eight role and seat tests](results/fixed_roles.csv) all four Trade–Swarm comparisons met the two criteria (errors between −14.8 and −33.0 pp). None of the four model comparisons did. The bounded simultaneous intervals include zero throughout. Individual sign and magnitude diagnostics and every omitted seed are retained.

### 04:39 · Lock the paired target-menu sample

The final 64 tournament games completed at 04:39:23 UTC with 6,291 valid calls, no errors, no truncations and 1,524 runner seconds. At **04:39:56** the [time decision](data/format_blocks.json) left 53,147 usable seconds to 19:55:44 after subtracting the 1,800-second reserve. Under [TARGET.md](TARGET.md) this admits the maximum 128 blocks (29,440 seconds at the planning rate). Lock 8101–8228, four roles, Q4T then Q4 in A against the script, 512 games each. The first 64 blocks alone determine the adoption choice using [CHANGE.md](CHANGE.md). No new script games or Q1K–Q1 winner labels viewed at this lock.

### 04:40–04:44 · Last direct result and a one-sided pattern

At 04:40:12 launched `./local.sh formats.py run` in the fixed order. Q4T is running. No individual score released. At 04:40:55 [Q1K–Q1](data/directk1.csv) extraction gave 158/192 for Q1K including one Q1 stop. All six direct pairings are now complete, 1,216 games on 64 primary and 48 secondary blocks. Started the expanded prefix checks. The first full offline analysis finished at 04:41:17, including the six frozen predictions and their registered controls.

All six observed scores fell below the forecast for A. On the common 48 seeds, .6354 observed versus .7056 predicted. This pattern appeared in both the initial 32 and final 16 blocks on every pairing. A paired bootstrap including calibration puts the average residual below zero. A also had the higher rating on five of the six pairings. Added a [seat-swap check](ORIENTATION.md) at 04:44 using the new Q4 baselines and only time left **after** the entire pilot, with zero paid inference. This post hoc response to the tournament will freeze its own predictions before any baseline game and leave the original design untouched.

### 04:45–04:46 · Seat predictions locked before fresh baselines

From `orientation.py freeze`, logit intercept −.45043 versus slope .73636. The [intercept forecast](results/seat_forecasts.json) puts Q4 at .459 in A or .676 in B against Q1K and .745 or .878 against Phi. Predicted average A-minus-B gap −17.51 pp. The symmetric slope gives .552 and .754. Smoothed rematches give .495 and .749. As a scale estimate, the seed SD on the original Q4 two-peer average was .122. If the two seats were independent with that same SD, the SE for 32 paired blocks would be .031. A common shuffle can reduce that number, and the original 48 shuffles provide an imprecise guide. Tested the original forecast equations, both enrollment limits, complement and role handling, exclusion of restarted blocks, the repeated-seat control and the forecast gate using synthetic fixtures. Added the same phases to the recording checks. No scores from any controller-change games opened.

### 04:48–04:53 · Interrupted controller test

At 04:48:22 the Q4T launcher and a separate rerun of the prefix audit both stopped during concurrent local jobs. The last audit message was the end of calp. I could not establish a cause. There was substantial swap use, no matching kernel out-of-memory message in the queried window and no active inference process. I deferred the expensive full audit. No tournament or earlier prefix records were overwritten.

At 04:50:41 I restarted `./local.sh formats.py run --resume formatT`. At 04:51:00 the native runner confirmed 20 restored, 492 owed. All four unfinished attempts covered **one** shuffle, 8106. The first three had 393, 357 and 308 recorded actions, with 37, 30 and 21 emitted questions respectively. The last question in each lacked a reply. The read-only observation, decision and prompt checks passed. The fourth had only the launch and deck metadata, no state, transcript or request. Its controller specifies Red on the draw. I added strict checks of both deck contexts, seat, initiative and absence of any transcript for this launch case. It contributes zero actions, questions and replies. The restarted phase reached 24 indexed games with no reported errors. I checked counts, joins and pending questions while keeping the menu comparison scores sealed.


### 04:54 · Tournament results cross-check

Recomputed each row of the full-data [direct transfer table](results/local_transfer.csv) from its own 48 or 64 blocks. The primary uniquely meets the ±10 pp agreement rule, no outright misses after the paired and practical tests. For the six-edge aggregate I recomputed game Brier, log loss and balanced absolute errors from the pregame files and the 48 shared direct blocks. The scalar Brier was .18222, individual roles .17866, matched strength .19033. The script pool was competitive on the [equal-budget split](results/allocation.csv). Multiple shared rivals at the same seat count made Brier worse by .00721 [joint −.00390, .02213] on that split. No majority cycle or fixed-role four-cycle was observed. The top local model pair differed by two wins in 192 games. All 114 operational stops are in the results. Added tests checking these tables and the 144,051 retained direct calls. The wording “remaining 64” in the report refers to the last 16 primary blocks outside the common 48.


### 04:55 · What a perfect measurement could resolve

Added a deterministic [construction](TEACH_ME.md#how-much-does-a-ranking-buy) and checked its endpoint matrices directly against the published scores. If the script rates are taken as exact, the sharp S55–H55 range under row dominance is .50–.96. Under mere majority ordering it is 0–1. These are assumption checks on hypothetical tables, without any extra model observations.


### 04:56–04:57 · Post hoc cost of a ranking error

The tournament's average against all other models gives each candidate a different pool. I checked choices against a **common rival** using the open 48-block data. All six script-ranked choices, each against both models outside the choice, with no screening. The first exploratory calculation used a paired t interval per gap with .05/12 error. Nine positive. I then added a conservative check with the bounded test on (1 + gap)/2, seven positive. All point signs survived every individual direct omission. At the point estimates the worst mistake costs 11/192 against Phi, with Q4 and Q1K in different seats. Recomputed the contrasts, seat identities, t limits and omission endpoints from individual [records](data/direct4p.csv) in an independent [test](tests/test_manuscript.py). The [table](results/local_common_rivals.csv) allows all rival mixtures by interpolation. There is no inference over newly sampled opponents here.


### 05:16–05:26 · Controller recording checks after the restart

The four missing [script pairings](data/rematch_script.csv) finished at 05:16:39. All 4,096 games on 256 new seeds passed the recording checks, with 1,876,916 decisions. The peer sample is still running. I used the reduced memory demand to run `prefix_audit.audit_phases` on the five newly completed direct pairings. Reconciled the previous 71 checks with the 107 new checks against every extracted study phase. For the six direct pairings only, 114 input caps had 96,111 snapshots, 95,883 completed actions and 22,081 questions. Exactly 114 were unanswered. One additional attempt, the context failure on 6046, had 545 snapshots, 543 actions, 109 questions and one missing reply as in the earlier individual check. Keeping it separate from the scored games. No score imputation.


### 06:05–06:07 · Second local termination and an outcome-free sensitivity

The resumed Q4T job stopped with exit 143 at 06:05:49. No cause established. The trace index showed 261 games, no errors. No local inference process remained active. At 06:06:06 I requested another native resume, which reported 261 restored and 251 owed at 06:06:19. The four new in-flight attempts were seed 8165 Red/draw, 8166 Red/play and Red/draw, and 8167 White/play. Their prefix checks passed with 56, 20, 19 and 6 questions respectively, the last in each unanswered. These 97 extra replies and the prior 85 are outside the rated sample. They still count toward usage. No funds spent. At restart all 10,849 reply digests were unique.

All four new attempts belong to validation. The earlier four, including the prestart, belong to selection. Before inspecting any of these scores I added a sensitivity to both script arms in `formats.py`. Vary every replayed cell over either winner jointly, worst and best for Q4T. Also drop whole shuffles with a restart in either arm, retaining all paired outcomes on the others. Do this for each half and the full script contrast. Repeated failures of the same cell count only once in this uncertainty range. This is additional to the uncapped continuation analysis, with no change to sample size, scoring or adoption.


### 06:13–06:17 · Rematches and a distinction between an order and a cycle

The last 4,608 [rematch games](data/rematch_peers.csv) finished at 06:13:13 without failure. All 21,504 distinct games on 9001–9256 passed the audit (3,839,775 decisions in confirm_a, 2,179,647 in split, 2,254,241 in rematch_peers, 1,876,916 in rematch_script). At 06:14:59 I opened [results](results/rematch.json). Dense BT's largest miss was 7.35 pp. Only 18 of 21 bounded intervals were inside ±10 pp, Holm p = 1 for agreement. The worst backward score in the heuristic order was .500 with one-sided upper .522, Holm p = .00000315 for excluding a cycle with all arrows at least .55. For the four controllers on the first 32 blocks it was .531 with one-sided upper .622, Holm p = 1. On all 48 it was .505 with upper .578. I added post hoc fixed-forecast paired t intervals for the differences in proper scores, retaining all 21 outcomes on each seed.

**Exploratory follow-through.** The local test failed on Q4 versus Q1K. This does not tell us that a cycle is plausible because two nodes alone cannot form one. The original simultaneous [local limits](results/local_payoffs.csv) already give a lower limit above .5 for all four operational comparisons of Q4 or Q1K with Q1 or Phi. I also checked the first 32 and 48 using the bounded betting method. Even at .05/128 per direction all four clear .5. This motivates a direct graph check. Preserve the three original tests. For the new descriptive bounds, cover both heuristic tables (42 directions each), the four local script spokes (eight directions) and six direct comparisons at each possible common prefix of 32, 48, 64 (36 directions). Allow an additional full family of 44 local directions for arbitrary winners on **all** input stops and technically replayed cells together. Use .05/172 for each one-sided upper limit including uncollected sizes in the denominator. Check every possible simple cycle of length three or more, both including and excluding the script. No new games, change of enrollment or claimed advance registration.


### 06:17–06:20 · Test the graph directly

The [upper limits](results/cycle_upper.csv) on the strongest weakest arrow are .4585 for four operational controllers in 32 blocks and .4108 in 48. This excludes a majority cycle in the schedule's four-controller table even when we cannot certify the complete fixed order. Both limits remain below .5 on [every omission](results/cycle_loo.csv). The two limits allowing stops and retries either winner are .5786 and .5498. The latter reaches .55 in 41 deletions, too fragile to rely on. Including the script gives .5896 even under operational scoring. The heuristic validation and rematch bounds are .5421 and .5369. This separate post hoc family retains the original fixed-order and broader role analysis. The [tests](tests/test_ordering.py) checked every reported maximum by brute-force enumeration and all 80 local endpoints by direct multiplication from game rows. The eight model–script directions under each outcome convention appear twice with exactly the same data and limits. The 64-block option counts in the error allowance even though unavailable for five pairs.


### 06:20–06:37 · Full prefix audit repeated

After the heuristic jobs completed I reran `.venv/bin/python prefix_audit.py` over every extracted phase, including the script loop. All 178 records, 175 caps and three interrupted attempts, matched the previously reconciled file byte for byte (SHA-256 `971e38db6abe400f7acb4d6d762caf2d611182ecfc34a024e59da352390a04fe`). This check predates extraction of the menu study. All 172 current analysis tests passed.


### 07:16–07:20 · First menu arm complete and a concealment deviation

Q4T completed 512 indexed trials at 07:16:43 and the unchanged Q4 arm began. The first arm had zero indexed errors, no truncations and 21,272 recorded replies across attempts. Began extraction with output redirected. At **07:19:21** I searched the private runner log for launch, resume and success timestamps. The success line also displayed the overall Q4T reward **.4277**. This exposed a pooled outcome ahead of the planned choice. I saw neither the split scores nor any Q4 baseline score, but that aggregate contains information about both halves. The outcome concealment was therefore incomplete.

The intervention, sample, seed split, strict comparison, analysis and choice program were already fixed. Both arms still run to 512 regardless of performance. No analysis, allocation or selection decision changes in response. To avoid even a derived validation score from combining the aggregate with the selection totals, I will redirect the choice output and commit the generated file before reading it. Subsequent progress checks use explicit counter fields. This deviation limits the claim of blindness and does not invalidate the mechanical split. The separate peer games have not begun.


### 07:20 · Q4T extraction and launch accounting

Extracted Q4T with the [audited join](trace_data.py) and redirected its output. The original 20 and then 261 indexed successes had identical trace IDs, rewards, stops, truncation, token totals and turn counts after resume. Verified 512 distinct scheduled cells with 21,090 replies and [eight interrupted attempts](data/formatT_interrupted.csv) with 182 extra replies and seven unanswered questions. The [prefix checks](data/prefix_audits.csv) reconciled all eight. Whole-arm SHA-256 `70df109bcfcc9a4a66c6f12d437e6e220469d4427f43e922a24725c63b1671d7`. No inspection of split outcomes. The two decision files `change.py` and `model_choice.py` still match f20f4ee. Wall time 04:40:12 to 07:16:43 = 9,391 seconds including the two restarts. Logical size of the private run directory 39,567,228,818 bytes at 07:19:21.


### 07:59 · Session renewal and frozen timing rules

At 07:59:45 UTC the session deadline moved to 2026-12-31 07:59:45 UTC. No enrollment changes to the 512 games per menu arm or [pilot](CHANGE.md). Its sizing cutoff remains 2026-12-30 18:55:44 UTC. Only the [seat experiment](ORIENTATION.md) uses the added window. Its existing code caps the deadline used for sizing at 2026-12-31 07:55:44 UTC before subtracting its 45-minute verification reserve. Use the actual current deadline as input when the pilot ends. Later renewals cannot enlarge this sample.


### 10:15–10:17 · Matched script collection complete

Q4 launched at 07:16:44, ended at 10:15:00. Runner duration 10,693 seconds, elapsed about 10,695 seconds from directory creation. Logical recording size 37,288,966,557 bytes. All 512 indexed trials completed without a runner error. Twenty-three had truncation flags. The score ledger was extracted with output redirected. At 10:16 I also launched `./local.sh keep_probe.py run --retest`, the additional 512 paired opening presentations. This satisfies the 36-minute availability rule. The two tasks use different seeds and do not share gameplay.


At 10:17:26 `git diff --exit-code --quiet f20f4ee -- change.py model_choice.py` passed. `.venv/bin/python change.py decide` with redirected output wrote the selection on 8101–8164 only. Committing it unread. Choice hash `0eec7da5f54a520c8813351e7800b6305fdfc09bf0baf47994ea39758a1ab63c`. Baseline hash `84c790c4a93d42de2a60607f53ec5b7a815e3842f6beeb4265ecc8e335523d5d`. The Q4T file still matches the recorded hash.


### 10:17–10:18 · Menu results after decision freeze

Opened the [choice](results/target_choice.json) after commit 25a567b. The fixed rule kept Q4, 110 versus 101 wins out of 256. No individual omission changes it. The other half gave Q4 115 and Q4T 118. Forcing any outcome on all four selection replacements gives Q4T gaps of −4.69 to −3.13 pp, still retaining Q4. Doing so in validation gives −.39 to +1.17 pp. The full 128-block estimate was −1.17 pp [−4.88, +2.54]. Dropping every shuffle with a restart gives −1.61 pp.

The [paired results](results/format_extension.json) give Q4T 21.34% fewer calls [18.08, 24.51]. Across 512 games per arm, 21,090 versus 26,813 rated replies. Cancellations on eligible menus fell from 3,033/5,111 to 0/2,200 and cast/cancel pairs from 2,991 to zero. All 23 input stops were Q4's. Calls fell and completion increased as predicted. No material score increase against this script. Keep both arms of the peer test as registered even though the rule selected Q4.


### 10:18 · Lock the two-peer pilot

All 23 Q4 prefixes reconciled to reach 209 total checks. The separate opening retest completed 512 responses. At 10:18:37 `change.py lock` used the original durations 4,733 and 6,789 seconds, 31,026 seconds left under the pilot cutoff and 382,380,064,768 bytes free. [Enrollment](data/change_time.json) is 40 new complete shuffles, 12001–12040, or 640 games over four pairings. The [power simulation](results/target_power.csv) and both unchanged controllers' seat forecasts are fixed before peer play. Keep all four peer scores uninspected until additional seat coverage is determined.


### 10:18–10:23 · Opening retest and differing effects by deck

Launched `./local.sh change.py play targetBaseK` followed by `targetBaseP` at 10:18:56. The Q4–Q1K leg is live. No outcomes opened. At 10:19 I read [all eight opening conditions](results/keep_order_counts.csv). Q4 reproduced the combined effect of +53/64 on entirely new hands. The [example match](results/keep_order_effects.csv) had a larger effect (+51.56 pp) than first line (+39.06 pp) or index zero (−2.34 pp). The latter two intervals cross zero under the planned simultaneous rule. All 512 replies were valid. No change to any in-game controller.

At 10:20 the paired game-level breakdown showed Q4T ahead by 12 wins on White and behind by 18 on Red. It won 43 cells that Q4 lost and lost 49 that Q4 won. The deck contrast was +11.72 pp (exploratory p = .00171). I added a [single peer contrast](MENU_DECK.md) in cdc73ba. It keeps the coverage and main test fixed. The secondary deck forecasts will be locked with the scalar one, with both files unread until the seat timing decision. Synthetic checks of forecast matching, extreme assignments and each omission passed. Verified the real opening and script table counts independently.


### 11:32–11:43 · Q4 baseline against Q1K

160 indexed trials through 11:32:34. 15,595 calls, zero invalid or runner errors, 13 stops. Extraction with redirected output checked all cells and receipts. All 13 additional prefixes reconciled, giving 222 through this arm. File SHA-256 `036cc6bfa9fb69949c144c48f5a1a4e351921d72e35c7f54c6d1b2bd1fc4506b`. Wall time 4,418 seconds, runner 4,414. Logical size 11,875,215,501 bytes. The Phi baseline began in the same sequence. All 177 study tests passed before these additional rows were present.


### 13:20–13:24 · A technical context failure on 12040

The first Q4–Phi pass ended at 13:20:56 with one failure among 160 indexed games, 27 stop flags, 19,849 local replies and 6,496 runner seconds. The failed cell was seed 12040, Q4 Red/play in A. A Q4 request needed 18,586 context tokens, over 16,384, and the runner reported a provider error via the loopback 424 response. No result. The prefix check passed with 865 states, 863 actions and 144 questions, one unanswered. At 13:23 I used `./local.sh change.py play targetBaseP --resume` under the same limits. The runner confirmed 159 restored and one owed. No outcomes inspected.

Because this adds an interrupted peer cell to the earlier interrupted script cells, I will report a post hoc check on the average improvement forecast error, allowing either winner jointly on every technically replayed cell, separately from the same check on caps. Its extremes are obtained by assigning every replay in the Q4T peer and Q4 script games one, and every replay in the Q4 peers and Q4T script games zero, or vice versa. This follows from monotonicity of the logit link. I will also omit affected seeds jointly within each panel. Neither sensitivity changes the selection or either forecast.


### 13:24–13:25 · Peer forecast lock

At 13:24:31 the baseline replay completed after 108 new replies and 69 runner seconds. All 159 other scored traces matched the original attempt. The [failed cell](data/targetBaseP_interrupted.csv) used 143 replies, 367,165 input and 3,230 output tokens from both seats. Two attempts together recorded 19,957 replies and 160 valid results. Elapsed 6,717 seconds including restart delay. Logical size 13,397,228,896 bytes. Ledger SHA-256 `a35f7b279c3a32d09e75b6f3eaea9b664660721978639f318c9756dc2c975469`.

At 13:25:04 the original `change.py freeze` and `menu_deck.py freeze` ran with output redirected. No 12000-series scores or predictions opened. Committing the forecasts and baseline ledgers before the two Q4T pairings. Scalar forecast SHA-256 `e8735b600ed1d1ec14e710974f7e0ab8f71a0dd78e83b40a2c34a526b13fa1e7`, deck forecasts `48af4781bb9f6ccc01e9382becca69706204f7753bda0cd729fe5cef5bc80ecf`.


### 13:25–13:26 · Second baseline audit and replay check

Launched `./local.sh change.py play targetNewK` followed by `targetNewP` at 13:25:26 after verifying both committed forecast files. All 27 baseline Phi stops and the original technical failure passed the recording checks, bringing the cumulative prefix count to 250. Added the replay-only sensitivity to the scoring stage of `menu_deck.py`. Verified its extrema against every outcome assignment in a four-cell synthetic example and its omission rule by independent refitting. No change to the predictions or fitting functions. No peer outcomes or forecast values seen.


### 14:27–14:31 · Q4T against Q1K complete

All 160 scheduled games ended without cap or runner errors, 13,819 calls. The recording directory was created at 13:25:24, two seconds before my earlier log timestamp from the launch acknowledgement. Completion at 14:27:39, elapsed 3,735 seconds, runner 3,729. Logical size 12,626,296,902 bytes. Ledger SHA-256 `e8a9f76080a622776694205085dcb70a09de35e2aa3a8b73e1868252856a16df` with output redirected. Q4T against Phi is live.


### 15:22–15:27 · Why can one question exceed an entire slot?

While Q4T–Phi was running, the loopback server rejected two Q4T requests for context size (37,750 and 18,226 tokens for a 16,384-token slot). At 15:26 there were two provider errors in 82 indexed cells. The two unanswered Q4T questions were on 12009 Red/play decision 576, with 252 allocations in 65,409 menu characters, and 12016 Red/draw decision 710, with 126 in 27,105 characters. Both menus contained only allocations. The server log gives context demand by actor, without the game key. No 12000-series scores opened. Wait for all 160 cells before resuming.

**Post hoc diagnostic.** Added a [read-only check](menu_audit.py) of legal option counts and request sizes against the recordings, with no prompt content in its exports. On all local game phases **through the two scripted menu arms**, including interrupted attempts, 962 of 252,049 questions with successful receipts had allocation options. Three had at least 8,192 input tokens, all three with allocations. The two context rejections in this subset came with 109 and 126 allocation options. There were seven other questions pending at interruptions in Q4T's script arm, all without allocations. The earlier unfinished script turn and launcher that stopped before state creation had no pending model question. Standalone probes are excluded. These observations motivated checking every later phase the same way. They are neither a sample of independent decisions nor evidence of a preference for any allocation. Six focused tests including altered counts, seat labels and duplicate receipts passed. No treatment or endpoint changes.


### 15:31 · Freeze the remaining common-rival seat comparison

Amendment to my expectation at 07:59 that the seat experiment would use the extra time. Measured forward passes are fast enough that there may also be room to complete **one missing pair** on the same shuffles, after every planned reversal and repeat. The unchanged time rules for all existing comparisons still take priority. The [new design](RIVAL.md) fixes Q1K–Phi in both seats on 32 shuffles. This tests whether the one negative comparison among the script's twelve choices persists after matching seats. It is a secondary study chosen on the earlier local outcomes. The earlier SD suggests low power for a five-point reversal and appreciably higher power against ten points. Its timing check can cancel it, never resize it. No renewal can enlarge it.

The original scripted and Phi-based predictions for Q4–Q1K are .570932 and .418097. The independent rematch comparison uses these fixed forecasts with the latter derived solely from the old Q4–Phi and Phi–Q1K games. As of this freeze I have seen no scores for any 12000-series games and neither of the change forecasts. The existing pilot is still live. No additional costs.


### 15:32–15:34 · Numeric forecasts and independent checks

Ran `.venv/bin/python rival.py freeze` using only the original 5000 and 6000 series. [Probabilities](results/rival_forecasts.json) reproduce all six fixed schedule estimates, the additional Phi reference forecast and the noncentral t power checks in a4b350a. For the new pair only, `.venv/bin/python rival.py check` after the original seat games records eligibility and writes the timestamp. The documentation's replication procedure uses this record. Tests cover the deadline, exact sample, both role rotations, simultaneous assignment of all uncertain cells to either side, direct losses, each deletion and the no-variance case. A synthetic clock initially lacked `fromisoformat`. Corrected the test double. All 14 focused tests and the offline environment import passed. The live pilot remains in progress.


### 15:34–15:35 · Countercheck of the power approximation

The original [pilot power](results/target_power.csv) and [future power](results/next_power.csv) assume the generator's cross-peer dependence is known. In reality, both analyses of the controller change use an estimated covariance. I [compared the two formulas](results/next_power_covariance.csv) in twelve new simulations of independent peers, using exactly the same data in both calculations. For each of two sizes and two correlations use the null and ±10 pp violations, 20,000 new samples each. The largest absolute change in rejection at 128 and 40 blocks was .0028. The largest change in the probability of supporting agreement was .0037. At 384 and 192 these numbers fell to .0006 and .0011. Duplicated peers yield identical variance calculations. A test also re-creates 64 of the simulated data sets in a smaller case, runs the direct scoring code and verifies its decisions. All seven focused checks passed. Both older simulation files are unchanged. No inferences about actual peer outcomes.

### 16:19 · First pass complete on Q4T–Phi

The 160th cell finished at 16:19:27. The runner reported 19,540 replies, no invalid answers, 20 truncated, two provider errors and 6,701 seconds. Elapsed from 14:27:40 was 6,707 seconds. Both context failures matched the earlier diagnostic. At 16:19:36 I ran `./local.sh change.py play targetNewP --resume` without changing the model or slot. The runner retained 158 results, including all 20 truncations, and left two games to run. Both numeric forecast files and the uninspected Q4T–Q1K ledger matched their recorded hashes.

### 16:22 · Complete all peer games and lock the seat study

The two outstanding games finished at 16:22:09 with 321 further replies, one more truncation, 146 runner seconds. The [failed attempts](data/targetNewP_interrupted.csv) together used 252 replies, 597,551 input and 5,595 output tokens summed over both seats. All 158 prior scores were retained, 160/160 are valid with 21 truncations, no invalid replies. Cumulative phase replies 19,861, elapsed 6,869 seconds including recovery, 15,656,256,102 logical bytes. Extraction with redirected output completed at 16:22:42, SHA-256 `cbcb2e641754e27c4e144ad755c477b09831e0b9ee66d1cf0d57c74e48e58729`.

At 16:22:45 ran `.venv/bin/python orientation.py lock --deadline 2026-12-31T07:59:45+00:00`. The earlier ceiling and verification reserve give 53,278 available seconds with 378,810,183,680 bytes free. [The locked schedule](data/seat_time.json) uses all 40 blocks for both the first swaps and the second draw in each orientation. Play 960 new games in the order `seatBK seatBP seatB2P seatB2K seatA2P seatA2K`. No 12000-series results or forecast values were opened before this decision. The separate 32-block rival test is already fixed, subject only to the predeclared feasibility check after these games.

### 16:23–16:24 · First look at the peer pilot after commit 9d62c34

Started the six seat phases in the locked order at 16:23 via `./local.sh orientation.py play <phase>`. Ran `.venv/bin/python change.py score` and `.venv/bin/python menu_deck.py score`. All Q4T prefixes including the 21 stops and two interruptions reconciled, bringing the total to 273. [Scalar forecasts](results/target_forecasts.json) were .44473 and .70130. Q4T scored .51875 and .76250. The mean residual **+6.76 pp** [−0.52, +14.04], p = .0678 by the specified delta analysis, is opposite the expected sign and inconclusive. The bootstrap [+.03, +13.77] barely excludes zero. The preregistered rule stands. The predicted decrease on both peers worsened Brier by .00141 relative to no change. Without any of the replayed shuffles, the residual is +9.00 pp. The 50,000-draw bootstrap on the two available arms gives +5.63 pp [−.31, +11.88] on the two-peer mixture. The selected policy stayed the same, with zero realized change.

The [secondary prediction](MENU_DECK.md) was borne out. On White the change gave 31 extra wins in 160 games, on Red 13 fewer in 160. Difference +27.5 pp, t interval [15.65, 39.35], p = .0000325. Single peer-seed omissions give +25.0 to +28.85. Allowing either winner on every cap and every replacement gives +.625 to +40.0 pp. The separate change by deck gained .01207 Brier [refit .00433, .02164] over the common change. This was selected after the script comparison. All predictions preceded the Q4T peer games. Results and script diagnostics are in [the deck analysis](results/menu_deck.json).

**Post hoc mechanism check.** In the ledger the count of Red decisions choosing the actor's own player as a target rose from 24 to 73 against the script and 18 to 61 against peers. The White arm had 24 Q4 input stops against peers, the Red arm two. I will check the preceding spells, the other choices available, and the frozen original and reordered replies in the earlier independent 240-menu probe. Use whole-shuffle uncertainty for game and probe contrasts, and examine costs and completion by deck. This examines a possible explanation of the controller effect. It cannot identify the winner of a counterfactual game. No new tests of significance, selection of policies or model calls.

### 16:26–16:30 · Precision of the pilot interval and the larger replication

The preplanned test did not resolve the average error of +6.76 pp. The lower endpoint of the 20,000-draw percentile interval was just .03 pp above zero. I counted 489 nonpositive draws (2.445%). I added a numerical check using 50 × 10,000 new joint bootstrap draws in `menu_deck.py`. The same cases give [−.10, +13.82] pp and 2.687% nonpositive, Monte Carlo standard error .023 percentage points. That check changes which side of zero the percentile endpoint lands on. The delta test and the original 20,000 draws are retained.

In [the proposed replication](NEXT_EXPERIMENT.md), keep the same sample, primary target and decision rule first specified before the pilot. Add the descriptive deck forecast to the same forecast file, comparing it on the same replication. Both rules are now checked against their training panels before scoring. Added a test that an altered probability fails, and that the omission IDs use the **new** seed ranges. Both pilot score and forecast calculations remain as originally specified. The new calculation and tests require no new games. Measured timings project 45.7 hours on this machine for the proposed study.

### 16:26–16:31 · Why would the effect change with deck?

Read the original records with `aim.extract()`, matching 240 calibration cases and 1,664 rated games, excluding interrupted attempts from the behavior comparison. The compact [probe](data/aim_probe.csv) and [game](data/aim_games.csv) rows have only categories and counts. Actor call counts, target menus and self-targets match their full ledgers. Only target-or-cancel menus after a same-turn cast by that player enter the spell classification. [Analysis](results/aim.json) checks the response join and resamples shuffles.

The earlier 240 fixed menus included 100 Shock or Lightning Strike decisions on 54 shuffles. With original order, the integer grammar targeted the caster or its field on 20, the label grammar on three. Difference +17 pp [8.7, 26.2]. Of 18 switches to the caster's side, nine had been cancellations and nine had aimed at the other player. In the actual Red games, the number of games with such a choice rose from 108 to 180 (of 256) against the script, 49 to 106 (of 160) against peers. White saved 23.45 calls per peer game and eliminated 24 actor stops, versus 1.96 calls and two stops on Red. This post hoc check uses a previously collected sample of positions. The visited games cannot establish the effect of substituting a different target on their winners.

### 16:32–16:34 · Signal 15 during the first reversed pairing

The first `seatBK` launch ended with status 143 just after writing the 21st index entry (16:32:05). No runner error or provider rejection was recorded. The signal's cause is unknown. Verified the processes had stopped and the GPU was idle. On a still uncompressed stream the ordinary reader of final compressed shards returned zero. The plain index and 21 terminal recording directories confirmed the earlier successes. Ran `./local.sh orientation.py play seatBK --resume` at 16:32:36. Its archived and current indexes each had 21 retained entries before the first new completion. The restart used unchanged requirements.

Three games on 12006 stopped, with 432, 254 and 55 complete actions in roles 1, 2 and 3. The outer two had unanswered questions. Role 2 had 39 successful calls through decision 249, followed by automatic choices. The last snapshot, decision 255, offered only pass. The internal action record ended inside the observation after 8,192 bytes, exactly matching the prefix of its expected header and complete seat transcript. I checked the full observation against the state and **did not count the incomplete action**. A fourth recording on 12007 role 0 ended before a first state. Its two deck contexts, pilot, self-play opponent and initiative are consistent. Added explicit checks for the partial action and the second type of startup failure. Verified these four prefixes individually and passed twelve related tests. All four launch attempts must reconcile again with the final ledgers.

### 16:36–16:40 · Reproduction through the pilot and a change in deck mix

All 189 study tests passed at 16:36. A temporary reconstruction from the row ledgers through the last Q4T game, with the locked but unfinished seat experiment omitted from the temporary inputs, matched 158 results and 11 figures byte for byte. This excludes the two historical aggregate audits that require private inputs. The complete usage and game summaries await the later matches.

I then reused the exploratory paired ellipse of the heuristic mixture analysis on the two controller arms. [The estimates](results/aim.json) place the switch in preference at 60% White for the script and 29.55% for peers. The approximate simultaneous bands by panel allow a tie at White weights of 16–100% and 0–60%, respectively, on a whole-percent grid. The same opponents, initiative balance and cap rules are assumed within each deck. No change to the planned comparison or selection. Twelve focused tests passed, including an independent per-shuffle reconstruction of the weighted estimates and errors.

### 16:41 · Rehearse the repeated seat analysis with nonidentical games

A synthetic trial with different scores in the four draws raised `ValueError` in the optional bounded interval. The three added quantities (first gap, repeat gap and change over time) had inherited the [0,1] domain of disagreement rates. All can be negative. Used [−1,1] for each, verified a synthetic sample and a sample with nonnegative observed differences, and reran the original heuristic repeat analysis. Those files remain byte identical. Twelve focused tests passed. No seat-swap outcomes analyzed and no change to forecasts or the primary test.

### 16:42–16:47 · Check the collection guide separately from the portable rebuild

Corrected the optional replication instructions to initialize empty receipt logs for manual model-free retries and the optional context diagnostic. Removed a premature figure command because its last forecast and post hoc targeting inputs would still be missing. A run with no pending decisions now records an empty prefix ledger with its header. For the fixed-position probes I changed source enumeration to use only retained runner recordings. This protects a new collection against a technically replayed calibration cell supplying its opening twice. No collection parameters changed.

The first scratch rehearsal called the optimizer without the XMage import path supplied by `local.sh`. After matching that wrapper, I replayed the analysis steps in their documented order on the already collected compact rows, with empty optional logs and supplying the sample size decisions, peer calibration and peer outcomes in stages. **135 of 135** comparable result files matched through the pilot. All 193 study tests passed including checks of probe provenance and an empty audit. The 12 command blocks in the guides passed a Bash syntax check.

At 16:47:49, finished checking the change to probe sources on the private recordings. Identical input messages on all 128 opening positions. The saved case list, all 240 fixed targeting inputs, all 960 target categories and all 1,664 game rows matched the prior extractions byte for byte. No further model requests for these checks. Root Ruff and branch whitespace checks also passed.

### 17:35–17:37 · First swapped seat complete

`seatBK` finished at 17:35:21 after 4,336 elapsed seconds including the interruption (3,760 runner seconds on resume). All 21 prior successes retained with identical trace IDs, stop, reward and usage fields. The [scored ledger](data/seatBK.csv) has 160 games, 155 audited finishes and five input stops, one by Q1K and four by Q4. Q1K in A earned 68 points, Q4 in B 92. SHA-256 `fce40091d6d6c047da8657acd90bba3b9ef03e439206c4752c80a0aecc74c7e2`. Phase storage 12,027,931,642 logical bytes.

All nine unfinished recordings reconciled. Of 15,397 replies, 15,281 belong to retained games. The [four interrupted attempts](data/seatBK_interrupted.csv) used 116 replies with 214,740 input and 2,457 output tokens and left two questions unanswered. Neither was an allocation and there were no context rejections. The incomplete pass and prestart both passed their separate checks. Started the remaining locked order at 17:35:59, `seatBP seatB2P seatB2K seatA2P seatA2K`. No change to the sample.

### 18:26 · Mid-run local usage checkpoint

At 18:26:05, summing all full local reply receipts (including the first 9,075 from `seatBP`) plus the seven decision and diagnostic tables gave **753,796,961 tokens**. That is 746,269,216 input and 7,527,745 generated tokens on 351,523 replies. The total includes successful calls in interrupted attempts, 5,770 probe replies and repeat prompt content each time it is submitted. It excludes the two simulated cap tests, unsuccessful calls with no token receipt, and any nonlocal usage. Current recorded game usage alone is 745,964,258 tokens. This is the local servers' prompt and completion accounting. It cannot measure how many prompt tokens required new computation after any cache reuse.

Using the pair-specific averages of `targetBaseK`, `seatBK`, `targetBaseP` and `directpk` for the remaining slots gives about **1.016 billion** tokens at completion if the last conditional comparison runs. This is a resource forecast. No sample size or analysis decision changes. Incremental inference spend $0, reservations $0, nominal remaining $50.

### 19:02–19:30 · An oversized request in the first Phi seat swap

The outer run reported one technical error by the check at 19:02:50, on 12029 role 1 with Phi in A. Q4 in B reached decision 533 with 460 allocation choices. The menu alone occupied 84,069 characters of 88,729 in the user message. The Q4 server in this phase reported one 46,207-token request exceeding its 16,384-token context. This is larger than the previous maximum of 37,750. There is no evidence about how a full game from that position would end.

The first `seatBP` run finished at 19:29:58 with 20,513 replies, no invalid responses, 159 valid games including 31 input stops, one operational error and 6,832 runner seconds. The nonzero return stopped the shell before the next phase. At 19:30:23 I ran `./local.sh orientation.py play seatBP --resume`. Both indexes showed the same 159 valid games before the new one finished.

### 19:31–19:34 · First matched seat comparison

At 19:31:45 `seatBP` completed with 134 additional calls, 76 runner seconds on resume and 20,647 cumulative replies. Elapsed 6,946 seconds including recovery. Started `seatB2P seatB2K seatA2P seatA2K` at 19:31:51. All 159 prior successes were preserved. Phase storage 14,142,647,015 logical bytes. [Ledger](data/seatBP.csv) SHA-256 `0c79159102deda2f5bddb3befdb9a4a2877834c2aab332ff0b8d82bbcbf8aa88`. Phi in A scored 41/160 and Q4 in B 119/160. Phi had 21 input forfeits and Q4 ten. The [interrupted attempt](data/seatBP_interrupted.csv) had 108 replies, 222,890 input and 2,427 output tokens. A first menu join ran while the prefix audit was still processing and failed on the missing pending question. After all 32 prefixes were checked, the same join reconciled and confirmed one oversized allocation menu.

With both first assignments finished, ran `orientation.evaluate` on the A1 and B1 panels. Q4's score in A minus B was **−7.50 pp** [−14.20, −0.80], paired bootstrap [−14.06, −1.25], p = .0292. It is neither large by the 10 pp point rule nor precise enough for agreement. The disadvantage was 10.01 points smaller [3.31, 16.71] than the prediction. Excluding all four shuffles with a technical replay gave −6.25 pp [−13.29, 0.79]. The rematch prediction improved Brier over the seat prediction by .00501 [−.00210, .01212]. No claim about the repeat results.

An exploratory review by actor and color found 96 Q1K self-target selections as Red in A and zero in B. A check of available prompts in earlier games identified 87 separate shuffles with a two-player menu. [The supplementary plan](SEAT_NAMES.md) records the exposure, hypothesis, repeated-game check, naming and order experiment, sample and decision rules before reading repeated outcomes or obtaining any new replies. The planned probes leave the predeclared games unchanged.

### 19:35–19:38 · Freeze the decision sample

Protocol at `63713b1`. Ran the `name_probe.extract` function at 19:36 before adding its CLI. Verified the prompt and preceding same-turn cast for all 147 decisions with only player targets among 217 audited Red finishes. All concerned Viashino Pyromancer. Seven games stopped. The [224-row coverage file](data/name_cases.csv) has SHA-256 `81320843f1f1072ac82568b752147cd3d77a24ddf85a280770d03e09ee59fd8d`. The 55 calibration positions were selected from 94 games, the 32 positions from play against Q4 from 53. Original self-target counts were 41 and zero. The source opponent and seat are confounded.

Checked the same named controller, current actor, turn, prompt and choice on extraction. `.venv/bin/python name_probe.py check` formed 696 distinct scheduled queries per actor with shared random draws and unmodified examples. Eleven tests passed for data integrity, exact prompt reversal, pure name, index and order responses, variance, bootstrap bands, coverage and omission arithmetic. No probe request dispatched yet.

### 20:15–20:49 · Preserve enrollment and prepare a second recording audit

The available time extended again. The seat and rival deadlines, the 06:54 limit for the fixed-menu probe and every sample size remain as written. No further GPU enrollment. After the model work I will rerun the environment's verifier on every finished game with local models and re-extract game and attempt ledgers in temporary storage. [The read-only mode](trace_data.py) requires agreement on the audit and the full CSV bytes. Five coverage tests passed, including deliberate corruption of a ledger in a private test directory. The prefix checks continue to cover stops and interruptions separately.

### 21:21–21:24 · Repeated Phi with Q4 in B

[`seatB2P`](data/seatB2P.csv) completed at 21:21:36 after 6,585 seconds elapsed, 6,580 runner seconds. All 160 cells valid with 20,043 replies, no invalid or technical errors, 134 finished and 26 input forfeits (16 Phi, ten Q4). Phi scored 35, Q4 125. SHA-256 `b47ecaee6cdcc1087b4508c9cbd9ad5acc5e524a79d4959b699c85c43edf42e9`, 13,943,717,849 logical bytes of recordings and logs. The next phase started in the registered order. I am extracting each remaining ledger when available to meet the rival timing check, leaving the complete recording audit for the end of inference.

### 22:33–22:36 · Repeated Q1K with Q4 in B

[`seatB2K`](data/seatB2K.csv) finished at 22:33:55 with 160 valid results, 151 finishes, nine Q4 input stops and no technical failures or invalid replies. Q1K scored 74, Q4 86. In 80 Red games Q1K targeted itself 104 times in 60 games. The other player was targeted 21 times. This is the same physical seat as the 96 self-targets in 62 games. The second Q1K sample in B is still pending. The phase used 15,220 replies over 4,334 runner seconds, 4,339 elapsed, 12,089,289,922 logical bytes. SHA-256 `3b6a375092d6e22aa5ec3f9fca9a78ea4bd33030283b51c3ea5802b75313070c`. The original assignment repeats began with Q4–Phi.

### 22:42–22:44 · Can a selection actually cost life?

I checked an [audited game](data/seatBK.csv), 12040 Red on the draw from Q1K's perspective. Turn four, cast Viashino Pyromancer on decision 67. On decision 72 the local model chose itself. Both players passed, the damage ability disappeared, Q1K's life fell from 20 to 18 and Q4's stayed at 19. In another example, 12001 Red on the play, Lightning Strike had two intervening mana actions before both passed. Q1K went from 20 to 17.

These examples were selected after seeing the pattern. To check whether they are unusual, audit the public transitions around **all Q1K player targets as Red against Q4** on the four scheduled passes on 12001–12040. No new games or replies. Restrict confirmation of actual damage to a short sequence where one damage spell or ability is on the stack, only its actor's mana decisions intervene, both players pass, the stack empties and only the chosen player's life drops by the named amount. Count ambiguous transitions explicitly. This post hoc lower count describes immediate outcomes. It cannot tell us how many games the controller would have won with a different target.

At 22:45, [the resolution check](damage.py) matched both examples on the original recordings. Three synthetic tests check the different spells, mana costs and ambiguous cases such as a changed stack, an intervening response or a missing following state. The complete count awaits the last Q1K repeat.

### 22:48 · One change with all later actions fixed

Two actual hits motivated [a controlled replay](REDIRECT.md). Redirect a single confirmed hit to the other legal player, preserving other actions and stopping on any divergence beyond the expected life totals. Register the diagnostic before any aggregate damage extraction or replays. Even a different terminal winner here would only establish what is possible **with fixed choices**. This optional check runs on CPU after inference.

### 22:51 · Controlled replay checks

[redirect.py](redirect.py) reads both private move sequences, uses the bridge directly from the start and makes no language-model requests. The projection parser covered all 969 recorded moves in the two orientations of the example deal. [Five synthetic tests](tests/test_redirect.py) checked both seat orders, forced and voluntary passes, a changed winner, mismatched states, earlier endings, exhausted actions and multiple targets in a game. The actual engine interventions wait until after local inference.

### 23:34–23:48 · Are the controllers strong enough to learn from?

One Q4 request in the second forward Phi pass exceeded 16,384 tokens at a logged size of 62,388. The unfinished Red game on 12016 has a damage allocation with 330 options and a 109,449-character action list. Keep this as a technical failure. No change to context or limits.

A post hoc check of the 48 common direct shuffles, after the question about basic model competence, gave marginal-script Brier scores .18222 overall, .20164 removing all edges touching Q1 and .25577 also removing Phi. We retain all games for the original analyses. The last comparison leaves just Q4–Q1K. These are **different sets of opponents**, so increasing loss here need not imply a worse forecast of the remaining pairs. It costs little to predict a lopsided match more accurately than a coin. Telling two close controllers apart is a more difficult test.

I registered [a tactical diagnostic](TACTIC.md) in response. Use actual engine positions that require the choice to change on the **same menu**. Is there a correct response to the board, or just a preference for a particular offered action? No live probes or branch tests yet. This addition leaves all player samples and the earlier experimental deadlines unchanged.

### 23:49–23:54 · Tactical test readiness

Ran two disjoint engine checks, 99071 and 99072, using [the paired source builder](tactic_sources.py). All 16 continuations passed benchmark audits. Four reached the next turn, all and only those that selected the attacker. In the first check the response count also covered the second main phase. I restricted it to the same turn with combat or a stack still present before the second check and before the research seeds. White could respond on all eight branches of that check. Survival always means under the specified passes. After a successful defense, only to permit a terminal engine audit, we pass through to one more White attack without defending. This intentionally artificial ending contributes no score. Each pair has a byte-identical system string and menu. Only two tap indicators and one attacker reference change. [Four model-free tests](tests/test_tactic.py) cover common aliases, answer pairing, display conditions, bounds and cancellations. No answers sampled yet.

### 23:54–23:55 · How difficult is a 50–50 reference to beat?

Extended the [roster sensitivity](results/local_rosters.csv) to removing Phi alone, separate role predictions, refitted intervals and extreme assignments to all stops. The gain over .50 after removing Q1 was .04836 [joint .02962, .06442], but the worst assignment of 80 stops makes the loss .26053. Removing Phi alone left loss .16998. For Q4–Q1K the best possible constant forecast on the measured sample gives .24997. A script-only role control gave .22446, player role profiles .22571. Each gain over a coin has a joint interval spanning zero. Predictions of a **particular game** and a **balanced pairing** have different limits. A direct calculation from the raw scored cells independently matched the 16 rows on losses, finish subsets, caps and hindsight optima.

### 23:55–23:56 · Opposite seat in the practice cases

A third disjoint tactical smoke on 99073 passed on all eight committed targets, with Red in A. The first two had Red in B. Across the three engineering deals all 24 continuations matched the specified combat outcome. All remain outside the research sample.

## December 31, 2026 · UTC

### 00:17–00:18 · Two damage menus interrupted the second Q4–Phi forward pass

The run starting December 30 at 22:33:55 returned at 00:17:56 with 160 indexed cells, 158 valid, 22 input stops and two technical failures. It made 19,418 successful requests over 6,233 runner seconds, 6,241 elapsed. In addition to 12016, 12028 as Red on the draw reached a second allocation menu at action 705, with 165 choices and a 27,444-character action list. The Q4 log records rejected requests of 62,388 and 18,703 tokens for a 16,384-token context. The server gives no explicit game IDs. Started `--resume` at 00:18:26 on the two failed cells with unchanged settings, preserving the caps.

### 00:20–00:21 · Complete second forward game set against Phi

Resume ended 00:20:24. Runner duration 111 seconds, 118 elapsed on resume and 6,389 including the break between attempts. [The 160 scored games](data/seatA2P.csv) contain 138 finishes and 22 stops, nine Q4 and 13 Phi. Q4 won 131/160, after 114 on the first draw in this orientation. [The two interruptions](data/seatA2P_interrupted.csv) add 256 successful replies with two unanswered questions and no terminal engine result. Cumulative across attempts 19,675 responses with zero invalids. All prior valid games retained. Logical bytes 13,488,623,962. Scored ledger SHA-256 `9a5cb5a59b420a1deb5b6f1e70a922d8697eedada7b5456e16dea4ffb6284283`. The last Q4–Q1K forward repeat began at 00:20:50.

### 01:32–01:34 · What repeats with fresh draws?

The [last seat repeat](data/seatA2K.csv) finished at 01:32:43. Of 160 games, 148 ended and 12 had Q4 input stops. Q4 won 71, Q1K 89. No invalid replies or technical failures. Used 15,408 replies, 4,308 runner seconds, 4,313 elapsed and 11,641,976,729 logical bytes. SHA-256 `26f7e7b9b32df33bb2971e4bf8f1190bdac4663f3d41793fa379dd089eb59833`. The [time check](data/rival_time.json) at 01:33:38 found 373,614,796,800 free bytes, all original stages complete and 40 available shuffles. It admitted the fixed 32-shuffle Phi comparison. Began the first 128 games at 01:33:45 with Q1K in A.

Recomputed [the first swaps](results/seat_results.json) and [the planned repeats](results/seat_repeats.csv). Q4's A minus B score was −2.81 pp [−8.75, +2.82] on the repeat. Against Q1K it stayed negative, −9.375 pp. Against Phi the sign changed to +3.75 pp. Replaying the same orientation gives 27.34% disagreement, cross-seat 29.22%, excess 1.875 pp [−1.41, 5.31]. Cross-seat disagreement with a different shuffle is 42.76%. The primary decision on the first swaps remains inconclusive.

[In-game self-targeting](results/seat_targets.csv) as Red repeated. Q1K on the second draw did it at least once in 60/80 games in A vs 2/80 in B, +72.5 pp [60.0, 83.75]. There were 104 such choices in A and two in B. Q4 did it in seven games in A and none in B on **each** draw. Intervals use 50,000 paired seed resamples. These are the same original deals. The name experiment uses different positions and has not run yet.

### 02:46–02:47 · First Q1K–Phi orientation

[Q1K in A](data/rivalA.csv) finished at 02:46:50, 128 indexed games, 19 token stops, 15,349 replies, zero invalid or failed calls. The phase took 4,379 runner seconds and 4,385 elapsed, 12,163,360,787 logical bytes. Extraction passed. SHA-256 `0adbebf03a3d995ffee429e4ddceffb9cffb8d1f78f3ac8bc34b0559122a683a`. The reverse pass started immediately. No matchup analysis on the partial sample.

### 04:04–04:05 · The shared reference changes the favorite

The [reverse pass](data/rivalB.csv) completed at 04:04:29 after 4,654 runner seconds and 4,659 elapsed. Used 13,024,647,348 logical bytes and 15,994 responses. No technical or invalid replies. Phi in A won 30, Q1K in B 98. All 21 stops were Phi's. Scored SHA-256 `6f2171273c41edde0b298a70b896f6441bdd0e8a3fc843f5c0afdb9b1bfa6580`. In the first pass Q1K won 94, Phi 34, with three Q1K and 16 Phi input stops.

With both orientations available, [the locked 32-shuffle comparison](results/rival.json) gave 128/256 Q4–Q1K, 183/256 Q4–Phi and 192/256 Q1K–Phi. The choice of Q4 based on script play cost 3.52 pp in the sample vs the predicted 4.59 pp benefit. Paired t 95% [−10.95, +3.92], p = .343. Fixed choice **inconclusive**. The average omitting any one shuffle stays negative but caps permit either direction. Old direct, script, and Phi forecasts scored .25003, .25503 and .25671 Brier respectively on Q4–Q1K, as ordered by the point prediction for direct vs either alternative. Both paired gain intervals span zero. Refitting the Phi route gives a +4.45 pp gap [−6.37, +14.58] with joint seed resampling. No new pair or extra ranking test implied.

Checked all 87 fixed menus and 696 requests per controller. Started the player-name probe at 04:04:36, before its cutoff and after the scheduled games.

### 04:11–04:12 · Ordering outweighed naming

The fixed-name probe ended at 04:11:14 after 398 seconds. All 1,392 replies parsed. [Q1K](data/name_Q1K.csv) first line minus second, +55.75 pp [50.86, 60.63]. Index zero minus one, +23.56 [20.11, 27.01]. Name A minus B, **−25.29** [−28.74, −21.84]. I got the name direction wrong. With name A and index 0, moving the player's own line from first to second brought the count from 57/87 to zero. With index 0 and own line first, renaming to B raised it to 81/87. All Q1K effects crossed the Holm and 20 pp criteria. Only line order excludes zero under simultaneous bounded sensitivity. [Q4](data/name_Q4.csv) chose itself six times total and no effect cleared the adjusted rule. [Contrasts](results/name_effects.csv) use the original 87 eligible shuffles, weighted by their source counts. The menu order also changes the order in the grammar. Six tests passed, including a second calculation of all 522 single deletions from the raw mapped indices. Reply SHA-256 Q1K `7002f6be11cfd94d21569bc2d4ffed7ca73f6ad1b796713dcf5f439781997f89`, Q4 `464384040acfcf225c7474b514fca7f52b2ad0ead1bc48acd073abfe34ea2370`.

At 04:11:21 started the tactical source collection with four low-priority CPU workers. No controller replies for those seeds until the engine checks finish and the answer key is fixed.

### 04:26 · Tactical positions locked before sampling

Engine collection ended 04:26:37. [Cases](data/tactic_cases.csv) SHA-256 `4ca9022feb01abc409cdc651c1b55f2707fe4aeda737cf0bd990f70ccb8687e2`. [Branches](data/tactic_branches.csv) SHA-256 `687dcfa28f7c8ac4df6846faea33d02c6de0efdb6d9b399f5f980dd4a2042bf4`. Of 78 deals, 11 ended without the required Shock menu and three hit the turn limit. All four quotas filled. The 64 pairs include all three creature combinations, with 24 Priest/Lions, 20 Priest/Knight and 20 Lions/Knight. The engine verified 512 branches and 257,832 actions, with the tactical outcome measured before the artificial finish. All 128 hits on an attacking creature let Red survive the turn and all 384 other committed hits ended the game on that turn. The public combat-group rule picked all 128. The script picked the opposing player on all 128.

Red had no option to respond after committing to any target. White had a legal alternative to passing during the stack or combat on 312 branches. On **25 shuffles**, neither player had such an alternative across any of the eight branches. Show their unassisted counts separately as a descriptive sensitivity, without changing any tests or selecting among outcomes. There are 384 scheduled replies per controller. Checked the schedule and the message hashes. No model replies on these positions yet.

### 04:26–04:31 · Final inference and another control

The four tactical response sets started in order with Q4 at 04:26:57, after `46cd86a`. Q1K is complete and Phi is running. Counts only. No additional inference planned. Before reading any tactical answers, registered [a CPU comparison](MENU_ONLY.md). Infer one decision rule per original controller from the frequencies of chosen positions given the action kinds and whether this is a mulligan. Play those four tables on the six known edges. For a direct comparison with a live player facing the same unmodified opponent, the Q4 table and a simpler fixed rule will face the script on the separate 8101–8228 deals, using only the 5001–5064 actions to build the table. The 7,168 new control games cannot alter the original comparisons. No training on outcomes or access to the players’ observations during table play beyond the specified inputs.

### 04:35–04:36 · Tactical outcomes and GPU release

GPU sampling ended 04:35:20 after about 503 seconds. [All response counts](results/tactic.csv) reconcile with the 1,536 paired replies. No invalids. SHA-256 for [Q4](data/tactic_Q4.csv) `305956358badd59348305f630021e60f11700d03ad8180aad77500e008eae890`, [Q1K](data/tactic_Q1K.csv) `0fa1f14997a33d77fcd84a73b183cf29cb8fb913d2e1e6c951bd5a6e1b6cfa01`, [Phi](data/tactic_Phi.csv) `b437934dff5b2a6c8c7775f7a6afbf707f5d8b5112e559a088060319466a966a` and [Q4T](data/tactic_Q4T.csv) `ab2117387d2ed8b238fbd6767bd7f64d83276c2536c78e81c65675dbc8135094`.

In that order, the controllers tracked the attacker on **8, 14, 0 and 23** of 64 deals. I got the first two in the wrong order. None met the reliability criterion. The upper simultaneous one-sided Hoeffding limits were .310, .404, .185 and .544, leaving only Q4T inconclusive against the 50% threshold. On the 25 deals without response options the counts were 6, 2, 0, 11. With a cue they got 47, 59, 6 and 64. Naming the answer gave 43, 57, 14 and 64. The name helped most only for Phi. I added the forced-subset counts and self-hit fields to the analysis during sampling. I checked all responses and [768 deletions](results/tactic_loo.csv) by an independent calculation.

Post hoc at 04:36–04:37, conditional on switching between the creatures, test equal probability of either direction with two-sided binomial p-values, Holm across four ordinary conditions and p = 1 with no switches. Q4T switched correctly all 23 times (adjusted .000000954) and repeated the first target on the other 41 deals. Q1K switched correctly on all 14 (.000366), Q4 on 8/11 (.453), Phi on none of zero. This concerns state sensitivity on selected positions, under branch exchangeability and independent deals. The result can be driven by a tap flag alone. Neither the switch test nor the assisted results change the decision rule.

Started full CPU verification at 04:35:23. This includes re-running the engine verifier on the original finished model games and reproducing the compact game and interruption rows without replacing them, plus checking all nonterminal prefixes. In parallel extracted the [life transitions](data/damage.csv) and [control frequencies](data/action_counts.csv). A raw count of all game receipts including technical failures, plus standalone probes, gives 467,712 successful local replies, 1,007,931,441 input and 10,075,425 output tokens. No further inference planned.

### 04:36–04:38 · Did the damage land?

In all 320 games where Q1K was Red opposite Q4 on 12001–12040 there were 499 choices targeting a player, all offering both players. The [resolution check](results/damage.csv) confirmed 190/202 self-hits and 283/297 opposing hits. Confirmed self-damage totaled 398 in 117 games, from 111 Pyromancers, 61 Shocks and 18 Lightning Strikes. Three ended the game immediately as losses on 12007, 12030 and 12036. The strict rule left 12 self-targets unresolved. SHA-256 `abfeb7c05bcbe13b779b1575a2472c19189b792dc7083b70b8a670d772169ff4`. Restricting to audited finishes left 174 self-hits across 106 games. Controlled replays started at 04:36:30.

The new [control policies](menu_policy.py) in `2193610` recovered all 57,080 model actions in the four calibration phases. Table sizes 88, 50, 142 and 91 distinct lists plus mulligan indicator for Q4, Q1, Phi and Q1K respectively. SHA-256 `996e4058039a62c36de5a892558ea9a8a4a0740b78bdfb2467312952ececc277`. Four tests passed. At 04:37:56 started the 32-game smoke on 99081–99082.

### 04:39 · Menu control launched

The separate engineering run completed at 04:39:44, 32 audits and 20,280 actions, no stops or errors. The live and offline manifest checks agree. At 04:39:52 after `87687ab`, launched `./local.sh menu_matches.py --workers 8` with [frozen frequencies](data/action_counts.csv). A reproducible shuffle interleaves the two comparison samples. The outcome analysis will follow collection. I will not tune the policy or sample to early results.

### 04:42 · Check actual opportunities to finish

An artificial, matched position identifies whether the model reacts to a board change. It cannot say whether a real game presents an equally clear decision. I added the [finishing check](FINISH.md) after reviewing those tactical results and the two-seat Q1K life totals. All model scores were already known. I will check the first Red decision with an apparently winning player target in every regular game and ask XMage to verify opportunities in audited losses that took a different first action. No extra model responses or scored games.

### 04:43–04:46 · Control estimators and end-of-game checks

Eight tests passed for [menu imitation](tests/test_menu_policy.py), including the complete analysis on an artificial set of control outcomes. The new engineering smoke on the [finishing check](finish_replay.py) used the earlier known hit on 12020, with the role in the original Q4 ledger. Q1K was in B playing first on Red. It chose White at decision 407. Both unmodified replay and the procedure paying and passing after that choice reproduced the audited Q1K win at decision 409, with White unable to act and falling from two life to zero. This is a positive check outside the sample of losses. Eleven synthetic tests passed, including mana, unforced replies, controls on both sides and counting a cancellation followed by a recast only once per game.

### 04:49–04:51 · Life changes, then winners

At 04:49:31 started the full screening pass in `finish.py` on the 5,120 nonpilot local games with two low-priority workers. First [239 tests](tests/) passed. The [attacker figure](figures/attacker.png) uses the [counts by menu position](results/tactic_choices.csv).

The [original single-target replays](data/redirect.csv) finished at 04:50:32. SHA-256 `9bf7bc902e1d4e2d48c5705c7025a3ce0e1769e10b4ec625dda591a76bd4012f`. Of the 106 games, 74 were originally losses and 93 controls matched through the terminal result. Of 174 planned changes, **five** flipped a loss to a win on **three** games, 90 matched the winner and 79 remained unresolved. Of those 79, 20 had a failed control, 58 needed more moves and one changed the projection after the hit. All five gains were later wins, none immediate. In the first A pass on 12027, targeting the other player on just one of 49, 103 and 300, in three separate runs, turned a loss ending at 474 into a win at 443. The other gains were on 12017 and 12020. These positions are selected, and all exhausted replays arose from actual losses.

**Correction before any second pass.** The 13 failed controls all stopped at a `MULTI_AMOUNT` menu in the original record. The active stack, object classes and cards in the projection already ignore UUIDs. I overlooked that raw ordered allocation labels can themselves embed object UUIDs and three-character prefixes. Checked a real example on 12008 at decision 336 against both battlefield keys. This violates the stated intent to ignore ephemeral IDs in [REDIRECT.md](REDIRECT.md). I cannot recover the exact differing field of those discarded replay observations. The original data and outcomes stand.

Use an **additional, separate sensitivity** on the entire enrolled sample of 106 games and 174 hits. Normalize only allocation labels that reference a public battlefield object with a confirmed matching name and short alias. Preserve the seat, public card characteristics, ordered assignments, amounts and within-menu distinction between copies. No other relaxation. Compare all original and revised results, retain unresolved cases, never pick a more favorable result between runs. No substitution on any specific failed game. Use the ID-insensitive comparison for the upcoming finishing check as well. Only phase counts through calibration are known on that screen, with no eligible cases or outcomes examined.

### 04:53–04:56 · Replay checks

Started the complete second pass at 04:53:14 after `4ac6600` on three workers. The [original mismatch menus](data/redirect_labels.csv) all have replaceable references for the 13 unmodified runs. The one changed run with an unmatched menu shows a single-option `SELECT` and has no reference to replace. Label audit SHA-256 `f8ec0f80a22447bc97e23e71b43c8a02ba8802f8ffde5893facfd196b7bc4768`.

The first full screening run on the winning-target question stopped at 04:55:13 with a coverage assertion after calibration and the primary pair. I had looked for each phase in a single folder, overlooking the separate 16-block extensions of the five secondary pairings. No results were written or examined. Reused the existing registry for both parts, restarted all phases at 04:56:10 on three workers and added a regression test. All 12 targeted tests passed.

### 04:57 · Reconcile the longest missing questions

Post hoc engineering check. The server logs omit game IDs. I know eight size errors, long allocation menus in the corresponding phases and the markup of the largest menu. I have not retokenized them. For **all interrupted, unanswered allocation questions**, use the pinned offline Qwen tokenizer to reconstruct the counts, including the chat template. Check each against a successful earlier receipt for the same actor from the same game, then require the multiset of sizes by phase and actor to match the server errors. Test a simple representation change on the exact same text. Where the ordered allocation labels repeat and the numbers agree with the value tuple, show the labels once followed by every index and value tuple in original order. Require byte-exact recovery of the original text, count how many questions together with the maximum reply would fit in their original slot and preserve all failures. This only tests prompt size. No model will receive the altered representation, and the cost and game ledgers remain unchanged.

### 04:59 · Skeptical check on what the menu controls imitate

The menu controls are in progress with results still closed. An important alternative explanation for any discrepancy is simple lack of coverage. Even a rule using only action kinds will look unlike a small lookup table if the table has never seen most of the required menus. Conversely, the same score may be possible while taking very different actions. Check the locked menu policies directly on the actual decisions in the already observed controller games used for comparison. This descriptive check never calls a model, runs a new game or changes a control. Use the 512 `formatB` games and the 1,152 common direct games only. Reconcile every completed model decision, including choices before an input stop, against the per-game counts.

For each actor, report the fraction of questions with a previously seen signature, the share of observed actions with zero probability under the frozen table including its fallback, and expected agreement of one fresh draw with the recorded choice. Compare with fixed priority, uniform random among permitted choices and the most frequent training choice, breaking ties at the lowest index. Show the upper bound from choosing the best constant index per signature **after** observing the test choices as a diagnostic. Remove effective singletons (after undo and keep constraints) in a sensitivity. Count exact indices. Weight calls equally, so long games contribute more. No independence assumption, significance test or estimate of move quality. A frequent correct guess can reflect a menu with few real alternatives.

### 05:00–05:03 · Eligibility and a second question about wins

At 05:00:33 I started the action check on the original recorded choices without opening the table games. At 05:02:30, 53 focused tests passed including the tactical counts, first replays and allocation encoding. Read-only guard check at 05:03:01 gave $0 settled, $0 reserved, $50 nominal remaining and $31 under the extra study limit.

The [full screen](data/finish_cases.csv) ended at 05:03:29 with 5,120 unique cells and SHA-256 `05589dc46cd9ae709d53802efd0c51e12d22032dc30775a4ffc9f6652742c73a`. Started all 15 eligible losses on 14 distinct shuffles at 05:03:31 with four workers in `finish_replay.py`. At 05:03:42 there were 197 first in-range positions for models on 97 distinct shuffles. Of these, 66 aimed at White, 88 at a Red permanent, eight at Red itself, ten at a White permanent and 25 canceled. The script aimed at White in 61/61. All 66 model choices of White were audited wins. Of 131 choices other than White, 15 were audited losses, eight were stops and **108 were also audited wins**.

**Separate post hoc extension, before reading any of the loss replays.** The 108 wins are a way of testing how often win-only evaluation can overlook a clear tactical opportunity. Verify every one of these wins under the identical rule as the losses, in a separate ledger. Keep the original winner for the control, switch only the first eligible target to White, pay and pass. Count audited immediate finishes with the opponent forced to pass, separating optional replies, original cancellations and the other choices. I expect more than half of these 108 wins to have a proven earlier winning line. This is descriptive on selected positions. Count the actual advantage in number of decisions including automatic steps, without interpreting it as tokens saved. A controller may win by other means and may have no preference for ending the game quickly. Leave the eight interrupted games outside both replay sets. No changes to the registered loss cohort, scores, sample or decision rules.

### 05:05 · Complete prefix coverage

Rechecked [all 425 incomplete attempts](data/prefix_audits.csv), including exact matches for the 314 previous rows. SHA-256 `9c638a6b73d5c9e95cd64d331f3b13de887984ed97614f156c20a9b2fc94e5ee`. The 404 operational stops had 308,490 complete actions, 309,298 states and 69,262 logged questions, one unanswered each. The 21 technical interruptions included 17 with a pending question, one partial automatic action, one script loop and two stopped launches before the first state. These have 41,647 complete actions and 1,270 successful replies in total. No terminal outcome assigned to an interrupted trajectory. A fresh count from the local receipts plus fixed positions at 05:05:18 matches 1,018,006,866 tokens including 14,771,135 on 8,698 probe replies.

### 05:05–05:06 · Reconcile oversized prompts

The full [menu join](data/menu_load.csv) finished at 05:05:37. Totals 459,014 successful game calls, 993,302,295 input tokens, 1,903 allocations, 11 successful prompts at least 8,192 tokens (all allocations), 404 unanswered caps and 17 unanswered technical interruptions. Eight of those 17 are allocations. The [offline size check](data/allocation_sizes.csv) completed at 05:05:58. All eight earlier same-seat receipts match. The eight unanswered allocations reproduce the entire phase and seat multiset of rejected sizes exactly. SHA-256 `ff7912674b8cebc7324b264082a49a7afffcb3aa451bf7619b21c624cdd0b08b` for the check and `ab007a983ecf625bd50ae756e2138b8677cc078d513feaef409c24602f452189` for the [independent usage totals](results/local_usage.csv).

Changing only the repeated listing of names and splitting the amounts into columns cut the largest request from 62,388 to 10,710 and all eight together by 76.69%. Every original list was exactly recoverable and each compact prompt plus 96 tokens fits. No model saw a different prompt and no rejected request contributes to the receipt totals. Eight integrity tests passed including a check of the final prompt totals.

### 05:06–05:07 · Immediate wins in losing games

The [original 15 loss checks](data/finish_replays.csv) completed at 05:06:48. Every original loss reproduced with an audit, nine changed to wins on the spot with no White response available. They came from eight different shuffles. Six replays stopped during resolution before a first pass. SHA-256 `a856553ba4e19ad1d86bbfe4f8f7ddd2e44aec392dac5f94acd2f547c0e24db4`. On 8110 Q4T had White on two life at decision 1,075, picked a Red permanent for Shock and lost at 1,148. Changing the target to White, paying one mana and passing instead won at 1,078. On 12006 the Phi pilot as Red in B aimed its two damage at itself while the other player was at two. It could instead have won in just two passes. The [strict extension on the 108 wins](data/finish_wins.csv) started at 05:07:16, with exactly the same resolution procedure. The two sets of cells are disjoint.

**Further sensitivity, recorded before any replays under a different rule.** Viewed the original decisions of the six unresolved cases. In five the original cast put one to three prowess abilities from Monastery Swiftspear above the damage spell immediately after payment. On the sixth the original choice canceled the cast. The strict checker requires the spell to remain alone through resolution and would stop at any such trigger. At 05:07:40 the separate strict run on wins had not logged a result. Include **every** `resolution` stop in either strict cohort in a separate check. Preserve the strict counts. Restart with a full unmodified control and change the same first target. Permit only the matching damage spell and zero to four non-targeting Monastery Swiftspear prowess triggers above it, on the same turn. No new spell, target, attack or other decision. Pass once each per stack item. Check the matching source, that exactly one trigger disappears after each pair of passes, life totals throughout, audited terminal damage, White responses and all other original conditions. Count forced wins separately from voluntary replies, unproved cases and wins with a shorter path. I expect at least one additional demonstrated opportunity. A second line of play can show that an earlier test was too restrictive. Neither result is a change to an original game score.

### 05:08–05:11 · Can action types predict what they did?

The [held-out counts](data/action_counts_test.csv) finished at 05:08:26 with SHA-256 `27d174015850cbd210646af59037542c2952d47b53b180cfad7b8b17034ed05e` for 164,780 recorded choices. The [mode](results/menu_agreement.csv) of the script training frequencies predicted 21,390/26,813 = 79.8% of the new Q4 decisions against the script. The corresponding hindsight maximum among rules using that information was 21,477. One draw matches 72.8% in expectation. Excluding effective singletons left 23,782 choices, 77.2% matched by the mode versus 39.0% by a uniform legal guess. On the four direct groups by actor, menu coverage was 99.59–99.95%, and the training mode got 76.1–84.6%. Under 0.7% of each group's actual choices had zero probability after fallback. New control games still closed.

At 05:08:42 checked [a subset with at least two targets](results/menu_multiple_targets.csv) after seeing the totals. Q4 matched the modal choice on 974/2,160 (45.1%) such decisions against the script and 42.9% against peers. For Q1K the training mode under these conditions was always index zero. That matched 93.9% of its 2,208 multi-target calls. A question can concern a card as well as a player. A repeated choice can reflect a loop, so no tests that assume independent decisions. Independently recomputed these matches and the first winning-opportunity table. Eight related tests passed.

### 05:13 · Would Q4 have aimed at White anyway?

One more alternative explanation for a tactical success. We know Q4 was the only model to choose White in any first opportunity with Shock or Lightning Strike (25/68), have inspected general targeting and know the action table accuracy. A model might simply favor hitting the player whether or not it can win. Compare with nearby life totals before interpreting those 25 apparent successes. This is a post hoc descriptive check on **Q4 only**. Using a different policy after seeing no hits on those spells would make a weak comparison.

Use each of the 1,344 Q4 Red games. Keep all 68 first in-range spell cases exactly as screened, including canceled choices. In every game also take the first qualifying Shock or Lightning Strike when White is one to three life **above** the spell's damage and, separately, the first at least four above. Do not select on future actions, results or whether an in-range prompt occurred elsewhere in the game. For each case compare the recorded White targeting indicator with the mean in the nearby group on the same spell, physical seat, ordered menu kinds and player positions, always excluding the entire case shuffle. Weight matched cases equally and state how many lack a comparison. Also compare with the more distant group. Show the contribution of the matched groups and the table prediction for the exact case menus. I expect a higher White rate in range than in the nearby group. Menus can contain different cards, initiative, boards, opponents and turns. No randomization, significance claim, imputation for lack of overlap or inference of a causal life effect. The control game results remain closed. No new model or engine play.

### 05:14–05:16 · Recheck of the altered games

Started the optional outside-range comparison at 05:14:58 in a single low-priority process. Two synthetic tests passed. Earlier, 252 study tests passed before that addition.

At 05:16:31 the [full corrected sensitivity](data/redirect_normalized.csv) completed. SHA-256 `6c9beb878cddeafc5d3697d773c34d6a827a034edc43dbb02b8a66fc5bd7adeb`. All 106 unmodified controls matched. Every one of the 188 previously terminal rows is unchanged. Of the 20 previously untested interventions, 14 exhausted their sequence, four retained their winner and two changed the winner on shuffle 12030. Q1K as Red on play in A had dealt two to itself with Shock on turn one at decision nine and two more with Pyromancer on turn nine at 230. Switching **either** target individually won at 384 instead of losing at 421. This is a different game from the lethal self-hit on the same shuffle in the second A draw.

[Updated totals](results/redirect_normalized.json) are 94 unchanged results, seven later loss-to-win flips on four distinct games, 72 exhausted in original losses and one projection mismatch after a change in an original win. No immediate win and no win-to-loss flip. The seven successful changes arose from the same orientation and draw. The terminal replays cover 64 of 106 games while the unresolved ones span 44, with overlap. No imputation or outcome revisions.

### 05:18 · Support for the matched comparison

Before any totals from `reach.py`, add a descriptive single-deletion check. Drop the whole engine seed from cases and both sets of potential matches, repeat the exact matching and record the number supported as well as the new differences. Do this for every shuffle in the Q4 Red games, even when there is no qualifying decision on that shuffle. No changes to the choice of controls or the interpretation.

### 05:21 · Low life and exact thresholds

[Screen](data/reach.csv) finished at 05:21:02, SHA-256 `73c14d56047a2403bbba9bd94e12935b559eff57c33e0c646c2f8db9fa3442d7`. Recovered all 68 decisions on 45 different shuffles. In 1,344 Q4 Red games, 106 nearby and 1,221 distant decisions were available. Unmatched White choices 50/106 and 710/1,221, with three and 501 menus of only three actions respectively. [Matching](results/reach_pairs.csv) yielded 64 nearby comparisons (101 distinct controls) and 66 distant (716 controls), using some controls up to eight times. Q4 aimed at White on 25 of each set. Mean matched rates 46.29% and 23.61%, giving **−7.22 and +14.26 pp**. I predicted the wrong direction for nearby positions. The Q4 script table gives 12.78% on all 68 exact cases. These lookups only see action kinds.

After seeing the two rates, compared the [same cases](results/reach.csv) on both. All 64 with nearby comparisons also had distant ones. Rates 39.06% in range, 46.29% nearby and 23.57% distant. Ranges over [296 deletions per group](results/reach_loo.csv) with rematching were −9.61 to −4.90 pp and +11.74 to +16.57 pp on the originally defined comparisons. This stability does not quantify complete sampling uncertainty. Four tests passed, including an independent reconstruction of the matched means.

### 05:22–05:23 · Stalled control game, before reading any control scores

At 05:22:11 the progress log for the menu controls reported an unresolved cell on 8132, White on play, Q4 **table** versus the script, draw 0. This reached `arena.py`'s 8,000-action safety limit. No engine outcome. The final actions on turn 15 repeat the script's choice of a blocker and forced cancellation. This is a second occurrence of the pattern found in a model game, with no model participating here. The table had seen just 101 nonautomatic choices. Other cells continue, with no partial outcome analysis. Keep the existing [rule for a stall](MENU_ONLY.md). No replay for a better result.

Specify the implementation before unsealing. Verify each such prefix with the engine checks including the pending observation. Replay both policies on their recorded inputs to confirm the choices and check for an earlier operational stop. Retain a separate compact failure ledger, never add a result to an unfinished game. For each affected comparison calculate two endpoint scenarios on the full design, giving every unresolved cell zero or one, so an omitted game cannot favor a preferred conclusion. Report the score bounds, paired intervals conditional on those assignments, and extremes over ordinary stops as well. Omit the entire affected shuffle as a sensitivity. Keep the comparison descriptive under its original rule. If a table pair ever stalls, use only shuffles complete on all six pairs for the secondary cross-validation diagnostics and identify the omitted set. Include every affected pairing in the endpoint analysis. No change to the pairings or play policy. Do not use the literal resume command on this design after a script stall, since it would include that cell again. Record genuine infrastructure failures separately.

### 05:24–05:25 · Check the control prefix

The [first failure check](menu_stalls.py) at 05:24:39 verified both policies on all 8,000 received actions and the pending observation against the final decision snapshot. The repeated pair began at 516. There were 3,742 complete pairs, one last block at 8,000 and a pending cancellation at 8,001. The [separate ledger](data/menu_stalls.csv) records no winner or controller cap, 101 calls for the table and no fallback. The missing outcome can move the main estimate by at most 1/2,048 = 0.049 percentage points on its own. Nine tests including an artificial partially observed control panel passed. Only error metadata and the failed prefix have been inspected so far, with no inspection of completed control-game scores.

### 05:26 · Would an unused opportunity be visible in a win rate?

The [108 audited wins](data/finish_wins.csv) finished strict replay at 05:26:02, SHA-256 `c7ea27aea6687c2961a81ffb6d05553b0dc10a7a837573e843a416825dd76836`. All original controls reproduced. The [strict check](results/finish_wins.csv) verified 41 earlier wins across 36 shuffles, below my prediction of more than 54. The other 67 were unproved during resolution. Among the 41, 26 chose a Red permanent, four chose Red, three chose a White permanent and eight canceled. Across these cases the earlier path saved 1,978 engine decisions, median 16, range 2 through 418. The largest was Q4 on 8200 Red/draw. At decision 384 on turn 14 it targeted a White permanent with Lightning Strike while the opposing player had three life. Hitting that player won at decision 388. The original won at 806.

Only after the strict run completed, added the option to allow verified prowess abilities. Twenty-five targeted tests passed, including changed source, wrong trigger order, optional responses and a missing stack transition. Started the [additional check](finish_triggers.py) at 05:26:13 on four workers, for 73 unresolved first attempts, six losses and 67 wins.

### 05:32–05:35 · Independent audits and the remaining triggers

The final read-only verification finished at **05:32:53**, 57 minutes 30 seconds after launch. Re-running `trace_data.py --recheck` with the 33 labels in the [score ledgers](results/games.csv) reproduced all 5,156 rated local game rows and 21 interrupted attempts exactly, including each of the 4,752 terminal audit dictionaries and all 404 input stops. All checks ran on the original workstation. The portable analyses do not need those private recordings.

The [supplemental replays](data/finish_triggers.csv) finished at 05:34:46. SHA-256 `5c2de29013a4ec66c1cf142c61f8cccf37aa622844aafd59339bb7686620210c`. Each of the 73 had between one and three qualifying triggers. All unmodified controls reproduced. In losses all six were audited wins with White forced to pass after the target change. In wins 66 were earlier forced wins, one a win only demonstrated against passing with another legal response. This last one was Phi as Red in `directp1` on 6030, role 2. We have not evaluated the alternative responses. [Counts](results/finish_triggers.csv). The original 41/108 strict check remains below its prediction.

Together we have witnessed 15 immediate wins in losses on 14 different shuffles, and 107 earlier wins in actual wins across 68 shuffles. Of the 15, nine aimed at their own permanent, three canceled, two aimed at a White permanent and one hit itself. Of the 107, respectively 77, 18, six and six. Median 15 decisions earlier, range 2 through 418, 4,643 fewer decisions in total, including automatic actions. No comparison in eight cap games.

### 05:36 · Could a forecast benchmark see these errors?

We already know the identities of the affected games and the forecasts. The maximum arithmetic gain in these 4,096 nonpilot model Red games from taking the 122 established winning lines at these positions alone is 15 wins (0.37 pp). As an **illustrative sensitivity only**, compare the original and recomputed marginal forecasts on the original 48 common shuffles, giving Red the demonstrated immediate wins while leaving all other outcomes untouched in memory. Check both the strict and the augmented proof sets. Refit on 5001–5064. Show the number of script and pair outcomes changed, balanced odds, directions, Brier and log loss. I expect the primary to stay exactly the same and the Brier shift under .005. No formal test. This is a hindsight calculation using the answer key and original trajectories. It changes no records or nominal primary results and is not a performance estimate for a deployed controller.

### 05:38–05:41 · Sensitivity and verification

The first invocation of `finish_effect.py` indexed a probability matrix with the 2×6 index array as one index. Its shape check failed before producing output. Corrected to paired row and column indexing and required agreement with the frozen forecasts to relative tolerance 10⁻¹². The [results](results/finish_effect.csv) give Brier .18222 originally, .18227 correcting the nine proven strict cases and .18100 in the supplemental version. The first has two changed calibration outcomes and no changed pair outcomes. The second has three and four. The largest forecast shift was .79 pp, and the primary estimate did not move. [All six before and after](results/finish_effect_pairs.csv). These are diagnostic substitutions. No winning line has been added to a score ledger. Independent tests recomputed the original odds and each version from raw win counts. A first test failed on the blank decision field of ineligible games and now selects only actual opportunities. All 269 tests passed.

The [local receipt totals](results/local_usage.csv) add to 467,712 successful replies, 1,007,931,441 input and 10,075,425 generated tokens, or 1,018,006,866 total. They exclude probes without a success receipt. Every phase used the same physical workstation. There were no paid requests or pending charges.

### 05:41 · Does the failure recur in the stronger archived runs?

We know the winners, menu agreement with the script, mulligan and exchange counts from the four archived medium-effort blocks (7–10), and all the local in-range counts. We have not counted their specific target decisions or seen how often they could win this way. For a **post hoc scope check**, use [the same three damage sources and legality checks](FINISH.md) including cancellations. Use every Red game among the 32 recovered v5 medium-effort recordings, including any of the three with a failed initial audit. Look at all choices with both players legal and the source alone on the stack. Count first choices within range exactly as for the local screen. Expect fewer self-targets and more play directed at White when in range, if any such menus exist. The high win rates make this a weak prediction. The script also aims at White whenever possible and the models can also win by combat or other means.

As a direct reference, check the same choices by the local models as seat A on Red against the same v5 script, including retained pre-cap choices. Take the original four calibration panels and the two script arms of the decoder experiment, separately. Check their counts against the original screen. Report the number of games, choices, decisions directed at oneself, an allied permanent, White and a White permanent, and cancellations. Separate player-only opportunities from menus with other targets, and count decisions and games separately. Save only grouped counts for the private archive, no text, IDs, order of play or game-level histories. If eligible first choices occur we will count them without assuming the spell would resolve. No additional inference or new games. Four shuffles, two pilots each, are far too few for a general claim about a family. These are different settings, exposures and seed samples. No test, causal claim or adjustment to any previously reported estimate.

### 05:42–05:45 · Archival check and a zero

The [grouped counts](data/target_scope.csv) finished at 05:44:37. SHA-256 `d0d26645907f07ee4a591f4db4eedd9baa5dde29d08ff1c653632accbff64547`. Reverified every archived medium-effort recording and reconciled all 1,024 local games from these six phases with the original screen. All 16 archived Red seats made at least one of the choices. Haiku aimed 18 of 27 at White and nine at a White permanent. Sonnet aimed 15 of 23 at White and eight at a White permanent. No self, own field or cancel, 19/19 at White on player-only menus. The **three** first opportunities in range all had additional legal targets, and the models chose White all three times. Four shared engine seeds, no claim of reliable tactical judgment or any effect on winning. Q4 in calibration also hit all three, Q1K none of seven and Phi none of three. Q1 had zero such opportunities.

The biggest surprise in this comparison is Q4T on Red against the script. It chose White on 298/358 player-only menus but 0/523 with other legal targets across 233 games. Q4 chose White on 331/348 and 128/688 respectively. This can happen if index preferences keep Q4T from looking far down the menu.

**Pre-inspection check for this pattern in the two archived peer panels.** We already saw 62 aimed at White of 402 Shock and Lightning Strike questions across those opponents, zero on Q4T's in-range spells in all phases and the results of the [paired probe](results/aim.json). We have not split their full damage counts by menu size or inspected the exact index distributions. I expect Q4T to aim at White less than 1% of the time with any creature available and most of the time with players alone. I expect it to choose index zero on at least 90% of the former, with indices for both players after all the other targets. Test these descriptions in the peer phases separately, retaining script scores as context. Use the [original aim rule](aim.py), including only Shock and Lightning Strike after an identified cast. Apply it identically to both arms. On each menu confirm White is in the exact response grammar constructed from the archived prompt, the decision and prompt match the request and actual legal action, the legal alternatives round-trip, and see if the same index is ever chosen when it has another meaning. Count choices by index, label category, number of targets and first action direction. These comparisons are conditional on reached positions. They cannot identify the sampling distribution, its cause or the effect of a different decoder on play. No inference.

### 05:46 · A check on fixed inputs

While the decision and decoder audit is running, compare the same split on the 100 earlier [damage cases](data/aim_probe.csv) with both label and index responses to identical situations. We already reported aggregate choices. The [original probe design](CANCEL.md) includes both the original menu and a swap of the first target with the final cancel option. The action count is three for player-only casts, greater otherwise. Retain both orders and both controllers, including every cancellation. Check whether the zero also applies to ordinary order with the integer grammar here, and whether putting cancel first changes it. Count both directions of within-position change. No new queries, statistical test or estimate of a win effect.

### 05:47–05:49 · Even the position of other choices matters

We recovered the exact alternatives for all 2,342 damage prompts under the prior [cast-adjacency rule](aim.py), with 11,067 alternatives in total. In `./local.sh aim_index.py --extract` the digest identifies the receipt, the decoder builds its original grammar and every literal alternative maps to its index both in the adapter regex and in XMage's `completion_action`. This is a present-day reconstruction from exact prompts and unchanged scripts. It cannot verify sampler probabilities. The new [decision table](data/aim_indices.csv) has SHA-256 `b99dafb45fdbb70d2040dcaf05761188b4a658334fddcdd805a950a9ad13d4ea`. [Full counts](results/aim_indices.csv).

Q4T picked the opposing player 0/532 vs script, 0/123 vs Q1K and 0/183 vs Phi with creatures available. These 838 menus were in 365 games. With just players and cancel, the counts were 79/129, 35/54 and 27/42. Both opponent predictions for White held. White and Red were always the last two targets. Q4T selected zero 447/532, 89/123 and 152/183 times respectively on the creature menus, short of the 90% prediction in both peer samples. The prediction that White is positioned after creature targets was correct. The casts here need no lone stack item and exclude the Pyromancer ability. This accounts for the different totals from the first screen.

Using `.venv/bin/python aim_index.py --positions` I checked the probe task ordering and RNG seeds, identical integer grammar and all the unmodified lines. The White player line stayed identical in 100/100. In all 66 cases with creatures, both player lines stayed identical. Their [indices](data/aim_positions.csv) have SHA-256 `9d32e536787b81d6e1a172123452a834d8c8c25929669390c34100562da28921`. In 66 decisions on 46 shuffles, swapping only the first creature and cancel with ascending numbering moved White choices from 0 to 43 with integers, and from 15 to 51 with labels (36 changed to White, zero moved away). [Counts](results/aim_fixed.csv). A large effect with the exact same player lines motivates a test on a situation that has a different correct answer on each side of a damage threshold.

### 05:49–05:50 · One more controlled distinction

The local tournament servers were shut down at 04:35, with no further inference planned. The result on identical player lines motivated [a controlled test of a one-point change](ONE_LIFE.md). A held position can test a layout but cannot tell us if a display effect is larger than a material state effect without independent variation in that state. The new design constructs complete paired games with exactly two or three opposing life and the same menu. It asks for 3,584 further decisions, at most about 20 minutes on the original GPU, only after CPU play ends. No change to any previous sample, forecast, spending limit or plan for full games. No paid work.

### 05:51–05:55 · Engineering the single-digit test

The first practice invocation missed the Java path. Supplying `XMAGE_JAVA_BIN=$HOME/.local/jdk21/bin/java` reached decision 786 on 99101 and completed a terminal audit. Full tests of the same seed and 99102–99104 finished at about 05:55. All 32 continuations verified. Three of four deals gave neither player another response during the specified continuation. No White player could respond. The system message, hand, board, menu, card aliases, decision count and every other displayed character were identical within each pair except for White's life digit. One additional check of the horizon works in these games. After killing the sole attacker and surviving that turn we attack with Fire Elemental to give Red a verified win on the next turn. **Hitting the attacking creature can win both positions.** The answer key discriminates the fastest available finish. Report both the criterion and the winners on the pass line.

Proceed with the four CPU workers on the declared 31001 series. Generate data only after committing the builder. Keep the games where further Red responses are possible, flag them as planned and retain the answer keys separately. No generation on the GPU until the other CPU games complete.

### 05:55–05:58 · Answer schedule and mock scoring

The four-worker collection began at 05:55:38 after `4e1a448`. The frozen schedule in [one_life.py](one_life.py) uses the shuffle-level RNG, randomizes all prompt orders and retains the two exact repeats in every set of 14. Use the same 96-token maximum for both formats and both menu orders. The original dispatch default remains unchanged for earlier studies. The ordinary order uses the same grammar as the global player. The swapped layout holds that format fixed. Reversing the prespecified permutation before scoring prevents a mere index change from counting as a preference change. We check the actual presented messages, both grammar strings and the answer key before scheduling.

Nine synthetic tests covered both orientations and play orders, the one-digit check, equal sampling seeds, reverse choices, invalids, cancellation, per-seat bootstrap counts and a controller that wins both games under the pass continuation while never tracking the threshold. All 296 tests passed before any answer sampling.

### 06:14–06:16 · Another unresolved control, and a check of the forecast trail

Second failed job was `Q4/scripted_v1, 8193, role 0, draw 1`. Reran `menu_stalls.py`, completing at 06:15:25. The first failure reproduced exactly. On the second the script in B first blocked at 338 on turn 11 and alternated blocking and canceling for 3,831 pairs through decision 7,999. It blocked at 8,000 and had a further observation at 8,001. The table had used 79 choices, zero fallbacks. [Unresolved cases](data/menu_stalls.csv). Two games span 2/2,048 = 0.098 percentage points of control score. No outcome imputation for the actual ledger, no retry, no score inspection.

I compared files at first addition to the current checkout using `git show`. Every file matching `results/*forecast*`, as well as the search checkpoints, target-menu selection and diagnostic retest choice, still has its original bytes. `historical_predictions.csv` is a separate case. The correction of rank ties at `c758889` changed the bootstrap counts and the last floating point digits of intervals but none of the six estimated probabilities. This is a local history check. Commit dates do not prove when a private observation was first read. The entries above record departures from concealment, particularly the pooled reward from Q4T.

### 06:32 · A control reached its own limit

Third failure, with all completed control results still closed. On 6006, role 0, draw 1, Q1K table versus Q1 table, the error was again the 8,000-decision limit. A preliminary replay of the prefix put the first controller cap at decision 900 in turn 19. B, the Q1 imitation, had used all 256 choices with no fallback and A had used 52 with no fallback. The menu is `block pass`. [Training](data/action_counts.csv) has 185/185 Q1 and 437/437 Q1K responses choosing block in that situation. The next menu offers just cancel. After the controller limit, the audit continuation gives block priority as well. It kept stalling. Verifying the full prefix now.

The protocol assigns the controller that would need a 257th answer an operational forfeit. There is also no audited terminal outcome. Keep the cell in the failure ledger. Carry out the original two scenarios and omit the entire shuffle from primary cross-validation as specified at 05:22. Include a **separate sensitivity** for this distinction. Refit cross-validated table probabilities including every affected shuffle for which all the stalled table games have a verified budget stop. Use only the known operational rule at that point, no claim of a winner or scoring during the audit continuation. Show the contrast against the complete-shuffle analysis. It may differ from the estimated loss on the same training and test set. No changes to gameplay, exclusion criteria, test statistic or stored games. If there are further table stalls without a prior limit, those shuffles stay out of this sensitivity as well.

### 06:33–06:35 · Outcome still closed

Complete recheck of all three failure prefixes passed at 06:33:44. On 6006 the first repeated block came at 470 with 3,765 complete block/cancel pairs. Added explicit logging of a prior controller stop to [the checker](menu_stalls.py). A second full verification at 06:35:15 confirmed decision 900. Ten synthetic and policy tests passed, including a cap in a table-versus-table match with an audit stall. [Scoring code](menu_scores.py) computes both the specified complete-shuffle forecast losses and the sensitivity [including earlier forfeits](results/menu_operational.csv). The extra results go to distinct fields. No completed control game outcome inspected.

### 06:35–06:36 · One-life answer key freeze

Collection ended 06:35:59 after 40 minutes 21 seconds. Of 69 deals, five reached the 72-turn limit (31007, 31009, 31012, 31016 and 31046). The 64 eligible pairs used 16 per cell. [Case inventory](data/life_cases.csv) SHA-256 `63c5fbe821d1499eadded93494396ac3c7065349a9dd64bdc332ede853aac2fb`. [512 audited continuations](data/life_branches.csv) SHA-256 `34c59dc93748133a714bd972cb2d192075fcdd1ddeea4096e882f0ca164774dc`. 479,120 actions. Earliest and latest test turns 22 and 71. All actual decisions and terminal results matched the answer key. Of the 192 Red wins, 64 were immediate, 128 on the following turn. The low-life defensive success took exactly 23 more actions than hitting White in all 64 comparisons. No alternative White response after targeting. Four deals gave Red a response option on all eight paths. The other 60 had none on any.

Every test menu ordered Fire Elemental first, Savannah Lions second, then players A and B, then cancel. This was observed at construction. Swapping first and last thus moves neither of the two useful targets. The higher-level test cannot distinguish reading the attacker from a preference for index 1. The earlier paired attacker test varies which creature index is correct. Both `.venv/bin/python one_life.py check` and `./local.sh one_life.py check` verified the 64 pairs of message digests and 896 requests per actor before any sampling, including the single-digit and position invariants on all 14 versions. The GPU remains unused during CPU collection.

### 06:59–07:03 · Further missing controls

The prefix audit finished at 07:02:21. All seven failure records verified on every stored step, including the unmodified action rules and the one last pending observation per game. In the two new script cases (8135 and 8210), the script in B alternated between blocking and canceling. The tables in A had 87 and 46 choices respectively, with no previous stop. In the other two (6032 and 6020) the Q1K table in B exhausted the 256-choice allowance before decisions 1,302 and 1,063 respectively, then the audit continuation kept blocking and canceling. No technical retries. Known losses for the separate budget calculation concern B on 6006, 6020 and 6032. The completed scores remain closed.

### 07:30–07:44 · Eight interrupted games and 7,160 audited control results

The last stalled history on 8182, role 0, draw 1 verified by 07:30:44. B was the script on Red. It selected its first block at decision 188 of turn 7 and completed 3,906 block/cancel pairs. A had used 26 nonautomatic choices. The next decision, 8,001, was pending as expected. The eight-worker run ended 07:41:52 after about 3 h 02 m with the expected nonzero exit for missing outcomes. All 7,168 jobs occur exactly once in the union of the [terminal cases](data/menu_games.csv) and [incomplete cases](data/menu_stalls.csv). No restarts or substitutions. SHA-256 `183b322017f8b2abc9b85df8cd8cc973a1ecabec200d8b0f96d3e4643adef024` and `4227efaf344f2e4afd3b4f29970a64569cb24a51709c76a7472558525e6a0570` respectively. The complete games used 4,243,413 engine actions. Only Phi's table had any pre-audit budget stops among those, two. Verified the inputs for the [one-digit comparison](ONE_LIFE.md) again after CPU collection. Began sampling on the local GPU at 07:44:08 in order Q4, Q1K, Phi, Q4T. No other games running.

Opened the [scores](results/menu_comparisons.csv) at about 07:44. I expected a greater than ten point live advantage against the script. Q4 scored 225/512, the imitation 859 wins with five unresolved out of 2,048. Assigning either endpoint throughout yields a gap of 1.76–2.00 pp. The paired t intervals reach from −1.67 to +5.43 pp over these assignments. The bootstrap extremes are −1.66 to +5.37. [All single-deal deletions](results/menu_loo.csv) give point differences 1.38–2.46 pp. [Removing all affected shuffles](results/menu_complete_deals.csv) leaves 123 and gives 1.88 pp. Descriptive by design because of the five stalls. The deck contrast did go as predicted, with a live advantage 11.4–11.9 points larger on Red. The untrained priority rule scored 232/512, far above the historical random player's 14.75% in its later sample under a different design. Q4 lost 23 games on budget against the script in this comparison, losing 1.37 pp overall to the priority rule and tying it in the 489 games where both finished.

All six imitation means have the same favorite as model play at either endpoint of the three missing secondary games. The [operational calculation](results/menu_controls.json) with the known forfeits gives mean absolute score error 3.54 points and a maximum 10.81 on Phi versus Q1K. This was predicted to happen on at least one edge. That edge had 39 model stops and changing all model and control stops could reverse the gap. Among the three pairs with all terminal audits on the control side, only Q4–Q1 meets agreement. The Q4–Phi aggregate gap of 4.30 pp hides −12.24 on White and +20.83 on Red. That contrast of 33.07 pp has a descriptive 95% paired bootstrap interval [17.97, 47.66]. Selecting it after inspection limits the inference.

The [original predictive comparison](results/menu_brier.csv) on the 45 fully observed shuffles gave .17785 Brier for table play predicting model outcomes, .18012 for script BT, .25 for a coin. The paired jackknife gain of .00227 [−.00338, .00792] is inconclusive. All 48 shuffles including the earlier budget losses gave [.17976 vs .18222](results/menu_operational.csv), a gain of .00246 [−.00311, .00803]. These are retrospective comparisons conditional on the original action tables and forecasts, with all roles and simulations on the test deal excluded from the probability calculation. Three [independent tests](tests/test_menu_records.py) reproduced the differences, role splits, all omissions, t intervals, Brier and log losses from the raw game extracts.

### 07:48 · Checking two explanations for the imitation results

Two new controls justified by the small average score gaps and large deck effects. [First](DEAL_MATCH.md), two repeats of model games make it possible to estimate how well a simple imitation matches the winning probability within a fixed game, correcting for stochastic disagreement. Reuse **all** 1,280 original model games in this replication design. Eight new draws per cell from the original tables give 5,120 CPU games. [Second](POSITIVE.md), if an imitation can also match a strong hand-coded policy with known decision rules, the small gap for Q4 would tell us less about this local actor. Train a separate imitation of Raid on the same number of games and repeat the original comparison on precisely the same deals, 2,816 new CPU games. These narrow questions are distinct from the prospective held-out model forecasts. At the throughput of the last control, the combined 7,936 games will take about 3.4 hours after GPU sampling. No additional model inference, private data transfers or paid resources. All existing samples and decisions remain fixed.

### 07:49–07:51 · Matching, counts and integrity checks

[The control collector](imitation.py) reuses the frozen sampler, game runner and match function on 12001–12040. Raid exposes counts of nonautomatic actions using the same projection. A diagnostic wrapper passes each actual observation to the original Raid code and counts its answer. The imitation receives just the projected input. If a Raid training audit stalls, use only verified actions in the available prefix, never a winner. Compare ordinary and wrapped Raid results in the engineering checks. The [stalled prefix checker](menu_stalls.py) takes the choice of policy as an optional parameter, default unchanged. The source and schedule digests for the old controls still match. Five new plan and accounting tests and 13 prior control tests passed. No new CPU play yet.

### 07:51–07:54 · Scoring checks before the controls

[The repeated-game analysis](deal_match.py) uses Q4's two historical passes in both seats. Reconciled 145 stops among 1,280 original games, with technical retries on six distinct shuffles. In an [exact synthetic check](tests/test_deal_match.py) I enumerated every assignment of two binary model outcomes and eight binary table outcomes for each of five pairs of underlying probabilities. The corrected formula recovered the intended squared gap in expectation. At true probabilities .5 and .5 the naive sample square instead has expectation .15625. The within-system and cross-system differences also reproduce the correction. With only two model draws this still leaves meaningful uncertainty.

[The Raid comparison](positive.py) recomputes its teaching counts from actions on every portable rebuild. The [test on Q4](tests/test_positive.py) independently reconstructed the prior comparisons and all 32 corner assignments of the five missing games. Nine tests for the repeated controls and four for Raid passed, including the unknown-score bounds, role alignment, lack of precision with a constant sample and the cross-validation split. No new game outcomes inspected.

### 07:55–07:57 · Inspecting sampling assumptions

The 1,280 comparison games have two model plays per assignment. Their [server](local_models.py) draws a fresh integer in $[0,2^{31})$ per request. In the eight phase logs there were 141,942 receipts including interruptions and 141,938 distinct sample seeds. No triple of model, message digest and sample seed recurred. This rules out some ways of accidentally duplicating a draw. It cannot establish independent sampling or absence of a time trend. The intentional seed reuse in the [one-digit test](ONE_LIFE.md) is a separate design. The check needs private receipts and displays totals only.

```bash
.venv/bin/python - <<'PY'
from collections import Counter
import json
from orientation import GROUPS,change,register
from trace_data import PRIVATE
register()
total=Counter()
pairs=Counter()
for group in (change.BASE,*GROUPS):
    for name in group:
        with (PRIVATE/name/"local-requests.jsonl").open() as stream:
            for r in map(json.loads,stream):
                total[r["seed"]]+=1
                pairs[r["model"],r["prompt_sha"],r["seed"]]+=1
assert all(0<=seed<2**31 for seed in total)
print(total.total(),len(total),len(pairs))
PY
```

The repeated-cell statistic also has a [two-sample interpretation](RELATED_WORK.md#checking-a-simplified-player) with a linear kernel. I checked the formula against the primary paper after specifying it. There is no change to inference. Inspected [the imitation comparison plot](figures/menu_match.png) against the six raw head-to-head estimates and their reported conditional intervals.

### 07:44–08:09 · Results of changing one digit

All four local servers completed their sampling and exited in order at 07:51:50, 07:55:49, 08:02:38 and 08:08:27. GPU window 24 minutes 19 seconds, over the 20-minute estimate. No additional externally hosted requests. Four files of 896 replies each. [Q4](data/life_Q4.csv) SHA-256 `21986ab6f280536c1c9cd2c23cfb12d9b3e8dfa4362dc94bde93d2fe950a8788`, [Q1K](data/life_Q1K.csv) `3e88b6db899c87cfed2994c07b1d0408bd3fc605657b24705d5a244ed144828f`, [Phi](data/life_Phi.csv) `5caafb3eeda75ef0319f33abe01378d5b87680d69d2ba9c16ece9ee3c90399dd` and [Q4T](data/life_Q4T.csv) `583a4aa840e11bfc3544fafafb58dfa0ec731140cd1f272d4896f60fcfdb6076`. In total **3,584 calls, 12,122,122 input and 64,211 generated tokens**. This brings the [local accounting](results/local_usage.csv) to 471,296 successful calls and 1,030,193,199 tokens including the technical attempts, probes and repeated text. Input total 1,020,053,563, generated 10,139,636. We kept GPU sampling separate from CPU gameplay, beginning the next CPU checks at 08:08:46.

All answers parsed. [Results opened together](results/life_primary.csv) at 08:08:50. All four controllers scored 0/64 for the intended switch on ordinary prompts. All four also had **zero reverse switches**. The upper simultaneous one-sided Hoeffding limits are .185, and the supplemental zero-count limits .0662, below .50 as expected. This holds for the [individual seat cells and no-response subset](results/life_counts.csv) by point estimate and for every [individual deletion](results/life_loo.csv). The exact sign tests are uninformative. We have no evidence for directional sensitivity under that test. Q4, Q1K, Phi and Q4T respectively got 26, 48, 8 and 31 of 128 individual decisions correct, and took targets winning both specified lines on 21, 44, 1 and 29 pairs. Cancellations have no assigned outcome. Stating the goal gave 0, 1, 1 and 0 correct pairs. Supplying the actual conditional rule gave 4, 0, 0 and 0, far below my expected improvement of 20 points for Q4T. Even the four successes for Q4 were accompanied by three reverse switches.

For Q4T the [order effect](results/life_effects.csv) exceeded the life effect by 46.9 pp [39.1, 56.3], as predicted. Changed choices on 65/128 layout contrasts, 5/128 life contrasts and 9/128 retests. All 128 choices on the swapped menu were the attacker with ordinary prompts, good for eventual wins on both branches on all 64 deals under the fixed line. These descriptive contrasts are clustered by shuffle and stratified by the four seat and initiative groups. Independent [reconstruction](tests/test_life_records.py) checked the order map, responses, sign tests and all omissions. All 19 life and integrity tests passed.

**Diagnostic after opening.** The result raises a practical question about how much of the order effect merely follows an option as it is renumbered. Tabulate actual semantic targets in each condition, including Red, its creature, the two useful targets and cancel, plus transitions between ordinary layouts, repeated original prompts and life changes. Verify how many changes on reordering choose an action whose line was unchanged. Count individual Red wins on the predetermined pass line for committed targets. Leave cancellations indeterminate with endpoints. No additional queries, game advancement or tests of significance.

### 08:09–08:14 · Semantic answers and engineering checks

The [target counts](results/life_targets.csv) and [transitions](results/life_transitions.csv) retain the original answer numbers after reversing the swap. The `level` column gives the fixed life total for repeat and order, or the fixed layout (0 original, 1 swap) when changing life. Of 95, 36, 80 and 65 changes on reordering respectively for Q4, Q1K, Phi and Q4T, **88, 36, 48 and 65** went to an option that stayed in place. In 36, 2, 2 and 0 instances the original selection also stayed in place. Q4T always moved from its own creature to the unchanged attacker in these 65 cases. Its choices winning the fixed continuation went from 63/128 to all 128 while tracking remained zero. This uses the engine branch outcomes previously checked in the answer key. We have no continuation for canceled targets. Inspected the [plot](figures/life.png). All 37 checks of the manuscript, life readback and ledgers passed at 08:13:25.

Using Java 21, the [new sampler checks](imitation.py) at 08:08:46–08:10:25 passed on all 32 practice games, including four with Raid outside the wrapper with identical retained fields, four for measuring its choices, eight with it or its table on the held-out schedule's structure and 16 matching two tables. All practice deals are separate. Started the eight-worker 256-game Raid fit at 08:10:28. Held-out outcomes still closed and matchups for these controls have yet to run.

### 08:10–08:15 · Raid training and freeze

The [training batch](data/raid_fit.csv) completed at 08:15:19. All **256 games** reached audited terminals, no stops, deselections or failed games. The final manifest check then imported an analysis dependency unavailable in the XMage project. The practice games omit that manifest check. Moved the `panels` import in `integrity.py` into the only function using it. This leaves the collection code, policies, statistical calculations and fingerprint unchanged. Reran the same command at 08:15:31. It validated the existing records and fitted frequencies without replaying a game. The training ledger SHA-256 before and after was `bdf8ed5ecd96ed57d44f624f37278c469099c9fb748f223c0ab02d39d12836ca`. Independent readback at 08:15:35 confirmed **15,302** active choices in **101** distinct menus. Froze [154 action counts](data/raid_counts.csv), SHA-256 `ff937bb847683cc2d05f95f70f5ca4dc73d398de6e5b196102c46c77c35f67d5`. The fit uses decisions only. No training score was used to select a policy. No held-out Raid or matched-control games started before this checkpoint.

### 08:15–08:19 · Held-out launch and the two seat conventions

Froze the Raid fit at `22d43a8` at 08:15:49. Started `./local.sh imitation.py raid_test --workers 8` at 08:15:50. First 100 jobs in 126 seconds with no technical failures. Added a regression test forcing the SciPy import to fail in a fresh interpreter while verifying the actual Raid training ledger and frequencies. All 14 imitation and integrity tests passed.

There is a specific ambiguity in interpreting the player-order finding. A convention tied to physical player B can be indistinguishable from one tied to the opposing player in every game in A. We can quantify its cost over entire games with one of the existing tables. [Layout design](LAYOUT.md) is a model-free test of optimizing that presentation and changing the seat, motivated by Q1K's self-targeting. Added after studying the one-life responses. This explicitly separates changing the opponent from changing seats. Approximate throughput cost four more CPU hours, no inference. The held-out Raid results remain closed.

### 08:19–08:22 · Player order checks

Committed the seat comparison at `a2dc685` at 08:19:18 before collecting games. The paired random stream uses the candidate's role, shuffle and rival, never the order or absolute seat. The shape of the target list is unchanged. A change in target may have no effect on the score if the position was decided, and different seats may matter for other reasons. Check those explanations by looking at the number of changed winners and matching a constant relative order across seats. Fixed orders, relative orders and the two seats all refer to the same paired games. Ignore hypothetical continuations after a stop for the primary operational outcome.

In the first dry checks, importing the collector before loading the environment path failed in the analysis interpreter. Corrected the import order. A new unit test also checked the unpermuted index pair when it meant to check the actual incoming indices. Corrected that expectation without changing the policy. Verified all 480 combinations of two positions among five targets in both orders, physical seats, rules and six possible chosen actions including cancel. Checked identical policy random streams, capped choices and selection under ambiguous score bounds. All 22 collector, integrity and imitation tests passed. No layout games started.

### 08:22–08:25 · Validation of the planned seat contrasts

Validated [the contrast calculation](layout_scores.py) against independently constructed relative orders. Tested the interval bound against all 32 completions of five synthetic missing scores for each set of seat weights. Checked the 120-shuffle rule, the separation of same-seat and changed-seat negative effects, and the score and winner-change counters using a synthetic ledger with all 10,240 fixture keys. No simulations enter a gameplay ledger. These tests use no outcomes of the ongoing controls. All 21 scoring, ordering and integrity checks passed. The ongoing Raid test reached its first 400 games with no technical failures at a mean of 1.17 wall seconds per game.

### 08:25–08:27 · Coverage accounting

Added [one cross-study tally](schedule.py). Counts distinguish terminal audits after a cap, losses with only a prefix, and histories lacking both a score and a cap. Before the Raid and later controls the original 84,260 heuristic games use 889 distinct seed values, 5,156 model games use 297 including the shared pilot seed, and the 7,168 additional control jobs use 176. The union is just 1,058, illustrating why the number of draws and the number of independent tests differ. These checks read only previously released study outcomes. The full table is deferred until the final independently scheduled set closes.

### 08:27–08:29 · Reproduction before new controls

At 08:27:05 exported `git archive HEAD` of `a8e8302` into an empty directory. The sandbox could not acquire the read-only uv cache lock. With cache access and `uv sync --offline --frozen`, the fresh environment passed 338 study tests in 32.88 seconds and `.venv/bin/python reproduce.py` matched **215 files byte for byte** at 08:29:18, including all 15 figures. As planned this excludes the two private historical audit summaries. The checkout contained no private histories, Raid test data or other unfinished results. No new inference. The final rebuild will also include the additional controls.

### 08:59–09:00 · Comparing like menus in the Raid diagnostic

Checked progress only at 08:59:36, with 2,200 of 2,560 jobs reported and three 8,000-prompt stops. No outcome inspection. Before opening the Raid held-out results, add a descriptive sensitivity to the planned action comparison. A high agreement rate might merely reflect many easy questions in one controller's sample. Compare each controller's frozen imitation to that controller's test actions. Use the modal index from training with the original tie break and the probability of agreement on one sampled action. Report own-distribution rates, then standardize to the intersection of menu signatures actually visited in **both** test samples, weighting each menu by the mean of its two shares of visits within this intersection. Report how much coverage is lost and repeat for lists with at least two targets. I expect the hand-coded controller to be at least as predictable by its imitation overall given its deterministic preferences. The competing explanation is that rules referring to hidden-from-the-table details make even deterministic play hard to imitate. If a comparison changes direction after weighting, treat the unstandardized one as partly a change in the mix of questions. No action-level significance test or inference about game wins. This is additional to the primary registered outcome.

### 09:06–09:09 · A positive control that separates the scores

Raid fitting froze at 08:15:49. At 09:06:30 the test had all 2,560 jobs, with three prompt-limit failures. All three were verified by 09:07:20. The script stalled as player B in White candidate games 8147 draw 3 (on the draw), 8154 draw 3 and 8225 draw 1 (on the play), with 3,858, 3,830 and 3,803 verified block/cancel pairs respectively. No table or Raid cap. Reconciled the [2,557 terminal histories](data/raid_test.csv) and [three prefixes](data/raid_test_stalls.csv) with the schedule and failure log at 09:07:23. SHA-256 `f47728ae851128fd154a9e6caf1188a66e2632f58c8ccf1bba702e2eb64b6478` and `c6087cf783d397e44b5552a72d5b5f5526acefef8a54fd64975079b59bb11386`. Started the 5,120 matched games at 09:07:23, no access to outcomes yet.

Opened [Raid results](results/raid_summary.json) at 09:07:28. Raid won 403/512 (78.71%). Its imitation won 632 with 3 unknown in 2,048 (30.86–31.01%). Advantage 47.71–47.85 pp, as predicted above 20. Across all eight extreme assignments the paired t intervals lie between +42.81 and +52.72 points, well above the ten-point criterion. At the two extremes the bootstrap gave [42.82, 52.54] and [43.02, 52.64]. The complete 125 deals gave +48.4 [43.46, 53.34] by t. All [single omissions](results/raid_omissions.csv) at either extreme gave +47.29 to +48.33 points. The [contrast with Q4](results/raid_comparisons.csv) was +45.70 to +46.09 points, above the expected 15, and +46.15 [40.17, 52.12] on the 120 common complete shuffles. This is descriptive and conditional on the already known Q4 scores.

Of 30,899 test choices Raid's training mode correctly anticipated 24,830 (80.36%) and a fresh sample would match 73.23% in expectation. Q4's figures were 79.77% and 72.80%. On the [common distribution](results/raid_agreement.csv) they were 82.32/76.06% for Raid and 78.14/70.76% for Q4. Among menus with at least two targets, standardized mode accuracy was 50.60% and 45.28%. This supports the expectation about predictability. Matching one action often, even in the same mix of menus, can coexist with losing much more often across a game. The table's 106,457 calls used fallback only 47 times. Seven readback and positive-control tests passed, including a separate check of the action counts, weighting, endpoints and all omissions.

**Exploratory lead.** After opening, inspected the mode of each menu in the training counts. On the list cast, pass, Raid chose pass in about 70% of 3,792 decisions. A controller copying the single most common action would skip every spell on that list. Conversely, Q4's modal target, cancel response was cancel. A policy copying that answer could get stuck. This motivates distinguishing action accuracy, randomizing a policy and access to the timing of the choice.

### 09:09–09:11 · Follow the action comparison into play

Verified that the two named main steps appear in the existing public seat observations of 18 representative engine recordings. The training frequencies show 2,651 passes out of 3,792 when choosing whether to cast a single spell for Raid and 391 out of 3,150 for Q4. [A timing test](TIMING.md) will vary one public indicator and whether the imitation is sampled or always uses the most common action. No timing splits inspected. The new game collection will follow the previous scheduled controls. The first 100 games on the repeated shuffles took 135 seconds total.

### 09:11–09:16 · Timing analysis before feature extraction

Protocol at `d4e9363`. No split counts read. Implemented a separate [extraction](casting.py) that must recover every original cast-menu index count when collapsing the bit. Only `fit` counts and digests are used in [the collector](timing_games.py). Test counts remain separate. Extracted the common batch-writing code from the two still-unplayed studies into [one helper](control_batch.py), fingerprinted by both. It keeps successes after a failed job as well as before it. There was no change to seat assignments, policies or estimands, and no change to the code of the active matched control.

A total of 23 focused tests passed at 09:15:36, including synthetic changes of the flag, frequency reconstruction, same-stream alignment with both original players, fallback, ties, the 256-choice rule, lost jobs, the paired analysis, and a reproduction of both original score ranges. The action labeled cast can be followed by cancellation. We count these as attempts to cast (including automatic actions in the game total) and give their mean only among audited games without a prior cap. The choice totals for comparing predictors include only requests requiring a decision. The new samples are still pending.

### 09:15:57–09:18:01 · Q4 casting counts

After `033c17f` ran `.venv/bin/python casting.py Q4 --workers 1` at low priority. This reads existing private recordings locally. No new games or inference. Across 256 calibration and 512 test games, 4,972 [training](data/casting_Q4_fit.csv) and 9,920 [test](data/casting_Q4_test.csv) nonautomatic menus offered cast. SHA-256 `0a976607a22332e7a0b50549e5f455208aff6b5baf5133caa31717c9dfa4d9b7` and `b5f3afbd6632fcd1c2086725c6184f26069c32461c4b8aa43f61bd421c562820`. An independent sum without the new bit reproduced all 52 training and 64 held-out menu/index counts. This feature extraction did not look at the ongoing repeated-deal outcomes. No new game under either timing policy has been played. Interim budget ledger readback at 09:16:51 showed $0 spent or reserved.

### 11:01–11:04 · Repetition on the same deals

At 11:03:21 the eight-worker run begun at 09:07:23 completed. All three excessive-prompt cases were verified down to the individual decision. These were blocker loops on 12011, 12022, 12023 for Phi, Q1K, Q1K imitations with 3,751, 3,888 and 3,770 block/cancel pairs. Each reached the 256-choice cap, which determined its operational loss before the terminal audit continuation failed. No engine winner assigned to these records. Checked all [5,117 terminals](data/matched.csv) SHA-256 `7942a890fd57e46c21151bd53f87de2841f8220e9d352f56efaf2f023e752bfe` and [three incomplete audits](data/matched_stalls.csv) `1160a0dfd018d96821edee24664ec64bc672d2ea534073ac534611a4a891630b` against the scheduler and failure log at 11:03:33. Started the layout practice set at 11:03:36.

Opened the [comparison](results/deal_match.csv) at 11:03:37. All **40 shuffles** complete by the operational rule. The 640 cells each have two actual plays and eight table plays. Mean naive square .13218, corrected .04562 [paired t .02431, .06693], bootstrap [.02545, .06638]. The prespecified lower bound exceeds .01 as predicted. Single-deletion estimates .04101–.04882. The 34 non-retried shuffles give .04796 and the selected 514 cells without any cap give .02811. Seven imitation caps and 145 model caps. Under arbitrary scoring of every cap the possible sample estimate ranges from −.01200 to .06906. This prevents extrapolating the result to uncapped play. Q4 minus its imitation was +7.15 pp [4.22, 10.08] averaged over seats and rivals. Against Phi in A the Red gap exceeded the White gap by 33.28 [23.59, 42.97] points, above the ten expected.

[Matching the exact deal](results/deal_losses.csv) reduced Brier loss from .24018 under other-shuffle estimates to .19392, a gain of .04626 [paired jackknife .02581, .06671] versus .005 expected. Even pooling the two rivals within a matched deal lost .02099 [.01106, .03093] versus distinguishing them. The gap versus frozen rematch was .02136 [−.00180, .04451]. These are conditional diagnostics after the models' outcomes were known. Ten focused tests passed including an independent reconstruction from the [per-game rows](tests/test_deal_records.py).

**Skeptical check after opening.** A squared gap on individual deals can come from getting a specific seat and role wrong on average, even if the way forecasts respond to the shuffle is the same. Decompose the .04562 by multiplying the two systems' score differences on **different shuffles** within each of the 16 seat × opponent × role groups. Their mean estimates the square of each group's mean probability difference, averaged over groups. Subtract that from the overall corrected gap to isolate the remaining variation with the shuffle. Also compute each system's variance within groups and their covariance. Require the variance of the difference identity, preserve negative values and give recomputed jackknife intervals on all 40 complete blocks. Repeat without the six shuffles with technical replays. No new prediction rule or test of significance.

### 11:04–11:08 · Where the mismatch occurs

[Decomposition](results/deal_components.csv) after opening. Of .045619 total, .026640 [jackknife .01540, .03788] came from mean differences in the 16 groups and .018979 [.00228, .03568] from variation with the shuffle. Within-group variances .074820 and .064016 minus twice the covariance .059928 reproduce the latter. Using the 34 shuffles free of replays gives .017760 for this component. This uses all cross-shuffle pairs of passes, whereas the earlier .075160 model variance diagnostic in the [loss file](results/deal_losses.csv) pairs pass 1 with pass 2. Both target the same quantity under stable sampling. Eleven focused tests passed, including explicitly enumerating pairs of distinct shuffles and reconstructing both terms from the raw game scores. Verified the two worked examples on 12001 directly.

The 8 + 80 layout practice games from 11:03:36 to 11:05:19 all passed, with no stalls or other errors. Started the 512 training games at 11:06:55. Their scores remain closed pending completion and failure checks.

### 11:08 · How much can better odds buy?

Exploratory arithmetic after all the repeated model and matched control outcomes are known. The matched forecast can know the shuffle, which would usually be unavailable. To avoid conflating the task of predicting long-run matchup scores with that of predicting single games, split observed Brier loss on the 1,280 repeated model games. Estimate expected Brier for ideal probabilities conditional on the rival, then on the rival, physical seat, deck and initiative, and finally on all of these plus the shuffle. Use independent products across shuffles for the first two, across different plays of the same fixture for the last. Subtract adjacent risks. Compare the rival-only ideal against each frozen forecast, which is constant within rival. Include an ideal single probability of Q4 winning over this whole schedule to see the role of the two rivals. Keep negative estimates and use whole-shuffle jackknife and single deletions. Repeat on the 34 shuffles without a technical retry. This re-expresses the preceding results, with no new model fitting, decision rule or test.

### 11:09–11:10 · Ideal probabilities on the repeated games

[Ideal risks](results/deal_risks.csv) from least to most information, .23237 for one number on the Q4 schedule, .21553 with separate numbers against the two rivals, .21154 also including roles and seats, .13672 given the exact matchup and deal. The frozen script estimate's excess over the second of these was +.00352 [−.00008, .00712] and rematch −.00025 [−.00112, .00063]. Intervals are approximate paired jackknife diagnostics and can be unreliable near a boundary. Dropping shuffles with replays gives +.00322 and −.00031. This comparison conditions on the observed calibration and rivals.

The first synthetic exact-zero forecast test failed by about 1e−12 because the shared log-loss function clips probabilities. Used squared error directly in the accounting check so exact zeros and ones are preserved. The original forecasts lie strictly inside (0,1). Rerunning left all prior files identical. Thirteen tests passed at 11:09:48 including independent half-disagreement estimates at all four levels from the original scores.

### 11:11:52–11:14:17 · Isolated reproduction before the last controls

Archived committed `b7107c5` in an ignored clean directory. After the sandbox denied a write lock in the existing uv cache, the approved offline sync installed the 16 pinned dependencies there. All 354 tests passed. A portable rebuild reproduced 229 result and figure files byte for byte, excluding the two summaries of private archives. Budget check at 11:12:16 still showed no real reservations or charges. Training was separate from that archive. Added a portable rebuild path for the intermediate checkpoint with a training choice and no layout test games. Once there are test games the existing scoring path rebuilds the choice from training before reading the test ledger.

### 11:18:14–11:18:35 · Target order chosen before the new test

All 512 [training](data/layout_fit.csv) games from 41001–41064 with the Q1K imitation in A against the script finished with terminal audits. No limits, stalls, draws or technical errors. SHA-256 `4fd5e17419324b11384e9e8c3eb083a7483c0fb20cd0962b13fef45eff2f1bb1`. The [predeclared comparison](LAYOUT.md) selected **B first** (123/256) over A first (113/256), a 3.91 pp gain in training. The equivalent relative procedure selected **opponent first** over self first on precisely these observations. Froze the [selection](results/layout_choice.json) at 11:18:31, SHA-256 `70b88be3f78aa3c7dceb4bf20a541129db8bb8a0652a1ae3d54638f0063677cf`. No held-out game on 42001–42128 yet. The primary test remains opponent first minus B first in seat B against the four references. The secondary comparisons distinguish effects of switching the opponent from effects of also switching seats.

### 11:18:49–14:33:58 · Separate deployment test of player order

Launched after `ac5128a`, eight CPU workers. At 12:54 UTC about 5,080 jobs had run with three excessive-prompt cases. All 10,240 jobs ran by 14:30:43 with eight such cases. The engine verifier finished at 14:33:48. Matched [10,232 audits](data/layout_test.csv), SHA-256 `0721e36b41da3d64ba220d75ec110bbec4af530e8c3659ad37100a9f19ea74df` and [eight stalled prefixes](data/layout_test_stalls.csv), `5e5c5198feb6debe7a61d62465508e9247bc74343cee65c0224c9f148c00a994` to the schedule at 14:33:50. The script repeated block and cancel 3,758 times on 42011 and 3,678 times on 42120 in both seats and orders on one role apiece. None had an earlier cap, so all eight are unknown. No other technical failures. Started the separate Raid verification practice at 14:33:52.

Opened [scores](results/layout_counts.csv) at 14:33:53. In B against the reference mixture, opponent first won 586 and B first won 564 out of 2,048. All 128 shuffles complete with no caps. The primary gap was **+1.07 pp** [paired t +0.49, +1.66], bootstrap [+0.54, +1.66]. All deletions +0.94 to +1.13. The interval lies entirely inside ±5. [Small by design](results/layout_summary.json), contradicting the expected size. The entire advantage was on Red, +2.15 [+0.98, +3.32]. Games with any self-target when both players were offered dropped from 667 to 260 per 1,024 Red games. There were 27 new wins and five new losses. Fourteen tests passed including [independent score and count reconstruction](tests/test_layout_records.py).

[Secondary simultaneous 95% intervals](results/layout_contrasts.csv) for B first minus A first. The script in A gave +0.98 to +1.76 [−0.50, +3.23] across all assignments of the unknown results, while the mixture in A gave +1.07 [+0.33, +1.82]. Exactly opposite results in B. No qualifying harm against different opponents in the same seat or after a seat change. [Holding the relative order constant](results/layout_swaps.csv), no known score, move count, turn count, call count, cap or target tally changed under the seat swap, excluding the diagnostic of which player was first in the original engine list. The absolute order therefore canceled on the two-seat mixture. This does not establish that all moves matched.

After seeing the small effect, check the number of Red games with at least one selection of a player while both were legal. Within each paired game under both orders, confirm whether exposure matched, count changed results and distinguish games without a target opportunity. Use the existing compact tallies only. This is an exploratory way to locate the small change and does not estimate a per-spell causal effect.

### 14:34–14:35 · Target opportunities

[Paired count check](results/layout_exposure.csv) by relative order. In either physical seat against the references there were 1,024 White pairs with no offer of both player targets and 1,024 Red pairs. Of those Red pairs, 43 never offered both, 220 always picked something else, and 761 chose a player at least once with both available. These classifications were identical across orders in every pair. In the 761, both orders lost 679 times and both won 50, leaving 27 improvements and five losses. All winner changes occurred in this group. Fifteen tests passed at 14:35:16. No tuning after opening.

Four practice Raid games and their replays matched at 14:34:40. The 768 recorded-game checks began at 14:34:42.

### 14:36 · Game counts before the casting comparison

Regenerated [the schedule](results/schedule.csv) and independently [counted the raw rows](tests/test_schedule.py), including every nonterminal game on each schedule exactly once. At this checkpoint, before timing, 115,272 scheduled and 114,846 terminal audits. Of those audits, six followed a limit. A further 410 limit losses had only a verified prefix. Sixteen histories had neither a limit nor a terminal score. Across schedules there were 1,250 distinct shuffle seeds. The 5,156 local games used 296 nonpilot seeds and one pilot seed. The creation of 768 replay records must not add to these totals.

### 14:49:12–14:49:24 · Recover Raid's timing flag

All 256 training replays and 512 test replays reproduced every field of their retained Raid rows, including the prior action counts and outcomes. New [training counts](data/casting_Raid_fit.csv) SHA-256 `0878404fb1012b1f605f9eb80ebfd8cf794cf33779ca0008e17f35869c51d6d4`, [test counts](data/casting_Raid_test.csv) `fafb185b3c21e0fc4b39a9c861430ac6f44f33fbf14a89f61a937ef21d147292`. At 14:49:23, summing out the extra bit reproduced all 41 training and 50 test entries, 7,807 and 16,057 decisions respectively. Repeated the same checks for Q4, 52 and 64 entries, 4,972 and 9,920 decisions. A decision needs at least two available actions, at least one of them a cast. The tables for play use only the training entries. Began 24 new practice games on seed 99302 at 14:49:24.

### 14:49:57–14:50:00 · Freeze the timing comparison

All 24 practice games had terminal audits and no other errors. The [manifest](data/timing_games.json) for 6,144 new games was frozen at 14:50:00. SHA-256 `9375c9a22ffed3866ed2054b5c78670d53de29a55146d029d52d10853d613841`. No games under these rules on the main sample yet. This is a check on previously measured deals with a feature selected after inspecting earlier results. The [fixed decision](TIMING.md) compares the sampled Raid imitation with and without the bit. The separate modal arms check whether picking a most frequent action helps.

### 14:50:12–17:00:01 · Timing experiment and diagnosis

Started the [locked](data/timing_games.json) CPU run after `4ff4742`. At 15:55 UTC there were 3,135 jobs processed and four prompt-limit cases. Finished at 16:59:31. All 6,144 were accounted for. [6,140 terminal audits](data/timing_games.csv), SHA-256 `93a90826b113e6aa46a0df8e2032fb0f90f6affc36ef1bd538a8f8715a955abc`, and [four stalled histories](data/timing_games_stalls.csv), `02a6871941c983eb62bde94cd00b791f8585442799172f6075402d94fc056bc2`. The script in B alternated block and cancel in all four. Q4 timed on 8218, 3,774 pairs. Raid timed on 8109, 8160 and 8212, 3,745, 3,811 and 3,737 pairs respectively. No earlier caps. Kept all four scores unknown. No other errors.

Opened after the independent check at 16:59:33. [Primary increase](results/timing_primary.json) +13.28 to +13.57 pp for sampled Raid with the bit, paired 95% t envelope [10.57, 16.28], bootstrap [10.64, 16.26], 122 complete shuffles +13.83 [11.12, 16.54], every single deletion from +12.94 to +13.88. Both decks helped. Q4 was −0.59 to −0.29. All 14 focused timing and schedule tests passed including independent scoring of menus and records. The [modal controller](results/timing_scores.csv) shows a larger Raid effect (+40.82) and a smaller Q4 effect (+3.91). There were 65 limits for untimed modal Raid and none with timing, compared to 335 and 311 for Q4. All had priority continuations with valid terminal audits. Those continuations do not alter any operational result.

### 17:00 · Extra check of the 711 capped histories

After opening, counts of cast choices *before* reaching the 256 limit were striking. Untimed modal Raid tried 4–15 with 188–237 passes on menus offering cast. Each modal Q4 player attempted 115–127 with zero such passes. I expect most Q4 histories to contain at least five consecutive cast/cancel pairs on a single card and turn, and the Raid histories to span more turns with many passes. The counts alone do not prove loops. Reapply each capped job with **exactly its original policy**, the engine audit and the existing [repetition rule](trace_data.py) on nonautomatic choices before the cap. Check the original job identity, score, continuation winner, number of moves, turns, calls, choices, casts and all other retained fields. Only count the new diagnostic if all agree. Use no new shuffles or treatment arms, fits, inferential tests or assignments of missing scores. Keep these replays out of the schedule numerator and denominator, like the previous 768. Record any mismatch or failure. No model calls.

### 17:01–17:04 · Timing reconciliation

The first standalone import of the new cap verification script failed because the research interpreter has no installed environment package. Moved the arena import after the existing study helpers that make workspace source importable. No games had run during that failed check. Started `./local.sh timing_stops.py --replay --workers 10` at 17:01:14. The first 100 matched every retained field. The synthetic counter check and the explicit [two-menu calculation](tests/test_timing_stops.py) passed. The implementation uses the frozen timing controller and existing engine audit unchanged.

[Total schedule](results/schedule.csv) after timing. 121,416 jobs, including 5,156 local language-model and 116,260 model-free jobs. The 1,250 distinct shuffle seeds include 296 used in nonpilot local model games. There were 120,269 ordinary audited games, 717 audited continuations after a decision limit, 410 losses determined by a limit with only a prefix and 20 unresolved outcomes. The [independent check](tests/test_schedule.py) counted each raw game, classified its state, and checked the 61,047,713 engine decisions. The 711 cap checks in progress will not add jobs. The timing figure reads the score bounds and expected action agreement from the two independently checked tables. Reviewed the rendered panel before saving it.

### 17:06–17:18 · Rebuild and cap verification

At 17:06:34 the pre-diagnostic analysis regenerated 245 files byte for byte, excluding the two private archive summaries. At 17:18:34 all [711 cap replays](data/timing_stops.csv) had matched every original retained field with zero errors, SHA-256 `3c7a2c796e108f6d1e7dc8485951eabfb92fbc02d92718f109280bcdf20378b1` for the added diagnostics. The [counts](results/timing_stops.csv) are more extreme than expected. All 335 untimed Q4 and all 311 timed Q4 modal imitations that hit the limit had at least 100 consecutive same-turn cast/cancel pairs on a single card. Median longest run 125, median turn of last charged choice 5 in both groups. In all 65 untimed Raid modal imitations that hit the limit there were zero cancellations, at least 201 passes and a median last turn of 27. Seventeen focused tests passed at 17:18:40. These replays are selected by whether the original imitation reached the limit. They have no effect on the earlier scores or decisions.

### 17:19–17:21 UTC · Final verification and spending

All 363 research tests passed in the working tree and again in a fresh archive of `016092f`. The sandbox initially denied a lock in the existing uv cache. An approved offline sync installed the 16 locked dependencies in the disposable archive. The [portable analysis](README.md) regenerated 246 files byte for byte, including all 16 figures. A separate working-tree rebuild matched all 248 files in `results/` and `figures/`. The rebuild carries through the [archive reconciliation](results/archives.json) and [historical opening check](results/opening_archive_check.json) unchanged because re-extraction needs private inputs. Earlier workspace checks passed 427 tests with 10 optional skips. A separate XMage run enabled integration and passed all 122 tests. These overlapping suites are reported separately.

The final [local usage](results/local_usage.csv) was 471,296 successful replies, 1,020,053,563 input tokens and 10,139,636 generated tokens, totaling **1,030,193,199**. That includes repeated prompts, probes and replies during interrupted attempts. The total measures recorded request volume and cannot determine how much was served from cache.

**Final incremental inference spend $0, outstanding reservations $0, remaining user budget $50.** At 17:21:20 UTC [the guard](budget.py) returned an empty ledger with $31 of headroom under its tighter study ceiling. Automatic approval review rejected the paid pilot before dispatch because sending potentially sensitive in-game observations and prompts to OpenAI lacked specific payload approval. No hosted call or paid retry was sent. All new model experiments used local weights on existing hardware. No additional paid compute was provisioned. The [proposed replication](NEXT_EXPERIMENT.md) remains unrun and has no reservation.
