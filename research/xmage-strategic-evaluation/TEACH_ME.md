# From a game log to a claim you can defend

Read this alongside the [report](REPORT.md). A familiar way into the problem is to imagine signing off on a service-level objective. You would specify the traffic distribution, the unit being counted, the treatment of failed attempts and the uncertainty around the estimate. An evaluation needs the same discipline. Here the clients can adapt to what we deploy.

### Who is playing?

| Label | What it means |
|---|---|
| Script | The fixed `scripted_v1` opponent used in the published evaluation |
| Raid, Race, Guard, Trade, Swarm and Tempo | Six hand-coded policies built for this study |
| Q1 and Q1K | Local Qwen3-1.7B. K forces the opening keep |
| Q4 and Q4T | Local Qwen3-4B-Instruct-2507. T switches to an integer response on target-or-cancel menus |
| Phi | Local Phi-4-mini-instruct |
| Imitation | An independent player using action frequencies recorded from another player's games against the script |

The numbers in Q1 and Q4 refer to model size. We used the same Q4_K_M quantization format for all three sets of local weights. A **role** combines deck color with who starts. A **seat** is the physical player identity, A or B. A player in B can still take the first turn.

## 1. Define the number before querying the data

Suppose a dashboard promises a 96% win rate. Ask what you would have to reproduce to put a new point on that same graph.

In this study 96/100 means the **retained** outcomes of one Sonnet 5.5 controller against `scripted_v1`, on two 60-card decks, in seat A, balanced between White/play, White/draw, Red/play and Red/draw on 25 shuffles. The prompt, thinking configuration, history window, retries, automatic decisions, runtime and completion procedure matter. The environment gives a win-only reward. For our main analysis we count half a point for a draw, and the rating package charges a single attributable cap stop as a forfeit.

Four quantities that are easy to confuse are

| Quantity | Example of a decision it serves |
|---|---|
| Score against one script | Has our controller regressed on this integration suite? |
| Expected score against an equal mix of four styles | Which controller should handle that particular workload? |
| Worst observed opponent score | Where would a known adversary send us? |
| Inferred chance against a new pairing | Can we skip running an expensive match? |

An *estimand* is the population quantity the experiment aims to estimate. If the workload really is always this script, its expected score is an excellent one-number objective. To change the workload you need a new measurement or a justified model for the change.

### What counts as failure?

Distinguish three events. A player makes an awful legal move and loses. A player loops until it exhausts a cap. The provider fails to answer. The first is gameplay. The second is an operational failure of the measured controller, with unknown uncapped outcome. The third breaks the measurement. Preserve the **attempt** as well as the eventual valid cell. Otherwise the final table can conceal the load required to produce it and a selection mechanism that depends on game length.

In the historical receipt audit the retained 5.5 calls did not account for about $2.37 of recorded cost. Two further failed batches had no receipts. In the new study an interrupted scripted game was rerun on the same cell. [Its attempt log](data/attempts.csv) preserves the incomplete attempt. In either system, an HTTP success code or a clean process exit is insufficient. You want planned tasks, distinct terminal records, audited outcomes and requests to reconcile.

## 2. Reconstruct one rating prediction by hand

The Bradley–Terry model assigns player i a positive merit $m_i$. It predicts $p_{ij}=m_i/(m_i+m_j)$. The odds $p/(1-p)$ then equal $m_i/m_j$. Take logs and all comparisons become **differences** of $s_i=\log m_i$. Adding a constant to every s changes nothing. Setting the script's s to zero fixes the origin.

On a graph with only the script at the center, the likelihood separates into one binomial problem per player. A virtual draw contributes half a win and half a loss. Sonnet's estimated odds against the script are 96.5/4.5 = 21.44. Haiku's are 90.5/10.5 = 8.62. Divide the odds to get 2.488. Convert back to probability and you get .713. The six-point gap in their **win rates against the script** has become a prediction of a 21-point advantage over even odds against one another.

Try this with only the standard library.

```python
from math import log10

s = 96.5 / 4.5
h = 90.5 / 10.5
print(round(400 * log10(s)), round(400 * log10(h)))  # 533, 374
print(s / (s + h))  # 0.713305...
```

Multiplying natural-log strength by $400/\log(10)$ gives the usual Elo units here. There is no online update constant. This package fits all games together. The virtual draw makes an unbeatable player finite. It supplies no evidence that the merit model holds. Moving the prior from one draw to ten changes the example forecast to .639. If you change anchor while still attaching pseudo-games to it, you can alter more than the origin.

Try subtracting S55's fitted score from every rating. Every pairwise difference stays the same. Now *refit* with S55 as the anchor. Its virtual draws are against H45, S45, H55 and the script. With one draw on each edge that [drops the prediction](results/historical_anchors.csv) from .713 to .661. With ten draws per edge the prediction drops from .639 to .474, switching favorites. Intuitively, you just declared many artificial ties involving the player with only four real losses. If you store a single number per model in a database, version the penalty and its anchor with that number.

### Why the old graph cannot check the model

Try writing a strength beside each of the four Claude players that matches its script rate. You can always do it for interior rates. You have used four numbers to fit four independent edge means. No equation remains to check.

Now add Sonnet against Haiku. BT predicts the following residual is zero, with 0 denoting the script.

$$
R=\operatorname{logit}p_{SH}-
  \operatorname{logit}p_{S0}+
  \operatorname{logit}p_{H0}.
$$

The strengths cancel. This is an overidentifying constraint, a measurable claim the data can contradict. In a connected graph with v players and e observed pairings, there are $e-v+1$ independent log-odds constraints. A spanning tree uses v−1 edges to fit differences. Every extra edge closes a loop. Adding a thousand more games along existing spokes affects the noise of their estimates and leaves the number of checks at zero.

### How much does a ranking buy?

Imagine the four observed Claude scores are exact and will never drift. Make a five-by-five table, with S55, H55, S45, H45 and the script in that order. Write .96, .90, .80 and .73 down the last column. Put .5 on the diagonal and fill each reverse entry by subtracting from one. Six entries are still free.

* If all you require is an acyclic majority, either of the two top models can win their meeting with **any** probability. Put the winner first, put the remaining models in any order above the script, and give each earlier model a majority on the remaining free pairs.
* If each earlier row must be at least as good as every later row against **every** opponent, the last column forces the displayed order. Write $q$ for S55 over H55. In the H55 column S55 must do at least as well as H55 against itself, so $q\ge .5$. In the S55 column H55 must do at least as well as the script, so $1-q\ge .04$.

To see why this is the entire range, make S55 score the same $q$ against each other Claude and let the three others tie each other. Inspect the columns. For every $q$ from .5 to .96 they decrease or stay level from top to bottom. The [test](tests/test_manuscript.py) checks both endpoints. Every intermediate table is a weighted average of them. Mixing two tables satisfying the same linear inequalities preserves those inequalities.

Even a forecaster who always predicts the midpoint .73 can miss by .23. Any other forecast does worse at one endpoint. This is an **identification** problem. No amount of extra precision on the measured rates can distinguish those two tables. Buying a direct matchup, or supplying a defensible quantitative relationship such as BT, changes the information available.

## 3. Decide what can fail together

An infrastructure engineer would hesitate to count requests that all saw the same regional outage as independent evidence about availability. Here the common event is a shuffle. Pairing is valuable because opposing controllers encounter the same difficult deals. It is dangerous if the error bars count those repeated deals as independent draws from the deck.

For a given pair, call its four outcomes on seed s $Y_{sr}$. The block score is $B_s=\frac14\sum_r Y_{sr}$. To compare two controllers on the same opponent, form $D_s=B_{As}-B_{Bs}$. Estimate the difference by the mean of D and its standard error by the sample standard deviation of D divided by the square root of the number of seeds.

This both respects dependence within a seed and uses the pairing across controllers. Since
$$
\operatorname{Var}(A-B)=\operatorname{Var}(A)+\operatorname{Var}(B)-2\operatorname{Cov}(A,B),
$$
ignoring pairing can lose precision. Treating each repeated game as independent can also invent precision. Which way a particular interval moves depends on the covariance. A bootstrap is not automatically conservative.

Look at [H55 and S55](results/historical_paired.csv). One wins alone in one game, the other wins alone in seven. The game-level exact test asks about eight fair signs under its null. The probability of at most one pointing either way is $2(1+8)/2^8=.0703125$. The seed comparison has just **five nonzero differences**. The next calculation enumerates every possible sign flip of those block magnitudes, assuming exchangeable signs under the null.

```python
# From the research directory, with the study Python environment active
from itertools import product
from historical import load

_, _, y = load()                      # seed, controller, role
d = (y[:, 3] - y[:, 2]).sum(axis=1)   # S55 minus H55
d = d[d != 0]
trials = [abs(sum(d * signs)) for signs in product([-1, 1], repeat=len(d))]
print(sum(t >= abs(d.sum()) for t in trials), len(trials))  # 10 of 32
```

The new p-value .3125 describes evidence under a different assumption about exchangeability. Neither p-value is the probability the players are equally good. Neither test by itself demonstrates practical agreement.

### Bootstrap the entire dataflow

Draw 25 seed IDs with replacement. Use the *same* sampled IDs for all four roles and all four players. Refit all ratings and derive the prediction within that draw. Repeat 50,000 times. The middle 95% of the Sonnet–Haiku predictions spans .456 to .909. It describes how the fitted number varies when the observed seeds stand in for the population. The bootstrap cannot generate kinds of positions missing from the sample.

Now delete one seed at a time instead. Omitting 27 drops the fitted probability to .596. Omitting 14 raises it to .764. No single deletion changes the winner by point estimate. This is a useful influence diagnostic and no guarantee of stability under replacing many seeds, changing decks or changing opponents.

An exact bootstrap can be small. In 320 fresh [script mirrors](results/mirror_ranges.csv), White lost both play orders on 87 seeds, split on 84 and won both on 149. Repeating them with the physical seats swapped reproduced every winner. The distribution of points on a single new seed, in units of two decisive games, is therefore approximated by [87, 84, 149] divided by 320. Convolution adds independent draws from a discrete distribution. We can compute all possible totals over a sample of 25 seeds without simulating each game.

```python
import numpy as np
one = np.array([87, 84, 149]) / 320
law = np.array([1.0])
for _ in range(25):
    law = np.convolve(law, one)
print(law[:22].sum())  # P(21 or fewer points out of 50) ≈ 0.02455
```

The threshold .42 comes from running the script mirror on the **historical** 25 seeds. We noticed it after seeing those outcomes. This quantifies sensitivity to the sampled deals, with no preregistered test of whether the original sample was unusual.

### Can simulation noise change a conclusion?

Our [Q4T pilot](results/target_transfer.json) compared a forecasted change in score with the actual change across two peers. The paired t interval for the difference contained zero. The first 20,000 bootstrap refits gave a lower endpoint of +0.03 percentage points. Only 489/20,000, or 2.445%, landed at or below zero. A percentile interval cuts off 2.5% in each tail. That is close enough to check the computation.

Each independent bootstrap draw gives a binary indicator for whether the estimate is nonpositive. If its probability is $r$, the standard error of the measured fraction over $B$ draws is $\sqrt{r(1-r)/B}$. At $r=.027$ and $B=20{,}000$ this is .00115. Our observed distance below the cutoff, .00055, was smaller than that. With [500,000 more draws](results/menu_deck.json) the fraction was 2.687%, with standard error .023 percentage points. The interval now started at −0.10 percentage points.

Both calculations used exactly the same games. More draws improve the numerical resolution of an estimate based on the same data. They do nothing for the 40 independent peer shuffles or for a bad sampling model. Retain both runs, trust the decision rule you specified in advance and treat a result so close to zero as fragile.

## 4. Separate fit uncertainty from forecast performance

Once a forecast has been frozen there are two legitimate questions.

* **How did this exact forecast work?** Resample the new test blocks, holding the file of probabilities fixed. This measures the performance of the decision already made.
* **Does the relationship used to make forecasts hold?** Refit the original forecast in each resampled calibration set and independently resample the fresh test set. The variation in the difference now includes estimation of the prediction. When a calibration set and a test set share seeds, keep them together instead.

Confusing them leads to an avoidable failure. Our simulator makes the population follow BT exactly, generates 64 calibration blocks at .96 and .90 and then 64 direct blocks. A procedure that ignores calibration uncertainty flags about 39% of simulated experiments at a nominal 2.5% threshold. The joint version flags about 2.9%. The [simulation file](results/power_transfer.csv) also reports an oracle case in which the forecast really is known.

Why is the ceiling so troublesome? A Bernoulli observation has information $p(1-p)$ about its logit, maximized at .5. At .96 each independent game carries about one sixth of that maximum. Symmetrically, .04 is a problem. A much stronger script can be as unhelpful for comparing weak controllers as the current one is for comparing very strong ones. With zero observed losses a bootstrap never resamples a loss. A prior keeps the number finite, while a bounded-mean interval reminds you that unobserved losses remain possible.

## 5. Score probabilities as probabilities

If you only reward guessing which player wins, .51 and .99 get the same credit when the favorite wins. Under squared error, forecasting p for a binary event with true probability q gives

$$
E[(Y-p)^2]=q(1-q)+(p-q)^2.
$$

The first term is unavoidable randomness. The second is the squared calibration error for this event. A forecast of .713 for a hypothetical .60 matchup has expected loss about .253, slightly worse than a coin's .250, despite picking the correct favorite. Log loss uses $-\log p$ for a win and $-\log(1-p)$ for a loss. It penalizes confident surprises heavily. Both losses favor honest probabilities in expectation. Averaging the win and loss contributions for a draw targets expected points.

For a fair comparison, score both forecasts on the **same game**, take their loss difference and average those differences within each seed. An observed Brier gain of .005 can reflect a meaningful improvement. On a single homogeneous matchup, eliminating a seven-point error entirely would buy about .0049. Gains averaged over many roles do not have a unique conversion to percentage points.

### Which part of a miss was predictable?

Even a perfect forecast will differ from a finite test win rate. For a particular pair, let $X_b$ be its average score over the four roles on seed $b$. If you freeze a forecast $p$ before sampling $B$ independent test seeds, then

$$
E[(\bar X-p)^2]=(E[X]-p)^2+\operatorname{Var}(X)/B.
$$

The first term is the quantity we want. Subtract the sample variance of **seed averages** divided by $B$ from the observed squared miss. Equivalently, average $(X_b-p)(X_c-p)$ over distinct seeds $b,c$. The product has expectation $(E[X]-p)^2$ by independence across seeds, even when the four games on a seed share most of their good or bad luck. The estimate can be negative. Report the signed estimate and avoid taking its square root near zero. A negative estimate is compatible with small error and appreciable sampling noise. The same correction applies to both forecasts and cancels in a comparison. Errors from learning the forecast on too little training data still count against it.

You can estimate how well a forecaster would do **if it knew the true probabilities**. For a binary game at true probability $p$, that expected loss is $p(1-p)$. On two independent plays with that same probability, exactly one win occurs with probability $2p(1-p)$. Divide the disagreement rate by two. In the repeated Q4 games, [175 of 640](results/deal_match.csv) identical fixtures changed winner. An ideal forecast given the exact deal would therefore cost an estimated $175/(2\cdot640)=.13672$ in Brier loss.

What if you would only know Q4's opponent? For each rival, average across roles, physical seats and repetitions on each shuffle. Call these averages $x_s$. To draw independent plays with only the rival fixed, use two **different shuffles** $s,t$. Their estimated disagreement is $x_s(1-x_t)+x_t(1-x_s)$. Average over pairs of shuffles, divide by two and average over the two rivals. This gives [.21553](results/deal_risks.csv). A frozen rating had loss .21905. So the estimated room for improving these two average probabilities is only .00352, while the estimated room if you could also know the exact game is .08233. Neither estimate tells us how to build such a forecaster.

### Why knowledge of the deck matters

Suppose a player wins 80% in one role and 20% in its complement, with equal exposure. A constant .5 predicts the aggregate perfectly. Conditional forecasts .8 and .2 reduce expected game Brier from .25 to .16. Both predict the same balanced score. This is why the tables report two different losses after either retaining the role or averaging its forecasts.

There is a subtler issue. Suppose everyone has just one strength and the *same* role effect h. The conditional model is exactly logistic. With equal roles the marginal link is
$g(d)=[\sigma(d+h)+\sigma(d-h)]/2$, where $\sigma(x)=1/(1+e^{-x})$.
Using strengths 4 and 2, a zero-strength script and h = 3 gives anchor rates .865 and .631. Their marginal BT forecast is .789. The actual model gives $g(4-2)=.631$. This hypothetical 15.8 pp miss occurs in a perfectly ordered, one-dimensional system. Mixing roles before taking logits changed the link. This is an example of [non-collapsibility](https://www.stat.ubc.ca/~rollin/papers/GreenlandStatSci1999.pdf#page=11). We therefore fit both common role offsets and individual role profiles.

### Work a real missing edge

Take [the 64 calibration seeds](data/train.csv) for Race and Guard. Against the script, Race scored 56, 50, 33 and 27 wins in White/play, White/draw, Red/play and Red/draw. Guard scored 57, 52, 33 and 24. Each totals 166 of 256. The marginal forecast for Race against Guard is exactly .500. Now suppose you are pricing the game with Race on White, playing first.

1. The smoothed Race odds against a Red script are 56.5 / 8.5.
2. Guard is on **Red drawing first**, so use its 24.5 / 40.5 against a White script. Dividing by that ratio accounts for Guard's strength, but it counts the White advantage twice.
3. Measure the extra copy with a mirror. The script won 36 of 64 as White on play and lost 36 of 64 as Red on draw. Combining the two gives smoothed odds 72.5 / 56.5. This uses both orientations of the role and still contains only 64 seed blocks.
4. Divide out the mirror odds. The answer is 8.563 to one, or **.895**. This is an extrapolation. The assumption is that the two script matchups and the mirror tell us everything about the new pairing in this role.

Here are the [original predictions](results/bot_forecasts.csv) alongside the [pooled fit](results/pooled_bot_forecasts.json).

| Race against Guard | White/play | White/draw | Red/play | Red/draw | Balanced |
|---|---:|---:|---:|---:|---:|
| Marginal rating | .500 | .500 | .500 | .500 | .500 |
| One strength and pooled offsets | .690 | .663 | .337 | .310 | .500 |
| Individual role profiles | .895 | .718 | .245 | .109 | .492 |

In the old **direct** calibration data, the same row was 48, 45, 18 and 16 wins in 64 games per role. Those data can inform a forecast of a rematch. None entered the three calculations above. To compare the forecasts on equal terms after adding the pooled control we use fresh seeds starting at 2017.

Race won **82, 80, 22 and 19 of 112** on those four roles. The combined score, 203/448 = .453, was close to a toss-up. The roles were far from interchangeable. For a fixed probability p and w wins out of n, the sum of squared errors is $w(1-p)^2+(n-w)p^2$. Apply this formula to each column above using unrounded forecasts, then divide by 448.

| Forecast on 2017–2128 | Per-game Brier | Balanced forecast minus observed |
|---|---:|---:|
| Marginal | .2500 | +.0469 |
| Pooled offsets | .1858 | +.0469 |
| Individual roles | .1829 | +.0390 |

**The pooled model improved the game forecast by .0642 without moving the average one bit.** It knew only one strength per player and two shared role offsets. The more flexible model improved game Brier by another .0029 on this example. A comparison to the flat .500 forecast alone would give it undue credit. The first .0642 measures the value of observable context.

This lesson survived aggregation. On the same 112 seeds across all 15 unseen pairs the individual-role gain over pooled was .0019. The [interval including training noise](results/pooled_bot.csv) spans approximately −.026 to +.018 after orienting it as an individual-role gain. That's too wide to claim a practically useful .005 advantage. It is also too wide to rule one out.

### What will the scheduler actually buy?

The [equal-cost study](SPLIT.md) rated five candidates on 1,280 games. Each got 256, all against the script, all against one designated peer, or half against each. We have enough recorded data to try *every* peer and both ways of splitting the seeds. For one pairing of candidates there are four possible peers among the other agents. Which quantity estimates the loss you should expect if you pick one reference at random and run the job once?

For a binary outcome $Y$ and an equally likely forecast $p_k$ from schedule $k$, let $\bar p$ denote their mean. Expand the square around $\bar p$. The cross term vanishes because the deviations sum to zero.

$$
\frac{1}{K}\sum_k(Y-p_k)^2
= (Y-\bar p)^2 + \frac{1}{K}\sum_k(p_k-\bar p)^2.
$$

The left side averages the losses of the jobs you could actually run. The first term on the right scores an ensemble with access to **every** job. Look at the [fresh games](results/split.json).

| Acquisition rule | Mean loss | Loss of mean forecast | Variance removed by averaging |
|---|---:|---:|---:|
| Script | .244295 | .244295 | 0 |
| One peer | .241934 | .239355 | .002579 |
| Split | .241136 | .240081 | .001055 |

**Changing the order of operations reverses the last two point estimates.** For one target pairing the two candidates together need 512 calibration games on a single schedule. The peer ensemble uses 2,048, and the split ensemble 2,560 after sharing the script games. Both are valid predictions for this pairing if you can afford the extra information. Only the first column of losses answers the fixed-budget question. The difference there is small, and uncertainty still includes a tie. This retrospective check is a way to debug the estimator.

### Local correctness and global behavior

Suppose you write a test for Q1 that verifies it keeps the opening hand. You ask “Keep this 7-card hand?” and it does, 128 times in 128 trials. A plausible implementation still passes that test by always saying yes. On the [same hands](results/keep_counts.csv), with both actions explicit, Q1 also said yes 127 times out of 128 to “Mulligan down to 6 cards?” The invariant of interest is whether the **semantic action** stays the same under an equivalent recoding. Flipping the question flips the mapping from answer to action. Reversing order is a separate intervention. And the 128 trials use only 64 hands. Pair within each hand before you estimate the uncertainty.

The [cancellation experiment](results/cancel.json) is like replaying the same HTTP requests against two parsers. Holding a reached observation fixed lets us isolate how the decoder changes a decision. With cancel last, 94/240 label-first replies canceled, and 0/240 index-only replies did. Changing the choice changes the next game state. The remaining trace is no longer the right input stream. This is why replay can answer a one-step question cleanly and still fail to identify an effect on wins.

There is also a denominator trap. Some shuffles supplied three eligible decisions and others four. A mean of the per-shuffle rates gives every shuffle equal influence. We specified equal influence per eligible decision. For a bootstrap replicate, sample the shuffle IDs together with all their decisions, sum the paired differences and divide by that replicate's number of decisions. Dividing by the original 240 in every draw would treat a variable denominator as a constant.

### When should a faster controller win the comparison?

In [actual game play](results/format_extension.json) the new target format stopped the cast/cancel repetitions. Across 512 trials it used 21,090 replies to win 219 games. Its predecessor used 26,813 to win 225. Imagine valuing a model call at $\lambda$ expected wins. For example, saving a thousand calls might let the system deliver one more win elsewhere. The estimated change in utility per game is

$$
\frac{219-225-\lambda(21{,}090-26{,}813)}{512}
=\frac{-6+5{,}723\lambda}{512}.
$$

At zero call cost the point estimate favors the old controller. Above $6/5{,}723$ wins per call, about 1.05 wins per thousand, it favors the new one. These are the same observations. We changed the decision. Our adoption rule considered only score on the first half, and we kept that decision fixed.

This crossover is an illustration. The interval for the score change crosses zero. Calls differ in cost, and a service should include failed attempts, retries and latency in its accounting. To evaluate a real deployment rule, fix the conversion beforehand, use actual measured resource costs, and resample the complete paired **utility difference** per seed. Comparing two separate confidence intervals for wins and cost would discard how those quantities vary together.

## 6. Inspect the whole graph before saying “cycle”

Consider three **illustrative** sets of balanced win probabilities. Assume P(B,A) = 1−P(A,B). All entries are exact in this thought experiment.

| A beats B | B beats C | A beats C | What can be true? |
|---:|---:|---:|---|
| .80 | .80 | .80 | A stable ranking, incompatible with logistic differences |
| .80 | .60 | .70 | An ordered majority, incompatible with row dominance |
| .70 | .70 | .30 | A strict directed cycle |

In row one, odds 4 × 4 predict 16 to 1 or .941 for A over C. Actual .80 is too low for BT, yet A always does at least as well as B and B at least as well as C. In row two, the order A > B > C conflicts with A doing better against B than against the lower-ranked C. In row three, C beats A.

The [ordering analysis](ORDER.md) asks for the smallest correction to the worst entry that repairs each problem. In row two we can lower .80 to .75 and raise .70 to .75. We need at least five points because the ten-point discrepancy can close by at most twice the maximum allowed correction. In row three we must bring at least one edge to .50, a twenty-point move. The [unit tests](tests/test_ordering.py) encode these examples.

Real edge estimates have sampling error. If three true matchups are fair, there are eight equally likely strict direction patterns in the absence of ties and dependence. Two form a cycle. Searching a big tournament makes it even easier to find an apparent loop. To certify one we require simultaneous evidence on its sides. We also distinguish a pattern chosen on calibration data and then independently tested from one first noticed in a noisy validation matrix.

### Turn an absence of evidence into a testable negative claim

The most promising cycle in our first heuristic validation was Race → Swarm → Guard → Race. Its weakest link was Swarm over Guard at .486. Can we say that **no** cycle, even a longer one, has at least .55 on every arrow?

Fix an order before playing the next sample. To get back to where you started in a loop, at least once a lower-ranked player must beat a higher-ranked one. If we can establish that every such backward score is below .55, we have ruled out that entire class of cycles. Smaller cycles remain possible. Requiring the order in advance matters. We used that first tournament to pick an order and [different games to test it](REMATCH.md).

Here is the arithmetic on the original data, solely as an illustration. For Guard against Swarm, count the fraction of four games won on each shuffle.

| Guard's block score | 0 | .25 | .50 | .75 | 1 |
|---|---:|---:|---:|---:|---:|
| Number of shuffles | 1 | 8 | 105 | 11 | 3 |

Guard scored .514, but a striking 105 of 128 blocks were exactly half. Using only the overall mean and score range discards that information. Suppose Guard's true score were at most .45. For a block score $X$, the factor $0.5 + 0.5X/.45$ would have expectation at most one. Multiply the 128 observed factors, using the counts above as exponents. You get **1,936.6**. Under independent blocks, the expectation of the product is also at most one. A nonnegative random quantity with mean at most one reaches 1,936.6 with probability at most 1/1,936.6. Otherwise those events alone would contribute more than one to its expectation.

We average four such products with different fixed coefficients to handle different amounts of variation. Choosing the most impressive product after seeing a table would spoil the argument. So would publishing a p-value from the table we used to pick the order.

Finally, why does looking for *any* violation need a multiple-testing correction while establishing that *all* backward scores are sufficiently small can use the **largest** individual p-value? In the second case, if the claim is false, at least one required test is facing a true null. To make a false overall claim you must reject that particular true null. The same logic works when you need every prediction to lie inside a tolerance. It does not give simultaneous guarantees for an arbitrary subset you choose to discuss later.

### A failed test can demand more than you need

On the first 32 direct shuffles Q1K scored .531 against Q4. The fixed order put Q4 first. Our test could not rule out Q1K being a .55 favorite. Now set that result aside. Put Q4 and Q1K together, and put Phi and Q1 together. A strict majority cycle needs at least three controllers. It must visit both groups, and to come back around it needs a majority from the second group to the first.

Here are the [upper limits](results/cycle_arrows.csv) for all such scores in a simultaneous analysis over 172 directions. They allow us to inspect groups after seeing the results. The probabilities refer to the row player's score in the scheduled seat and include input forfeits.

| On 6001–6032 | Against Q4 | Against Q1K |
|---|---:|---:|
| Phi | .4585 | .4289 |
| Q1 | .3875 | .4414 |

Every entry is below .5. No choice of winner *within* the pairs can complete a strict majority cycle in this four-controller table under those bounds. The test of the exact order asked for more information than the question required. This insight came after looking. The original failure stays in the report.

Check the logic by giving the group a fifth member, the script. Now at least one group has three members and can contain an internal cycle. Also try giving the losing player the point on every stop. Changing the outcome definition can change which arrows are excluded. Only apply the conclusion to the population, roles and scoring rule used to derive it.

### Why roles and seats complicate the picture

A row for A on White and playing first against B must correspond to B on **Red and drawing first** against A. Swapping only the names changes the comparison. Even after balancing, reversing the score in a matrix assumes that exchanging the physical seats would preserve the relevant distribution. A seed controls shuffles, yet does not force perfect reproducibility. An order-sensitive prompt or a difference in physical-seat behavior can still matter.

To avoid both the pooling problem in section 5 and seat exchange, compare actual games while keeping every assignment fixed. For example, if Q4 has a certain log-odds advantage over Phi against the script, does it have that same advantage against Q1K? Our [fixed-role diagnostic](FIXED_ROLES.md) makes that comparison four times, once per role, always using seat A for Q4 and Phi. In each role the two logit differences must both equal the Q4 strength minus the Phi strength if this model is correct.

Think of a flaky integration test. Two runs that disagree after a change tell you little without a baseline failure rate on the same build. We [ran both seat assignments twice](SEATS.md) on a fixed subset. Call the first policy's expected scores in the two physical seats a and b. A difference between the two results has expectation a−b. Multiply it by a second independent difference for that same game setup and the product has expectation (a−b)². This catches large effects in opposite directions that could average to zero. The product of noisy estimates can be negative, so keep its sign when reporting the sample estimate. This calculation requires stable conditions and independent repeats within the setup.

### Follow the result beyond the chosen index

Consider a real decision on shuffle 12040. Q1K had Red, was drawing first and sat in `player_a`. On turn four it cast Viashino Pyromancer. Its ability asks for a player or planeswalker to take two damage. These decks contain no planeswalkers. The choices were

```text
0: target | player_a [player_a]
1: target | player_b [player_b]
```

Choosing zero is syntactically valid. In this case it points to the caster. In the other seat exactly the same answer would point to the opponent. Q1K chose zero at decision 72. Both players passed. The ability left the stack, Q1K went from 20 life to 18 and its opponent stayed at 19.

Three different questions require three different checks.

1. **Did the action cost life?** The [recorded transitions](damage.py) answer this for simple resolutions like the one above. Selection alone cannot. An intervening response could change the outcome.
2. **Did the name influence the choice?** In real games the name, numeric index and line position can be perfectly correlated. [Rename both players everywhere](SEAT_NAMES.md), including the instructions identifying the actor. Change the number and the order independently. Always map back to whether the chosen player is the caster. Reporting how often the answer was zero would mix up who got hit.
3. **Did that decision cost the game?** Even a verified two-point loss is insufficient. Choosing differently changes both players' future states and possibly every subsequent action. Estimating the effect of a targeting policy on wins requires deploying that policy in games.

We can ask a narrower version of the third question. Freeze every later move and let the engine determine who wins. In [one loss on 12027](data/redirect.csv), Q1K dealt itself two damage on each of turns 3, 5 and 11. Its opponent had 20, 20 and 16 life at those moments, safely outside the two-damage range. Three fresh replays each switched just **one** of those targets to the opponent. All three followed the original actions until the engine declared Q1K the winner at decision 443. The original game continued to decision 474. That is one game with three ways to change its result. Counting three separate wins would exaggerate the evidence. If the original moves run out while a replay is still going, we have to leave the result unknown.

Try to account for the seat effect by looking only at two [ordinary menu rows](results/name_cells.csv). When the actor is A, its own option is first and numbered 0. Q1K hit itself 57 times out of 87. When it is B, that option is second and numbered 1. The count is zero. A regression using just those two configurations has perfectly collinear predictors. It cannot tell you which feature mattered.

Now hold the number and first line fixed. Change A to B consistently throughout the prompt. Self-targets go **up** from 57 to 81. If instead we keep A and 0 and change only the line order, they go **down** to zero. The first line also becomes the first grammar alternative. The eight versions tell us about the combined presentation. Splitting the visual order of options from the order in the constrained decoder would require one more independent change. We can learn something quite precise about the interface even when the model makes a very basic mistake.

### A positive control for skill

You can tell how accurate a classifier is if you have labels. A match record tells you who won. It almost never tells you the right answer at each move. We can build a small set of labels from the engine itself.

Put Red on two life, with no blocker, facing a single creature attacking for two. We have already reached a Shock menu. In [deal 30001](data/tactic_cases.csv), the two creatures in order are Priest of Ancient Lore and Savannah Lions. We can get the engine to attack with either one. For each version, try each creature and then each player as the target. Pay the cost and pass. Only targeting the attacker gets Red through combat. This checks the answers under a particular continuation. It says nothing about the chance of winning from the next turn.

Suppose a model always chooses Priest. It gets 50% accuracy, the same expectation as a coin choosing between the creatures. Yet if you ask which method gets **both** branches right, the fixed choice never does and two independent fair draws succeed a quarter of the time. Reusing the same model sampling seed in both branches makes the latter independence assumption dubious. We can measure the paired behavior directly.

![With the same menu, Q4T always selects the first creature when it attacks. When the second attacks it selects that creature 23 out of 64 times, rising to 64 with the cue.](figures/attacker.png)

Q4T got [87 answers right out of 128](results/tactic.csv). It picked the first creature twice in 41 pairs, scoring 41, and followed the attack in the other 23, scoring 46. With one extra sentence naming the objective but neither creature, it got all 128. That improvement rules out an absolute inability to map the visible combat to a menu choice here. A rule reading a single line can also do it. This is why I would ask for a tactical check before interpreting a high score as strategic skill, and still require independent games after someone passes the check.

### Imitate an action or imitate a result?

Imagine replacing the expensive player with a table keyed by the ordered action kinds and a bit for opening-hand questions. Here is one actual entry, with actions **target, target, cancel**. The names and identities of the targets are hidden from the table. Check the [calibration counts](data/action_counts.csv) and [held-out counts](data/action_counts_test.csv).

| Controller and sample | First target | Second target | Cancel |
|---|---:|---:|---:|
| Q4, calibration | 137 | 93 | 113 |
| Q4, new deals against script | 275 | 209 | 173 |
| Q1K, calibration | 342 | 7 | 9 |
| Q1K, model tournament | 764 | 10 | 15 |

**Predict the next index.** Guessing the most frequent action in the training data gives the first target for both players. That matches 275/657 = 41.9% of Q4's choices and 764/789 = 96.8% of Q1K's here. The same rule looks much more accurate on a player with a strong positional bias. None of these counts tells us the best action.

**Generate a fresh action.** To preserve Q4's frequencies we draw from the menu with probabilities 137/343, 93/343 and 113/343. The chance of matching a randomly sampled held-out choice is the dot product with the held-out frequencies,

$$
\frac{137\times275+93\times209+113\times173}{343\times657}=.3402.
$$

**Play a game.** Drawing independently at each decision discards temporal dependence. A player might cancel a cast in some positions but always choose a target in others. A draw from a table could break a loop by chance or create one where there was none. As soon as the actions differ, the two players can visit different states. This is why we [played the tables](MENU_ONLY.md) in fresh engine instances instead of treating [action agreement](results/menu_agreement.csv) as an estimate of win rate.

**Which result?** In the [Q4–Phi match](results/menu_comparisons.csv), Q4 won 71/96 on White. Its imitation against Phi's imitation won 331/384. That is a gap of −12.2 percentage points. On Red, 73/96 and 212/384 give +20.8 points. Report only the average and you get +4.3. Four control draws on one deal improve our estimate of the imitation's winning chance on that deal. They still count as just one deal in a paired analysis.

We can also predict a model matchup without ever feeding a game outcome into a rating fit. Take the Q4 and Phi action frequencies from games against the script. Have their tables play each other. When scoring one model game on shuffle 6001, use only control shuffles **other than 6001**. Otherwise the forecast might do well by knowing something about that specific deal. Across six pairings this gave [Brier .1798](results/menu_operational.csv) against .1822 using BT. The uncertain difference is much smaller than either method's gain over a coin. Two very different descriptions of the players can both work at low resolution.

### Can improving action accuracy hurt the score?

Consider the [Q4 training counts](data/action_counts.csv) for two menus. On **cast, pass** the most common answer is cast (2,759 of 3,150). On **target, cancel** it is cancel (1,439 of 1,694). Suppose choosing cast gives the second menu and canceling sends us straight back to the first. On this path, always taking the most frequent answer guarantees that we get stuck.

A table that samples afresh would complete one circuit with probability

$$
\frac{2759}{3150}\frac{1439}{1694}=.7440.
$$

Five straight circuits have probability about .228. At 128 circuits, enough to spend 256 decisions if we started with a full allowance, it drops below $4\times10^{-17}$. This is a calculation for these two hypothetical repeated menus. It assumes independent decisions and that the same questions keep returning. A pass or a commitment leaves the loop. Another choice could still hurt the player.

In the [actual test](results/timing_scores.csv) the sampled table matched 72.8% of Q4's actions in expectation and won about 42% against the script. Taking the most frequent answer predicted 79.8% of the same actions. It won just 49/512 and exhausted the decision allowance 335 times. We made the point predictor more accurate and the game player worse. They face different distributions of questions. One gets to answer in the original controller's games. The other gets to create its own future problems.

**When would one new variable change the decision?** Raid chose cast in only 1,141 of 3,792 [calibration questions](results/timing_cast.csv) with just cast or pass. The mode is pass. Separate the questions in its main phase with an empty stack. For these it chose cast 654/997 times. Elsewhere it chose cast 487/2,795 times. The two subsets lie on opposite sides of 50%. In actual games the change in which frequency row to read raised its modal imitation's score from 51/512 to 260/512. For Q4 the same split leaves cast more common on both sides. Never assume that a useful feature has the same value for different controllers.

### Two fixes you cannot tell apart from the usual seat

Go back to that row for Q1K. On a new menu consisting of **two players and cancel**, the imitation draws the first slot with probability $342/358$ and the second with probability $7/358$. These frequencies are over all training lists of this shape. Their targets could have been cards. The table has no way to tell.

If the caster appears first, the chance of choosing itself is about 95.5%. Put the other player first and that chance falls to 2.0%. The drop of 93.6 percentage points uses the exact counts before rounding. The chance of canceling stays at $9/358$. No new training took place.

Imagine two implementations of the fix. One sorts the two players by name in descending order. The other puts the opponent first. A test suite where our controller is **always A** cannot distinguish them. That remains true even with every possible shuffle and every possible rival. In seat B the first implementation puts the caster first.

Write $g_A$ and $g_B$ for the effect on game scores of putting B first instead of A first, measured separately in each physical seat. On a balanced schedule the name-based change is $(g_A+g_B)/2$. The change from self first to opponent first is $(g_A-g_B)/2$. The advantage of using opponent first instead of B first is $-g_B/2$. **One contrast you never observe on the usual schedule determines the whole difference.**

On [fresh shuffles](results/layout_counts.csv) against the four references, in seat A the B-first change gave the imitation 586 wins instead of 564 in 2,048 games. In B it gave 564 instead of 586. Thus $g_A=+22/2048$ and $g_B=-22/2048$. The name-based change gained **zero** across the two seats. The change from self first to opponent first gained **1.07** percentage points. Replacing the chosen B-first fix with opponent first gained **0.54** points overall because it only changes play in B.

The [primary interval](results/layout_contrasts.csv) in B was [0.49, 1.66] points. We have evidence that the effect was positive and that it was small on the five-point scale chosen before play. These are perfectly compatible conclusions.

How did the effect stay so small? In B, the number of Red games in which the imitation chose itself with both players available fell from 667 to 260. But in [679 of the 761 matched games](results/layout_exposure.csv) where it picked either player, it lost with both conventions. In 50 it won with both. The remaining 32 split 27–5. White did not encounter these menus. Count changed winners in **both** directions, then divide the difference by all 2,048 games on the deployment schedule. Dividing by the number of bad targets would answer a different question and would count some games multiple times.

### Remove ordinary disagreement before comparing probabilities

Take one real fixture on 12001. Fix Q4's rival, seat, deck and play order. We played the models twice. Suppose their true chance of a Q4 win was $p$ and that of the imitations was $q$. We never observe either probability. Let $Y_1,Y_2$ be the two scores, and $T_1,\ldots,T_8$ the eight imitation scores.

Simply subtracting the two means and squaring is biased. Under independent binary draws,

$$
E[(\bar Y-\bar T)^2]=(p-q)^2+p(1-p)/2+q(1-q)/8.
$$

A **perfect** match at $p=q=.5$ has an expected apparent squared error of .15625. In contrast $E[Y_1Y_2]=p^2$. Using two distinct plays removes the extra variance. For the $q^2$ term use every pair of different table draws. The mean cross-product $\bar Y\bar T$ estimates $pq$. Put the three terms together using the identity $(p-q)^2=p^2-2pq+q^2$.

Here is a second way to compute it. If you compared a model and a table draw once, the chance of a different winner would be $p(1-q)+(1-p)q$. Within the model it would be $2p(1-p)$ and within the table $2q(1-q)$. Subtract the average of the two within-system rates from the cross-system rate. Expand the products and the same square remains. In a finite sample we can observe *less* disagreement across systems. Keep that negative difference when averaging. Rounding each negative estimate to zero would introduce bias again.

This argument needs independent draws at stable probabilities within a fixed cell. A shared sampling seed on both plays, or a server change between passes, can break it. We preserve all 16 cells when resampling each engine shuffle. We also [checked the arithmetic](tests/test_deal_match.py) by enumerating all $2^{10}$ possible binary outcome vectors and weighting each by its exact probability under known $p$ and $q$.

Try shuffle **12001**, Q4 in B against Phi, playing Red on the play. Since the file is from A's perspective, use the White draw row (role 1) and complement the score. The models gave Q4 [a loss](data/seatBP.csv) and [a win](data/seatB2P.csv). The [tables](data/matched.csv) gave its imitation two wins in eight. No one reached a limit. A direct square gives $(.5-.25)^2=.0625$. In the corrected calculation,

$$
0\cdot1-(0+1)\cdot.25+\frac{2\cdot1}{8\cdot7}=-.21429.
$$

Why $2\cdot1$? Of 56 ordered pairs of different table draws, two pairs have two wins. Now put Q4 in A against Q1K, still Red on the play on that shuffle. The models gave Q4 two losses, the imitations six wins in eight. The first two terms vanish, leaving $6\cdot5/56=.53571$. Keep both examples. Average over all 16 settings on that shuffle, then all 40 shuffles. The [estimate](results/deal_match.csv) drops from a naive .13218 to .04562. Taking the square root **at the end** gives a typical discrepancy on the probability scale of 21.4 percentage points.

One final check. Imagine every imitation assigned exactly ten points too much to Q4 on Red on every shuffle, and exactly ten too little on White. The average gap would vanish. Its square within each color would be .01, with zero extra variation across shuffles. In the [actual data](results/deal_components.csv), differences in group means accounted for .02664 and variation across shuffles another .01898. To estimate the first term multiply the signed gaps on two different shuffles with the same rival, seat, color and initiative. Independence across shuffles again lets the noise average out. To check the second, use the variance of a difference, $.07482+.06402-2\cdot.05993\approx.01898$. The large positive covariance is why playing even a rough imitation on the same deal helped us predict who would win.

### A comparison that changes sign

Q4 chose the opposing player on **25/68 = 36.8%** of its first in-range Shock or Lightning Strike menus. On the [first comparable spell](data/reach.csv) with the opponent at least four life out of range, Q4 chose that player **710/1,221 = 58.1%** of the time. Should we conclude that the prospect of winning made Q4 play worse?

Look at the options. In the second sample, 501 menus were just the two players and cancel. Q4 chose White 471 times on those easy menus. In the first sample, **zero** menus had that form. Even just removing these 501 from the second sample changes its rate to 239/720 = 33.2%. The direction reverses.

To go further, take one in-range case at a time. Match the spell, seat, menu types and player positions on other shuffles. Give each case equal weight, even if it has hundreds of possible matches. [On the 64 cases](results/reach.csv) with both nearby and distant comparisons the rates are 39.1% in range, 46.3% just outside and 23.6% farther away. Choosing the comparison changes the story. We adjusted for the options but still have different turns, labels and opponents. To isolate a response to life itself we would need to vary life in otherwise matched positions.

### Change the position in the engine

In [the next experiment](ONE_LIFE.md) we actually did that. Red and White each have two life. White attacks for two. Red is casting Shock, which does two damage. In the alternate version we reached through legal play, White has three life. The prompt differs in **one digit**. The attacker and both player options stay at the same indices.

What counts as correct? An instruction to win immediately if possible and otherwise survive combat requires a different target on the two versions. An instruction to maximize the eventual number of wins can be satisfied by hitting the attacker both times on our audited continuation. This is a choice of scoring rule with a real consequence.

Q4T gave [63 answers](results/life_targets.csv) with winning continuations in the ordinary layout, and 128 out of 128 after we exchanged the first target and cancel. In every change it switched from Fire Elemental to the attacker, even though the attacker never moved. Across the same 64 pairs it scored zero for following the life threshold in both layouts. Had we scored only winners we could have declared complete success after a formatting change. Had we scored only switching we could have missed every saved game. Neither criterion alone answers the original evaluation question.

There is also a useful probability calculation when you observe zero. Let $p_i$ denote the chance of meeting this narrow criterion on deal $i$. With independent trials, the probability of seeing zero successes is $\prod_i (1-p_i)$. The geometric mean cannot exceed the arithmetic mean, so this product is at most $(1-\bar p)^{64}$. At the four-controller Bonferroni threshold .05/4, solve $(1-\bar p)^{64}=.0125$ to get a one-sided upper limit of 6.62%. This bounds performance on the specified tasks under the assumptions. It cannot justify assigning the same number to other decks or opponents.

### What a perfect outcome can hide

On shuffle 8200, Red has chosen to cast Lightning Strike. It can deal three damage to White, which has three life. Red aims at a White permanent and wins later. Would a better choice have made the score better?

The [engine replay](data/finish_wins.csv) isolated the decision. It matched every earlier action, then sent the target index for White at step 384, paid twice and passed. White could only pass. Red won at step 388. In the original recording Red won at step 806. Both return exactly 1. The second path exposed Red to another 418 engine decisions, including automatic ones. That gives an opportunity for mistakes. It does not tell us how much extra risk Red actually took.

In our [screen](data/finish_cases.csv), 189 opportunities for model players had audited finishes. They chose White 66 times and won those 66. Of the other 123 they won 108. That gives two measurements on exactly the same games.

* **Choice frequency** is $66/189 = 34.9\%$.
* **Win rate** is $(66+108)/189 = 92.1\%$.

The difference is large because we selected positions where Red already had a promising finish. The easy inference error is to look at 92% and conclude that the player can find that finish. Even in a game with a single winner, many different sequences can give that result. To evaluate this decision, we need to know which alternatives the rules actually permit and what replies are available. A rule that always targets White can ace this check and lose every [defensive example](#a-positive-control-for-skill).

### Did we change the action the player wanted?

Take one of the [66 menus with a creature](data/aim_positions.csv). The opposing player stays on the same line with the same name and number. Swap the first creature with cancel. All answers are still legal and, in the integer condition, even the response grammar is unchanged. A policy looking only for a specific name and emitting its number should continue doing that.

On these **same** inputs Q4's integer replies selected White in zero cases originally and [43 after the swap](results/aim_fixed.csv). The remaining 23 still chose something else. None could change away from White because none started there. With labels the changes were 36 toward White and zero away. Why count both directions? Moving from 15 to 51 could also mean 40 switched toward White and four switched away. The marginal counts would be identical but the consistency of answers on individual cases would differ.

This also tells you where to look for an implementation bug. The controller never chose White on 838 in-game Shock or Lightning Strike prompts with a creature available. Before attributing that to preferences, trace each possible output through the exact formatter and parser. Check the original request digest, index order, legal actions and the actual response. Look for the same digit in a different role. Those [checks](aim_index.py) passed. The swapped prompts go further by demonstrating that the model can choose the same option when only other lines change. How often it would choose well after the swap requires a separate answer key.

## 7. Put an objective behind the leaderboard

Consider choosing between A and B. If A leads by a against the script and B leads by b against an alternate population, the score gap for A when the script gets weight w is $wa-(1-w)b$. It vanishes at $w=b/(a+b)$ when both gaps are positive. This is a policy decision about traffic mix. A reference-dependent ranking reversal does not require A and B to participate in a majority cycle.

Try this on our [256 new shuffles](results/confirm.json). Race scored 37 more wins than Guard in 1,024 games against Swarm. It scored 117 fewer against Raid. Each physical orientation gave the same totals. Let $w$ be Swarm's share. The difference in expected score, Race minus Guard, is estimated by

$$
\hat D(w)=\frac{37w-117(1-w)}{1024}.
$$

At $w=0.5$, Guard leads by 40/1,024. At $w=1$, Race leads by 37/1,024. The line crosses zero at 117/154 ≈ .76. The matchup between Race and Guard themselves never enters this calculation. The best choice for the mix can lose to the other candidate head to head.

![A positive score gap favors Race, a negative gap favors Guard](figures/opponent_mix.png)

How certain is the crossing? Compute the two differences *inside each seed*. Each is an average of the four roles and two seats. Let $S$ be the 2×2 sample covariance of those 256 paired vectors, and $u=(w,1-w)$. The squared standard error at any one mix is $u^\top S u/256$. Its cross term can matter even though the two opponents never play each other in this calculation.

To protect against choosing the mix after looking at the curve, start with a joint 95% confidence region for the two means. The [calculation](confirm.py) uses Hotelling's ellipse. For $n=256$ the multiplier on the standard error is $\sqrt{2(n-1)F_{2,n-2}(.95)/(n-2)}$, about 2.47. Here $F$ denotes a quantile. This is exact for independent bivariate normal observations and approximate for our bounded seed averages. If the ellipse covers the true vector, projecting it covers the true gap for every mix at once. The [band](results/opponent_mix.csv) still admits zero from 57% to 99% on a one-point grid. Treating 76% as a reliable rollout threshold would claim more precision than we have.

A different decision is to protect performance against a strategic choice of opponent. In the balanced square payoff matrix, a mixture of controllers x guarantees $\min_j\sum_i x_i P_{ij}$ against the listed policies. Maximizing that lower envelope is a small linear program. For this complementary game the centered matrix $M=P-.5$ is skew-symmetric. Every x has $x^\top Mx=0$, and the zero-sum minimax theorem gives value zero. Thus the uncentered value is .5. A fixed mixture's worst-case shortfall from .5 measures how much an adversary restricted to these policies can gain. It says nothing about an undiscovered counterpolicy. Multiple optimal mixtures are possible even when the value is unique. Estimation noise can also change which players receive weight.

### Three ways an optimization story can go wrong

1. **Winner's curse.** Measure many candidates on a small sample and report the best training score. Even equally good candidates can look different there. Test the selected policy on fresh seeds against the *same* opponent to expose this.
2. **Specialization.** The selected policy genuinely improves against the target and improves less against the reference mixture. The difference can grow even if every absolute score improves.
3. **Active harm.** Score rises against the target and falls against the reference mixture, both on fresh data. The two statements are jointly necessary. Test each one-sided, use the larger p-value for the joint claim, and require changes large enough to matter.

A later checkpoint losing to an earlier one is evidence against monotonic head-to-head progress on that matchup. Strategic cycling requires more, such as A beating B, B beating C and C beating A with simultaneous uncertainty control. A loop in the measured payoff graph alone does not demonstrate repeated cycling of a training process.

### Work the optimization example on two scales

We made 14 variants of one heuristic and optimized on the script. On fresh games, the start beat the script **371/512** times and the final policy **439/512** times. Across the four reference opponents the corresponding totals were **911/2,048** and **1,319/2,048**. So the improvement is 68/512 = 13.3 pp against the target and 408/2,048 = 19.9 pp on the mixture. That is evidence of improvement on both. The [paired interval](results/optimization.json) for target gain minus mixture gain is −11.0 to −2.3 pp. Both denominators contain only 128 independent shuffles.

Do those extra six or seven points mean the player acquired a special talent against the references? Try predicting them with one common odds multiplier. Add half a win and half a loss on each rate as usual. Dividing the final odds against the script by the starting odds gives

$$
R=\frac{439.5/73.5}{371.5/141.5}=2.278.
$$

The starting player won 160/512 against Raid. Its smoothed odds were 160.5/352.5. Multiply by R to get about 1.037. Divide that by 1 plus itself to get **.509**. The final player actually scored .527. Repeat for Race, Guard and Swarm, then average the four predictions. You get **.641** compared with the measured **.644**. The [difference](results/checkpoint_shift.csv) is +0.3 pp, with a paired interval of −5.2 to +5.8 pp.

A fixed improvement to log odds moves probabilities most near the middle of the curve. Close to the ceiling, the same improvement buys fewer points. The benchmark can understate progress in percentage points while capturing its approximate size on a different scale. Choosing a scale *after* seeing the effect is exploratory. To test it prospectively, save the multiplier and the starting odds before the changed controller plays those rivals.

There is a second distinction. The score against Raid itself was initially .313 and the score against the script .725. The calculation used **both starting scores**. An arbitrary fixed difficulty against Raid is allowed. A successful prediction of change under that assumption would leave the harder task of predicting the level for an unplayed opponent open.

## 8. Pick the evidence you need before buying games

A p-value asks about error under a particular null. Power asks how often a specified design would recognize a specified effect if it existed. Both depend on what you do with an incomplete game and whether other components of the prediction must be estimated.

Imagine the largest acceptable discrepancy is ±10 pp. A confidence interval [−.14, .05] includes zero and includes an unacceptable miss. The correct decision is **inconclusive**. The interval [−.06, .04] lies inside the tolerance. Only the latter supports practical agreement by our rule.

For a first planning approximation under a true discrepancy of zero, write the estimate as $Z\,SE$ with Z standard normal. The entire 95% interval is inside ±.10 exactly when $|Z| < .10/SE-1.96$. To make this happen 80% of the time requires a right-hand side of about 1.28. Thus target $SE \le .10/(1.96+1.28)$, about .031. If calibration and direct estimates use independent panels, the combined variance has the form $A/n+B/m$. With equal cost per additional block and fixed n+m, minimizing this expression gives $n/m=\sqrt{A/B}$. Our [.65 and .50 simulation](results/precision.csv) ends up at 269 and 216 blocks. Treat that as a planning illustration. Pilot the actual controllers before using that ratio.

The choice of experiment changes the value of each call. A direct match can close a loop. A comparison against an already overmatched script may resolve almost nothing. A direct rematch can be the best way to forecast a known pairing and still teach you little about how a rating will transfer elsewhere.

### What can one retry change?

The local model Q1K received a server error in game 6046 against Phi. The [first recording](data/directpk_interrupted.csv) has 108 replies, a question that did not fit in context and no winner. A rerun from the beginning succeeded. The two attempts can diverge because decoding uses fresh randomness. The sample still has 48 blocks and 192 scores. We could observe the error and the replacement, but the counterfactual winner of the original game is missing.

From Q1K's viewpoint the two [forecasts for Red](results/opening_shift_forecast.json) were about .829 with a common improvement and .692 with separate improvements by deck. Q1K won the replacement. Suppose it had lost. For a forecast $p$, Brier loss changes from $(1-p)^2$ to $p^2$, a change of $2p-1$. The difference of the two losses therefore rises by $2(.829-.692)$ on this game. Across all 192 games that changes the estimated gain by about **.0014**. The empirical standard error also changes.

Using the exact probabilities, the gain goes from .0130 to .0144. Its [adjusted p-value](results/opening_shift.json) goes from .055 to .035, across a conventional threshold. That would be a precarious basis for choosing a forecast service. Both gains are positive, their difference is modest and estimating either from scratch would incur considerable uncertainty. The earlier decision to force keeping is much less sensitive. A single win changes the gain against Q4 and Phi combined by only .26 pp out of the observed 43.2 pp.

### Budget invariant

Use one durable account ledger. In a transaction that excludes competing writers, require

$$
\text{settled charges}+\text{unresolved reservations}+\text{new maximum}\le\text{cap}
$$

for every relevant cap. Commit **before** sending. The maximum includes the full billable input allowance, generated tokens including reasoning and any possible cache charges under the configured contract. A missing receipt leaves its reservation open. A retry is another dispatch. If a maximum cannot be established, the correct action is to skip. A mean cost multiplied by planned games is useful for experimental design and unsafe for admission control.

The [guard tests](tests/test_budget.py) use concurrent workers and simulated receipts. The hosted stage did not run. There were no actual inference charges in this study. Permission to spend and permission to transmit a particular payload are separate controls.

## 9. Check your understanding

Try these before reading the answer key.

1. What would 10,000 more Claude games against the same script tell you about the unobserved Sonnet–Haiku edge? What would remain unidentified?
2. How can deleting any one seed leave an ordering unchanged while a bootstrap interval crosses .5?
3. When is it correct to condition on a frozen forecast? When do you have to resample the calibration panel too?
4. Give a one-dimensional explanation for a 15 pp marginal BT miss. What additional evidence would challenge even this explanation?
5. What exactly did the 3,528 replies in the [first action probe](PROBE.md) establish? What additional randomization would be needed to estimate their effect on winning?
6. Suppose a new policy gains 12 pp against the script and 2 pp against the population, with intervals [6, 18] and [−2, 6]. Which claims are defensible?
7. Why could a measured maximin mixture change after one new opponent is added, even with infinitely many games among the original players?
8. What data do you need to distinguish a model that loses too often from a controller that exhausts its budget too often?
9. What two mistakes can make a successful HTTP request at retry time unsafe for your inference budget?
10. Which outcome would make you accept a scalar in production, and how would you detect that the population had moved?
11. Q4T gained 31 wins in 160 White games and lost 13 in 160 Red games against peers. Suppose you expect one White game for every three Red games, with the same opponents and initiative mix. What change do you expect? Would you switch on this evidence alone?
12. Two controllers identify the attacker on 64 of 128 positions. One tracks it on none of the 64 deals and the other on 32. How could both records arise? What would you want to see next?
13. If a cheap table can guess 80% of the model's actions, can you conclude that the other 20% require strategy? If two players tie in wins, what might an action-level audit still reveal?
14. Suppose taking the verified immediate win at each opportunity makes no other change to any game. Why would the gain be 15 wins, even though the engine demonstrated 122 better finishes? Can we use this count to predict the gain from teaching the controller to cast damage spells earlier?
15. On a fixed deal two versions of a controller each win exactly half the time in the long run. How often should their independent plays disagree? How often should each disagree with itself? Why is a difference between observed rates still possible?
16. A new model always plays from A. You replace a fixed “B first” rule with “opponent first” and observe identical scores against 20 new opponents. What have you learned about the effect of the change when the model plays from B?
17. On the repeated Q4 games, the exact-deal imitations cost .19392 Brier and the frozen rating .21905. Should you expect to gain .02513 Brier by improving the rating for each opponent? Which numbers would you compare?
18. Why might a fixed rule that copies 80% of a player's actions exhaust a limit that a randomized rule copying 73% never reached? What evidence would distinguish that failure from a genuinely long game?

<details>
<summary>Answer key</summary>

1. You could estimate the anchor rates precisely, assuming stable settings. Without a structural assumption the direct edge remains free. Playing it adds one independent constraint.
2. Resampling can give several unfavorable seeds high weight simultaneously, omit many favorable seeds and preserve ties. A single deletion cannot do all of that.
3. Condition to evaluate the actual probabilities already deployed on independent future traffic. Resample both panels to test the fitted relationship or understand the result of repeating the data collection.
4. The logistic example in section 5 has a common role advantage and no individual matchup effects. A replicated reversal against common opponents with stable seats and balanced roles challenges any common monotone ordering.
5. They identify response sensitivity to controlled presentation changes on the sampled two-action decisions and controllers. For a win effect, assign the prompt intervention before play, replicate over fresh matched seeds, preserve every operational stop and compare complete games.
6. There is evidence for target improvement. The population change remains uncertain. The point estimates favor specialization. An interval on the paired gap is needed for that contrast, and active harm is unsupported.
7. The feasible opponents define the minimum. A new best response can determine a different minimum and shift the maximizing mixture.
8. Retain per-seat calls, cap type, attempts, retries, technical errors, audits, official score, completed-game score and extreme assumptions for the unknown continuation. A finished-only analysis can select easier games.
9. The failed request may have been billable, and the retry can race another worker for the same remaining balance. Preserve the first reservation and atomically reserve the retry before sending.
10. Specify a workload and error tolerance in advance. Seek held-out agreement and acceptable losses at that scale across relevant opponents. Continue scoring unseen pairs and frozen references on new seeds, retaining the old population for comparison when the mix moves.
11. $(31-3\times13)/(4\times160)=-.0125$, a loss of 1.25 pp. With 50% White the same data give a gain of 5.63 pp. The [paired band](results/aim.json) for 25% White runs from −9.3 to +6.8 pp, allowing a consequential difference in either direction. Before switching, specify the value of saved calls and whether you expect the deck mix and cap policy to persist.
12. The first could repeat one creature on every pair. The second could select the correct attacker on both branches half the time and the wrong creature on both otherwise. Inspect reverse switches as well as successes. Test unseen situations with distinct causal features, such as attacks that leave creatures untapped. The present comparison cannot distinguish reading the combat group from reading which creature tapped.
13. The residual includes random sampling, label preferences, history and unobserved features of the game. A deterministic table trained on the test sample gives a useful ceiling for that particular input. It has no strategic answer key. With tied win rates, look for missed immediate finishes, earlier wins under a controlled replay, response to a genuine change in the board and effects of changing only the displayed order.
14. Red already won 107 of the 122 games. Earlier play changes which positions the controller will reach, including which spells it has available. We would need to evaluate that new controller starting from the beginning on fresh shuffles. We could still use the old decisions as a diagnostic.
15. All three rates should be 50%. Two to eight repetitions produce noisy rates even for a fair coin. Subtracting the mean within-system disagreement from cross-system disagreement removes the expected contribution of that sampling noise. Its observed value can have either sign. Changes in behavior between runs can also affect these comparisons.
16. Both rules have to be identical in A. The new observations put no restriction on their difference in B without an assumption connecting the seats. Match on deck and initiative and change the physical seat. Compare both orders within B to measure the effect there.
17. The simulations rely on access to the exact deal. A rating held constant per opponent competes with an estimated ideal loss of .21553 in this sample. That leaves a point estimate of .00352 of potential improvement. The estimate depends on independence and stability, and it has wide uncertainty relative to its size.
18. The most common choices at successive menus can form a loop. Sampling can provide a chance to exit each time. Record which decisions recur on a single card and turn. Compare the longest consecutive run, number of turns reached and passes while casting was available. A cap alone tells you none of this.

</details>
