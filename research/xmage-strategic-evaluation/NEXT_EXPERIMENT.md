# Does a controller improvement carry to new opponents?

**Run one paired test of a change to Qwen3-4B-Instruct-2507.** Use the script to predict how much that change will help against a fixed two-model population. This tests a decision a team actually faces after a benchmark goes up. It also gives a scalar a fair chance. The baseline player gets its own estimates against the exact opponents of interest. We only need the *change* in log odds to transfer.

## Why this one

Q4 spent 24.4% of its scripted calibration requests casting and canceling. A [counterbalanced probe](CANCEL.md) found zero cancellations with an integer grammar on 240 visited menus, versus 94 when producing labels. But reordering changed the chosen target in 116 of 157 larger menus. [Q4T](TARGET.md) uses that integer grammar **only** on target-or-cancel menus. The change could save turns, improve completions and still make targeting worse against a particular style. Neither a perfect replay score nor a win against the script can answer that question.

The [pilot result](results/target_transfer.json) makes this the most informative open question I would fund on the available machine. Q4T used 21% fewer calls on the script but scored 1.17 percentage points (pp) lower. The forecast transferred a decline of about one point to each peer. Q4T actually gained 6.25 and 5.00 points. The mean surprise of **+6.76 pp** has a 95% interval of **−0.52 to +14.04**. It admits zero and a miss large enough to matter. The [deck breakdown](results/menu_deck.json) was more striking. Against the two peers White gained 19.4 pp and Red lost 8.1 pp. A near-zero pooled change can conceal a costly choice on one deck.

This one replication can resolve the aggregate ambiguity and challenge an explanation for it in the very same games. It has more decision value here than another script leaderboard or a hunt for a large cycle in the already well-separated groups. It also avoids relying on access to a hosted endpoint or on a new model being compatible with the action interface.

The [paired combat check](results/tactic.csv) narrows the interpretation. With a direct instruction to hit the attacker, Q4T solved all 64 pairs, against only 23 unassisted. The proposed experiment concerns a release decision under the **ordinary** prompt. Even a decisive transfer result would leave the ability to choose a tactic and the validity of ratings for stronger players open.

Use Q1K and Phi with equal weight. One shares Q4's family and has a forced opening keep. The other is a different model family. Q4T has no role in choosing either opponent. The intervention, controllers and main result use fixed settings and weights. This is a forecast about **two** specified rivals. Extending it to a new model family is a further assumption. The [smaller pilot](CHANGE.md) uses the same forecast rule and different seed ranges. Treat this larger measurement as an independent replication. Do not pool in the pilot or change the direction or threshold in response to it.

## Design and forecast lock

| Panel | Opponents | Seeds | New games |
|---|---|---|---:|
| Script, both Q4 and Q4T in seat A | scripted_v1 | 15001–15384 | 3,072 |
| Baseline, Q4 in A | Q1K and Phi | 20001–20192 | 1,536 |
| New pairings, Q4T in A | Q1K and Phi | the same 20001–20192 | 1,536 |

Keep the same bridge, caps, fixed model digests, one decision of history and [sampling](MODEL_PANEL.md). Every block crosses both decks with both play orders. Pair the **engine seeds** across the two arms. Each game gets fresh sampling randomness. The role and seat identity stay fixed across arms. No selection of the better arm, stopping for a promising result or substitution of games from this study. Retain capped games as operational forfeits. A provider, transport or engine failure calls for an exact technical retry. Preserve it in the logs. The script and peer samples are independent. Use the same versions throughout, because fixed batch order could confound a time trend with the intervention.

Let $a$ and $a'$ be the baseline and variant script scores, $b_j$ the baseline peer scores, and $y_j$ the new peer scores. For a four-role block design with $n$ seeds, let $\ell_n(x)=\operatorname{logit}[(4nx+0.5)/(4n+1)]$. Use **only the first two panels** to freeze

$$
q_j=\sigma\{\ell_{192}(b_j)+\ell_{384}(a')-\ell_{384}(a)\}.
$$

The sole primary endpoint is the equal-weight mean of $y_j-q_j$. This is the error in the predicted improvement, since subtracting $b_j$ from both cancels. Any stable opponent-specific intercept for Q4 cancels on the logit scale. Interactions with the *change* can survive. A near-zero aggregate can also hide opposite errors. Show each peer, raw script and peer score changes, and the Brier gain over leaving the baseline unchanged.

Compute a two-sided 95% delta interval, t critical value with 191 degrees of freedom. The script influence is the paired logit difference times the mean derivative $q_j(1-q_j)$. The peer influence on each seed is the average of the new score minus the baseline logit influence times the corresponding derivative. Add the two independently estimated variances of the means. This keeps the covariance between interventions, between peers and between all four roles. Use 20,000 cluster bootstrap refits as a check. Resample one common set of indices for **all** peer games, including Q4 baselines, and draw a separate set for both script arms. Do not claim precision from a constant block sample. Show the extreme range allowing either winner on every cap in any panel.

**Preplanned secondary check, added after the pilot.** Use the same games to [repeat the deck analysis](MENU_DECK.md). Freeze the common and separate logit changes with the same starting probabilities by opponent and deck, with both methods calibrated to the same average smoothed Q4T script score. Score both on Q4T against the peers. I expect a larger gain on White by at least 10 pp, and a Brier improvement of at least .005 from separate changes. Report the paired interval on the deck contrast, 20,000 paired refits of the Brier gain, individual deletions and extremes over stops and replays. Treat this as a secondary diagnostic of the aggregate forecast. It cannot change the primary decision.

## What would change my mind?

* A mean error of at least 10 percentage points with a 95% interval excluding zero would contradict decision-relevant transfer of this logit shift. A negative miss means the benchmark oversold the change. To call it harmful, also require credible evidence of an actual script gain and an actual peer decline. A smaller peer gain can be useful.
* An interval entirely inside ±10 points would support this narrow use case. Check the size of the intervention and both peers. A negligible change is an easy transfer test. Large, opposite peer errors would constrain any deployment claim to this specific mixture.
* A wide interval reaching important errors and zero leaves the question open. If the result depends on assigning cap outcomes, describe the change in completion behavior and separate it from any strategic interpretation.
* If aggregate transfer looks good while opposite deck changes recur, report the deployment deck mixture with the score. If the richer predictor also improves probability loss, preserve those separate forecasts. If only the interaction repeats, the pilots could have detected real heterogeneity without learning a better predictor.

## Power and budget

These are **planning simulations** ([code](next_power.py), [all scenarios](results/next_power.csv)). Assume .50 for Q4 everywhere, .60 for Q4T on the script, and .60 plus the chosen miss for Q4T against each peer. The [block generator](power.py) repeats a common Bernoulli outcome across the four roles with probability $\rho$. Half these shocks also share a uniform draw between controllers. Either simulate the two peers independently or duplicate their full outcomes as a stress test. The actual analysis estimates their covariance. Each scenario has 20,000 simulations, maximum Monte Carlo SE .0036.

| Within-seed correlation | Peer outcomes | Reject under exact transfer | Detect −10 pp | Detect +10 pp | Support ±10 pp under exact transfer |
|---:|---|---:|---:|---:|---:|
| .2 | Independent | .048 | .945 | .954 | .893 |
| .2 | Identical | .050 | .837 | .839 | .659 |
| .5 | Independent | .048 | .879 | .879 | .752 |
| .5 | Identical | .050 | .742 | .722 | .439 |

Power here means excluding zero. A result must also reach the practical point threshold to be called important. With 256 script and 128 peer blocks, at $\rho=.2$ and duplicated peers, detection of −10 pp would drop to .670 and support for agreement to .313. The script effect is shared by both forecasts. Its estimation deserves more blocks, and it costs fewer model seats per block.

The planning grid uses the assumed dependence between peers in its standard error. A [second simulation](results/next_power_covariance.csv) checks how much that matters when independent peers are simulated but their covariance is estimated on each trial, as in the proposed analysis. On identical draws at 384 and 192 blocks, the largest change in rejection across the six independent scenarios was .0006 and in agreement .0011. With perfectly duplicated peers the formulas coincide. Partial dependence and the actual distribution of roles can matter much more.

**6,144 games, 9,216 model seat-games, $0 incremental inference** on already available local hardware. No remote requests during play. Electricity and machine time have real opportunity cost.

A separate [calculation using empirical pilot covariances](results/target_transfer.json) projects a 95% half-width of **3.47 pp** for this paired design. With fresh shuffles per arm throughout, the same game count gives 4.20 pp. Matching the arms within each opponent but drawing different shuffles for the two peers gives 3.23 pp. The last difference depends on a covariance estimated from just 40 shuffles. Keep the originally planned common panel to compare behavior on identical deals. Actual variability could differ. At the pilot point estimate a 3.47 pp half-width would exclude zero and still reach just beyond +10 pp.

The [wall times](EXPERIMENTS.md), including observed recovery delays, sum to 20,086 seconds for 128 paired script blocks and 21,739 seconds for 40 paired peer blocks. Scaling by 3 and 4.8 gives **45.7 hours** of play on the study GPU. The same multipliers on 76.86 GB and 53.55 GB of private records give about **454 GiB** of logical data. Plan for about 55 hours and 550 GiB with 20% slack, plus the runtime, weights and analysis space. This estimate assumes similar game lengths. Engine stalls can exceed it. The study machine had less than that much free space during the pilot. Check actual capacity and compression before launching and retain original recordings.

## Execute in a fresh checkout of this research branch

Keep the checked-in results and data in place. These commands use new phase names and seed ranges. Use a compatible existing GPU, Java 21, zstd and sufficient **private** recording storage. The first setup may retrieve public software and weights. The local mock uses simulated provider receipts only. Verify the [environment dependencies](../../environments/xmage_poc/README.md) before collecting.

```bash
set -euo pipefail
cd research/xmage-strategic-evaluation
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
uv sync --frozen
(cd ../../environments/xmage_poc && uv sync --frozen --extra dev)
.venv/bin/python -m pytest -q tests/test_followup.py
.venv/bin/python next_power.py
./local.sh collect.py mock
.venv/bin/python hosted.py mock
./fetch-local.sh
for phase in changeScript changeScriptT changeK changePhi
do
  ./local.sh followup.py play "$phase"
  .venv/bin/python followup.py extract "$phase"
done
.venv/bin/python followup.py freeze
sha256sum results/change_forecasts.json
```

Record the timestamped forecast and its hash before starting the new pairings. The [launcher](followup.py) refuses to freeze after the test has started or launch those pairings without the file. It rechecks the numeric forecasts against the original panels at scoring.

```bash
set -euo pipefail
for phase in changeKT changePhiT
do
  ./local.sh followup.py play "$phase"
  .venv/bin/python followup.py extract "$phase"
done
.venv/bin/python followup.py score
cat results/change_results.json
head results/change_deck_loo.csv
```

Extraction checks completed games and runs the [prefix audit](prefix_audit.py) on each unfinished recording. Each new phase gets a separate `data/<phase>_prefixes.json`, keeping the original study ledgers intact. A new kind of technical interruption can need a separate manual audit. Preserve and document any such case.

During script play, check the model request count, free space and progress of unresolved games. A growing state file with a flat request count can indicate a [script loop](data/script_loop.json). These commands show only file sizes and counts, without displaying any hand or prompt.

```bash
df -h .
wc -l private/changeScript*/local-requests.jsonl
find private/changeScript*/games -name states.jsonl -size +512M -printf '%s %p\n'
```

Size alone cannot diagnose a loop. Check for a repeated choice and cancellation on a single engine turn without a model request. Verify the exact recording, seed and JVM before interrupting a stalled game. Keep the failed recording and use the same phase with `--resume` on the play command after diagnosis. Repeat extraction once the full panel is valid, then continue at the next phase. The toolkit has [synthetic tests](tests/test_followup.py) for the forecast gate, paired variance, cap bounds and power code. The proposed 6,144 games have not been run.
