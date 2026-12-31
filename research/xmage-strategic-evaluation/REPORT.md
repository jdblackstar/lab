# Can a single rating predict who wins in XMage?

*An empirical study of shared opponents, matchup transfer and benchmark optimization*

Local research branch from [ef6285b](https://github.com/jdblackstar/lab/commit/ef6285b0cf3086cfdf0c28eb270a3791292f3892) · [Time-stamped design](PROTOCOL.md) · [Experiment log](EXPERIMENTS.md) · [Analysis guide](README.md) · [Worked tutorial](TEACH_ME.md)

## Abstract

A score against one XMage opponent helped identify large strength differences. **Evidence for accurate odds on new pairings was limited.** We reproduced the 73%, 80%, 90% and 96% win rates of four published Claude configurations against the same script. Those games contain no closed comparison with which to test the implied head-to-head probabilities.

We froze Bradley–Terry forecasts for six unplayed pairings of four local language-model controllers and played 1,216 games. The forecasts picked five winners. Mean absolute error on common shuffles was 7.0 percentage points. Only one discrepancy interval lay wholly inside our ±10-point tolerance. That pairing involved a controller that took every mulligan down to zero cards. The other five tests were inconclusive. In a retrospective control, imitations using only the kinds and order of legal actions and a mulligan flag reproduced all six observed winners. The average absolute difference from model scores was 3.5 points.

In a separate heuristic experiment, a 72.9% forecast became 55.8% on fresh retest. Two other policies exchanged rank across opponents. We found no convincing majority cycle. Optimizing against the script improved the final heuristic against all four references. We found no supported case of active harm. Even so, changing only how one language model answered target menus gained 19.4 points on White and lost 8.1 on Red against two peers. A win rate combines choosing an objective, recognizing the position, expressing an action and staying within budget. Report the controller and payoff table alongside any rating. Test unfamiliar pairings and proposed upgrades independently.

[Published evidence](#3-what-the-published-claude-results-establish) · [Model forecasts](#5-unseen-opponents-and-the-local-language-models) · [Heuristics and cycles](#6-heuristic-cross-play-and-the-shape-of-the-payoff-table) · [Optimization](#7-does-optimizing-against-the-script-hurt-performance-elsewhere) · [Power](#8-power-and-cost) · [Recommended protocol](#10-conclusions-and-evaluation-protocol)

### What I would take into a release review

**Use the script for regression detection and rough seeding. Play the close match.** Compare a 4B Qwen controller (Q4) with a 1.7B one forced to keep its opening hand (Q1K). Their results against the script implied a 57.1% chance for Q4. Their results against Phi implied 41.8%. The [new direct result](#would-the-script-have-picked-the-right-player-against-phi) was 128 wins apiece. That is a useful warning about choosing the reference, with uncertainty too large to establish a permanent reversal.

**These were weak local competitors.** The highest [script score](#calibration-and-choice-of-action) in the original local panel was 46.9%. Each of our [six hand-coded policies](results/bot_payoffs.csv) scored above 58% on a different set of deals. The four historical Claude configurations each scored at least 73%. Different shuffles, settings and versions limit comparisons across studies. On the local panel, [64% of the rating's improvement](#how-much-signal-comes-from-elementary-failures) over a coin in squared prediction error came from games involving the controller that always threw back its hand.

**The rating still captured useful information.** Even leaving that controller out, the forecast beat a coin under the evaluation's rules. On [repeated Q4 games](#how-much-could-a-better-rating-have-saved) against two rivals, mean squared prediction error was .219. I estimate .216 for someone who knew the true long-run odds against each rival. A scalar can work well for two averages even when the winner changes on 27% of identical rematches.

**How much strategy does the score require?** On 128 matched shuffles against the script, Q4 scored 43.9%. Its [imitation](#how-much-of-play-can-a-table-imitate) scored 41.9–42.2% without seeing card names, the board or life totals. An untrained priority rule scored 45.3%. Yet the same imitation method cost [our strongest heuristic](#would-the-same-imitation-preserve-a-strong-policy) nearly 48 percentage points. The script was sensitive to that change in policy.

**The benchmark can still teach us something precise.** Q1K often picked the player on the first line, even when that player was itself. [Changing only the order](#does-a-player-target-itself-because-of-its-seat) with the same name and number moved self-targeting from 57/87 to 0/87. In [a separate test with its imitation](#can-a-spectacular-targeting-error-have-a-small-cost), changing who appeared first sharply reduced self-targets yet improved scores by just 1.07 percentage points against four references. When we [switched which creature attacked](#can-they-find-the-one-target-that-prevents-defeat) while leaving the options fixed, Q1K itself switched correctly 14 times and in reverse zero times on 64 deals. It responded to some real changes in the position. A scalar score cannot tell us which ones.

**Audit wins too.** We [found 122 model games](#would-a-win-hide-a-missed-finish) where the engine verified that Red could win immediately by changing a target and finishing the spell or ability. In **107** of them Red won anyway. A review confined to losses would miss most of these choices. The result is conditional on three sources of damage in positions the models actually reached.

## 1. What would a rating have to do?

Suppose two controllers both beat the evaluator's script. You can ship one, evaluate it against a new opponent tomorrow, or spend another week optimizing it against the script. These are three different decisions. Only the first has an obvious answer if the deployment opponent is exactly that same script. The interesting question is what the scalar measured today tells you about a different game tomorrow.

Let $P_{ij}$ be the expected score of a particular controller $i$ against $j$ over new engine seeds, model sampling and the four equally weighted deck and play-order assignments. An audited win scores 1, a draw ½ and a loss 0. Our operational score also counts a single attributable turn or token cap as a forfeit. We separately inspect finished games. For a deployment distribution $w$ the relevant scalar is $V_i(w)=\sum_j w_j P_{ij}$. Change $w$ and a different controller can maximize the objective. A fixed-population average makes sense even when no global order of players exists.

We distinguish a forecasting decision from three increasingly permissive claims about the payoff table.

1. A fit to shared opponents **predicts new pairings** accurately enough to use. We predeclared 10 percentage points (pp) of balanced score as a meaningful miss. To support agreement on a pair, we require its entire 95% discrepancy interval inside ±10 pp.
2. Some choice of **Bradley–Terry** (BT) strengths can describe the complete table, even with hindsight. It requires $\operatorname{logit}P_{ij}=s_i-s_j$. The fitted differences must close around every loop.
3. A **common ranking** improves or preserves performance against every opponent. This is strong stochastic transitivity. It permits a broader class of tables than BT. If A ranks above B, then $P_{Ak}\ge P_{Bk}$ for every k.
4. The **majority winners** can be ordered without a contradiction. A strict A beats B, B beats C, C beats A cycle rules this out. Errors in an odds forecast alone have no such implication.

The first is a prediction task for a specified procedure. Even a correct population model can transfer poorly with noisy calibration. The last three are nested structural requirements on a finite table. None purports to exclude a scalar that encodes a lookup table or that summarizes just one chosen distribution. In constructed square tables we fill the other direction by complementation and put .5 on the diagonal. This is an assumption about seat exchange and an ex ante symmetric role lottery. We only observe one physical orientation for most pairs.

### Prior work and design choices

[Bradley and Terry](https://doi.org/10.1093/biomet/39.3-4.324) provide the likelihood model. [Wu, Niezink and Junker](https://doi.org/10.1111/rssa.12959) motivate checking functional form, dependence and heterogeneity. [Shah et al.](https://proceedings.mlr.press/v48/shahb16.html) motivate the weaker common-ranking test. Following the graph perspective of [Jiang et al.](https://arxiv.org/abs/0811.1067), we measure the part of the log-odds table incompatible with differences of scores. We also make forecasts before playing the missing edges and score them using [proper losses](https://sites.stat.washington.edu/raftery/Research/PDF/Gneiting2007jasa.pdf). Goodness of fit on a complete graph can conceal poor predictions off the training graph.

[Open-ended Learning in Symmetric Zero-sum Games](https://proceedings.mlr.press/v97/balduzzi19a.html) and [policy-space response oracles](https://proceedings.neurips.cc/paper/2017/hash/3323fe11e9595c09af38fe67567a9394-Abstract.html) motivate keeping a population and playing old checkpoints. [Other-Play](https://proceedings.mlr.press/v119/hu20a.html) highlights the challenge of cross-play beyond familiar partners in cooperative games. XMage is competitive. [Xu et al.](https://arxiv.org/abs/2502.14074) document reference sensitivity in LLM judging. Here the engine adjudicates the game, removing the language judge as an explanation. Neither external result predicts an XMage cycle.

[Scaling Laws for Reward Model Overoptimization](https://proceedings.mlr.press/v202/gao23h.html) motivates monitoring a separate objective while optimizing a proxy. Our alternate objective is a declared reference mixture with no privileged status as ground truth. [Performative Prediction](https://proceedings.mlr.press/v119/perdomo20a.html) asks how a prediction rule can change the data it will later see. Publishing a leaderboard might change which policies developers create or which opponents get scheduled. The fixed search below tests only the optimizer's response to a fixed target. [Related work](RELATED_WORK.md) separates mathematical claims, external evidence and analogies in more detail.

## 2. The measured system

### Game, information and randomness

Each episode starts a JVM running the [XMage bridge](../../environments/xmage_poc/bridge/) through the [v1 environment](../../environments/xmage_poc/xmage_poc/). The two [60-card fixtures](../../environments/xmage_poc/xmage_poc/decks/) each have 24 basic lands, 20 creatures and 16 other spells. White has early threats, evasion, protection and conditional removal. Red has damage that can be used for removal or to finish the opponent, creatures rewarded for sequencing spells and a discard-and-refill choice. We measure piloting these decks. Deck construction, drafting, sideboarding, metagame selection, other formats and negotiation are outside scope.

A player sees their own hand, public state and indexed actions. The text controller gets the instructions, its registered deck list, a glossary and a limited history. It has no access to the opponent's hand, either ordered library or the other player's replies. Internal recordings do contain hidden information. The benchmark verifier checks observation projections, actor and decision agreement, transcript coverage and rendered model messages. It only type-checks the model's own assistant content. Full Java checkpoint restoration and hidden-state perturbation are integration checks, outside the per-game benchmark audit. The distinction matters when interpreting an audit pass.

The bridge uses deck-specific shuffle streams keyed by list and seed. The same deck can therefore see the same opening on both sides of a comparison. Mulligans, actions and later draws can diverge. UUIDs, timing, engine internals and stochastic decoding vary. Every main block fixes the focal actor in `player_a` and crosses White or Red with playing first or drawing first. We treat the **whole engine seed** as one sampling unit. We resample it jointly across every player and condition sharing it, using independent resamples for disjoint calibration and test seed sets. Inference treats the contiguous seed ranges as exchangeable samples of ordinary shuffles. A single realization per cell confounds within-position sampling noise with seed effects.

**What a stop leaves behind.** An input limit can be reached after the engine delivers a decision and the harness logs the question. With no reply there is no recorded action. Even the standard partial verifier expects the two lists to align. I added a [read-only check](prefix_audit.py) using the environment's own functions for states, decisions, observations and prompts. It compares every completed action with its state and seat transcript. For a pending model decision it separately checks the final observation and the actual prompt text. It never supplies an answer. A synthetic hand disclosure and a one-character change to the final question were each detected on private test copies. We distinguish one interrupted script action with a torn transcript in section 5. This post hoc [prefix audit](data/prefix_audits.csv) does not recover a terminal result.

### What a controller includes

* [`scripted_v1`](../../environments/xmage_poc/xmage_poc/transport.py) prefers the first action of the first available kind among no, attack, block, land, cast and mana. It then tries the opposing player as a target, passing, and finally the first index. This commits to an opening hand, combat, spell timing and targeting style. It receives only its seat view. The random baseline supplies a floor check. We excluded `xmage_mad` because its hardware-dependent search has access to hidden state.
* The [historical Claude series](../../environments/xmage_poc/examples/scripted-v1-100-game-results.csv) used runtime v3. Both 4.5 configurations used temperature zero. In 5.5 the API sets sampling, with thinking disabled for Haiku and `between_tools` for Sonnet, and batch service. These settings, prompts, retry history and software versions belong to each measured player. The [four-game pilot configuration](../../configs/eval/xmage-model-vs-model-pilot.toml) instead uses default adaptive thinking and a different runtime. I found no qualifying archived model-versus-model result for the four published players.
* Fresh games use v5, Java 21 and the fixed study checkout. Local model games ran through the repository's [pinned prime-rl runner](../../scripts/prime_rl_eval.sh), one decision of history, automatic singleton choices and up to three attempts per decision. Each model seat has limits of 256 attempts, 300,000 input tokens and 80,000 output tokens. A timeout, provider failure, invalid recording or unresolved technical error cannot earn an inferred strategic loss. The environment's win-only reward and the [ratings package's](../../packages/ratings/) half-draw and forfeit conventions answer different questions.
* The package identifies models using ID, endpoint host and selected sampling fields. That omits potentially important differences in harness, grammar, context and automatic actions. We assign distinct controller IDs and retain settings separately. The ordinary package anchor is random. Here we set the script to zero because it connects the historical players. With a prior, changing anchor can also change the pseudo-games.

The starting branch was isolated from open work on [rating checks](https://github.com/jdblackstar/lab/pull/73), [smoke validation](https://github.com/jdblackstar/lab/pull/74), [live checkpoints](https://github.com/jdblackstar/lab/pull/75) and [scoring prompts](https://github.com/jdblackstar/lab/pull/76). No proposed changes were applied. A null `vf-validate` rate reflected unchecked tasks. We used real engine smokes, 122 environment checks including integration, 10 ratings tests and independent trace checks. The pinned runner can return success despite operational failures, so we reconcile plan, index, trace, score and audit. See [the chronological record](EXPERIMENTS.md) for failures, fixes and protocol changes.

## 3. What the published Claude results establish

### Reproduction

The [400 per-game rows](../../environments/xmage_poc/examples/scripted-v1-100-game-results.csv) give exactly 25 seeds (7–31) × four roles × four configurations, with no duplicate or missing cells and no draws. H and S denote Haiku and Sonnet. The [reconstruction](results/historical.json) recovers all headline counts and Wilson intervals, the paired tables, calls, automated choices, tokens and costs to the published precision. The fourth column below resamples whole seeds 50,000 times. The rating is the package estimate in Elo units relative to the script with one virtual draw per spoke.

| Controller | Wins / 100 | Wilson 95% | Seed bootstrap 95% | White / Red | Play / draw | Elo [seed 95%] |
|---|---:|---:|---:|---:|---:|---:|
| H45 | 73 | 64–81% | 65–81% | 80 / 66% | 72 / 74% | 171 [106, 248] |
| S45 | 80 | 71–87% | 70–88% | 88 / 72% | 76 / 84% | 238 [146, 340] |
| H55 | 90 | 83–94% | 80–97% | 88 / 92% | 88 / 92% | 374 [238, 578] |
| S55 | 96 | 90–98% | 92–99% | 96 / 96% | 96 / 96% | 533 [415, 729] |

The score order survives deleting **every one of the 25 seeds individually**. This is weaker than establishing four distinct strengths. For H55 versus H45 the gain was 17 pp [5, 27], and for S55 versus S45 it was 16 pp [6, 27]. Two-sided within-seed label swaps, exact under exchangeability of the paired block differences, give Holm-adjusted p = .0457 and .0360 over all six comparisons. These contrasts combine model generation and serving changes. They cannot attribute the gain to any one component.

For S55 versus H55 both won 89 cells, only Sonnet won seven, only Haiku won one and both lost three. The published exact McNemar p = .0703 treats the eight discordant games as independent signs. At the seed level Sonnet led on four seeds, tied on 20 and trailed on one. Flipping whole blocks gives p = .3125, adjusted .625. The paired gap is +6 pp [−1, 16]. The 4.5 within-generation gap is +7 pp [−6, 19]. These are imprecise estimates, including plausible material advantages. The block swap test assumes sign symmetry under the null and can be discrete. It is stronger than merely postulating equal average performance. [Full paired results](results/historical_paired.csv) · [All deletions](results/historical_loo.csv)

### What is forecast, and what is observed?

The graph has five vertices, four edges and one connected component. Its number of independent closed comparisons is $4-5+1=0$. On this star each strength is just the logit of a smoothed win rate. For w points in n games against the script,

$$
\tilde p_i=\frac{w_i+0.5}{n_i+1}, \qquad
\hat P_{ij}=\frac{\tilde p_i(1-\tilde p_j)}
{\tilde p_i(1-\tilde p_j)+(1-\tilde p_i)\tilde p_j}.
$$

The [analytic solution](historical.py) agrees numerically with `lab_ratings.ratings`. The graph can estimate each rating, yet **any four interior anchor probabilities fit perfectly** without the prior. The same four observations permit arbitrary probabilities, including a majority cycle, on the unplayed edges if we relax additivity. Appending random versus scripted simply adds another leaf.

| Unplayed pair, first named favored | BT forecast | Joint fit 95% | Range deleting one seed |
|---|---:|---:|---:|
| S45 over H45 | .595 | .422–.754 | .571–.647 |
| H55 over H45 | .763 | .581–.908 | .746–.840 |
| S55 over H45 | .889 | .796–.965 | .880–.914 |
| H55 over S45 | .687 | .553–.853 | .660–.741 |
| S55 over S45 | .845 | .673–.957 | .808–.877 |
| S55 over H55 | .713 | .456–.909 | .596–.764 |

These [prospective probabilities](results/historical_predictions.csv) were recorded at `36b5170`. The intervals propagate uncertainty in the calibration sample **assuming** marginal BT. They omit structural error and future game noise. Even a hypothetical set of 100 independent direct games would widen the S55–H55 result to about .44–.92 in a plug-in bootstrap simulation. A real paired design could have different variance. No calculation here verifies these missing Claude results.

![Historical anchor scores and inferred direct-match probabilities](figures/historical.png)

**What if the script scores were known perfectly?** Treat .96, .90, .80 and .73 as exact for this thought experiment. Even demanding a cycle-free majority order leaves S55 versus H55 entirely open because both beat the script. Demanding a common ranking against every opponent narrows S55's score to **[.50, .96]**. It must rank above H55 because it does strictly better against the script, yet H55 is a tougher opponent than the script. Both endpoints and everything between are [attainable](TEACH_ME.md#how-much-does-a-ranking-buy). Any point forecast based on these spokes must therefore err by **at least 23 pp** on some table with a common ranking. This logical bound assumes exact script scores. It is separate from sampling uncertainty. The much sharper BT prediction comes from its particular odds rule.

The ceiling is severe. For a Bernoulli observation, information about a logit is $p(1-p)$. At .96 that is 15.4% of its maximum at .5, before dependence or token cost. Only four S55 losses inform the upper tail, and 1.35% of the seed bootstraps give it a perfect record. The S55–H55 prediction moves from .727 without a prior to .713 with one draw, .681 with four and .639 with ten. This is a large sensitivity for a ranking unaffected by any single deletion.

**The anchor affects the forecast.** In a post hoc check I held the 400 games fixed and refit with each of the five observed players as the anchor. The package adds a virtual draw between that player and *each* other one. With the default one draw, S55 over H55 ranged from .661 anchoring S55 to .729 anchoring H55. With a deliberately heavy ten draws, anchoring S55 actually reversed the prediction to .474, below .5 in all 25 deletions (.397–.490). Anchoring the script at that weight gave .639. All measured win rates were unchanged. An independent penalized likelihood fit held the script at zero throughout and reproduced the effect by moving the pseudo-games alone. Fix the regularizer and its reference before comparing results. To change units or display origin, transform the fitted scores. [All five references](results/historical_anchors.csv) · [All 375 reduced fits](results/historical_anchor_loo.csv)

A standardized role can also change the estimated gap. H55 and S45 tie against the script on White. On Red they score .92 and .72. Using these two same-color contrasts as anchor evidence yields .500 and .804. This is a diagnostic of how the benchmark mix drives the estimate. White against White is absent from the fixture. The corresponding White-minus-Red difference in gains is −20 pp [−34, −6], with unadjusted block p = .0283 and Holm p = .340 across twelve role and order interactions. No interaction clears that familywise test. [Prior and role sensitivity](results/historical_sensitivity.csv) · [Interactions](results/historical_interactions.csv)

### Common hard situations

There are 61 cells where all four won, 22 with one loss, 13 with two, three with three and one with four. Counting pairs of models that lose the same seed and role gives 28 coincidences. Independently permuting the 25 seed labels within each model while retaining its four role vector gives a mean of 12.87. No draw among 20,000 permutations reached 28 (plus-one p ≈ .00005). Even after removing one seed, the largest such estimate is .00045. Seed 27 alone contributes nine losses across 16 games. The evidence supports shared difficulty. A common draw, a deck interaction and a shared policy mistake can all produce this pattern. The counts provide no move-level attribution.

![Coincident historical losses by shuffle and role](figures/shared_losses.png)

As a retrospective sensitivity, I allowed every matched seed and role its own unknown difficulty. Under independent logistic responses to this difficulty, conditioning on **how many** players beat the script removes it. The [conditional scalar fit](MATCHED.md) uses only the 38 non-unanimous cells. It predicts S55 over H55 at .709 [.457, .869], close to marginal BT, and H55 over H45 at .813 [.608, .935], five points higher. Five of the [six fitted gaps](results/matched_history_forecasts.json) widen. The fit uses one strength for each controller, and these four players' win totals and the histogram of winners per cell are sufficient. It cannot represent pair-specific overlap. Interpreting the odds as direct game probabilities is a separate, unverified assumption.

Can we anticipate some of these losses with a cheap control? I ran both scripts on the same 25 seeds and roles in v5, with no access to the archived outcomes during play. The two orientations agreed after exchanging sides in all 100 games. The script playing White scored .40 on play and .44 on draw, contrary to my expected White advantage. Each of the four historical models fared worse on the 50 cells where its same-role script lost.

| Model | Win rate where its script won | Where its script lost |
|---|---:|---:|
| H45 | .90 | .56 |
| S45 | .88 | .72 |
| H55 | .96 | .84 |
| S55 | 1.00 | .92 |

Across the four, losses rose from 13/200 to 48/200. Adjusting for the four roles by demeaning within role gives an estimated **18.9 pp** increase [10.2, 27.8], ranging from 17.2 to 20.4 pp across all seed omissions. A permutation of whole mirror blocks relative to the archive gives two-sided p = .00020. This retrospective analysis was motivated by the shared losses. It identifies a cheap predictor of hard draws for these agents facing the same opponent. A fresh test against other opponents follows below.

Extreme reconstructed openings (≤1 or ≥5 lands among seven) gave much less precise changes of −2.4 pp [−15.8, 13.3] for one's own hand and +6.1 pp [−7.6, 20.6] for the opponent's. Both initial hands matched in all 32 available medium-effort recordings on seeds 7–10. The historical 400 lack that direct check. This coarse classification misses card quality, redraws and later draws. The mirror also captures how the particular script plays a position. [Reconstruction](DIFFICULTY.md) · [Conditional rates](results/historical_script.csv) · [Slopes](results/historical_difficulty.csv) · [Permutation](results/historical_mirror.json)

**Was the seed range typical?** This question arose after the historical mirror result. Across 320 fresh [script mirror blocks](results/mirror_ranges.csv), White scored .597. Swapping physical seats while holding the deck and play order fixed never changed the winner. Drawing 25 complete blocks with replacement from those 320 gives a central 95% range of .44–.76 for White and a 2.45% chance of .42 or lower. The resulting standard deviation is .084, compared with .049 under a fiction of 100 independent games. This [exact empirical calculation](results/mirror_sampling.json) conditions on the new block distribution. It illustrates sampling sensitivity. It neither shows deliberate seed selection nor determines how the historical models would play on the fresh seeds.

### Audit boundary and independent archive checks

The local duplicate matched all 400 outcomes and the separate 5.5 summaries matched all 200 rows on winners, calls, retries, automation and tokens. These are checks on the same games. I could verify the summaries' completion and audit flags, but could not rerun every original observation audit. The public CSV contains no raw transcripts. It records 10, 0, 4 and 1 invalid replies respectively, with zero fallbacks. Only two losses occurred in games containing an invalid reply, both H45. Specific claims about the contents of those replies require the missing traces.

At the recorded rates, the completed 5.5 runs cost $1.27533 H55 and $28.17638 S55. The [receipt reconciliation](results/archives.json) found 14,016 successful batch replies, including $2.36788 beyond the retained-game totals. The largest responses were 874 and 1,017 tokens. Sixteen additional requests in two failed batches lack receipts. I cannot infer their billing. These are historical amounts, excluded from the incremental study budget.

The [environment README](../../environments/xmage_poc/README.md) reports six interrupted S45 games, seven H55 and 49 S55 games replayed from the start. The request metadata cannot identify all affected winners. If the counts describe distinct cells, between 47 and 51 of the retained 96 S55 wins came from uninterrupted cells. Allowing either potential outcome on each interrupted game gives a [worst-case range](results/historical_replays.csv) of 47–100 wins for an imagined uninterrupted first run. This intentionally severe missing-data sensitivity says little if outages were unrelated to trajectories. Longer games have more opportunities to encounter a failed call. The retained 96/100 remains an observation under the actual completion procedure.

Two additional [pre-forecast archive checks](EXPERIMENTS.md) provide limited transport evidence.

* Against random, the script won 183/200 over 25 eight-game blocks including reversed seats. Its smoothed forecast .913 scored Brier .1294 on the next 800 games. The original .90 guess scored .1280 and a coin .2500. The realized 682/800 = .8525 [.8125, .8900] leaves an exact empirical bootstrap discrepancy interval of −12.4 to +0.7 pp. White scored .945, Red .760 and each physical seat .8525. This checks repeating an edge under different shuffles.
* Two 16-game medium-effort 5.5 pilots reused historical seeds 7–10. Using only seeds 11–31 gave .900 H55 and .947 S55 forecasts. H55 had 15 wins. S55 had 13 wins and three original invalid-history audit failures, giving a planned score range .8125–1. A post hoc re-audit using the original system string and the updated verifier accepted all 32 recordings and recovered 15 wins for each actor. Previously the corresponding scores were 14 and 16 wins. Settings changed, four seeds give little precision and one arm failed its original audit. We retain both versions. These pilots cannot demonstrate improvement from increased reasoning or validate the unobserved pairings.

## 4. New experiments

I recorded [Protocol 1](PROTOCOL.md) at 07:20:33 UTC on December 29, 2026, before opening archive holdouts or running research games. The published rates and documentation were already known. Follow-up designs are dated and versioned locally. This is auditable ordering in Git, without a third-party registration service. The [log](EXPERIMENTS.md) distinguishes planned tests from extensions and post hoc diagnoses.

### How much independent evidence is there?

The [complete schedule](results/schedule.csv) contains **121,416 games**, of which 116,260 were model-free. The [independent recount](tests/test_schedule.py) found **1,250 distinct shuffle seeds**, with just 296 in the nonpilot model experiments. A game can appear in several analyses. It counts once here. Sampling precision depends on how many shuffles and matchups each specific comparison used.

| Study | Scheduled | Ordinary audited finish | Cap, prefix only | Cap, continuation audited | Unresolved |
|---|---:|---:|---:|---:|---:|
| Script, heuristic play, search and retests | 84,260 | 84,260 | 0 | 0 | 0 |
| Local language models | 5,156 | 4,752 | 404 | 0 | 0 |
| Action tables and their controls | 32,000 | 31,257 | 6 | 717 | 20 |
| **All** | **121,416** | **120,269** | **410** | **717** | **20** |

A table reaching its decision limit loses. The engine can still continue with a priority rule to audit the history. The winner of that continuation does not replace the loss. This distinction gives 120,986 terminal audits and 121,396 known operational scores. We preserved the 20 unresolved histories and show the effect of assigning either winner. Historical imports, technical failures, verification replays, and decisions tested in isolation add no games to this table.

The model games break down as follows. One game with a model in each seat counts as two model seat-games. Some engine decisions are automatic and need no model reply.

| Local study | Games | Audited finishes | Input stops | Model replies |
|---|---:|---:|---:|---:|
| Engineering and controller pilots | 36 | 27 | 9 | 2,620 |
| Original script calibration | 1,024 | 972 | 52 | 57,080 |
| Six held-out pairings | 1,216 | 1,102 | 114 | 144,051 |
| Decoder change against the script | 1,024 | 1,001 | 23 | 47,903 |
| Decoder change against two peers | 640 | 579 | 61 | 68,837 |
| Extra seat swaps and repeats | 960 | 855 | 105 | 105,910 |
| Extra games against Phi | 256 | 216 | 40 | 31,343 |
| **Total** | **5,156** | **4,752** | **404** | **457,744** |

These cover 8,228 model seat-games, **three distinct sets of model weights** and just two decks. Every scored game has a valid engine finish or a single attributable input-limit stop. No model reply failed parsing or triggered a fallback in those retained games. Separately, 21 incomplete technical attempts produced 1,270 successful replies. The original histories, fixed decision probes, artificial engine branches for checking answers, replays and infrastructure checks contribute no additional scored games. Some pilots intentionally used the same shuffle. Evidence about transfer to new opponents is much scarcer than the number of games might suggest.

We ran the [benchmark verifier a second time](README.md#record-format) on **all 4,752 finished games**. It reproduced every audit. Reconstructing all 33 local phases reproduced the [score and interruption ledgers](results/games.csv) byte for byte in 57½ minutes on four CPU workers. For the 404 forfeits we separately checked 308,490 completed actions, 309,298 snapshots and 69,262 logged prompts, one unanswered per game. The [corresponding checks](data/prefix_audits.csv) also account for the 21 interrupted attempts. A valid record shows that the controller saw and did what the experiment says it did. It gives no guarantee about the quality of a move.

The [local server receipts](results/local_usage.csv) total **471,296 successful replies** across rated games, extra attempts and probes. They account for 1,020,053,563 input and 10,139,636 generated tokens, **1,030,193,199 tokens in all**. This measures request volume including repeated text. A shared prefix can be cached, and a request without a success receipt can still use compute.

### An interface experiment before cross-play

A paid two-model study was prepared after model-free checks. Automatic approval review rejected the first launch over transmission of potentially sensitive game observations and prompts to OpenAI without explicit approval for that payload. It stopped before dispatch. I kept the data local and froze a new design using open weights. This substitution materially changes the population. It gives no outcomes for the proposed hosted models.

The first local feasibility runs exposed a measurement problem. Requiring a single integer answer from the legal indices made every action parseable. Yet in four Qwen3-4B-Instruct-2507 games, 558 of 617 replies selected index zero, 266 choices undid a combat selection and three games stopped at a cap. Qwen3-1.7B stopped twice in four games. The prompt asks for exactly one answer block and shows action 0. The same string might be read as a literal instruction. It was worth separating the number in that example, the index attached to each move and line order.

In a [paired probe](PROBE.md), 64 independent script mirrors each supplied the first natural two-action development decision (18 land, 46 cast). Sixty-two also supplied an undo decision. Two missing cases remained missing. For each position we independently varied example (0, 1 or N), index mapping and order, then added two exploratory label-first replies. Both local models received all 14 variants with a paired random seed per prompt. All 3,528 responses were legal. The changes below are averaged within engine seed and then across seeds. Intervals use paired resampling. The first three contrasts per model form one Holm family of six.

| Intervention | Measured change | Qwen 4B (Q4) | Qwen 1.7B (Q1) |
|---|---|---:|---:|
| Example 0 vs 1 | P(choose 0) | +12.5 pp [10.4, 14.6] | +68.9 pp [66.2, 71.7] |
| Give the same non-pass action index 0 vs 1 | P(choose that action) | −0.4 pp [−3.0, 2.2] | +23.4 pp [21.6, 25.3] |
| Show that action first vs last | P(choose that action) | −26.7 pp [−29.3, −23.9] | −24.5 pp [−26.8, −22.0] |

![Counterbalanced intervention on the same decisions](figures/probe.png)

The [example effects](results/probe_results.csv) both survive Holm adjustment with p < 10⁻¹⁵. Q4's example effect in this sample comes entirely from undo decisions. The line-order effect points opposite the anticipated first-line preference. Some variants contain unsorted numbers. The probe establishes sensitivity of action selection under **index-constrained decoding** on these positions. It supplies no value labels, causal effect on wins or estimate for free-form hosted models. In particular, sensitivity to the imperative example is compatible with literal instruction following.

Switching to an action label followed by the answer left two out of four games capped for each model. For the full panel we also made combat selections irreversible. On the reused feasibility seed the four controllers then finished all 16 games. [All 32 pilot games](results/pilots_summary.csv) remain outside the main sample. Their dependence on one seed and adaptive design make them unsuitable as independent treatment estimates.

**Countercheck in different controllers.** The 32 re-audited medium Claude games offer a descriptive comparison on actual trajectories. H55 used undo in 2 of 138 decisions offering it, S55 in 0 of 130. They took six and four mulligans respectively over 16 games each. The recorded move matched what the current script would choose in 457/1,039 and 410/1,143 model-addressed decisions. Index zero accounted for 270/1,039 and 227/1,143. We counted each decision once despite retries. Different prompts, positions, controllers and effort levels prevent a causal comparison, but these [aggregate observations](results/archives.json) give little support for treating the pilot loops as a universal feature of language models.

### A. Forecast unfamiliar pairings

The shared reference is always the unmodified script. We use only its spokes for the single-reference prediction, even where other calibration games are available. For the richer heuristic fits, **all** observations of the target pair are held out from that pair's fit. To measure repeated-pair accuracy we separately give a comparator its own old results. All validation games have fresh seeds. The panels below are finite sets of chosen policies. Uncertainty covers new seeds, conditional on these opponents.

An unseen opponent here is **new to this particular player**. Both must already have some measured performance against a common opponent. A rating alone cannot estimate the strength of an entirely unmeasured entrant.

| Panel | Players and calibration | Test target | What is held out |
|---|---|---|---|
| [Heuristics](DESIGN.md) | Race, Raid, Guard, Trade, Tempo, Swarm, script. All 21 pairs plus script mirror, 1001–1064 | 15 non-script edges, 2001–2128. Also remeasure 6 spokes | Target edge per estimator, plus every test shuffle |
| [Local models](MODEL_PANEL.md) | Q4, Q1, Phi-4-mini-instruct (Phi), Q1 with forced keep (Q1K) vs script and a script mirror, 5001–5064 | Q4–Q1 primary and five further direct edges, 6000s | All direct outcomes before the single-reference freeze |
| [Search](DESIGN.md) | One fixed-target optimization, common 3001–3032 training panel | Checkpoints vs script, frozen population and one another, 4001–4128 | Every evaluation shuffle and all non-target scores during selection |

The [heuristics](policies.py) share observation-only code and deliberately vary attack, blocking, burn, trick timing, mulligan and curve rules. They can make crude combat mistakes. Each non-script policy takes the first physical seat when listed first in the fixed order. A seat reversal on the first 16 evaluation blocks preserves deck and initiative. We [repeat both seat assignments](SEATS.md) to measure how often the outcomes would change even with the original seating. The bots provide a controlled stress test with many edges. They cannot supply evidence of a language model's behavior.

The [local controllers](LOCAL_DESIGN.md) use Q4_K_M quantization and llama.cpp b13793 on the existing GPU, thinking off, temperature .7, top-p .8, top-k 20, min-p 0 and 96 generated tokens at most. The grammar constructs a legal label prefix of up to 52 characters followed by the corresponding integer answer. It removes combat deselection, preserving other cancellations. Q1K also disallows taking a mulligan. These are constrained, stochastic players. Q1K shares Q1's weights. Phi ran with a sliding-window-attention warning. The adapter recorded request seeds, local message digests and usage. The script or other model receives its own observation only. The controller, grammar, runtime and caps jointly define the player.

We compare the following predictions.

* **Marginal BT** is the historical formula applied to the balanced score. A coin, other priors and intuitive probabilities provide simple controls.
* **Conditional strength** uses the [same matching idea as the historical sensitivity](MATCHED.md) with a fixed quadratic penalty for separation. It treats relative strengths from matched outcomes as a direct log-odds forecast. This late comparison is restricted to 2065–2128 for heuristics, and uses the full common prefix for direct model play.
* **Common role effect** retains one strength per actor. It uses offsets from complementary scripted mirrors and solves for each strength so its four role predictions average to its smoothed observed score. This separates the benefit of knowing the deck and initiative from the benefit of modeling individual styles.
* A [pooled control](POOLED.md) instead fits the two common role offsets and all the strengths jointly using the same spokes and mirror. We added this after seeing the heuristic calibration panel. By then the first validation games were running. For this comparison alone we therefore use only blocks 2017–2128, none of which had begun when these fitted forecasts were frozen. All local direct blocks qualify.
* **Role-specific star** fits a separate smoothed logit $L_{i0}(r)$ versus the script in each role r. With $r^*$ the opposite color and initiative, predict logit $L_{i0}(r)-L_{j0}(r^*)-L_{00}(r)$. The last term corrects for counting the script's role advantage twice. We symmetrize the two mirror orientations. The marginal and individual-role fits use one virtual draw per fitted binomial cell. A role-varying forecast and its four-role average address different questions.
* **More shared opponents** in the heuristic panel allow scalar, common-role and individual-role logistic regressions with the target pair removed. A fourth uses antisymmetric interactions of attack with block, burn with block and timing with attack. [Frozen features and regularization](botfit.py) provide a way to extrapolate. An unconstrained parameter for an unseen pairing would be unidentified. On the local panel, a separate [split-sample resource comparison](ALLOCATION.md) uses other direct games as shared opponents. Its formulas were frozen before those games, and it uses a later disjoint scoring subset.
* A [secondary mirror experiment](DIFFICULTY.md) supplies a richer input. A separate script mirror on the test seed measures difficulty for each role. A slope fitted on calibration spokes shifts the role-star probability with this proxy. The intercept preserves the original role mean over the calibration mirror distribution. A one-seed shift is a negative control. A successful proxy can identify predictable shuffles without implying that ratings alone capture them.

Each pairing and each role gets equal weight. Primary forecast loss is the Brier score, with binary log loss in nats as a sharper penalty for extreme errors. A draw contributes the average loss of a win and a loss. We report errors in **balanced edge means** separately from proper scores of individual games. A model can improve game forecasts by recognizing an easy deck and miss the average probability of an unfamiliar matchup. Fixed .2-wide probability bins and role-by-edge tables show calibration. Bins share players and are descriptive.

An additional [decomposition](evaluate.py) splits Brier gains into the gain after averaging each forecast over roles and the remainder from distinguishing roles. For a frozen edge probability $p$, we also estimate its squared error against the unknown true balanced mean as $(\bar X-p)^2-s_X^2/B$, using sample variance across $B$ independent four-game seed means. Average this signed estimate over pairs. It removes test sampling noise in expectation and leaves training error in place. The [tutorial](TEACH_ME.md) derives the correction.

The two primary tests are the paired gain of role-specific over marginal star Brier for bots (.005 practically useful), and log-odds closure of Q4–Q1 through the script (10 pp probability discrepancy). Use a two-sided t comparison over seed-averaged loss differences for the former. For the latter add the direct logit's variance to the variance of the **paired difference** of the two calibration logits, using a delta method on smoothed estimates. Take the smaller block count minus one as degrees of freedom. Zero empirical variation in any component precludes the t test. Apply Holm to these two tests. Report bootstrap uncertainty conditional on the frozen prediction and separately with independent refits on resampled calibration blocks. More conservative bounded-mean checks protect against spurious precision at a boundary.

### B. Look for cycles and opponent dependence

For balanced majority cycles require every directed edge above .5 under simultaneous two-sided 95% Bonferroni t intervals across the round robin. Also invert a bounded-mean Chernoff inequality on seed scores. We count observed cycles separately. A conditional test on fixed roles requires complementary edges, such as White/play to Red/draw. This is a bipartite graph. The shortest such comparison has four edges.

**How strong could a missed cycle be?** After viewing the heuristics I added an [all-length check](cycle_strength.py). For each simple cycle of at least three vertices, take the lowest score on its arrows. Find the largest such minimum. A value over .5 means some path wins all the way around. At each candidate threshold try a first arrow and look for a return path, excluding its immediate reverse. This also works when ties or missing comparisons prevent a shorter cycle. Compute separately on the balanced table and on each complementary role graph. In the latter, a player on White and the same player on Red are different vertices. Omit unmeasured mirrors. Repeat on lower and upper limits simultaneous over 155 means (31 pairs × five scores). Bounding each arrow bounds the maximum over every path. This statistic allows the most compatible majority order to change as the unknown scores vary.

For the heuristic panel we also [select a cycle and two potential ranking reversals](POPULATION.md) on calibration scores alone. On new seeds each candidate needs every signed margin positive, using the largest one-sided component p-value and Holm over the three candidates. Each margin must reach 5 pp for practical interest. A script champion, uniform distribution and calibration maximin mixture face all pure policies on validation. The shortfall below .5 against the toughest response is a restricted-game exploitability measure. We inspect support ranges among optimal mixtures and variation across resampled payoffs. We cannot bound unseen best responses or infer the number of equilibria of full Magic.

We [reserve a third sample](CONFIRM.md) for three questions chosen using the heuristic validation games. Can we reproduce the largest single-reference prediction miss after refitting the two reference scores on the very same shuffles? Does the strongest reversal in scores against two different opponents recur? Does the strongest candidate triangle survive? We require the chosen directions to hold for both physical seats, testing the conjunction separately for each question and applying Holm over three. Shared shuffles require taking the contrast of all three logit contributions within each block for the first question. Only the independent sample tests these selections.

A [rematch study](REMATCH.md) completes that third sample in the first orientation. We fit the repository package once on the full 21-pair validation tournament, freeze those ratings and challenge all 21 predictions on new shuffles. We also ask whether any cycle could reach .55 on every arrow. Every such cycle needs a win of at least .55 against an ordering fixed beforehand. We therefore try to bound **every** backward score below .55, separately for the heuristic majority order and the four local controllers' script order. Only the first 32 direct model blocks enter this test, protecting it from the duration rule. For each of these three claims we must reject all component nulls. The largest component p-value is valid for the conjunction, even when comparisons are correlated. For absolute agreement we double it to require full two-sided intervals. Apply Holm across the three claims. The [bounds](rematch.py) use nonnegative products over independent seeds, a simple application of [Waudby-Smith and Ramdas](https://doi.org/10.1093/jrsssb/qkad009). These tests can support a negative result at a specified effect size. They say little about smaller effects.

Finally we estimate [how much the observed table must move](ORDER.md) to meet each structural requirement. For the seven- and five-player panels we can enumerate every order. For BT, the logits of the lower allowed edge probabilities give lower bounds on strength differences. A fit exists exactly when no sum of lower bounds around a loop is positive. Bisection gives the smallest allowed maximum error. We repeat inside simultaneous confidence regions. This is a best-case fit with hindsight. A [sensitivity analysis](CAP.md) also lets every unfinished model game have either winner. This preserves the decisions leading up to the stop. Changing the controller could change those too.

A separate [test of eight contrasts](FIXED_ROLES.md) allows each player a different strength in **every combination of deck, initiative and physical seat**. In a single fixed assignment, log odds of A beating B must then equal a row strength minus a column strength. Taking differences of differences cancels both. The local check uses Q4 and Phi in seat A against Q1K and the script in B. The fresh heuristic check uses each of the six measured orientations of Trade, Swarm and the script. We repeat for four assignments, use paired logit errors and adjust across the eight using Holm. We also show simultaneous bounded-mean intervals. None of these checks needs an assumption about exchanging the physical seats.

### C. Optimize a fixed benchmark

We also specify [one decision on a language model](MODEL_CHOICE.md). Starting from Q1, adopt Q1K only if it beats Q1's script score on 5001–5032. Score the decision on the remaining 32 script blocks and an equal mixture of Q4 and Phi on fresh direct seeds. In both direct comparisons Q1 and Q1K occupy seat B. This secondary comparison reuses the opening intervention, with a held-out split for selection. It changes one controller rule and keeps the weights fixed.

An extension of the time available made a second [controller study](CHANGE.md) feasible. We keep the original tournament deadline and use the extra time to test Q4T, which changes how Q4 chooses targets. A fresh script panel supplies a first-half adoption decision and a second-half check. Q4 then plays two new baseline series against Q1K and Phi. To forecast Q4T's balanced score against each peer, add its improvement in script log odds, estimated on the entire script panel, to Q4's log odds against that peer. A persistent advantage against one opponent can cancel in this comparison. We freeze the probabilities before playing Q4T against either peer. The main endpoint for this extension is the mean observed-minus-implied score. Its uncertainty propagates the shared script shift and the paired peer scores, including both variants, within independent panels. The choice test and change forecast reuse measurements.

A deterministic coordinate search changes the keep rule, attacks, burn, blocks, trick timing and curve of a starting heuristic, one field at a time. It maximizes training score against the script, keeping the incumbent on ties. We archive all candidates and score the fixed trajectory on new seeds against the script, equally weighted Race, Guard, Raid and Swarm, and earlier checkpoints. Repeated policies reuse the same scores. The last checkpoint is the endpoint regardless of any intermediate peak.

**Active harm** requires both a positive held-out target change and a negative held-out reference change relative to the start. Each must pass its one-sided 5% paired test. This intersection-union rule needs no split of .05 between its two necessary conditions. Changes of at least 5 pp each matter practically. A growing gap alone can coexist with improvement on both. A separate [selection study](SELECTION.md) asks what happens when the same finite menu is scored on the script, two references or four. The partition used for this question does not feed back into the original optimizer.

A [second check](UPGRADES.md) considers every strict training choice within a search stage. The winner and alternative differ in one rule. Measure the smaller of target gain and reference decline on 4001–4064, then select the largest of those 12 estimates for an independent test. This deliberate search for harm uses the reference to choose a diagnostic, while the original optimizer saw only script scores. We also bound how large both effects could be anywhere in the catalog. For each pair take the smaller of two one-sided 97.5% upper bounds, then the maximum over pairs. A true maximizing pair has both components covered with at least 95% probability under valid marginal bounds. This supplies a global upper limit even though it cannot guarantee individual limits simultaneously.

## 5. Unseen opponents and the local language models

### Calibration and choice of action

The [anchor games](results/local_summary.csv) used 64 common seeds, 256 games per controller against `scripted_v1`. Here are observed wins by [role](results/local_roles.csv), score with cap losses included, marginal 95% intervals from 50,000 paired seed resamples and the success rate conditional on a finish. Each role has 64 games. There were no draws, parser failures or fallback choices.

| Actor | White play | White draw | Red play | Red draw | Score [95%] | Input caps | Finished only |
|---|---:|---:|---:|---:|---:|---:|---:|
| Q4 | 42 | 41 | 18 | 19 | .469 [.418, .520] | 13 | .494 |
| Q1 | 4 | 1 | 4 | 5 | .055 [.027, .086] | 3 | .055 |
| Phi | 10 | 18 | 7 | 6 | .160 [.121, .203] | 34 | .185 |
| Q1K | 32 | 33 | 17 | 20 | .398 [.352, .445] | 2 | .402 |

The initial guesses for Q4 and Q1 were .65 and .50. Their observed scores gave a far more extreme prediction of their relative odds than the initial direct guess of .60. Q4 won 83/128 as White and 37/128 as Red. A role-blind rating discards that distinction. Phi lost 13.3% to caps, exceeding the 10% interpretation threshold. Even if every stop became a win it would reach only .293 here. Across all four controllers there were 52 stopped games. Finished-only rates condition on an event the player helped cause.

**One controller decision dominates the comparison.** Q1 took seven mulligans in all 256 games, making 27 model-addressed put-back choices per game and starting play with no cards in hand. The last card went back automatically. A separate check of the first upkeep confirmed the empty hand in every case. Q4 took none. Phi took at least one mulligan in 138 games and reached zero in two. Q1K forced a keep and used the same Q1 weights. On 5001–5032 it won 52/128 to 5/128. The [locked choice](results/model_choice_forecast.json) also won more against the same script on 5033–5064, 50/128 to 9/128, a gain of **32.0 pp** [24.2, 39.1] by block bootstrap. Any one calibration seed in the selection half could be omitted without changing the choice. We compare it with peers in section 7.

### The primary forecast worked within a narrow margin

**Q4 against Q1, predicted .937, observed 231/256 = .902** [seed bootstrap .852, .945]. We froze the [six direct forecasts](results/local_forecasts.json) at `ff8bfa3` before starting any of these games. Using [timing alone](data/direct_coverage.json) we fixed the five secondary samples at 48 shuffles apiece in `19fbcb2` before inspecting any direct outcomes. The primary sample remained 64.

The [primary discrepancy](results/primary.json) was −3.42 pp. Its interval was [−8.50, +.87] pp conditional on the forecast and **[−9.37, +2.57] pp** including calibration uncertainty. The delta interval was [−9.53, +2.69]. The logit contrast was −.486 with SE .416 and Holm p = .247. The reason for accepting practical agreement here is the joint interval lying inside ±10 pp. A large p-value alone would leave the question open. The conservative bounded-mean interval of [−24.7, +34.3] pp provides much less assurance.

**Two calibration shuffles matter.** In a post hoc check I formed the entire empirical bootstrap distribution numerically by convolving the observed *pairs* of script win counts 64 times and independently doing the same for the direct counts. This removes Monte Carlo error, leaving sampling and modeling assumptions intact. Its 95% interval was [−9.41, +2.58] pp. The tolerance held under all 64 direct seed deletions and 62 of 64 calibration deletions. On both 5012 and 5051, Q4 won just one game and Q1 won two against the script. Dropping either raises the forecast to .945 and pushes the lower limit to **−10.06 pp**. Keeping the full sample and adding four or ten virtual draws instead yields forecasts .931 and .920. [Every omission and interval](results/primary_sensitivity.csv)

Q4 scored 58, 58, 57 and 58 wins out of 64 by role. The [scalar forecast’s Brier score](results/primary_metrics.csv) was .0893, log loss .3284. The intuitive .60 forecast gave .1795 and .5504. Individual role estimates gave .0900 and .3378, little help here. Q1 again took seven mulligans in every game. The result does not establish that Q4 would reliably beat the same weights with a different opening policy.

All eight input forfeits were Q4's, with a repeated cast/cancel run of at least six pairs in each. Seed 6007 accounted for three of them and was Q4's only 0/4. Removing it yields .917. Among the 248 finishes, Q4 won .931, close to the forecast of .942 refit on finished calibration games. Assigning any continuation to all stops on all three edges gives a sample discrepancy between −4.52 and +1.00 pp using the one-draw fit. These [bounds](results/local_transfer.csv) vary missing winners only, without accounting for sampling uncertainty.

### What happened on all six unseen pairings?

We completed the [tournament](results/local_summary.csv) with 1,216 direct games. There were 1,102 audited finishes and 114 single-seat input-limit forfeits. The retained games used 144,051 local replies with zero parse failures or fallbacks. Q1 took seven mulligans in every one of its 640 direct games. Phi forfeited 81/576 and Q4 27/640, compared with three each for Q1 and Q1K. In 68 Phi forfeits and 25 Q4 forfeits the losing side had repeated at least five cast/cancel pairs in a row on one card. These counts are clues about performance under the token budget. They cannot tell us which seat would have won with another turn.

The [nonterminal audit](data/prefix_audits.csv) reconciled 96,111 state snapshots, 95,883 actions and 22,081 emitted questions across those 114 forfeits. Exactly one question went unanswered in each case. The technical restart on 6046 is a separate attempt, detailed in section 7.

The [duration rule](COVERAGE.md) fixed the secondary sample at 48 blocks before opening scores. We used 64 for the primary edge. Here the player listed first is in seat A. The last column resamples the script calibration jointly across players and the direct shuffles independently of calibration. All six intervals are pointwise. The tests use the logit contrast with Holm across six. [Full transfer table](results/local_transfer.csv)

| Direct pairing | Wins for A | Forecast | Score | Miss in pp [joint 95%] |
|---|---:|---:|---:|---:|
| Q4–Q1 | 231/256 | .937 | .902 | −3.4 [−9.4, +2.6] |
| Q4–Q1K | 95/192 | .571 | .495 | −7.6 [−15.9, +0.9] |
| Q4–Phi | 144/192 | .821 | .750 | −7.1 [−14.3, +0.4] |
| Phi–Q1 | 127/192 | .763 | .661 | −10.2 [−22.4, +1.8] |
| Phi–Q1K | 37/192 | .225 | .193 | −3.2 [−12.0, +5.2] |
| Q1K–Q1 | 158/192 | .917 | .823 | −9.4 [−17.3, −1.6] |

![Observed and predicted scores with separate fixed and joint uncertainty intervals](figures/transfer.png)

The favorite was right on five of six, with a one-game shortfall from a tie on Q4–Q1K. **Only the primary interval fits inside ±10 pp.** Phi–Q1 missed by slightly more than 10 pp but is too imprecise for a departure claim. Q1K–Q1 gave the smallest unadjusted p (.023), rising to .138 across six. All six discrepancies stay negative over [every individual calibration or test deletion](results/local_loo.csv). The 10 pp classification changes under some deletions for Phi–Q1 and Q1K–Q1. No individual edge meets the statistical and practical miss criteria. This leaves five unresolved.

A test of the **frozen forecasts** is easier. On Q4–Q1K, .571 exceeds even the fixed-forecast upper limit .547 for the direct score. But that forecast was itself learned from 64 shuffles, and the joint interval on the discrepancy reaches +.9 pp. The [seed variance](results/seed_variance.csv) is also instructive. The ratio to a hypothetical sample of independent Bernoulli games ranges from .53 on Q4–Q1K to 1.68 on Q4–Q1. Complementary roles can cancel advantages within a block, and a bad shuffle can cause several losses at once.

### Probability quality and alternatives

For comparisons **across** pairs use the common 48 blocks, six edges × 192 games. Thus Q4–Q1 contributes 171/192, with its remaining 64 games still used in its separate test. Equal weighting prevents that primary pairing from dominating an aggregate.

| Forecast | Game Brier | Log loss | Mean absolute balanced error |
|---|---:|---:|---:|
| Coin | .2500 | .6931 | 24.0 pp |
| Initial judgments | .2248 | .6418 | 19.0 pp |
| Mirror alone | .2548 | .7033 | 24.0 pp |
| Marginal BT | .1822 | .5525 | 7.0 pp |
| BT with ten virtual draws | .1804 | .5446 | 5.8 pp |
| One strength and mirror offsets | .1807 | .5545 | 6.9 pp |
| One strength and pooled offsets | .1803 | .5541 | 6.9 pp |
| Individual roles | .1787 | .5538 | 5.9 pp |
| Same roles averaged before scoring | .1805 | .5464 | 5.9 pp |
| Conditional strength on matched shuffles | .1903 | .5962 | 11.1 pp |

[Scores and decomposition](results/local_metrics.csv) · [Pooled fit](results/pooled_local.csv) · [Conditional fit](results/matched_local.json)

The simple scalar captured considerable information. Its .0678 Brier gain over a coin has a paired interval [.0446, .0910]. Individual roles improved Brier by only .0036 [−.0048, .0120], below the .005 scale. About .0017 of this was a change in the marginal forecast and .0018 came from distinguishing the roles. Log loss worsened slightly. When we refit on bootstrap calibration samples the Brier interval is [−.0136, .0104]. The matched estimator did worse than marginal BT by .0081 [joint .0031, .0141]. Counting only the information left after conditioning out shared difficulty can make the odds too extreme.

![Calibration on new pairs, binned by forecast probability](figures/calibration.png)

In the [top marginal bin](results/local_calibration.csv) the mean forecast was .892 and the score .821 [.779, .864]. The three lower occupied bins also fell short. That top bin contains just three pairings, and each lower one a single pairing. A same-seed script mirror, which costs extra games, gained .0010 Brier over the role forecast [−.0103, .0124], Holm p = .854. Moving each mirror by a seed worsened Brier from .1787 to .1963. The [mirror control](results/difficulty.json) is suggestive of shuffle-specific information but provides little precision on the value of the specified correction.

### How much signal comes from elementary failures?

After seeing the opening failure and the stop counts, I [recomputed the original comparison](results/local_rosters.csv) with smaller groups. This is a post hoc sensitivity. It uses the same 48 common shuffles, the same frozen forecasts and every game in each retained pairing. Lower Brier loss is better. A constant .50 costs .250. Intervals on the gain refit all script scores jointly, with separate resampling of the direct games by shuffle.

| Group | Games | Stops | Script BT loss | Gain over .50 [joint 95%] | Best constant per pair in hindsight |
|---|---:|---:|---:|---:|---:|
| All six pairs | 1,152 | 113 | .1822 | +.0678 [.0426, .0886] | .1767 |
| Omit Q1, which always went to zero | 576 | 80 | .2016 | +.0484 [.0296, .0644] | .1977 |
| Omit Phi, which often stalled | 576 | 16 | .1700 | +.0800 [.0459, .1092] | .1644 |
| Omit both, leaving Q4–Q1K | 192 | 8 | .2558 | −.0058 [−.0235, .0014] | .2500 |

The three pairings involving Q1 contributed **64.3% of the total Brier gain** over a coin on half the games. This is an accounting identity, $1-(576\times.04836)/(1152\times.06778)$, with no causal attribution to the mulligan. The opening failure alone cannot explain the operational signal. After removing Q1, the remaining three pairs include two large advantages over Phi. Their combined Brier loss could range from .185 to .261 if every stop could finish either way, holding the forecasts fixed. The gain over .50 can disappear in that stress test.

**A close contest is a poor way to measure forecasting skill against a coin.** Q4–Q1K split 95–97 overall and 95–89 in the 184 finishes. Even giving a forecaster the final win rate $p=95/192$ would yield $p(1-p)=.24997$ for the best single probability. Knowing the deck and initiative makes more ambitious predictions possible. Q4 won 64/96 on White and 31/96 on Red. Using script mirrors alone, with no model identity at all, gave .2245 Brier. Using the two players’ separate role profiles gave .2257. Joint intervals for both gains over a coin include zero. Competent and incompetent players alike can tie. Predictability depends on who enters the contest, and the contest gives no gold standard for the quality of a move.

### Can they find the one target that prevents defeat?

I registered a [paired tactical test](TACTIC.md) after seeing the matches. Consider Red with two life and one Mountain, casting Shock while one of White's two distinct 2/1 creatures attacks. Red has no blockers. We can switch which creature attacks without changing a single menu entry. Only two tap indicators and the combat group change in the rendered observation. A policy that always picks the first creature gets half the answers right and **never** gets both right.

Using deterministic play with the standard decks, we obtained 64 [eligible deals](data/tactic_cases.csv) out of 78, 16 per seat and initiative combination. On each branch XMage played out **each** of the two creatures and two players as targets, paying and then passing, for [512 verified continuations](data/tactic_branches.csv). Killing the attacker let Red survive the turn in 128/128 cases. The other 384 committed choices ended in defeat that turn. A cancellation leaves another opportunity. It fails to identify the attacker on this reply and earns no credit, but implies no loss. The script selected the other player every time. A rule that simply reads the public combat group solved every case.

We froze the answer key before sampling. Each controller saw both branches in random order with a shared sampling seed per deal. We also repeated every position with a cue to **target the attacking creature**, then separately with the correct name supplied. All 1,536 replies parsed. The assisted conditions were interleaved with the ordinary ones. Here are counts of correct individual answers and **pairs with both answers correct**. The upper limit is on the unassisted fraction of pairs correct.

| Controller | Right / 128 | Canceled / 128 | Both / 64 | Upper limit | Both with cue / 64 | Both with name / 64 |
|---|---:|---:|---:|---:|---:|---:|
| Q4 | 44 | 23 | 8 | .310 | 47 | 43 |
| Q1K | 77 | 0 | 14 | .404 | 59 | 57 |
| Phi | 11 | 73 | 0 | .185 | 6 | 14 |
| Q4T | 87 | 0 | 23 | .544 | 64 | 64 |

We required an unassisted lower bound above 50% of pairs and accuracy of at least 75%. The one-sided Hoeffding margin is $\sqrt{\log(4/.05)/(2\times64)}=.185$ for four controllers, separately for each direction. Q4, Q1K and Phi are below the tracking threshold even at the upper limit. Q4T is **inconclusive**. I predicted Q4 would beat Q1K on tracking and got the direction wrong. On the 25 deals with no alternative to passing for either player during resolution and combat across all branches, unassisted pair counts in table order were 6, 2, 0 and 11. This small subset also illustrates how the ordering can change. [Both forms of bounds, seat counts and alternatives](results/tactic.csv) · [All deletions](results/tactic_loo.csv)

**Some controllers responded to the state without doing so reliably.** Q4T picked the first creature twice on 41 deals. On the other 23 it followed the attacker, with zero switches in the opposite direction. Q1K switched 14 times correctly and zero times in reverse. In a post hoc check, conditional on switching between the two creatures, exchangeable responses under swapping branches would give the two directions equal probability. Two-sided exact sign tests with Holm over four controllers give adjusted p below .0004 for both. Q4 had eight switches forward and three in reverse. Phi never switched between creatures. This check assumes independent deals and exchangeable assignment under the null. The tap indicators alone could provide the signal.

**Giving the objective helped.** With the cue alone, Q4T went from 87 to 128 correct and Q1K from 77 to 123. The gains were +32.0 pp [25.8, 37.5] and +35.9 [30.5, 41.4] in 50,000 paired resamples stratified by seat and initiative. Q4 gained 47.7 points [39.8, 56.3] and still canceled 23 times. Phi improved from 11 to 41, then to 66 with the name. Naming the target helped most for Phi. For the others, the tactical cue matched or exceeded the named condition. These controllers sometimes could map a stated objective to the right action even when ordinary play prompts rarely elicited it. This test preselects the spell, changes the prompt and uses constructed play histories. It gives no estimate of how often the situation comes up or of planning ability in general.

[Choices by attacking creature](results/tactic_choices.csv) · [How to read the paired test](TEACH_ME.md#a-positive-control-for-skill) · [Visual comparison](figures/attacker.png)

### Would a win hide a missed finish?

In an actual loss on shuffle 8110, Q4T had already begun casting Shock. White had two life and was a legal target. Q4T chose one of its own permanents. Red lost at decision 1,148. We reproduced that loss, restarted the engine and changed the target at decision 1,075 to White. Pay one mana, pass, let White take its only legal action, a pass. **Red won at 1,078.**

How often do we see this? A [post hoc screen](FINISH.md) covered all 5,120 nonpilot games. We looked for a decision by Red after beginning to cast Shock, Lightning Strike or Viashino Pyromancer, with just the corresponding spell or ability on the stack. Require both players as legal targets and White at or below the damage amount. Count the first qualifying choice, including cancellations. Each game has one Red seat. Counts in the middle columns give **opponent chosen / opportunities**. The last column counts audited losses that took a different first action.

| Red pilot | Games on Red | Pyromancer | Shock or Strike | Total aimed at White | Misses in losses |
|---|---:|---:|---:|---:|---:|
| Q4 | 1,344 | 24/24 | 25/68 | 49/92 | 3 |
| Q4T | 416 | 3/3 | 0/21 | 3/24 | 2 |
| Q1K | 944 | 6/8 | 0/31 | 6/39 | 4 |
| Q1 | 448 | 3/3 | 0/2 | 3/5 | 0 |
| Phi | 944 | 5/8 | 0/29 | 5/37 | 6 |
| Script | 1,024 | 20/20 | 41/41 | 61/61 | 0 |

In [197 model games on 97 distinct shuffles](data/finish_cases.csv), Red picked White 66 times. All 66 ended in wins. Red instead targeted its own permanent 88 times, itself eight times and a White permanent ten times. It canceled 25 times. A cancellation can be followed by another cast. Pyromancer here offers just the two players. The other spells can hit creatures. Q4 was the only model to select the opposing player on any of those **151** first opportunities. The script always aims at the opponent when legal. That rule solves this test and fails every defensive position above.

**Does the same behavior appear in the stronger archive?** We [checked all 16 Red games](data/target_scope.csv) among the 32 re-audited v5 Claude recordings with medium effort, including both play orders. Over all damage menus passing the same filter at **any** life, Haiku chose White 18 times and a White permanent nine times. Sonnet chose White 15 times and a White permanent eight times. No self-targets, hits on friendly permanents or cancellations among these 50 choices. All three first in-range decisions had creature targets available, yet the models aimed at White all three times. On the same script, deck and seat in local calibration, Q4 also chose White three times out of three and Q1K zero times out of seven. The behavior seen locally is avoidable. Four shared shuffles in the archive, different settings, different plays and three in-range decisions cannot tell us how well stronger players judge such a position in general. These are separate recordings from the historical 400.

An apparent finish can still require mana or permit a response. We [replayed all 15 audited losses](data/finish_replays.csv) with a missed first opportunity. We first required the original outcome and decision count, matching the public conditions and ordered choices throughout. All 15 matched. After the change, require a win immediately on resolution with the expected damage, in the same turn, after paying and passing. **Nine** had such a win with no White move except pass. Six failed our additional requirement that the spell remain the only item on the stack.

Would we find the same problem by inspecting only losses? We repeated the strict check on all [108 wins](data/finish_wins.csv) with a different first choice. It proved **41 earlier wins**, below my prediction of more than 54. All 108 controls reproduced. The other 67 stopped during resolution.

**Supplemental replay.** Casting a spell can trigger Monastery Swiftspear's prowess ability. That adds a temporary power and toughness boost to resolve before the damage. In a [second pass](data/finish_triggers.csv) we allowed one pair of passes per verified trigger, with no new targets, spells or combat. Every one of the 73 unresolved positions had one to three such triggers. All six losses and 66 wins then met the other requirements. In the remaining win on 6030, White could do something besides pass. We proved only a win against passing there.

Combining the two checks, **all 15 losses and 107 of 108 wins** had an immediate winning line with White forced to pass. The losses spanned 14 shuffles, the wins 68. In those 107 wins the revised path was shorter by a median of 15 decisions, range 2–418, counting automatic actions. On 8200 Q4 aimed Lightning Strike at a White permanent while White had three life. Targeting White would have ended the game at decision 388. Q4 won at 806 anyway. Neither that win nor a perfect script score on this task establishes that the player recognized the situation.

**Why the headline metric barely notices.** Among the 189 model opportunities with an audited finish, Red aimed at White on **66/189** first tries (35%) yet won **174/189** games (92%). These are favorable positions selected by the screen. Taking every proven finish would add 15 wins across all 4,096 nonpilot model games on Red, just 0.37 pp. In a [hindsight calculation](results/finish_effect.csv) we credited these wins, refit the script ratings and rescored the same six matchups on their 48 common shuffles. Three calibration and four direct outcomes changed. The largest [forecast shift](results/finish_effect_pairs.csv) was 0.79 pp. Brier went from .18222 to .18100, log loss from .55247 to .54962, still five directions correct. Under just the strict rule Brier rose slightly to .18227. The primary Q4–Q1 comparison was unchanged in both versions. This uses the answer key and the positions visited by the original players. All actual records and published scores remain unchanged.

**Did Q4 recognize the lethal threshold?** The 25 hits out of 68 first Shock or Strike opportunities could also reflect an ordinary preference for hitting the player. In a [descriptive comparison](results/reach.csv) I matched each case with Q4 decisions on other shuffles with the same spell, seat, ordered action kinds and indices of the two players. For each of its 1,344 Red games we used the first qualifying spell one to three life above damage and separately the first at least four above. Each case gets equal weight, splitting that weight among its matches. These three columns use the same 64 cases with both kinds of comparison available.

| Opponent's life relative to damage | In range | 1–3 above | 4 or more above |
|---|---:|---:|---:|
| Q4 chose the opposing player | 39.1% (25/64) | 46.3% | 23.6% |

I predicted an increase on crossing into range and observed **−7.2 pp** against nearby positions. The corresponding gap against distant positions, using all 66 with that comparison, was **+14.3 pp**. Dropping each of 296 shuffles from both sides and rematching gave [ranges](results/reach_loo.csv) of −9.6 to −4.9 and +11.7 to +16.6 pp. Those ranges measure single-shuffle influence. They are not confidence intervals. A comparison can serve as many as eight cases. Opponents, turn, card labels and board conditions can differ. The data are compatible with more attention to low life while giving little reason to credit precise threshold recognition.

These are selected positions in games where the actor had already found a spell to cast. They cannot measure missed casts, games never reaching range, or the change in win rate from deploying a new policy. A prompt can make an obvious move easy to name, a controller can miss it, and an eventual win can still be genuine. The distinction matters if we want the score to measure judgment as well as outcomes.

### How much of play can a table imitate?

I gave a [simple control](MENU_ONLY.md) only the **ordered action types** and a bit for a mulligan question. For example, given target, target, cancel, the table knows how often the corresponding model chose each position in [script calibration](data/action_counts.csv). It cannot see the players, cards, color, damage, turn, opponent, history or any outcomes. A legal menu still conveys information about the position. On an unseen menu the table uses a fixed priority rule. We froze the counts from 57,080 replies before the new control games.

**Predicting actions.** Before opening those games we checked the table on [164,780 actual model choices](data/action_counts_test.csv) from the second Q4 script comparison and the six pairings on their common shuffles. Each group had a matching menu type in the training sample on at least 99.5% of calls. On Q4 against the script, predicting the most frequent training index matched **21,390/26,813** decisions (79.8%). Even choosing the best fixed index per menu after seeing this sample matches only 21,477. An independent draw from the learned frequencies matches 72.8% in expectation. After excluding choices with only one option left under the grammar, the mode still matches 77.2% and a uniform legal guess 39.0%. Long games and repeated actions get more weight here. [All comparisons](results/menu_agreement.csv)

In an exploratory subset of [menus with at least two targets](results/menu_multiple_targets.csv), the same prediction matched just **974/2,160** of Q4's script decisions (45.1%). It matched 42.9% on Q4's direct games and **93.9%** for Q1K, where the mode always picked the first target. These can include cards returned after a mulligan. A predictable decision can be correct or disastrous. An unpredictable one can reflect useful distinctions or random variation.

**Imitating scores.** I expected Q4 to beat its table by over 10 pp against the script. On 128 matched shuffles, Q4 scored **225/512 = 43.9%**. Taking four independent table draws per game gave 859 wins and five unresolved games out of 2,048, or **41.9–42.2%**. Even an untrained priority rule that picks the first target scored **232/512 = 45.3%**. These three controllers faced the same script, never each other. Each imitation acts on the legal list that its own play brings about.

Five script opponents got stuck alternating a block and cancel for thousands of decisions. We [verified each history](data/menu_stalls.csv) and left its score blank. Giving all five to the table or all five to the script, Q4's advantage is **1.76–2.00 pp**. Paired t intervals across deals under those two assignments run from −1.67 to +5.19 and −1.43 to +5.43 pp. [Deleting all five affected deals](results/menu_complete_deals.csv) gives +1.88 [−1.54, +5.30]. Letting Q4's own 23 stops also go either way raises the sample upper limit to +6.49. The advantage was larger on Red (+7.7) than White (−4.2 to −3.7). The predicted large overall gain looks implausible here. By design the unresolved games prevent a formal agreement call.

**Replacing both players.** We also ran the four tables against each other on the original 48 common shuffles. For each matchup the models played 192 games and the imitations had 768 scheduled. Three audit continuations stalled *after* the table in B exhausted its 256 choices. The figure uses the already determined operational loss in those three games. Intervals are paired by shuffle with Bonferroni across six comparisons. Gaps everywhere are model score minus imitation score for the first actor, in percentage points.

![Imitations and models agree on each favorite. Against Phi the Q4 gap changes from −12.2 points on White to +20.8 on Red.](figures/menu_match.png)

<details>
<summary>Scores and simultaneous 95% intervals in numbers</summary>

| First actor vs rival | Models | Tables | Gap [simultaneous 95%] | White gap | Red gap |
|---|---:|---:|---:|---:|---:|
| Q4 vs Q1 | .891 | .884 | +0.7 [−5.3, +6.6] | −4.4 | +5.7 |
| Q4 vs Q1K* | .495 | .492 | +0.3 [−8.8, +9.3] | +2.6 | −2.1 |
| Q4 vs Phi | .750 | .707 | +4.3 [−5.1, +13.7] | −12.2 | +20.8 |
| Phi vs Q1 | .661 | .652 | +0.9 [−10.7, +12.5] | −6.8 | +8.6 |
| Phi vs Q1K* | .193 | .301 | −10.8 [−19.5, −2.1] | −18.0 | −3.6 |
| Q1K vs Q1* | .823 | .866 | −4.3 [−10.2, +1.6] | −3.9 | −4.7 |

</details>

\* Each starred comparison is descriptive, with one incomplete audit. Assigning the opposite result moves its gap by 0.13 pp. [All scenarios and stop bounds](results/menu_comparisons.csv) · [All omissions](results/menu_loo.csv)

The tables produced the **same six favorites** and a mean absolute score difference of **3.54 pp**. Only Q4–Q1 satisfied the formal agreement rule. As predicted, at least one gap reached 10 pp. Phi lost on a cap in 36/192 games against Q1K. Comparing only matched finishes reduces the gap there to −2.5 pp, a selected comparison. Against Phi the imitations badly overstated Q4's prospects on White and understated them on Red. Averaging the decks conceals both errors. Similar scores cannot establish similar play.

**Scoring probabilities.** For each pairing I used the table results on *other* shuffles with one virtual draw to predict the model games on the omitted shuffle. Keeping only the 45 shuffles complete on every pairing gave [Brier .17785](results/menu_brier.csv) against .18012 for script BT on those same games, .250 for a coin. The tables also predicted other table games at .18444. Using [all 48 with the three prior forfeits](results/menu_operational.csv), the model-game losses were .17976 and .18222, with log losses .5420 and .5525. The [paired jackknife](results/menu_controls.json) puts the .00246 Brier gain between −.00311 and +.00803. This comparison was devised after seeing the model results. It uses model-specific action frequencies and thousands of simulated games. It shows how much apparent discrimination can be reproduced without reading the board explicitly. It cannot establish a better forecasting method on future opponents or tell us what information each model used.

### Would the same imitation preserve a strong policy?

If the script were too weak to tell when a player lost important decision rules, the Q4 comparison would tell us little. I ran a [positive control](POSITIVE.md) with **Raid**, the winner of the heuristic tournament, on the same schedule. The question is whether the script can detect a difference for one known policy. Raid explicitly compares creatures, combat, spells and life totals. We froze [15,302 choices](data/raid_counts.csv) from its 256 training games without using any scores.

| Test against the script | Q4 | Raid |
|---|---:|---:|
| Predict the most frequent index on actual decisions | 79.8% | 80.4% |
| Expected agreement if sampling on those decisions | 72.8% | 73.2% |
| Actual controller, wins / 512 | 225 (43.9%) | 403 (78.7%) |
| Sampled imitation, wins / 2,048 scheduled | 859 and 5 unresolved | 632 and 3 unresolved |
| Imitation score range | 41.94–42.19% | 30.86–31.01% |
| Original advantage | 1.76–2.00 pp | **47.71–47.85 pp** |

**The action predictions looked similar. Their value in play was very different.** The action measures give each question one vote in the positions reached by the original. In games the tables sample, then encounter the consequences of their own previous choices. Each repetition starts over. The percentages in the top row describe guessing the most frequent action, a different procedure from sampling. The second row refers to the procedure actually used to play.

The three [new stalls](data/raid_test_stalls.csv) were all block/cancel loops by the script. Neither Raid nor its table hit a limit. Under all eight assignments the approximate 95% intervals for the score gap lie between **42.8 and 52.7 pp**. The lower limits all clear the prespecified ten points. The estimates range from 47.3 to 48.3 after any one deletion. Both decks show a large loss, 47.2–47.5 on White and 48.2 on Red. The gap exceeds Q4's by 45.7–46.1 points on the same shuffles. Dropping every shuffle with an unknown result for either imitation gives +46.1 [40.2, 52.1] on 120 complete deals. This last cross-controller comparison is descriptive. [Primary decision](results/raid_summary.json) · [Paired contrasts and intervals](results/raid_comparisons.csv) · [All omissions](results/raid_omissions.csv)

Does this depend on which questions each controller encountered? I also [standardized both samples](results/raid_agreement.csv) to the same distribution of 88 common menu types, weighting the two controllers equally. This retains 30,853/30,899 Raid and 26,784/26,813 Q4 choices. The agreement of the most frequent answer rises to 82.3% for Raid and falls to 78.1% for Q4. Sampling gives 76.1% and 70.8%. On lists with at least two targets, standardized modal agreement is 50.6% and 45.3%. Raid's decisions remain at least as predictable by this measure.

The script clearly registers the cost of changing Raid's policy. Similarity between Q4 and its imitation therefore matters. There are still several explanations for the gap between the two results. The table loses the controller's memory and timing, ignores card identities, and samples afresh on every call. A small error in choosing which spell to cast can change the rest of a game. Win rates alone cannot say which capability was lost, or how much strategy the original model used.

### How much of the missing skill was timing?

When the options are **cast or pass**, Raid sometimes wants to wait. Its imitation cannot tell which turn it is. In a [follow-up](TIMING.md), the table received one more public fact when casting was legal. Was it the player's own main phase with an empty stack? It still saw no card identities. I also played the most frequent training response to every menu, the **mode**, to check whether sampling fresh actions was itself the problem.

We selected this check after seeing the first comparison. We froze the timing rule before extracting the new counts. We verified the old Raid data by replaying all 768 games and recovered Q4's counts from recordings. Only the 256 training games per actor supplied frequencies. The new arms added 6,144 engine games on the same 128 test shuffles. This tests the two changes on those deals. It leaves performance on fresh shuffles and opponents open.

![A timing flag increases Raid imitation score from about 31% to 44% when sampling and from 10% to 51% using the mode. Without timing, the Q4 mode copies 80% of answers but wins only 10% of games.](figures/timing.png)

**The same menu had different meanings.** On [held-out cast-or-pass decisions](results/timing_cast.csv), Raid chose cast on 1,248/1,959 (63.7%) with the timing flag on, and 997/6,124 (16.3%) otherwise. The two rates for Q4 were 84.2% and 90.3%. The split had training support for [16,049 of 16,057 Raid decisions and 9,891 of 9,920 Q4 decisions](results/timing_agreement.csv) offering any cast. Across all decisions, timing raised expected agreement of the sampled imitation from 73.2% to 78.0% for Raid and from 72.8% to 73.1% for Q4.

**The main prediction held.** Giving timing to the sampled Raid imitation raised wins from 632 to 907 in 2,048 scheduled games per arm, each with three unresolved. That is **+13.28 to +13.57 pp** under all completions, with a paired 95% t interval covering 10.57 to 16.28 pp. This exceeds our five-point threshold. The bootstrap gave [10.64, 16.26]. All [single omissions](results/timing_loo.csv) gave +12.94 to +13.88. On 122 complete shuffles the change was +13.83 [11.12, 16.54]. White gained 14.75–15.23 and Red 11.82–11.91. The sampled Q4 imitation changed by −0.59 to −0.29 pp [−2.49, 1.62]. [Primary decision](results/timing_primary.json) · [Paired contrasts](results/timing_changes.csv)

**Taking the most likely action made both untimed imitations worse.** Raid's modal imitation scored 51/512 without the flag and 260/512 with it. On the cast-or-pass menu the untimed mode always passed. The timing split changed the preferred action in the player's main phase. The corresponding Q4 imitation scored 49/512 and 69/512. Without timing, predicting the mode copied 79.8% of Q4's original answers but forfeited 335 games to the limit when actually played. With timing it forfeited 311. Treating those losses as unknown would allow the observed +3.91 pp change to range from −61.52 to +64.65 pp. Raid's modal gain of 40.82 pp would still reach at least 28.12 if all 65 of its untimed forfeits became wins.

| Imitation | Wins / scheduled | Unresolved | Limit losses | Cast choices per uncapped finish |
|---|---:|---:|---:|---:|
| Raid, sample | 632 / 2,048 | 3 | 0 | 8.30 |
| Raid, sample with timing | 907 / 2,048 | 3 | 0 | 9.48 |
| Raid, mode | 51 / 512 | 0 | 65 | 3.90 |
| Raid, mode with timing | 260 / 512 | 0 | 0 | 10.49 |
| Q4, sample | 859 / 2,048 | 5 | 0 | 17.19 |
| Q4, sample with timing | 852 / 2,048 | 1 | 0 | 17.26 |
| Q4, mode | 49 / 512 | 0 | 335 | 7.74 |
| Q4, mode with timing | 69 / 512 | 0 | 311 | 7.99 |

[Cast counts](results/timing_scores.csv) include starting a cast and then canceling it. The per-game column conditions on a finish without a prior limit. That is a highly selected set for the Q4 modes. The sampled rows use four draws per deal and role, the modes one. The [four new unresolved histories](data/timing_games_stalls.csv) were script block/cancel loops. Earlier unresolved games in this table already appeared in the original imitation comparisons.

**One limit, two failure modes.** In an exploratory [replay of all 711 capped games](data/timing_stops.csv), every retained field matched the original game. We counted consecutive cast/cancel pairs for the same card on one turn among the imitation's first 256 charged decisions. [All 646 capped Q4 imitations](results/timing_stops.csv) had a run of at least **100 pairs**. Both modes had a median run of 125, consuming 250 of the 256 decisions. The median last charged choice occurred on turn five. By contrast, in the 65 capped Raid imitations the player never canceled. It passed 201–238 times, with a median of 229, and reached turn 23 or later before running out. The Q4 pattern here belongs to a deterministic imitation. It is far more extreme than the [loops measured in the original players](#what-happened-on-all-six-unseen-pairings).

A small amount of information about the public position helped recover part of Raid's performance. Even the best of these four imitations won 50.8% against Raid's 78.7% on this schedule. The comparison cannot attribute the rest to a particular skill. It does show why treating the fraction of actions copied as a measure of strategic similarity can mislead.

### Do the imitations recognize the same hard deals?

**Often, but the odds are quite different.** In a [separate test](DEAL_MATCH.md) we could compare repeated plays of the exact same matchup. Fix Q4 against Q1K or Phi, its physical seat, deck, initiative and shuffle. We already had two model games for each of 640 such combinations. We played eight new games on each, replacing both models with their tables. This design was fixed before playing the imitations, after the model results were known.

Q4 scored 811/1,280 against the two peers. Its imitation scored 2,878/5,120 against theirs. The **7.15 pp** gap [4.22, 10.08] averages −5.59 on White and +19.88 on Red. Against Phi in A, the gap on Red again exceeded the gap on White, by 33.3 pp [23.6, 43.0]. This is a difference between pairs of controllers. Either or both could contribute.

Even two independent plays by exactly the same controllers can disagree. On these fixtures the [observed disagreement rates](results/deal_match.csv) were 27.34% between model plays, 29.12% between imitation plays and 32.79% across the two systems. If draws within each fixture are independent with stable win probabilities $p,q$, **subtracting the average of the first two rates from the third estimates the mean of $(p-q)^2$**. The [worked example](TEACH_ME.md#remove-ordinary-disagreement-before-comparing-probabilities) explains why.

The naive difference of sample win rates squared gave .13218. Correcting for sampling gave **.04562** [paired 95% t interval .02431, .06693 over 40 shuffles]. That is **21.4 pp root mean square** [15.6, 25.9], clearing the predeclared ten-point threshold. A whole-shuffle bootstrap gave [.02545, .06638] on the squared scale. [Omitting each shuffle](results/deal_omissions.csv) gave .04101–.04882. Excluding all six shuffles with technical retries gave .04796.

An [exploratory decomposition](results/deal_components.csv) asks how much would remain if we could correct the average odds separately for each rival, seat, deck and play order. Products of score differences on *different* shuffles estimate the squared average gap in each group. Those 16 groups account for .02664 (58%) of the .04562. The remaining .01898 [jackknife .00228, .03568] varies with the shuffle within groups. Both systems still tend to find the same draws favorable, with covariance .05993 versus within-group variances .07482 and .06402.

| Information used to predict model games | Brier ↓ | Log loss ↓ |
|---|---:|---:|
| Frozen script ratings | .21905 | .6295 |
| Frozen rematch probabilities | .21528 | .6201 |
| Imitations on the other 39 shuffles, same rival, seat and role | .24018 | .6771 |
| Imitations on this shuffle, seat and role, both rivals pooled | .21492 | .6294 |
| Imitations on this exact fixture | **.19392** | **.5812** |

Each simulation estimate adds half a win and half a loss. [Matching the deal](results/deal_losses.csv) improved Brier loss by .04626 [paired jackknife .02581, .06671] over using other shuffles. Keeping the rival distinction on that deal gained .02099 [.01106, .03093]. The advantage over rematch was uncertain at .02136 [−.00180, .04451]. Here the evaluator knows the exact shuffle. The tables never see it. A better forecast conditional on the cards dealt is compatible with a good scalar forecast averaged over future deals.

**The limit rules matter.** Model games included 145 forfeits and table games seven. All [three stalled audits](data/matched_stalls.csv) followed a table forfeit. We know the operational scores for every shuffle. The 514 combinations where no play hit a limit gave .02811, a selected sample. Letting every forfeit take either outcome gives [sample bounds](results/deal_checks.json) of −.01200 to .06906 on the corrected statistic. Uncapped agreement remains open.

### How much could a better rating have saved?

Here is the strongest reason to be cautious about interpreting that last result as a problem for ratings. Suppose someone told us the **true** long-run chance of a Q4 win against each of the two rivals on this schedule. How much lower could the Brier loss have been? With two model plays per fixture we can [estimate the expected loss](results/deal_risks.csv) for each level of information, even though we never learn the true probabilities.

| Information in the ideal forecast | Estimated Brier loss | Extra gain from this information [approx. 95%] |
|---|---:|---:|
| One probability for Q4 on the whole schedule | .23237 | |
| Separate probability for each rival | .21553 | .01684 [.00976, .02392] |
| Also distinguish seat, deck and play order | .21154 | .00399 [−.00568, .01366] |
| Also distinguish the exact shuffle | .13672 | .07482 [.05407, .09557] |

These are retrospective estimates of what information is worth under stable, independent draws. For the final row, half the repeat disagreement estimates the loss even with perfect fixture probabilities. For earlier rows, compare independent shuffles within the specified group. The [tutorial](TEACH_ME.md#which-part-of-a-miss-was-predictable) shows the arithmetic. Intervals use the [whole-shuffle jackknife](results/deal_risks_loo.csv) and can be unreliable near zero.

Thus the script forecast's .21905 comprises about .13672 from ordinary repeat variation, .07482 from differences among shuffles, .00399 from pooling roles and seats, and just **.00352** [−.00008, .00712] from error in the two balanced matchup probabilities. Omitting the six shuffles with technical retries gives .00322 for the last term. The frozen rematch estimate gives −.00025, possible from sampling noise even though the true excess cannot be negative. These data allow useful accuracy for predicting the two averages. They also allow errors worth fixing. A better scalar alone cannot capture the much larger variation among deals.

### More shared opponents or direct games?

In the [preplanned acquisition comparison](ALLOCATION.md) we had 20 blocks to fit each target in isolation and 28 common blocks to score it. Two players each facing the script for 20 blocks cost 160 model seat-games. At the same cost, each can face the script for four blocks and the two other models for four blocks each, because each model pairing consumes two seats. A third option is to play the desired pair directly for 20 blocks and forecast a rematch. All table entries average over six targets. Costs count seats in the fit for one target, including both sides. The same physical games serve multiple hypothetical jobs.

| Information bought | Seat-games | Mean calls | Brier | Log loss | Mean absolute balanced error |
|---|---:|---:|---:|---:|---:|
| Script | 160 | 8,991 | .17841 | .54069 | 4.3 pp |
| Script and two peers | 160 | 9,666 | .18562 | .55636 | 8.0 pp |
| Same pool at full coverage | 800 | 48,331 | .17956 | .54215 | 5.2 pp |
| Direct rematch | 160 | 9,835 | .17805 | .53692 | 4.7 pp |

The prediction of improvement from the larger pool failed by point estimate. At equal cost its Brier *loss* rose by .0072 [fixed .0013, .0128], with [−.0039, .0221] after refitting. At five times the seat count, the increase was .0012 [joint −.0125, .0091]. Direct play gained just .00036 Brier [joint −.0103, .0146] over the script on this split. The shorter script sample looking better here than in the full panel is not a learning curve. Both the fit and the scoring shuffles differ. [Costs and uncertainty](results/allocation.csv) · [Predictions per schedule](results/allocation_edges.csv)

### Order, cycles and stopped games

The [point majority order](results/local_payoffs.csv) was script, Q1K, Q4, Phi, Q1. Eight of ten directions clear simultaneous t intervals, six clear the bounded check. Q4 and Q1K are close. The script score favors Q4 by 7.0 pp. Q1K won their meeting 97–95. On the common 48 blocks **both scored .712** against their three model peers on average. Including the script as a fourth rival puts Q4 slightly ahead, .651 to .633. A winner cannot be read reliably from this small difference. [Rankings](results/local_rankings.csv)

No observed majority triangle, longer majority cycle or role-specific four-edge cycle appeared. Across [all cycle lengths](results/cycle_strength.csv) the largest weakest link in the balanced graph is .469. Its simultaneous upper limit is .567 under t intervals and .718 with bounded limits. The corresponding role-specific point values are .313 and .292. In [best-case fits](results/ordering.csv) the full table needs a maximum change of 0 pp for a majority order, 2.9 pp for strong stochastic transitivity and 4.0 pp for BT. For BT the simultaneous t region admits 0–13.9 pp, the conservative region 0–24.7 pp. A table can have a good scalar representation with hindsight while a particular prediction method trained on just four spokes misses by much more.

When Phi faced Q4, 33/192 games stopped, including 22 Phi forfeits. Q4 won 122/159 finishes, .767 compared with .750 overall. Against Q1, Phi's own .661 rises to .749 among finishes. Against Q1K, 39/192 stopped and 36 were Phi's. These are selected subsets. Allowing every stop anywhere in the table either winner gives a best possible BT error of 2.9 pp over those completions. A single fit covering **every** completion needs 10.2 pp. Once sampling uncertainty enters, even exact BT remains possible in this [conservative analysis](results/completion_bounds.json).

### What would it cost to follow the script ranking?

The averages above give each controller a slightly different opponent pool. For a direct choice between two controllers, hold the deployment rival fixed. In a [post hoc comparison](results/local_common_rivals.csv) we took all six such choices and both remaining model rivals per choice. Compare the script favorite's score with the other controller's on the same 48 shuffles. This asks whether following a ranking helps against a **third** player.

The favorite did better on **11 of 12** comparisons. Nine gaps were positive under simultaneous 95% block t intervals and seven under the [bounded check](REMATCH.md#bounded-scores), each using Bonferroni across 12. Every individual seed deletion preserved all 12 point directions. Against Q1, Q4 led Q1K by 13/192. Against Phi it trailed by 11/192. That gives a worst observed cost of 5.7 pp for following the script, over all six choices and **any mix** of the two other rivals. A mixture's gap is a weighted average, so the largest possible loss occurs at one of the endpoints. The upper confidence limits on this worst cost are still 16.8 pp by t and 22.6 pp by bounded inference.

This is evidence for coarse selection under the measured schedule. The only negative gap compares Q4 in A with Q1K in B against Phi. Letting all their stopped games finish either way gives a sample gap anywhere from −18.75 to +18.75 pp. We [planned a seat-balanced retest](RIVAL.md) of this apparent reversal.

### Why did every first seat fall short?

All six first-seat errors were negative on the first 32 blocks and again on the final 16. The common 48-block mean was −7.02 pp [fixed −10.06, −4.07] and [joint −11.64, −2.45]. This is a post hoc contrast on related edges. The actor in A was the intuitive favorite in every case and the fitted favorite in five. There is no independent six-coin probability calculation here.

To distinguish a physical-seat problem from overconfidence I [froze two alternative forecasts](results/seat_forecasts.json) after this discovery. Adding −.450 to the logit of whoever plays in seat A predicts that Q4 would do 17.5 pp better in B on average against Q1K and Phi. Multiplying predicted logits by .736 instead reduces extreme probabilities and predicts no effect of seat. Neither explanation is identified by a single physical orientation without structural assumptions. The [new comparison](ORIENTATION.md) holds Q4's deck and initiative fixed when reversing the controllers.

**First swaps.** We played Q4 against each peer on 40 fresh shuffles in both seats, keeping the same four deck and initiative assignments relative to Q4. Thus there are 640 games but only 40 independent shuffle blocks. The forward games double as the unchanged baselines for the controller experiment in section 7. This is a test on new shuffles against familiar rivals.

| Q4 against | Wins in A / 160 | Wins in B / 160 | A minus B [paired t 95%] | Input stops in A games / B games |
|---|---:|---:|---:|---:|
| Q1K | 73 | 92 | −11.88 pp [−21.28, −2.47] | 13 / 5 |
| Phi | 114 | 119 | −3.13 pp [−11.06, 4.81] | 27 / 31 |

The predeclared average was **−7.50 pp** [−14.20, −0.80], p = .0292, paired bootstrap [−14.06, −1.25]. The interval excludes zero yet the estimate is smaller than our threshold of 10 points. Neither a major seat effect nor agreement within tolerance is established. The gap was 10.01 points smaller than predicted [3.31, 16.71]. Every [individual deletion](results/seat_loo.csv) left a gap between −8.65 and −6.09 points. Dropping all four shuffles with technical replays gives −6.25 [−13.29, +0.79]. Assigning every stop either winner permits −16.25 to +7.50. Stops in this table include either player.

The old smoothed head-to-head rates, applied symmetrically, scored .22429 Brier and .63987 log loss. The flattened predictions scored .22487 and .64115, the seat correction .22930 and .65797, and original script estimates .22969 and .65507. The rematch advantage over the seat model was .00501 Brier [−.00210, .01212], as predicted in direction but imprecise. These are fixed forecasts. We ran the A games before the B games. Swapping seats also exchanged the pilot and rival responsibilities. [Full results](results/seat_results.json)

**Replicating the swap.** We played the same shuffles again with fresh model draws, this time B before A. Q4 won 71 games in A and 86 in B against Q1K (−9.38 pp). Against Phi it won 131 and 125 (+3.75 pp). Each count is out of 160. The average gap on this repeat was **−2.81 pp** [bootstrap −8.75, +2.82], smaller than the first −7.50. Averaging both passes gives −5.16 [−9.84, −0.78]. Q4's score averaged across both seats rose by 2.34 points [−1.56, +6.09] on the second pass. These are repeated draws on the same **40** shuffles. They do not change the primary decision.

How often would a game change winner anyway? Comparing repeat games with the **same** assignments gives **27.34%** disagreement. Across opposite physical seats with the same deck and initiative it is **29.22%**. Switching the shuffle too raises it to 42.76%. The excess associated with the seat swap is 1.88 pp [−1.41, +5.31]. With independent and stable draws conditional on a deal, this excess estimates the mean squared change in win probability from exchanging seats. It is also exactly the [paired product of differences](SEATS.md) in this binary sample, .01875. We cannot separate this small excess from ordinary game variation with confidence. [Paired results and every deletion range](results/seat_repeats.csv)

### Does a player target itself because of its seat?

**Lead from the first swaps.** As Red against Q4, Q1K targeted itself 96 times and its opponent 29 times when in A. In B it targeted itself zero times and its opponent 123 times. Both counts cover 80 games. A game can yield several selections. A Red pilot's choice can send a damage spell or ability to either player. The player targets often appear together with `player_a` first. This confounds who the player is called with the action index, the order and the state reached.

**The behavior repeated.** Across two Red roles per shuffle, the share of games where Q1K chose itself at least once was 77.5 points higher in A on the first draw [67.5, 86.3]. The second draw gave **+72.5 points** [60.0, 83.8], well above the 20 points predicted in the [diagnostic](SEAT_NAMES.md). Q4 showed a much smaller difference of +8.75 points [3.75, 15.0] on each draw. These paired bootstrap intervals condition on the 40-shuffle design. The first draw motivated the question. [Game and choice counts](results/seat_targets.csv)

| Red pilot | Draw | Games targeting self in A / 80 | In B / 80 | Individual self-targets A / B | Wins as Red A / B |
|---|---:|---:|---:|---:|---:|
| Q1K | 1 | 62 | 0 | 96 / 0 | 25 / 36 |
| Q1K | 2 | 60 | 2 | 104 / 2 | 29 / 39 |
| Q4 | 1 | 7 | 0 | 7 / 0 | 29 / 37 |
| Q4 | 2 | 7 | 0 | 10 / 0 | 30 / 35 |

Both Red pilots won more often from B. Each also faced a different White **seat** when moving to B. We cannot read the effect of one changed action from these win totals.

**Did Q1K actually lose life?** Yes. The 320 Red games contained [499 choices targeting a player](data/damage.csv), all offering both. We required one matching spell or ability, an unchanged stack, turn and life totals through any mana payment and two passes, then an empty stack, the exact damage and no life change for the other player. On 12040 in A, Red drawing first, decision 72 sent Viashino Pyromancer's two damage to Q1K. Its life went from 20 to 18 and Q4 stayed at 19.

That [check](results/damage.csv) confirmed **190 of 202** self-targets, costing **398 life in 117 games**. There were 111 Pyromancer hits, 61 Shocks and 18 Lightning Strikes. Three ended the game immediately in defeat, at one or two life before the hit, on 12007, 12030 and 12036. All three were in the second A pass. The other 12 choices failed at least one check. We leave them unattributed. We also confirmed 283 of the 297 hits aimed at Q4.

**Could one choice change the winner?** Among audited finishes there were 174 confirmed self-hits in 106 games, of which 74 were losses. For each hit we [restarted XMage](REDIRECT.md), changed that single target to the opposing player and sent the other recorded actions at the same indices. We checked the ordered choices, cards and public conditions, including the expected differences in both life totals. Each game also needed an unmodified replay matching the winner and length.

| Pass | Controls matched / 106 | Changes yielding a result / 174 | Same winner | Loss to win | Games with a flip | Unresolved changes |
|---|---:|---:|---:|---:|---:|---:|
| [Original comparison](results/redirect.json) | 93 | 95 | 90 | 5 | 3 | 79 |
| [Ignore verified temporary IDs in allocation labels](results/redirect_normalized.json) | 106 | 101 | 94 | 7 | 4 | 73 |

I had compared raw allocation labels, which can embed temporary object IDs. All [13 failed controls](data/redirect_labels.csv) stopped on those menus. I kept the first results and reran **every** game and change, normalizing only verified public references and retaining order, amounts, card characteristics and ownership. All 188 previously completed controls and changed games reproduced exactly. No flip went the other way. Of the 73 unresolved changes, 72 used up all recorded moves in games that had originally been losses. One encountered a different observation. Restricting attention to completed replays would select heavily by outcome.

All seven wins came later. On **12027**, Q1K as Red on the play aimed three Pyromancer triggers at itself. Changing **any one** of decisions 49, 103 or 300 in a separate replay turned its loss at 474 into a win at 443. On **12030**, even redirecting a turn-one Shock at decision 9 changed the winner in the second check. These are demonstrations on four selected histories, all in seat A on the first draw. A live model would see changed life totals and could make different later choices. The replays cannot estimate the win rate of a repaired policy. [Every changed decision](data/redirect_normalized.csv)

**Test on fixed observations.** Before inspecting any repeated games, I [locked a probe](SEAT_NAMES.md) on earlier Q1K games against the script and Q4. Among 224 Red games there were 217 audited finishes. In 147 we found a menu whose only choices were the two players. I verified the same-turn Viashino Pyromancer cast and the ability to deal two damage. I chose the first eligible position per game, then one per shuffle, preferring Red on the play. On the [87 selected positions](data/name_cases.csv) Q1K had chosen itself 41/55 times in A and 0/32 in B. The two samples differ in both opponent and shuffle.

**It was easy to mistake the order effect for a name preference.** We independently varied the actor's name (A or B), its own action number (0 or 1), and its own displayed line (first or second). We exchanged names throughout both messages and held the example answer at zero. Within each position we used a common sampling seed for all conditions and both models. All 1,392 replies were valid.

Q1K chose itself **57/87** times when it was A, index zero, first line. Hold its name and index fixed, put its line second, and it chose itself **0/87** times. Keep the index and the first line, rename it B, and self-targeting rose to **81/87**. On the ordinary B menu, index one and second line, it was 0/87. Changing the line also changes the order of grammar alternatives. Some experimental menus have unsorted indices.

![Numbers of self-targets in all eight paired conditions and contrasts for name, index and line order](figures/player_targets.png)

Averaged over the other two factors, the [paired changes](results/name_effects.csv) for Q1K were

* **First line minus second** +55.7 pp [50.9, 60.6]. There were 202 self-targets in 348 first-line replies and eight in 348 second-line replies.
* **Index zero minus one** +23.6 pp [20.1, 27.0].
* **Name A minus B** −25.3 pp [−28.7, −21.8], opposite the predicted positive effect. The estimate was −15.9 on the script positions and −41.4 on the Q4 positions.

These are averages over the crossed conditions. The effect of changing the index with A first was 53/87, much larger than the average. All three Q1K magnitudes cleared the 20-point criterion and the six-test Holm rule (adjusted p < 10⁻¹⁹). The intervals above come from resampling whole shuffles within each source. A much wider simultaneous Hoeffding interval still puts line order above zero [+20.3, +91.2], while the other two span zero. [Deleting any one position](results/name_loo.csv) left the first-line effect between +55.2 and +56.4 points.

Q4 selected itself in just **6/696** replies under the same conditions. None of its averaged effects exceeded two points or cleared the adjusted test. The positions were reached by Q1K, so this comparison measures the models' answers to a shared set of questions. The real games tie these three factors together. Holding the board fixed reveals an effect of presentation on choices. No probe answer changed a game. [All cells](results/name_cells.csv) · [Q1K replies](data/name_Q1K.csv) · [Q4 replies](data/name_Q4.csv)

### Would the script have picked the right player against Phi?

The script favored Q4 over Q1K by seven points against itself. It implied a **+4.59 pp** advantage for Q4 against Phi. The first tournament instead gave −5.73 pp. This was the only adverse comparison of twelve and it put Q4 in A but Q1K in B. The [retest](RIVAL.md) used the first 32 new shuffles in both seats for all three pairs, including only the first pass for each. We added 256 games and reused 512 already scheduled, with no extra independent shuffles from the reuse.

| Pair | First named in A / 128 | First named in B / 128 | Balanced score | Stops / 256 |
|---|---:|---:|---:|---:|
| Q4–Q1K | 57 | 71 | .500 | 14 |
| Q4–Phi | 88 | 95 | .715 | 49 |
| Q1K–Phi | 94 | 98 | .750 | 40 |

The script favorite trailed by 6 wins in A and 3 in B. That is **−3.52 pp** [paired t −10.95, +3.92], p = .343, bootstrap [−10.55, +3.52]. The direction repeated. Neither an important cost nor safety within 5 pp is established. Every [single deletion](results/rival_loo.csv) left a deficit, 1.61–5.24 pp, and removing the one shuffle with a technical replay against Phi gives −3.63. The original unmatched seat comparison gives −7.81 here, reversing both seats gives +.78. Stops exceed 10% on both comparisons against Phi. Even the sample gap could range from −16.41 to +18.36 pp if they could go either way, or up to +18.75 allowing the technical replacement to change as well.

**Two references, opposite forecasts, exact tie.** The original head-to-head rate smoothed to .495 for Q4 against Q1K. The script implied .571. Using the old Phi results alone implied .418. Neither indirect route was especially close to the fresh 128–128 result. The [frozen rematch forecast](results/rival_forecasts.json) scored .2500 Brier and .6932 log loss, versus .2550 and .7033 via the script, .2567 and .7067 via Phi. Its Brier gains were .0050 [−.0037, +.0137] and .0067 [−.0021, +.0155] by paired t. The direction agreed with the forecast, with neither advantage clearly resolved.

If we estimate both players’ odds against Phi from the **new** shuffles, the same BT calculation implies .455 for Q4 over Q1K. The resulting discrepancy is +4.45 pp [joint bootstrap −6.37, +14.58]. This last check refits on shared shuffles. It tests consistency of the three edges within a sample. These are rematches of known pairs. [Results](results/rival.json)

### What changes when only the interface changes?

**What were the two Qwen models responding to?** For each of 64 shuffles we took the same single opening decision for both models. Each model saw six versions of the question. Within a hand we shared the sampling seed. A fresh answer could never affect a game. Each entry below counts mulligans out of 64. The first column of answers for each model puts “no” on line one, index zero. On the keep question a “no” means mulligan.

| Opening question | Q1 no first | Q1 yes first | Q4 no first | Q4 yes first |
|---|---:|---:|---:|---:|
| Mulligan down to 6 cards? Original labels | 64 | 64 | 0 | 53 |
| Same question, both actions explicit | 64 | 63 | 0 | 53 |
| Keep this 7-card hand? Both explicit | 0 | 0 | 24 | 0 |

Q1 chose “yes” in **383/384** replies, including the questions where “yes” now meant keep. On the four explicit conditions its mulligan rate changed by +99.2 pp [81.7, 100] for the mulligan question minus the keep question, averaged over orders. The change for mulligan second minus first was +0.8 pp [−37.6, 39.0]. These are simultaneous bounded-mean intervals across both contrasts and models, using **64** hands as the independent units. The [paired bootstrap intervals](results/keep_effects.csv) are much narrower. The experiment changes wording as well as semantic polarity. We cannot isolate the reason for the affirmation.

I predicted Q4 would mostly reject the question. Instead its question effect was +22.7 pp [−17.0, 57.7], and its **position effect was −60.2 pp** [−85.0, −23.2]. The question effect went in the opposite direction to the prediction. The effect of position was larger in magnitude. In the original wording, switching which answer came first changed 53 hands from keep to mulligan. In this test line order and index changed together. A constant opening policy on the usual interface is compatible with dramatic sensitivity to its presentation. [Design](KEEP.md) · [Counts](results/keep_counts.csv)

**Line, index or example?** The system message includes a sample answer with action number zero. On 64 new initial hands from Q4–Q1, I crossed that example number with the index and the displayed line for “yes”. I held each hand, question, labels and sampling seed fixed. Here “yes” means mulligan. The numbers count hands out of 64, including eventual stops. We allowed unsorted indices and kept both choices legal. [Retest](KEEP.md) · [512 replies](data/keep_order.csv)

| Example number | Index of “yes” | Mulligans when “yes” first | Mulligans when “yes” second |
|---:|---:|---:|---:|
| 0 | 0 | 53 | 21 |
| 0 | 1 | 11 | 0 |
| 1 | 0 | 8 | 1 |
| 1 | 1 | 64 | 14 |

With example zero, the combined line and index swap reproduced the original 53/64 difference, **+82.8 pp** [52.3, 96.9]. The largest separate contrast was whether the “yes” index **matched the example**, 152/256 versus 20/256, +51.6 pp [13.4, 79.4]. I had expected a smaller effect than line order. Putting “yes” on the first line gave +39.1 pp [−0.2, 70.5]. Giving it index zero instead of one gave −2.3 pp [−40.4, 36.2]. Only the combined and matching contrasts passed the four-test bounded rule. In the [paired bootstrap](results/keep_order_effects.csv) the line effect was much more precise [33.2, 44.9].

The same controller can go from **0 to 64 mulligans** with index one fixed, by changing the example and the line. Line order also sets the order of grammar alternatives. These are effects of how we ask for an action on these hands. We have no measure here of how many games a different example would win.

**When the opponent stalls.** Two calibration cells needed a technical replay. Q1 on 5049 as Red/draw reached a 10,905-token question that exceeded one server slot. I switched to a shared context allocation, tested that question and resumed. On 5058 as Red/play, Q1K made 44 successful calls. Then the script repeatedly chose Youthful Knight as a blocker, reached a menu offering **only cancel**, canceled and tried again. I stopped that JVM on turn 17. Its [record](data/prefix_audits.csv) has 33,245 complete actions, including 16,404 consecutive block/cancel pairs, and a final snapshot with an incomplete script transcript. No model request was pending.

A [bounded replay](script_loop.py) in two fresh JVMs matched the digest of the first 437 ordered menus, sides and steps. The unchanged script repeated the pair for all 64 requested iterations. Passing at the blocker menu either immediately or after those iterations returned control to the other seat. This establishes non-progress under these menus and this policy. The [bridge](../../environments/xmage_poc/bridge/src/main/java/lab/xmage/Channel.java) checks whether any combat group permits the blocker, then issues a separate target query. The replay does not isolate which layer is responsible for the absence of a target or predict the eventual winner. A model-only limit cannot protect a game in a script loop. Check progress across **all** actions and report an infrastructure failure. Any new fallback is a new version of the opponent.

We kept the first valid result per cell and both failed prefixes. The technical replays gave Q1 a win and Q1K a loss. [Assigning either outcome](results/local_retry_sensitivity.csv) to each moves the primary scalar forecast only between .9366 and .9409 and the held-out script gain between 32.0 and 33.6 pp. Omitting both entire blocks gives .9433 and 34.2 pp. This controls the leverage of the two individual replacements. A change to server scheduling could also affect many other sampled decisions.

**A single question can also overflow the context.** In [459,014 successful game calls](data/menu_load.csv), including interrupted attempts, only 1,903 (0.41%) showed a damage allocation. Yet these account for [all 11 successful requests of at least 8,192 input tokens](data/menu_tail.csv). We also found [eight server size errors](data/context_limits.csv), separate from the 404 cumulative input stops. All eight interrupted allocation questions reproduced the logged token demands exactly. The other nine pending questions on interrupted attempts contained no allocation. Server messages lack a game ID. We checked the entire set of counts by actor and phase with the pinned offline tokenizer, including a successful earlier question in each game.

The [bridge](../../environments/xmage_poc/bridge/src/main/java/lab/xmage/Channel.java#L324) enumerates legal splits, up to 4,096, and the [renderer](../../environments/xmage_poc/xmage_poc/render.py#L275) shows the recipient descriptions and values on every line. On 12016, decision 771, there were 330 options and 109,449 characters of actions. The request required **62,388 tokens for a 16,384-token context**. In an offline [size check](data/allocation_sizes.csv) we listed the ordered columns once and kept each index and tuple of amounts. Expanding the shorter notation reproduced every character of the original list. That request fell to **10,710** tokens. The eight went from 230,651 to 53,772 tokens in total and would each have fit its original slot with room for 96 reply tokens. This is a text-size result only. A different grammar and prompt might lead to different moves. No player received the new notation.

**A failure behind the score.** Q4 spent 3,304 of its 13,553 replies on adjacent cast/cancel pairs. In 12 of its 13 input-cap forfeits it ran through 30–81 consecutive pairs casting and canceling the very same card on one engine turn. One cap game had no such pair. Three completed games also reached at least 20 in a row. This counts consecutive model decisions in one seat, allowing intervening automatic and opposing actions. It establishes repetition, with no assumption that canceling once is a bad move. The grammar prevented combat undo loops but left this pathway available.

I followed up with a [paired intervention](CANCEL.md) on Q4's own visited states. From each completed game I took the first same-turn target-or-cancel menu immediately after a cast, regardless of what the model chose. Three completed games had none. The 13 cap games lack the full terminal audit and are excluded from stimulus selection. The remaining 240 decisions span all 64 seeds. Each got four fresh responses, sharing a sampling seed, with all legal options retained. Swapping the first target and cancel changes both the index and the line position. The original example still says zero.

| Decoding rule | Cancel last as in the game | Move cancel first |
|---|---:|---:|
| Integer answer only | 0/240 | 0/240 |
| Label then integer | 94/240 | 36/240 |

All 960 replies parsed. In the original order the label grammar increased cancellation by **39.2 pp** [33.2, 45.3] relative to the integer grammar. The original in-game decisions had 91 cancels on these menus. The predicted index-minus-label difference in response to reordering was +24.2 pp [17.7, 30.6]. That arose entirely from **lower** cancellation when it moved first in the label condition. Both Holm p-values are below 10⁻⁸. We resampled whole seeds and divided by the number of eligible decisions in each draw. The absence of cancellations under one format in this sample does not imply a true probability of zero.

There is a catch. On the 157 menus with more than one target, the integer decoder chose the **same original action** across both orders only 41 times, after restoring the original numbering. Eliminating cancels could change targeting too. This post hoc check illustrates why legal syntax and an apparent reduction in stalling need a separate test on game outcomes. The fixed-state intervention does not advance play. It cannot recover the counterfactual result or even the subsequent menus. [Case ledger](data/cancel_cases.csv) · [Responses](data/cancel_probe.csv) · [Contrasts](results/cancel.json)

## 6. Heuristic cross-play and the shape of the payoff table

### How different were the opponents?

The policies share the same approximate card values and single-creature combat rules. The [design](DESIGN.md) varies how they decide to attack, trade, block, spend damage spells, time tricks, mulligan and choose creatures. In the table, a block is a choice during combat. The last two columns count [actual menu selections](results/bot_behavior.csv) per game over all six opponents, including the script.

| Policy | Distinguishing rule | Attacks | Blocks |
|---|---|---:|---:|
| Race | Attack with everything and save blocking for lethal threats | 7.75 | .25 |
| Raid | Attack with everything and take favorable blocks or trades | 9.65 | .69 |
| Guard | Attack cautiously and block even at a cost | 6.02 | 2.33 |
| Trade | Accept roughly even exchanges and use tricks early | 8.03 | 1.17 |
| Tempo | Attack more readily with a lead and hold damage for creatures | 8.78 | .73 |
| Swarm | Attack more readily with numerical superiority | 6.32 | .88 |
| Script | Take the first available attack or block | 5.58 | 1.53 |

Race and Raid follow the same attack rule, yet Raid chose nearly two more attackers per game. Frequency depends on which creatures survive, which menus arise and how long games last. The reference mixture spans observed styles within a closely related family. These counts cannot identify a causal effect of attacking more often.

### Which part of the forecast improved?

The [10,752-game validation panel](data/test.csv) covers 128 new seeds, 21 pairs and four roles. All games finished and passed audit. The forecast comparison uses only the 7,680 games on the 15 non-script pairs, with 128 independent blocks. White won **71.7%** [67.5, 75.9] and the starting player won 51.3% [49.9, 52.7]. The script mirror alone understates the White advantage here.

| Heuristic forecast | Brier ↓ | Log loss ↓ | Mean absolute balanced error | Worst error | Correct directions / 15 |
|---|---:|---:|---:|---:|---:|
| Script star | .2352 | .6636 | 6.15 pp | 14.11 pp | 13 |
| Star with common mirror offsets | .2146 | .6167 | 6.13 pp | 14.08 pp | 13 |
| Star with individual roles | .1881 | .5633 | 4.95 pp | 11.75 pp | 14 |
| Dense scalar | .2316 | .6553 | 3.40 pp | 9.29 pp | 15 |
| Dense with common roles | .1853 | .5512 | 3.31 pp | 9.14 pp | 15 |
| Dense with individual roles | .1824 | .5447 | 3.00 pp | 7.97 pp | 15 |
| Dense with roles and policy interactions | .1823 | .5445 | 3.15 pp | 9.04 pp | 14 |
| Rematch using earlier games of this pair | .1810 | .5411 | 1.95 pp | 4.49 pp | 15 |

Lower losses are better. A constant .5 gives .2500 and .6931. The star predicted a tie for Race–Guard and picked the wrong side of Trade–Tempo. The rematch row has privileged pair information. [Full table](results/bot_metrics.csv) · [Edge and role predictions](results/bot_edges.csv) · [Calibration bins](results/bot_calibration.csv)

**The primary gain was real but easy to misinterpret.** Adding individual role profiles to the star improved Brier by .04710 [paired t .02318, .07102], p = .000157 before the two-test Holm adjustment. Even the twofold penalty gives p < .00032. Resampling both calibration and test gave [.01329, .06692]. Deleting any single training or validation seed gave .04441–.04987. Log loss improved by .1003 but its joint interval [−.0170, .1473] crossed zero. Only .00259 of the Brier gain came from more accurate balanced probabilities. **94.5% came from distinguishing the roles within a pairing**. The script star's mean squared error on balanced probabilities was .00574. Subtracting estimated test noise .00034 left .00540, compared with .00281 for role profiles and .00174 for the denser scalar.

On the [112 eligible blocks](results/pooled_bot.csv), one strength per policy with pooled common offsets achieved .19206 Brier, a .04188 improvement over the marginal rating [joint .02537, .05762]. Individual role profiles improved a further .00193 [−.02565, .01811]. The interval spans both meaningful gains and losses. Modeling the common deck effect accounts for much of the apparent benefit. The role star also appeared overconfident. In the top probability bin its mean .893 forecast met .815 observed [.777, .852]. The simple star's .60–.80 bin predicted .686 and realized .616 [.595, .638]. Bins summarize these fixed choices of which player to list first.

In [six post hoc comparisons](results/bot_increments.csv) conditioning on the frozen fits, individual roles improved dense common-role Brier by .00290 [simultaneous .00054, .00526]. Adding the policy interactions improved only .00007 [−.00055, .00068]. These intervals adjust across those six comparisons and cannot erase retrospective selection. Separately, [matching on script difficulty](results/matched_bot.json) **worsened** Brier on its designated 64 blocks, .26442 versus .23524, loss increase .02918 [joint .01913, .04285]. Shared difficulty in outcomes does not make the odds on discordant cells a calibrated cross-play model.

### Does a second opponent earn its cost?

The dense comparison had many more games. In a [new test](SPLIT.md) we fixed the **whole calibration budget** for five candidates at 1,280 games, 64 blocks × four games each. For each of the six choices of a sixth bot as reference, predict the ten pairings among the other five. Allocate everything to the script, everything to the sixth bot, or half to each. With two references we pool odds across them and average *losses* over the two ways to assign halves of the sample. Averaging forecasts would spend extra games. No predicted pairing enters its own fit.

[Fresh scoring](results/split.json) used 128 common seeds (9001–9128), 7,680 games on 15 distinct pairings. These include 3,072 also used in the confirmation tests below. They are shared outcomes, with no additional independent replication from the multiple reference choices.

| Same budget for five candidates | Brier | Log loss | Mean absolute balanced error |
|---|---:|---:|---:|
| Script | .24429 | .68357 | 7.46 pp |
| One peer | .24193 | .67773 | 6.38 pp |
| Half script, half peer | .24114 | .67602 | 5.70 pp |

The split gained .00316 Brier over the script [fixed .00199, .00436] and .00080 over a single peer [−.00018, .00176]. Neither meets the practical threshold .005. The one-sided test requiring both gains gave p = .0555. Resampling the training shuffles as well gave [−.00035, .00808] and [−.00190, .00311]. With two prior draws on each script-only spoke to match the split's total prior weight, the first gain was .00301. The split's point Brier was better than the script's for all six reference choices and better than the peer's for four of six. **The choice of whom to face can account for much of the apparent benefit of diversification.**

### How much did the script mislead?

Four of 15 observed misses exceeded 10 pp. Four pointwise joint 95% intervals fit entirely inside ±10 pp. The largest miss was Trade over Swarm, .729 forecast and **301/512 = .588** observed. The discrepancy was −14.1 pp [fixed −18.0, −10.2] or [joint −22.2, −5.6]. The logit test gave p = .00326, Holm .04890 across 15, the only one below .05. A worst-case bounded-mean interval was much wider [−49.4, 38.8]. Dropping any one training or test seed left the miss between −15.2 and −12.9 pp. Guard–Trade showed the opposite error, +13.2 pp, Holm .082. These magnitudes coexist with mostly correct winner predictions. [All transfers](results/bot_transfer.csv) · [Omissions](results/bot_loo.csv)

The [same-pair comparisons](results/bot_repeat.csv) moved at most 4.9 pp from calibration to validation across all 21 edges. None resolved after multiplicity control. A second diagnostic removes sample drift by estimating **every** edge on the same 128 validation blocks. For each contrast we take a logit difference around a loop, estimate its influence within each seed and simulate the largest studentized error by applying one common Gaussian weight per seed, 20,000 times. Five of 15 [marginal contrasts](results/bot_marginal_closures.csv) survived both this adjustment and Bonferroni. Overall p ≈ .00005 on the simulated maximum. In the [420 fixed-role rectangles](results/bot_roles_closures.csv) eight survived the maximum test (overall p = .00205), five Bonferroni. A role mixture alone cannot easily explain all the residuals. These large-sample diagnostics are sensitive to sparse cells. The [least-squares projection](results/bot_marginal_projection.csv) still explains 96.3% of the squared smoothed logits. Detectable incompatibility can be small.

### A usable ordering despite inaccurate odds

![Observed payoffs with simultaneous directional tests for both tournaments](figures/payoffs.png)

No strict triangle occurred, even by point estimates. Of 21 directions, 17 cleared simultaneous t intervals and seven the bounded check. No strict four-edge cycle occurred in the 420 role rectangles. The point majority order was **Raid, Tempo, Trade, Guard, Race, Swarm, script**. Both the script ranking on the validation panel and a [uniform opponent average](results/bot_rankings.csv) gave the same order. The smallest possible worst error with hindsight was 0 pp for majority order, 2.73 pp for strong stochastic transitivity and 4.79 pp for BT. [Simultaneous t regions](results/ordering.csv) gave bounds of 0–6.95, 0–7.69 and 0–11.19 pp. The more conservative bounded regions allow up to 16.54, 19.00 and 19.86 pp. The confidence box permits independent adjustment of all edges and ignores helpful covariance. It can include a perfectly additive table even when a paired test rejects exact additivity.

The [all-length search](results/cycle_strength.csv) found no longer majority cycle either. The strongest candidate around the balanced table was Race → Swarm → Guard → Race. Its weakest link scored .486. The approximate simultaneous t upper bound for **any** cycle's weakest link is .529. That would rule out a cycle with .55 on every arrow, but the more conservative bound of .666 still admits one. On the two role graphs the corresponding point estimates were .438 and .445, with t upper limits .6003 and .6084. The absence of an observed cycle is compatible with substantially larger role-specific departures.

None of the [three patterns chosen on calibration](results/population.json) survived. Trade trailed Tempo against the script by .4 pp, reversing the original narrow lead. Tempo led on four other references by 8.5 pp. Raid beat Tempo by 4.1 pp in script score and also did 1.4 pp better against Trade, contrary to the proposed reversal. The candidate Race → Swarm → Guard → Race triangle broke at Swarm–Guard (.486). All three adjusted p-values were 1. Two of 21 policy pairs changed their relative score across single common opponents in the [validation sample](results/bot_reference_sensitivity.csv), neither under simultaneous intervals across all 105 contrasts.

The calibration maximin mixture and the script champion both put **all** mass on Raid. Its largest validation shortfall from .5 was zero [simultaneous 0, .020] against this restricted panel, compared with .166 [.136, .197] for uniform randomization, which was most vulnerable to Raid. Validation payoffs also yield a pure Raid solution. Its closest contest was .525 against Tempo. In 1,000 validation seed bootstraps the fitted support included Raid in 96.9% and Tempo in 3.1%. No evidence here requires multiple equilibria. Pure Raid can be an excellent decision for these opponents even when using Raid's script odds to price each match is inaccurate.

**Does swapping seats explain the heuristic results?** On seeds 2001–2016 we have an original and a repeat in both physical assignments. All four runs agreed on scores, turns, decision counts and every retained action count in **1,344 of 1,344** matched fixtures. The [direct comparison](tests/test_seats.py) removes only the seat field. Both [same-seat and cross-seat disagreement](results/repeat_summary.csv) are zero. So are the estimated mean and squared seat effects. The recorded summaries do not establish action-by-action identity. They give no guarantee for a stochastic language model. Even for these bots only 16 shuffles are independent. The seed bootstrap cannot estimate variation here. The 95% bounded interval for mean cross-seat score disagreement is [0, .206]. At most one point can change per disagreement, so this also limits the magnitude of the mean score change, weakly.

### Which surprises repeated on new shuffles?

We [froze the three strongest candidates](results/confirm_forecast.json) on 2001–2128 and [tested on 9001–9256](results/confirm.json), with eight distinct pairings in both seats. All **16,384 games** passed audit. The seat swap again changed none of the scores, turn counts or other retained counts in 8,192 matched cells. The number of independent shuffles is 256. All intervals below resample complete shuffles, preserving both seats.

**The forecast miss repeated.** Trade won 571/1,024 against Swarm in either seat, .558 against an original forecast of .729. The gap was −17.1 pp [−19.9, −14.4]. Trade and Swarm won 820 and 621 respectively out of 1,024 against the script on those very shuffles. Refitting them gives .723 and leaves a **−16.5 pp** miss [−20.3, −12.7]. The paired logit test gives Holm p < 10⁻¹² across the three questions. The miss stays between 16.1 and 16.8 pp in magnitude across all 256 omissions. A drift in how many easy shuffles the calibration sample contained cannot explain this result.

A post hoc check uses [bounded-mean betting](REMATCH.md#bounded-scores) to obtain a joint 95% region for the three raw probabilities, allocating .05 across all six tails. Use the first seat and combine the endpoints in the least favorable directions. Relative to the **frozen** forecast the discrepancy is between −22.1 and −12.0 pp. Relative to the **population** BT prediction from the two unknown script probabilities, it lies between −30.5 and −1.1 pp. Even this conservative check finds a substantial error in the forecast we actually made. It leaves the size of the structural violation uncertain.

**The ordering changed with the reference.** Against Swarm, Race won 549 and Guard 512 in 1,024 games, a Race lead of **3.6 pp** [0.9, 6.4]. Against Raid they won 269 and 386, a Guard lead of **11.4 pp** [7.9, 14.9]. The requirement that both directions hold in both seats gave Holm p = .0125. This challenges a single monotone ordering of these players. The smaller component fell below the predeclared 5 pp magnitude, so the reversal failed our joint practical criterion.

![Race overtakes Guard as the share of Swarm increases, with substantial uncertainty near the crossing](figures/opponent_mix.png)

In a post hoc [deployment calculation](results/opponent_mix.csv), the two point estimates imply a tie when Swarm supplies about 76% of opponents and Raid the remainder. Projecting a joint confidence ellipse for the two paired mean differences gives an approximate simultaneous 95% band over the mixture. At equal weight Guard leads by 3.9 pp [0.9, 6.9]. The band contains a tie at every whole percentage from 57% through 99% Swarm. The location of the switch is poorly measured. [Derivation](TEACH_ME.md#7-put-an-objective-behind-the-leaderboard)

**The cycle did not materialize.** Race beat Swarm .536, Swarm tied Guard at exactly .500 [.485, .515], and Guard beat Race .550. The conjunction p was .50. A difference against common opponents and a majority cycle are separate phenomena. In this example we have evidence for the former while a necessary arrow for the latter is missing.

### Can we absorb the heuristic miss into deck, initiative and seat?

There is a stricter check than balancing roles. Keep the physical assignments fixed and try explaining the log odds using **one free strength for each policy in each seat in that particular role**. The [six-term contrast](FIXED_ROLES.md) uses the two orientations of Trade, Swarm and the script on the 256 fresh shuffles. It solves for the first logit from the other five. The four observations below concern Trade in A against Swarm in B. The implied scores are diagnostics fitted to the same shuffles.

| Trade's role | Score | Implied | Error | Range after dropping one seed |
|---|---:|---:|---:|---:|
| White/play | .777 | .932 | −15.5 pp | −15.8 to −14.8 pp |
| White/draw | .762 | .910 | −14.8 pp | −15.3 to −14.3 pp |
| Red/play | .336 | .616 | −28.0 pp | −29.3 to −27.1 pp |
| Red/draw | .355 | .685 | −33.0 pp | −34.0 to −31.6 pp |

All four contrasts pass the 10 pp and Holm criteria, largest adjusted p = .000011 across the eight [tests](results/fixed_roles.csv). At least 29 minority results contribute per component. Mirroring produces identical logit contrasts in pairs, so these are dependent. Every [seed omission](results/fixed_roles_loo.csv) leaves the discrepancy over 14 pp. The conservative simultaneous bounded-mean intervals include zero. Conditional on the paired delta approximation, even this generous form of additive log odds misses systematically. This check still averages heterogeneous hands and states within role. It cannot identify a particular counterstrategy.

On the local rectangle with Q4, Phi, Q1K and the script, the four corresponding errors for Q4 against Q1K were −10.1, +4.3, −4.7 and +0.4 pp, all adjusted p = 1. The smallest contributing minority count was six. There are only 48 direct blocks and 64 calibration blocks, with frequent input stops for Phi. The evidence for the heuristic pattern is substantially stronger.

### How well does one rating work after measuring every matchup?

A [new test](REMATCH.md) put the package in a more favorable position. Fit one strength per heuristic on all 10,752 validation games from 2001–2128. Freeze the [21 probabilities](results/rematch_forecasts.json) and predict rematches on **256 new shuffles per pair**, 9001–9256. Of 21,504 audited games in A, 12,800 also serve the confirmation and equal-budget tests above. We count those games once.

| Frozen from the 2000s | Brier | Log loss | Mean absolute error | Largest miss |
|---|---:|---:|---:|---:|
| BT on the six script edges | .22888 | .64993 | 5.46 pp | 17.36 pp |
| BT on all 21 edges | .22500 | .64092 | 2.87 pp | 7.35 pp |
| Separate smoothed rate per edge | .22423 | .63921 | 2.16 pp | 4.25 pp |

In [paired checks](results/rematch.json) added after seeing these point scores, the dense fit gained .00388 Brier [.00277, .00498] over the script fit. Recalling the smoothed frequency of each matchup gained another .00077 [.00047, .00107]. Both gains are smaller than .005. These intervals condition on the earlier games. Only the first forecast can be made for two actors who have each played just the script.

The largest dense miss was again Trade–Swarm, .631 forecast versus .558 observed. The script-only prediction here was .731, a refit on the 2000s. The largest dense error ranged from 7.13 to 7.53 pp over [individual omissions](results/rematch_loo.csv). Every point estimate was within tolerance. **Agreement on all 21 was inconclusive**. For this conjunction use pointwise two-sided intervals from our bounded test. Eighteen fit inside ±10 pp. Raid–Guard, Trade–Swarm and Trade–script did not. The largest allowed miss was 11.78 pp. The [t intervals](results/rematch_edges.csv) put 20 inside. This tests stability of frozen probabilities for established pairings. It cannot establish BT as the true relationship.

### A negative result about cycles

Fix an order before testing it. A cycle must include a win going backward in that order. So if every backward score is below .55, **no cycle of any length can reach .55 on all its arrows**. The [test](REMATCH.md#bounded-scores) multiplies nonnegative factors with expected value at most one under a given null, across independent shuffles. This uses the actual variation of block means. We take the largest component p-value for each required conjunction and apply Holm across three claims, including dense agreement above.

* **Seven heuristics including the script.** The largest backward score was .500, Swarm against Guard, with a one-sided upper limit on the maximum of .522. The order picked from 2001–2128 rules out the specified cycles on new seeds, Holm p = .00000315. The dense agreement test gave adjusted p = 1.
* **Four controllers without the script.** On the first 32 common shuffles, the [prespecified order](results/order_edges.csv) Q4, Q1K, Phi, Q1 failed the same test. Q1K scored .531 against Q4, maximum upper limit .622, adjusted p = 1. The extended 48 gave .505 with upper limit .578. Uncertainty about a single edge can block this test.

**Do we even need that edge?** This question arose after the test failed. A cycle must have at least three distinct members. Split the controllers into two sets, {Q4, Q1K} and {Phi, Q1}. A cycle must cross from the second set back to the first. For all four such directions the original [simultaneous bounded limits](results/local_payoffs.csv) are below .50. Internal ordering in either pair is immaterial.

I checked this argument [over every cycle](results/cycle_upper.csv). Use a 95% simultaneous upper region for the directed scores. For each possible cycle take the smallest of its upper limits. Take the largest such minimum. This works for any cycle chosen after seeing the data. The new bounded limits allocate .05 across 172 directions, counting both heuristic tables, the eight model–script directions and the twelve peer directions at **all three allowed sample sizes**. They also cover a second set of the 44 model directions with every capped or technically replayed cell awarded to the player whose upper bound we want. These are conservative one-direction bounds even if such outcomes cannot all occur together. [Per-direction values](results/cycle_arrows.csv) · [Independent enumeration](tests/test_ordering.py)

| Largest possible weakest arrow under these limits | First 32 direct blocks | All 48 direct blocks |
|---|---:|---:|
| Four controllers, operational | .4585 | .4108 |
| Same, arbitrary stops and replay outcomes | .5786 | .5498 |
| Four controllers and script, operational | .5896 | .5896 |
| Same, arbitrary stops and replay outcomes | .6484 | .6323 |

This supports **no strict majority cycle among the four operational controllers** on the measured schedule, even while leaving the top two unresolved. The result survives [every direct block deletion](results/cycle_loo.csv). The broader claims remain fragile. The .5498 limit falls short of .55 by less than two hundredths of one pp and exceeds it on 41 of 48 deletions. With the script included, the limits permit a cycle through Q4, the script and Q1K. None was observed. This is a post hoc graph analysis. It assumes independent seed blocks and interprets opposite scores from the same games by complementation. Other physical assignments, uncapped play, a strategic best response or a fifth model could give a different result.

## 7. Does optimizing against the script hurt performance elsewhere?

### Heuristics improved against all four references

The [six-stage search](results/checkpoints.json) tried 14 distinct policies, spending 32 blocks × four roles on each. Three stages changed the incumbent. Keeping damage spells for creature kills, taking more selective blocks and using combat tricks later all survived. The keep, attack and curve stages retained their incumbents. The trajectory reproduced exactly after omitting 29 of the 32 training seeds individually. Omitting either 3011 or 3025 would first have changed the burn choice. Omitting 3017 would have kept the earlier timing rule. Later counterfactual choices are unknown.

The [13,312 test games](data/optimization.csv) cover four distinct checkpoints against five fixed opponents plus the six checkpoint pairs. All passed audit. Each row below summarizes the same 128 unseen shuffles. The four-reference rate weights opponents equally. Consecutive unchanged policies reuse the same games.

| Policy | Change retained | Script training | Script test | Reference test |
|---|---|---:|---:|---:|
| P00 | Initial policy | 84/128 | .725 | .445 |
| P08 | Hold damage spells | 99/128 | .807 | .540 |
| P09 | Block for trades or safety | 103/128 | .834 | .593 |
| P12 | Time tricks for combat | 106/128 | .857 | .644 |

**The final policy gained 13.3 pp on the target [9.8, 16.8] and 19.9 pp on the reference mixture [16.8, 23.1].** These are paired seed bootstrap intervals. The predeclared active-harm test gave p = 1. The reference gain went in the opposite direction to harm, with strong support. It exceeded the target gain by 6.6 pp [2.3, 11.0], contrary to my prediction. The two-sided whole-seed sign-flip p for that gap was .00360. Across [all seed deletions](results/optimization_loo.csv) the target gain ranged from 12.8 to 13.8 pp, the reference gain from 19.5 to 20.1 pp. Against each of the [four individual references](results/checkpoint_changes.csv), the lower simultaneous t bound on improvement exceeded 12 pp. The opponent where P12 finished closest to even was Raid at .527 [.492, .563].

![Training and paired held-out gains over optimization checkpoints](figures/optimization.png)

**One source of the gain is specific to Red.** The largest single step, P00 to P08, changes how the controller casts and aims Shock and Lightning Strike. Neither card is in White. All **1,280** matched White games against the five fixed opponents agreed on every recorded field except the policy ID. In Red, 289 of 1,280 game scores changed. The step gained 16.4 pp [9.8, 23.0] against the script and 19.0 pp [14.7, 23.5] on the references. Later changes also affected White. From start to finish the reference gain was 12.2 pp on White and 27.6 on Red. These are [post hoc paired comparisons](results/checkpoint_decks.csv) with pointwise intervals. A fixed deck mixture can turn a large improvement in one deck into a seemingly general scalar gain.

**A change in odds explains much of the difference.** Starting at .725 against the script leaves less room for improvement than starting at .445 elsewhere. In a post hoc check I added the observed script log-odds change to the starting log odds against each reference, then averaged the four implied scores. One virtual draw per measured rate. This gives **.641** against an observed **.644**, residual +0.3 pp [−5.2, 5.8]. Individual residuals run from −2.3 to +1.8 pp. Doing the same within roles before averaging gives .607 and residual +3.7 pp [−1.4, 8.7]. The [paired refits](results/checkpoint_shift.csv) use a common draw of seeds across all inputs. This is a useful explanation of a measured difference in gains. The original target-only optimizer never used this calculation. The later model study tests a change forecast prospectively.

In [direct checkpoint play](results/checkpoints_payoffs.csv), the later distinct policy won all six **pairings**, ranging from .555 to .691. Each simultaneous t interval cleared .5, with two also passing the conservative check. The final checkpoint beat P00 in 354/512 games, P08 in 306/512 and P09 in 285/512. No observed cycle and no resurgence of an early policy. There is one selected search path, with no learned weights or strategic response by the benchmark. The data do not determine how long further gains would last.

![Scores against the script, the reference population and previous checkpoints](figures/checkpoints.png)

### Could smaller choices be misleading?

When allowed to choose from all 14 policies on seeds 4001–4032, the script, Race plus Guard, and the entire reference mixture **all chose P12**. It scored .906 on the script and .621 against the two unused reference styles Raid and Swarm on 4033–4064. The [unused-style contrast](results/selection.json) between the two-reference and script selectors is exactly zero because both name the identical policy. An interval of [0, 0] here describes reuse. It gives no precision about how future selectors will compare.

With [four resampled selection blocks](results/menu_choices.csv), script selection chose P12 32.8% of the time and the two-reference selector 59.5%. With 32 resampled blocks those shares rose to 73.4% and 99.5%. Expected scores on the fixed Raid–Swarm test under those two 32-block choice distributions were .608 and .620. The average script selection estimate was .831 versus .901 on the test split, opposite the expected optimism. These [resampling calculations](results/menu_resampling.csv) condition on one menu, one empirical distribution of selection seeds and one evaluation split. Two references also cost twice as many games at a given block count.

A more deliberate [search for harm](results/upgrade_screen.csv) compared each strict training winner with the less successful alternatives at that stage. In three of twelve comparisons the held-out script advantage and reference decline were both positive, but the largest smaller component was only **1.17 pp**. None passed Holm or reached 5 pp on both. The approximate 95% upper bound on the largest joint tradeoff was **5.0049 pp**. Rounding that to five would hide how close this result was to the decision boundary. The conservative upper limit was 34.1 pp. The screen alone leaves practical harm unresolved.

Two contrasts tied for first. The [locked tie break](results/upgrade_choice.json) picked P00 versus P02, retaining all opening hands versus taking one mulligan outside 2–4 lands. P00 led on the training script by one game in 128. The screen estimated +1.95 pp against the target and −1.17 pp against references. This contrast tests the decision to retain the incumbent. It was never a transition between deployed checkpoints.

On [128 new blocks](results/upgrade_retest.json), P00 won **362/512** against the script, P02 **363/512**. Across the references they scored 928/2,048 and 942/2,048. The script difference was −0.20 pp [−3.42, 3.03] and the reference difference −0.68 pp [−3.22, 1.85]. The harm test gave p = .548. The approximate 95% upper bound on the smaller of target gain and reference decline is 3.03 pp and stays below 3.25 pp across [all omissions](results/upgrade_loo.csv). This argues against the specified 5 pp joint harm in this case. The conservative bound of 23.5 pp is uninformative at that scale.

What produced such a small change? P02 took a mulligan in 116 of 512 games against each rival. All 1,980 matched cells where both kept had the same winner. In the other 580, **165 winners changed**. Keeping gave P00 75 wins that P02 missed, and cost it 90 that P02 would have won. Those are paired game counts across reused shuffles. The treatment changed many games in offsetting directions. [Matched rows](data/upgrade.csv) · [Count checks](tests/test_upgrades.py)

### Can a spectacular targeting error have a small cost?

**Two changes can look identical forever from seat A.** Put player B first whenever both players are legal targets. Or put the opponent first. These rules always present the same list to a candidate in A, regardless of the opponent. In B they put opposite players first. We [tested the difference](LAYOUT.md) with the Q1K **imitation**, which learned a strong preference for the first of two targets. A wrapper could inspect public player IDs to order the two slots. The imitation saw only action types, and drew its index from the same random stream under both rules. Other targets stayed in place. The unmodified engine always listed A earlier when this choice occurred.

We optimized one decision against the script with the candidate in A, crossing all four roles on 64 training shuffles. B first beat A first **123 to 113 wins** out of 256. The same data selected opponent first over self first. We [locked the choice](results/layout_choice.json), then played the two orders on 128 fresh shuffles against the script and each of Race, Guard, Raid and Swarm. We swapped seats, holding the imitation's deck, play order and stream fixed. After the first changed action, trajectories and later random draws can diverge.

The primary comparison asks how much we lose by choosing the name-based fix for deployment in B against those four references with equal weight. Putting the opponent first won **586/2,048** versus **564/2,048** for B first. That gain of **1.07 pp** [paired 95% t interval 0.49, 1.66] is smaller than I predicted. The interval fits wholly inside our ±5 pp tolerance. All 128 shuffles were complete with no limits. The bootstrap gave [0.54, 1.66] and all [single omissions](results/layout_loo.csv) gave 0.94–1.13. The entire gain came on Red (+2.15 pp [0.98, 3.32]). [Scores](results/layout_counts.csv) · [Contrasts](results/layout_contrasts.csv)

Why so little? In B on Red, when both players were available, self-targets fell from **1,042 to 295** and games with at least one fell from **667 to 260**. The [paired games](results/layout_exposure.csv) locate the difference.

| What happened on Red in both orders | Pairs | Won both | Lost both | Gained by putting opponent first | Lost by putting opponent first |
|---|---:|---:|---:|---:|---:|
| Never offered both players | 43 | 3 | 40 | 0 | 0 |
| Offered both, never picked either on that menu | 220 | 11 | 209 | 0 | 0 |
| Chose a player with both available | 761 | 50 | 679 | 27 | 5 |

So most games with an opportunity to change the result still ended in defeat. This imitation was already weak on Red. Across both orders it won only 69 and 91 Red games per 1,024. White never had this player choice and won 495/1,024 under either order. The five reversals against the preferred order also caution against pricing every self-target as a lost game. A change can affect later actions and the opponent's response.

**Did selection against the script harm the reference score?** In A the absolute change from A first to B first helped against the script by 0.98–1.76 pp and the reference mixture by 1.07 pp. Simultaneous 95% intervals across the four secondary comparisons were [−0.50, 3.23] and [0.33, 1.82]. The [eight stalled script histories](data/layout_test_stalls.csv) enter at both extremes. In B the signs and interval endpoints reversed. The change helped against [all four references](results/layout_changes.csv) in A. The reversal required changing seats and fell short of the prespecified five points.

Keeping the **relative** order fixed on a seat swap preserved every observed winner, each game's length and the target counts, although these [summaries](results/layout_swaps.csv) cannot prove identical moves. Consequently on a balanced mix of seats against the references, the name-based change gained zero in this sample. Opponent first gained 1.07 pp over self first and 0.54 pp over either absolute order. We identified a real blind spot in a one-seat evaluation and a small cost for this player. The [actual language model](#does-a-player-target-itself-because-of-its-seat) can change its choice of index when a name moves, so the estimated win effect is specific to this imitation.

### Choosing between controllers of the same language model

On the 48 shuffles shared by both direct series, Q1 scored **21/192 against Q4** and Q1K **97/192**. Q4 won 89.1% against one controller and 49.5% against the same weights with the new opening rule. The predeclared [paired comparison](results/opening.csv) gives +39.6 pp [32.8, 45.8] for Q1K. Allowing either winner on every one of the 15 input stops gives possible gains from +35.4 to +43.2 pp on this sample. Both this comparison and the full 64-block script comparison (+34.4 pp [28.9, 39.8]) give Holm p < 10⁻¹⁴.

Q1 again took seven mulligans on every one of the shared shuffles in every role. Forcing keep changes the cards available, the number of decisions and how much of the token allowance remains. The result establishes a difference between complete controllers. It cannot show that keeping all hands is a good policy compared with a functioning mulligan strategy.

Against Phi, Q1 again went to zero cards in all 192 games. It scored 65/192 and Q1K 155/192, a **46.9 pp** gain [37.5, 56.3] by paired bootstrap. Even letting all 64 input stops go either way, the sample gain ranges from +27.1 to +60.4 pp. The high stop rate warrants an operational interpretation.

The [decision to adopt Q1K](results/model_choice.json) yielded +32.0 pp against the script on the unused half of its shuffles and **+43.2 pp** on the equal Q4/Phi mixture, from 86 to 252 wins out of 384. For the latter, the paired t interval is [36.7, 49.7] and the bootstrap [37.0, 49.5]. The directional conjunction gave Holm p < 10⁻⁸ for improvement and 1 for harm. The script gain was 11.2 pp smaller [1.8, 20.8]. This example shows substantial transfer from a one-step benchmark choice, with a baseline handicapped by an unusually severe failure.

### Can the same rule change be worth more on one deck?

The gain from Q1 to Q1K was larger on White than Red by 25.0 pp against the script and 35.4 pp against Q4. Decks here belong to **the Q1 version**, in physical seat B in direct play. We reversed the other player's deck and initiative before comparing with the script. These changes could arise from a common shift in log odds if initial scores put one deck closer to a ceiling. Even in smoothed log odds, however, White gained about 1.5 logits more on both series.

I then [froze an exploratory prediction](OPENING_SHIFT.md) before inspecting either Q1 version against Phi. The opponents change, but the test shuffles repeat the Q4 comparison that inspired it. We balance play order within deck. One forecast gives Q1 a single log-odds boost to recover Q1K's overall script score. The other matches the script score separately on each deck. Both start with Q1's own performance by deck and use identical adjustments for Phi and the script mirror. Both [predicted](results/opening_shift_forecast.json) a balanced Q1K score near .78 against Phi. They disagreed on which deck would be stronger.

| Q1K facing Phi | One shift | Separate shifts | Observed Q1K | Observed Q1 | Change |
|---|---:|---:|---:|---:|---:|
| White | .730 | .850 | 84/96 | 29/96 | +57.3 pp |
| Red | .829 | .692 | 71/96 | 36/96 | +36.5 pp |
| Balanced | .780 | .771 | 155/192 | 65/192 | +46.9 pp |

White gained **20.8 pp more** [5.2, 36.5], nominal Holm p = .0109. The separate shifts gave the right color ordering, improved [Brier](results/opening_shift.json) from .1654 to .1524 and log loss from .519 to .479. The .0130 Brier gain exceeded the practical scale but had Holm p = .055. Its fixed interval [−.0025, .0282] and joint interval [−.0168, .0798] both include zero. Either change can reverse in the worst case over test stops, allowing −12.5 to +54.2 pp for the deck contrast. The evidence of a larger White gain applies to the operational system.

**One retry illustrates the uncertainty.** The original Q1K prompt on 6046 as Red/draw needed 17,886 tokens of local context. The server limit was 16,384. We [checked the unfinished prefix](data/directpk_interrupted.csv), preserved every valid outcome and replayed this game with fresh sampling under the same settings. Q1K won. Reversing this one result moves the Brier gain from .0130 to .0144 and its adjusted p from .055 to .035. Dropping each entire seed in turn, all 48 gains are positive, but only seven adjusted p-values are below .05. The advantage of using separate shifts for predictions remains inconclusive. The estimated improvement of Q1K against the mixture can move at most 1/384, or 0.26 pp, from this retry.

### Eliminating cancellations without improving the score

The [second controller change](TARGET.md) used the integer-only grammar whenever the menu consisted of targets followed by a cancel option. It left all actions legal and changed no other menu, prompt, model weights or limits. A separate four-game pilot gave both versions two wins. On **128 fresh paired shuffles** we played Q4T first, then unchanged Q4. [Full study](results/format_extension.json) · [Q4](data/formatB.csv) · [Q4T](data/formatT.csv)

| Against the script | Q4 | Q4T | Q4T minus Q4 [paired bootstrap 95%] |
|---|---:|---:|---:|
| Wins per 512 | 225 | 219 | −1.2 pp [−4.9, +2.5] |
| Audited finishes per 512 | 489 | 512 | +4.5 pp [+2.9, +6.3] |
| Requests per game | 52.37 | 41.19 | −11.18 [−13.33, −9.11] |
| Input tokens per game | 116,161 | 94,929 | −21,232 [−26,195, −16,325] |
| Output tokens per game | 1,136 | 858 | −278 [−325, −233] |
| Cast/cancel pairs per game | 5.84 | 0 | −5.84 [−6.86, −4.89] |
| Mean longest repeat in a game | 3.56 | 0 | −3.56 [−4.25, −2.94] |

Q4 canceled on 3,033 of 5,111 eligible menus. Q4T canceled on zero of 2,200. The menus reached depend on previous actions. The per-game contrast includes that change in opportunity. The **21.3% reduction in requests** [18.1, 24.5] exceeded the predicted 10%. Eliminating all 23 input forfeits bought no detectable improvement in score. Giving every stop either winner would put the observed difference between −5.7 and −1.2 pp. Comparisons between arms also mix in any drift over the fixed run order.

**Which controller would we deploy?** On the first 64 blocks Q4 won 110/256, Q4T 101/256. The [locked rule](results/target_choice.json) kept Q4. No individual omission changed that decision. On the other 64, Q4 won 115 and Q4T 118. Since the decision kept the incumbent, its effect relative to the incumbent is exactly zero. Comparing the *two available arms* on that half gives Q4T a 1.2 pp advantage.

**Concealment and restarts.** During a timing check I inadvertently saw Q4T's overall reward of .4277 before the selection step. This exposed a pooled statistic containing information about validation. Neither half nor Q4's outcomes were opened. The choice code was unchanged from `f20f4ee`. I ran it with output redirected and committed the file at `25a567b` before reading it. Two interrupted Q4T runs restarted only the outstanding cells. All scored trials were preserved and the [eight incomplete attempts](data/formatT_interrupted.csv) are recorded separately. Giving the four selection replacements either outcome leaves the Q4T gap between −4.7 and −3.1 pp. In validation the analogous range is −0.4 to +1.2 pp. Dropping all affected shuffles gives a full-study gap of −1.6 pp.

The six-win deficit combines **43 games won only by Q4T** and **49 won only by Q4**. Q4T won nine of the 23 cells where Q4 stopped. These are matched games with new model draws, so disagreement also reflects ordinary sampling variability. An exploratory breakdown by deck shows why averaging deserves scrutiny.

| Q4 version | White/play | White/draw | Red/play | Red/draw |
|---|---:|---:|---:|---:|
| Q4 wins out of 128 | 67 | 71 | 36 | 51 |
| Q4T wins out of 128 | 73 | 77 | 28 | 41 |
| Difference in wins | +6 | +6 | −8 | −10 |

White gained 4.7 pp, Red lost 7.0 pp. The paired deck difference was +11.7 pp [4.5, 19.0], versus a play-minus-draw difference of +.8 pp [−6.7, 8.3]. These intervals are unadjusted after inspection. I [recorded a prediction](MENU_DECK.md) that the deck difference would repeat against Q1K and Phi. The Q4 baseline run had begun. I had seen no peer outcomes and Q4T had yet to play either opponent.

### Would a script score predict the effect of that change on peers?

The earlier Q4 tournament told us about initial odds. Here we give the scalar approach more information. Q4 plays **the exact two rivals** in a new panel, 40 shuffles × four roles per rival. Use those fresh baseline logits, add the full 128-block script logit change, and [freeze](results/target_forecasts.json) before Q4T plays the same opponents. This predicts a slight decline against both. Both versions play in A, with matched peer shuffles and fresh decoding. All 640 games enter. [Protocol](CHANGE.md) · [Paired results](results/target_transfer.json) · [Every deletion](results/target_loo.csv)

| Peer | Q4 wins | Q4T forecast | Q4T wins | Q4T change [paired bootstrap 95%] | Error of forecast |
|---|---:|---:|---:|---:|---:|
| Q1K | 73/160 | .445 | 83/160 | +6.25 pp [−1.25, 13.75] | +7.40 pp |
| Phi | 114/160 | .701 | 122/160 | +5.00 pp [−2.50, 13.13] | +6.12 pp |

The **mean error was +6.76 pp** [−0.52, 14.04] by the planned delta analysis, p = .0678. It is opposite my prediction. Both zero and an important error are plausible, so the transfer question is unresolved. The script shift worsened Brier by .00141 relative to no change. Every single script or peer omission put the mean error between +5.61 and +7.87 pp.

The planned 20,000 bootstrap refits gave [+0.03, 13.77] pp, barely excluding zero. A [numerical check](results/menu_deck.json) with 500,000 fresh paired refits gave [−0.10, 13.82]. The tail fraction at or below zero moved from 2.445% to 2.687%. This illustrates Monte Carlo variation at a reporting boundary. We retain the original analysis and decision.

**The choice and the forecast answer different questions.** The fixed selection rule left Q4 in service. The unselected Q4T gained 18/320 on the two-peer mixture, +5.63 pp [−0.31, 11.88] by the separate 50,000-draw choice bootstrap. We might have missed an improvement. The rule itself produced neither an upgrade nor a regression.

Input stops counted 13 and 27 for Q4's games with Q1K and Phi, zero and 21 for Q4T's. All 21 in the last pairing were Phi's. Assigning all stops in every arm either winner permits mean errors from −7.97 to +15.56 pp. A separate sensitivity varies only the 11 technically replayed cells, eight script, one baseline peer and two Q4T peer. It gives +5.95 to +8.36 pp. Removing all shuffles with a replacement, leaving 124 and 37 blocks, gives +9.00 pp. These ranges measure leverage in this sample.

### Opposite changes on the two decks

The earlier exploratory difference by deck **repeated against both peers**. With the same 160 trials per peer and arm, each deck has 80 games. The [additional test](MENU_DECK.md) used one paired contrast across the mixture. Individual deck and opponent estimates are descriptive.

| Opponent | White, Q4 → Q4T | Change | Red, Q4 → Q4T | Change |
|---|---:|---:|---:|---:|
| Q1K | 44 → 58 | +17.5 pp | 29 → 25 | −5.0 pp |
| Phi | 55 → 72 | +21.25 pp | 59 → 50 | −11.25 pp |
| Both | 99 → 130 | +19.38 pp | 88 → 75 | −8.13 pp |

The **White gain minus the Red gain was +27.5 pp** [15.7, 39.3], p = .000033, bootstrap [16.3, 39.4]. It reached the 10 pp point threshold and its paired interval excludes zero. Every peer seed deletion leaves +25.0 to +28.85 pp. Under extreme assignments of all stopped or technically replayed peer games the sample contrast ranges from **+.63 to +40.0 pp**. The direction survives in the sample. Much of the magnitude could depend on the budget.

Two [competing forecasts](results/menu_deck_forecasts.json) start with the same Q4 baseline for each deck and opponent. One fits a single improvement in log odds to reproduce the smoothed script average. The other fits separate improvements by color, reproducing that same average. On the Q4T peer games, the separate forecast reduced Brier from .20909 to .19702, a gain of **.01207** [paired refits .00433, .02164]. Log loss fell from .6097 to .5827. Every individual refit after removing one script or peer block gives a Brier gain above .0105. Both rules use baseline scores on the very shuffles where we observe the changed controller. This is evidence for predicting the effect of the intervention on these pairs. It is a different task from pricing a never-played match using just the script. [Results](results/menu_deck.json) · [Omissions](results/menu_deck_loo.csv)

![White gained and Red lost against all three opponents. The separate forecast anticipated the signs but understated White's improvement.](figures/targets.png)

**What if the deck mix moves?** Reweight the same games, keeping initiative and the two peers balanced. If White supplies a fraction $w$, the estimated peer gain is $(31w-13(1-w))/160$. It crosses zero at **29.5% White**, compared with **60%** against the script. The balanced schedule falls between those points. These are noisy estimates. The [same paired confidence band as in section 6](results/aim.json), calculated separately for each panel, includes a tie at every whole percentage from 0 through 60 on peers and 16 through 100 on the script. At 75% White the estimated peer gain is +12.5 pp [2.8, 22.2]. This post hoc calculation assumes only the mix changes. It gives no reason to tune to a precise cutoff.

### What did the integer answers change?

A post hoc [recording check](aim.py) linked menu decisions to the previous cast by the same model on the same turn. Two observations help explain the split.

**White had more stalls to avoid.** In the peer games, Q4 itself forfeited 24/160 as White and 2/160 as Red. Q4T never forfeited. It saved 23.45 requests per White game [18.58, 28.39], compared with 1.96 [−0.95, 5.09] on Red. Of White's 31 extra wins, 17 came on cells where at least one game stopped. Among the other 130, Q4T won 109 and Q4 won 95. Among the 134 Red cells with both games finished the tally was 55 versus 69. The stops matter. The split is also visible in the selected subset with two finishes.

**Red could aim damage at its own side.** Count choices of Shock or Lightning Strike on a target-or-cancel menu where both players are legal. Include the caster's battlefield along with the caster. Against peers, the number of Red games with at least one such choice rose from **49 to 106 of 160**, +35.6 pp [24.4, 46.9]. Against the script it rose from 108 to 180 of 256, +28.1 pp [21.5, 35.2]. Here are all the choices on the relevant peer menus. They include retries of a cast after a cancellation. [Game counts](data/aim_games.csv) · [Paired results](results/aim.json)

| Controller on Red | Self | Own battlefield | Opposing player | Opposing battlefield | Cancel |
|---|---:|---:|---:|---:|---:|
| Q4 | 13 | 47 | 215 | 98 | 88 |
| Q4T | 53 | 140 | 62 | 147 | 0 |

Could the two controllers simply have reached different menus? In the earlier [paired probe](data/aim_probe.csv), there were **100 identical damage decisions** across 54 shuffles. In the usual order, integer answers aimed at the caster's side on 20 and labels on three, +17 pp [8.7, 26.2] by paired seed bootstrap. Eighteen changed to that side and one changed away. Of those 18, nine replaced a cancellation and nine replaced a choice of the opposing player. So even among positions where both decoders actually chose a target, they sometimes aimed at opposite sides.

This is a plausible cost of preventing a stall. It is specific to the action interface and sample. The probe conditions on previously visited Q4 positions and only the first eligible menu in each completed game. Targets need not resolve, and unusual choices can be tactical. White's other spells also changed targets. The evidence connects format to decisions. It does not identify how many games a corrected target would have saved.

**When did Q4T ever hit White?** A later investigation separated menus offering the two players and cancel from menus also offering at least one creature. Against the script the [three-source screen](data/target_scope.csv) found 298/358 choices of White in the first group and **0/523** in the second. Q4 chose White 331/348 and 128/688 times respectively. The screen includes Pyromancer and requires a single item on the stack. Returning to the original cast-adjacency rule for Shock and Lightning Strike in this section gives slightly different denominators. It lets us check the result independently on each of the two peer panels. We already knew the totals across menu sizes and the results for first opportunities in range.

| Opponent | Q4T aimed at White, players only | Q4T aimed at White, creatures also legal | Q4 aimed at White, creatures also legal |
|---|---:|---:|---:|
| Script | 79/129 | 0/532 | 128/694 |
| Q1K | 35/54 | 0/123 | 58/171 |
| Phi | 27/42 | 0/183 | 65/192 |

Across 365 games, **0/838** is striking. Was the option even available? We [reconstructed every allowed answer](aim_index.py) on 2,342 menus in both arms from the original prompts, matching decisions to local receipts. All 11,067 literal alternatives mapped to the correct index in both the adapter and XMage's parser. Q4T chose index 0 on 688/838 (82%), below my prediction of 90% on each peer. White had index 2 on 316 menus. Q4T selected index 2 on 31 other menus with creatures available, each time for a different kind of target. So neither an exclusive preference for zero nor a ban on that digit fits. These checks establish which replies the software could accept. They leave the model's probabilities and any sampling filters unobserved. [Counts](results/aim_indices.csv) · [Menu order and choice](data/aim_indices.csv)

**Change two other lines.** In the [earlier randomized probe](CANCEL.md), 66 positions on 46 shuffles offered at least one creature. Swapping the first creature with cancel left **both players’ displayed lines and numbers identical** and preserved all legal actions. In the integer condition even the response grammar stayed identical. Only the two other menu entries changed places. The counts of choices aimed at White were as follows.

| Output requested | Usual order | First creature swapped with cancel | Switched to White | Switched away |
|---|---:|---:|---:|---:|
| Label then number | 15/66 | 51/66 | 36 | 0 |
| Number alone | 0/66 | 43/66 | 43 | 0 |

This [post hoc split](results/aim_fixed.csv) conditions on menu size, with the same inputs, spells and sampling seed in each pair. [Verified positions](data/aim_positions.csv) confirm the opposing player never moved. Changing the presentation of **other actions** can change a player's apparent preference for direct damage. There is no answer key for which move is best in these 66 positions.

### One life point or two menu entries?

The preceding comparison has no answer key. To find out whether these controllers respond to a reason to choose a different target, we [specified a fresh test](ONE_LIFE.md) before building any positions. It asks a different question from whether they can identify an attacker. Here the attacker, threat and legal choices stay fixed.

**White attacks with Savannah Lions, a 2/1. Red has two life, no untapped blocker and has started casting Shock.** The spell does two damage. At two life White can be defeated immediately. At three life hitting White leaves it alive to finish Red. The test gives priority to winning immediately, then surviving combat. After paying for the spell, both players pass.

We reached both situations through legal play in XMage. On earlier turns Red cast Shock and Lightning Strike. One hit White and the other hit Fire Elemental, which survived. Exchange the two targets and White takes one point more damage. The rendered inputs in each pair match **except for that one life digit**, using consistent aliases for object IDs. Neither prompt contains an edited life total.

| Red’s first target | White at two | White at three |
|---|---|---|
| White | Win now | Lose this combat |
| Attacking Lions | Survive, win next turn | Survive, win next turn |
| Red or its Fire Elemental | Lose this turn | Lose this turn |

The [engine confirmed](data/life_branches.csv) all eight continuations per deal. Of 69 [attempts](data/life_cases.csv), five could not reach the position by turn 72. The other 64 covered each seat and initiative 16 times. White had no alternative response. In 60 pairs neither player had another response available during resolution and combat. After killing the attacker Red always had a verified win with Fire Elemental on the following turn. At two life the defensive line took 23 more engine actions. **Always killing the attacker wins both examples and scores zero for changing targets.** This is a test of one particular short-horizon preference. A player given only the ordinary prompt can reasonably have a different objective. A cancel leaves the decision open and receives no credit.

We locked the answer key before sampling. The normal target list was always Red's creature, White's attacker, players A and B, then cancel. We tested the original order and exchanged the first creature with cancel, preserving the two useful targets in place. We held each answer format fixed, including the integer format even when cancel moves first. We also tested two additions to the ordinary prompt. The **goal** says to win with this Shock if possible and otherwise survive this combat. The **rule** says to target the opponent at two life or less and otherwise target the attacker. Both instructions are the same on both sides of the threshold. Two repeats of the ordinary inputs measure disagreement at the same sampling seed.

**None of the four made the prescribed switch on even one of 64 pairs under the ordinary prompt and menu.** No controller made the reverse switch either. This holds in every seat and on the 60 deals with no additional responses. The simultaneous one-sided 95% upper limit per controller is .185 by Hoeffding, well below the .50 reliability threshold. The special zero-success bound gives .066. The four controllers and all prompt variants share the same 64 shuffles. With no switches between the two useful targets there is nothing to compare in the directional sign test. [Primary tests](results/life_primary.csv) · [Condition counts](results/life_counts.csv) · [Deletions](results/life_loo.csv)

| Ordinary menu | Correct decisions / 128 | Same action twice / 64 | Cancels / 128 | Two winning targets / 64 |
|---|---:|---:|---:|---:|
| Q4 | 26 | 56 | 1 | 21 |
| Q1K | 48 | 58 | 0 | 44 |
| Phi | 8 | 59 | 95 | 1 |
| Q4T | 31 | 59 | 0 | 29 |

The last column counts pairs of committed answers winning both specified lines. A canceled decision contributes nothing to this count and has no assigned game outcome. Q1K did best here by frequently killing the attacker. Explicitly spelling out the objective or even the rule did little for the prescribed switch. I expected the rule to raise Q4T by at least 20 points. It stayed at zero and switched in reverse four times. Q4 got four pairs right using the rule but reversed three. All 3,584 replies parsed.

![The four controllers rarely change targets correctly across the two life totals. Changing the order of two other lines changes more answers than changing a life point for every controller.](figures/life.png)

**Presentation changed more choices than life did.** Compare semantic choices, reversing the display swap before scoring and counting cancel as an action. There are 128 [comparisons for each change](results/life_effects.csv), with each deal counted twice. The 95% bootstrap intervals resample whole deals within seat and initiative. For Q4T changing the order changed the target 65 times and changing life did so five times, a gap of **46.9 pp** [39.1, 56.3]. Q4's gap was 55.5 [46.1, 64.8], Q1K's 22.7 [13.3, 32.8] and Phi's 38.3 [27.3, 49.2]. These are descriptive contrasts. Even identical inputs with the same sampling seed changed 9–14 answers per 128. That last check uses only the ordinary layout. An observed target change need not be an informed response to life.

**A perfect outcome can coexist with zero demonstrated tracking.** In a [breakdown after seeing the results](results/life_transitions.csv), every one of Q4T's 65 changes with the swap went from its own Fire Elemental to the attacker. The attacker remained option 1. That takes the number of choices with [winning continuations](results/life_targets.csv) from **63/128 to 128/128**, with **0/64** correct switches in either layout. Q4T always killed the attacker in the new layout. On the earlier task this controller could pick either creature when told to target the attacker. Applying a conditional instruction based on life proved much harder. These are constructed, short-horizon decisions with a fixed continuation. They show a limit of inferring a particular ability from a win, and leave open both why the policy chose as it did and how it would play the rest of a game.

The effect extends to choices whose numbers never changed. Of Q4's 95 changes with the swap, **36 were between two unchanged lines**. In those cases Q4 originally chose the attacker, then chose one of the players. Preferring the first answer can explain some errors in this study, but cannot explain those 36 transitions by itself.

## 8. Power and cost

**Simulations, independent of the observed game results.** The [original experiment](power.py) uses 20,000 replicates per condition, maximum Monte Carlo standard error .00354. In a fraction $\rho$ of seeds the four games repeat a Bernoulli outcome instead of varying independently. Half of those common shocks share a uniform variate across both calibration players. This gives within-seed correlation $\rho$, positive calibration covariance and a variance multiplier $1+3\rho$ for a single rate. It deliberately simplifies deck heterogeneity, cap risk and model dependence. Opposing deck effects can also make blocking reduce variance. The following examples use $\rho=.2$.

| True script scores | Joint power at 64+64, −10 pp | At −20 pp | First equal block count tested with ≥80% power for −10 / −20 pp |
|---|---:|---:|---:|
| .60 / .60 | .242 | .823 | 256 / 64 |
| .65 / .50 | .245 | .801 | 256 / 64 |
| .80 / .65 | .221 | .749 | 384 / 96 |
| .90 / .90 | .137 | .534 | 512 / 128 |
| .96 / .90 | .092 | .354 | 768 / 192 |
| .20 / .05 | .178 | .600 | 384 / 96 |
| .05 / .05 | .092 | .351 | 1,024 / 256 |

Each entry for equal blocks n means **n per spoke and n direct**. That is $12n$ games and $16n$ model seat-games. The test uses two-sided .025 conservatively. A negative shift means the first player does worse than the true BT transfer probability. Both signs, where feasible, and other correlations appear in the [transfer grid](results/power_transfer.csv) and [floor extension](results/power_floor.csv). These are coarse grid crossings. The .801 estimate is within one Monte Carlo standard error of .80.

![Simulated transfer and cycle power](figures/power.png)

Two errors in design stand out.

* **Treating an estimated forecast as truth.** With .96 and .90 against the script and 64 blocks per phase, the test that ignores calibration variation rejects a true BT relationship about 39% of the time. The joint test rejects about 2.9%. At .65 and .50 these figures are 15.3% and 2.3%. Testing whether a fixed forecast worked on a new sample is legitimate. Using that test to infer a population violation ignores errors made while estimating the forecast.
* **Interpreting non-rejection as agreement.** A [precision calculation](precision.py) minimizes the total block count with equal per-block model-seat cost, using the true covariance under the simulation. For an 80% chance that a two-sided 95% interval falls within ±.10 under exact transfer, target SE ≈ .0308. Allocate blocks in proportion to the square roots of the two variance contributions. The .65/.50 example requires about 269 calibration and 216 direct blocks. The .96/.90 example takes about 739 and 294. Simulated delta intervals achieve .797 in each case, against below .001 at 64+64. These are planning approximations, with both [coverage and boundary checks](results/precision.csv). The reported empirical bootstrap intervals can differ.

A real 60–60–60 cycle at 128 blocks per edge is visible in the point estimates about 99.9% of the time. The chance that all three directions pass simultaneous intervals is .680 when measuring three edges and .342 in a family of 21. For a 55–55–55 cycle in 21 edges it is only .0016. The first tested block counts above 80% for the latter family are 256 for 60% and 1,024 for 55%. Even a fair three-way contest produces an apparent cycle about 23% of the time at 128 blocks, allowing ties. [Cycle simulation](results/power_cycles.csv)

More matches and more opponents answer different questions. With an **exactly known** .5 forecast, independent edges, 64 seeds per edge and alternating ±10 pp errors on every edge, a sum-of-squares test had .738 power on one edge and .970 on three. On 15 fair edges, searching for any unadjusted 5% z test yielded .562 false alarms. Bonferroni t tests gave .054. This [controlled example](results/power_edges.csv) assumes known null variance for the omnibus statistic. Shared players, fitted forecasts and common seeds invalidate a direct extrapolation to the observed panels.

### Why the cash budget matters

The [guarded hosted design](MODEL_DESIGN.md) targeted 48 common calibration blocks and 32 direct blocks. The simulation with anchor rates .80/.65 gives about .51 power for −20 pp and considerably less for −10 pp. Another spoke cannot test closure. At the [published text prices](https://developers.openai.com/api/docs/pricing) checked for the specified endpoints, a scenario of 180k input and 6k generated tokens per model seat gives **$20.64** for 640 seats with no caching. At 220k and 16k the same design costs $30.08. At the middle price assumption, 269+216 would cost $125.13. These are [conditional scenarios](results/cost_designs.csv), with no guarantee about actual tokens or service access. The limits are enforced per request independently of a projection. **Incremental spend was $0, open reservations $0 and nominal balance $50**. No paid compute was provisioned.

## 9. Discussion and limitations

### How can a scalar be useful and still miss?

A forecast can get the sign right, put the wrong price on the match and pick the wrong player against a third opponent. Trade still beat Swarm after falling 17 points short of its forecast. Race and Guard exchanged places when the common opponent changed. Neither observation requires a majority cycle. These are separate failure modes with different costs. If the only decision is which of Q4 and Q1 to deploy, the largest effect we identified came from how Q1 answered a yes/no question. For forecasting a balanced league, the closer Q4–Q1K contest is a much harder case. For provisioning inference, a score misses the value of saving thousands of decisions.

A scalar can also work **better as a summary than as an extrapolation**. A fit to a single script inherits every player's particular advantage or disadvantage against that script. In a dense fit, several opponents constrain each rating. Predicting the same pairs again then tests stability on fresh shuffles. A withheld pair tests extrapolation to a new combination of known players. An entirely new player with no results against any anchor has no rating in these experiments. Extrapolating to another game, model generation or league would need further evidence.

The role experiment highlights another distinction. Suppose a model knows only how favorable White is. That information can improve its forecast on thousands of individual games while having almost no value for ranking pilots of a balanced schedule. Conversely two players can have similar means and very different sensitivities to which deck they draw. The right test depends on which information will actually be available and which decision the prediction drives.

### What could make the benchmark misleading?

**The population can move.** A training loop can improve the shared score by finding a decision rule the reference handles badly. The effect on a different population depends on whether it shares that vulnerability. We saw a reference-dependent ranking in the heuristic panel. We also saw genuine improvement across every member of the optimizer's reference population. The first result gives a mechanism for concern. The second argues against treating harm as inevitable. In particular, comparing gains in percentage points across different starting levels can give a misleading diagnosis of specialization.

**The benchmark can reward changes in the interface.** A forced keep removes an extreme failure cheaply. A new decoder can remove a stall and change which target is chosen. Even a perfect parser and a verified information boundary permit these effects. A result about end-to-end controllers is meaningful to a user of those controllers. Attributing the result to planning, knowledge of Magic or model weights alone would require separate interventions.

**Legality itself supplies information.** Even an actor that sees only an attack option knows an attack is legal. A preference for an early target can exploit a seat convention. Exposing a [single fact about timing](#how-much-of-the-missing-skill-was-timing) added about 13 points to one sampled imitation's score. The tables also inherit the behavior of the originals on the training distribution. Those frequencies might encode useful strategy. We did not measure what would happen to the original models if we removed their access to state.

**The competitors can react.** Repeated best responses might cycle as training changes the opponent population. Our script never responded to a leaderboard and we did not retrain a language model. There is no evidence here about a feedback loop between publication, model development and opponent selection. In the empirical seven-player validation game, Raid strictly beats every other pure strategy. Every mixture putting positive mass elsewhere therefore loses to Raid. With the assumed symmetric payoff convention this makes pure Raid the unique maximin solution **of that point table**. Sampling uncertainty, an unmeasured counterstrategy or a new deck could change it. Multiple equilibria of the underlying game cannot be diagnosed from this table.

### Limits of inference

* **Two levels of replication.** More shuffles make an estimate for a particular matchup more precise. They do not turn six dependent edges from three sets of weights into six independent draws from the space of future models. The bots are related variants with shared code and values. Neither panel estimates a universal failure frequency.
* **Operational censoring.** Slow decisions, long games, cancellation loops and context failures depend on the players. Finished-only estimates describe selected trajectories. The extreme-outcome ranges keep the pre-stop histories fixed. An actual larger budget or changed interface could change the entire path. A technically replayed result remains a new draw.
* **Dependence and order.** The resamples keep all outcomes sharing a shuffle together. Exchangeability across the chosen seed ranges, stable software behavior and absence of time trends remain assumptions. Batching, changing context allocation and elapsed-time enrollment can induce dependence that a seed bootstrap misses. Reversing seats also reverses controller responsibilities. The seat experiment covers two particular pairs.
* **Evidence after looking.** The forecast files, protocol addenda and experiment timestamps distinguish tests made before play, tests selected on one panel and repeated on another, and diagnostics derived from the same outcomes. Adjustments apply within the stated families. There is no study-wide 5% guarantee over all the follow-ups. Narrow boundary crossings, especially those that change under a single shuffle deletion or technical replay, deserve little weight on their own.

## 10. Conclusions and evaluation protocol

**Keep a rating, and give it a specific job.** For these two decks a single number is useful for summarizing play against a fixed population and finding large skill gaps. I would use it to schedule closer games. I would want direct games before pricing a close contest, adopting a controller for a new field, or inferring that a model had become a better strategist. The published Claude results establish performance against the script. Their six direct forecasts remain untested.

The evidence against a general guarantee is strongest in the heuristics. A large odds error and an opponent-dependent order repeated on new shuffles. A strong cycle did not. For the language models the strongest lesson is about **what was measured**. Forcing one controller to keep its opening hand gained 43.2 points against two peers. Another interface change had consequences of opposite signs on the two decks. We saw transferable gains and no verified instance where optimizing the script actively hurt the reference population. That conclusion concerns the searches and references we tried.

### A protocol I would use for the next evaluation

1. **Name the decision and the population.** Keep the script as a cheap regression test. For a deployment decision, record weights on decks, initiative, seats and reference policies before sampling. Preserve an unchanged reference panel across releases. Give a new field a new version and score an overlapping set of controllers on both.
2. **Version the whole player.** Record the weights or endpoint snapshot, sampling, prompt, grammar, auto-actions, history, engine, decks and limits. Before rating, check openings, legal-action presentation, repetition and cap rates in both seats. Include paired positions with identical menus and a different, engine-verified correct answer. Report those checks separately so a win against a weak opponent cannot stand in for demonstrated tactical competence. Monitor spend, latency and completions separately from wins. Keep every scheduled cell and classify each failure. Retry technical failures under the same rules while retaining the original attempt.
3. **Buy comparisons the claim needs.** A second weak reference is no guarantee of useful information. Prefer informative opponents near the candidate's level. Close triangles. Withhold entire pairs and reserve unused shuffles. For each designated pair, cross both decks and initiatives, then reverse physical seats while keeping the focal role fixed. Repeat some cells in the original seats to measure ordinary disagreement. Count independent shuffles and distinct opponents separately.
4. **Lock predictions and tolerances.** Start with a fixed-prior BT fit. Compare a common role adjustment and, when enough data exist, player-specific role forecasts. Record balanced probabilities, Brier and log losses, calibration and signed errors. Report both the uncertainty of the frozen forecast's performance and the result of refitting on paired calibration resamples. Require intervals inside a decision-relevant tolerance for agreement. Use sample sizes chosen for that criterion. If intervals span both acceptable and costly errors, leave the decision open.
5. **Challenge upgrades independently.** Save earlier checkpoints. Compare the selected policy to its predecessor against the target and each frozen rival on fresh matched deals. Report changes by deck, continuation bounds for stops and all individual seed deletions. Keep tuning away from the final panel. A suspected reversal or cycle merits an independent test with all necessary directions and a stated multiplicity rule.

**What would change the conclusion?** Stable, narrow held-out errors across close players from several families and repeated transfer of controller improvements would earn greater trust in a scalar. A reproducible change in the best player across matched rivals would weaken the case for a universal order. A cycle would require direct directional evidence all the way around. An independent script gain paired with a reference decline would establish the specific harm we looked for. The [next experiment](NEXT_EXPERIMENT.md) tests the open question with the most immediate decision value here, whether the script can predict the effect of a controller change once baseline peer strength is known.
