# Can a densely measured rating table be trusted for rematches? · 2026-12-29 20:10 UTC

The first validation panel is open. Its balanced log odds show significant departures, yet the best in-sample fit misses by only 4.79 percentage points (pp) on its worst edge. A single scalar might serve an engineering purpose on **this measured population**. Also, the strongest observed majority cycle falls short of .5. Simultaneous confidence boxes are wide. A stronger way to test for the absence of large cycles is to fix an order in advance and challenge it on new outcomes.

This secondary study uses actual repository ratings. Heuristic 9000-series games for [the split comparison](SPLIT.md) have begun. Only their progress and error counters are open. Neither confirmation arm has begun. The calibration outcomes of the local models are open, all direct scores still closed. The further 8,704 heuristic games below became feasible with the time extension. No additional model requests. The original forecasts, tests and samples stand. The questions here were selected after looking at the first heuristic results.

## Freeze

1. On **all** 10,752 heuristic games on 2001–2128 fit a single vector with `lab_ratings.ratings`, script anchor and the usual single virtual draw. Freeze its 21 probabilities. For perspective also freeze the package's star on the same six script edges and a smoothed rematch rate (one draw per pair). Only the dense fit has a formal accuracy test. The controls differ in cost and information. None of these rematch evaluations validates a forecast for a previously unplayed pairing.
2. Use the observed heuristic majority order **Raid, Tempo, Trade, Guard, Race, Swarm, script**, strongest first. For local models use **Q4, Q1K, Phi, Q1**, the script-score order. Exclude the script from the latter test since its games were used to pick that order. Treat the missing physical orientation as complementary. Check this assumption against the separately planned seat results.
3. Expect no cycle in either group with **at least .55 on all its arrows**. Expect less precision on the local panel. Predict that dense rating errors on all 21 heuristic rematches will fall inside ±10 pp by point estimate. Whether we can establish agreement on all of them is uncertain.

## Test data

Use seeds 9001–9256, four roles each and the first orientation, on all 21 heuristic pairs. The eight frozen confirmation pairs in A already have 256 blocks planned. The other nine non-script pairs have 128 each planned. Add 128 blocks (9129–9256) for those nine and 256 for each of the four missing script spokes. No cell replayed and no seat B sample added. The 21,504 games include 12,800 that also contribute to the two other comparisons. Use a fixed complete sample, original audit and retry rules, no selection based on outcomes. Freeze before any new fixtures for this extension. For the local-model order use the first 32 direct blocks, the common prefix guaranteed before the initial secondary runs. Also show the entire [timed common prefix](COVERAGE.md) descriptively if longer. This sensitivity does not change the original direct analyses. If a required sample is incomplete, mark the relevant claim inconclusive.

## One family of three secondary tests

* **Heuristic rematch agreement.** Require that every expectation lie strictly within ±.10 of its frozen package forecast. Require both tails for all 21 pairs. Take twice the largest one-sided p, capped at one, to require a full two-sided 95% interval inside the margin even before multiplicity adjustment. Report Brier, log loss, maximum and mean absolute discrepancy and each edge's interval. Condition on these frozen ratings.
* **No large cycle in the heuristic panel.** Require every backward score in the frozen order below .55. A directed cycle of any length must include at least one backward arrow. This is sufficient to exclude the specified cycles while permitting smaller cycles, ties and failures of strong stochastic transitivity. Failure of the sufficient condition says nothing affirmative about cycles. Use the maximum one-sided p over all 21 comparisons.
* **No large cycle in the four-controller panel.** The same test across the six model pairings. Only operational scores with the stated caps are tested.

For each claim, a true null entails at least one true component null. Rejecting all components then entails rejecting that one. No multiplicity penalty within this intersection–union test is needed to assert the **whole conjunction**. Apply Holm at .05 to the three resulting p-values. The component intervals are pointwise, with no claim of simultaneous coverage for individual selected edges. Do not interpret failure of agreement as evidence of a miss.

### Bounded scores

Use complete four-game block means $X_s$ in [0,1], with all matching across players preserved. For a null that the mean is at most $t>0$, average the following four nonnegative products over $\eta$ in {.25, .5, .75, .9},

$$
E_\eta(t)=\prod_s(1-\eta+\eta X_s/t).
$$

Each factor has expectation at most one under the null. Under independent blocks so does each product, hence also their mixture $E$. Markov's inequality gives a valid p-value $\min(1,1/E)$. For mean at least $t$ use $1-X_s$ and $1-t$. An impossible null has p zero. For a null mean exactly at zero, any positive observation contradicts it. Invert each monotone test at .025 to obtain pointwise two-sided 95% intervals. This fixed-sample version of [bounded-mean betting](https://doi.org/10.1093/jrsssb/qkad009) uses how concentrated the block scores actually are. Independence across pairings is unnecessary. Show ordinary block t intervals as a sensitivity. Use every omission for the worst absolute forecast error and largest backward score. No uniform claim about other policies, shuffles chosen adversarially, other games or all possible opponent populations.
