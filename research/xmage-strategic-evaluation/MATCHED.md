# Can conditioning on difficulty rescue a single strength? · 2026-12-29 11:04 UTC

The historical loss overlap suggests a different way to use a common opponent. Race and Guard tie on the calibration spokes. Some historical pairs split very few games. Fitting a marginal rate per actor ignores which **exact same shuffles in the same roles** they win. Add one diagnostic to test whether eliminating a shared difficulty term helps. No new games. This is motivated by the archives, heuristic training and Q4 calibration. The primary comparisons stand unchanged.

## A conditional model

For player $i$ and anchor cell $c$ (one seed, deck and initiative), assume that the probability of beating the script is $\sigma(s_i-d_c)$. Suppose the outcomes for the players are independent given that scalar difficulty. For the subset $W$ of winners, conditional on its size $k$, the common difficulty cancels,

$$
\Pr(W\mid k)=\frac{\exp(\sum_{i\in W}s_i)}{\sum_{|A|=k}\exp(\sum_{i\in A}s_i)}.
$$

Multiply each Bernoulli odds once for each winner. Every subset of size $k$ has the same multiplier $\exp(-kd_c)$ and the same product of loss probabilities. This is the conditional likelihood idea of [Andersen (1970)](https://doi.org/10.1111/j.2517-6161.1970.tb00842.x), with controllers on the estimated side of a [Rasch model](https://w.cs.cas.cz/comps/PsychometricsBook/chapters/chapter7/chap7_irt.html). Unanimous cells contribute no information. Maximize summed conditional log likelihood minus $\tfrac12\sum s_i^2$ for finite estimates. Include a draw via equal fractional weighting of the two binary possibilities, independently for each drawn actor. Use only script spokes, with no mirror or direct results in fitting.

The scalar predictor is $\sigma(s_i-s_j)$. Linking it to an actual game is an **additional hypothesis**. A contest conditional on exactly one winning against the script has different rules from playing one another with complementary decks. Even if the logit model holds on the spokes, heterogeneity in direct games could attenuate the resulting odds. The fitted strengths depend only on actor win totals and the histogram of $k$, so this restriction cannot encode arbitrary interactions or distinguish players with equal totals. Conditional independence can fail badly for related or deterministic policies.

## Freeze and assessment

Use the original 64 calibration blocks. Around 3,300 heuristic validation games have been collected, with no winner inspection. Fix the heuristic estimates before seed 2065 and score on 2065–2128 only. Fit the local version from all four calibration arms after the Q1K choice freeze and before launching direct play, then score on the common direct prefix. Also compute the six missing archive probabilities retrospectively. Expect conditioning to spread apart historical estimates for pairs with many shared losses. Predict **worse** balanced Brier than marginal BT on the heuristic sample due to overshooting. Direction uncertain for local models.

Report the informative fraction of cells, probabilities, pointwise training intervals, error on balanced pair means, Brier and log gains against the ordinary script star. Use 20,000 whole-seed refits and independent resampling of validation blocks, equal weighting over pairs. Retain paired conditional intervals as well. Use the original .005 Brier scale for orientation. This exploratory comparison does not add a rejection decision.
