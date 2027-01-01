# Secondary validation of selected matchups · 2026-12-29 08:08 UTC

The artificial panel is still calibrating. I have seen its progress counters and key columns only. These plans precede reading the scores. The primary simultaneous 21-edge cycle test stands. This addition makes the planned new-seed check on interesting reversals concrete, without selecting an opponent from the evaluation results.

Using **calibration outcomes only**, choose each of these candidate patterns maximizing the weakest signed probability margin. Break ties by the first enumeration in policy order as in DESIGN.md. For a reversal, the two margins are A minus B vs the script, and B minus A vs the specified other reference. Roles get equal weight. For the cycle, use each directed win rate minus .5. Retain the best candidate even if the calibration margin is negative.

* Two distinct non-script policies A, B. Other reference is a uniform draw from the other four non-scripted actors.
* Same search, but choose one other non-scripted reference from the remaining four.
* One directed three-cycle in the seven-player panel, considering both orientations.

Freeze the exact choices with the forecasts before the validation panel. On untouched 2001–2128, each pattern is a conjunction. Use the maximum one-sided paired seed t p-value over its component margins, then Holm over these three selected tests. Require all estimated validation margins to reach .05 for a practically interesting supported pattern. Show the raw scores and the mixture fraction at which expected ranks tie when it exists. This secondary test has different coverage from requiring *all* edge directions in the validation graph to be certified simultaneously. Look for first-seat and color dependence before claiming robust reversal. A scoped ranking flip need not be an ordinal cycle.

Also freeze a restricted maximin mixture fitted to the balanced calibration payoffs, the calibration champion vs scripted and the uniform distribution. In a complementary seven-action game with .5 on the diagonal the centered value is zero by skew symmetry. Evaluate the score shortfall relative to .5 against every pure response on the separate validation panel. Give bounds simultaneous across the 21 mixture-by-opponent cells. This estimates vulnerability within this restricted game. Do not infer full-environment exploitability, a unique training solution or equilibrium selection. Other support and mixture checks are descriptive.
