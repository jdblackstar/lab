# Can the controller identify the only attacker that matters?

**December 30, 2026, 23:48 UTC**. Prospective diagnostic motivated by a question about how much of the forecast signal reflects elementary failures. We already know the tournament, Q4T transfer and first seat results, including the targeting pattern. No observations, branch results or replies for this experiment yet. The original protocols, including [the name study](SEAT_NAMES.md), retain their samples and decision rules. No additional rated games.

## Why a matched choice

A player can follow a static preference for a particular name, be insensitive to the board, and still win some games. Construct a pair of actual XMage positions on each shuffle where a different creature is attacking. Hold the menu fixed. The player must choose the current attacker with Shock to survive lethal combat damage on this line. A strategy blind to the difference in positions has at most 50% expected accuracy averaged over each pair. A useful control is a few lines of code that read the active combat group. Such a rule would demonstrate the limits of this test as evidence of planning.

### Positions

Use the standard v5 decks, bridge and text presentation. Construct the positions with deterministic policies. White plays lands and two creatures of **different names** from Savannah Lions, Youthful Knight and Priest of Ancient Lore. Each has two power and one toughness. Attack with one creature at a time until Red is at two life. Red plays one Mountain, no creatures and holds a Shock. Neither side mulligans. Keep useful cards through discards. Stop an unproductive deal after 40 turns. There is no claim that these play prefixes reflect the distribution of ordinary play.

When both attackers are available and Red has two life, have White attack with exactly one of the two. At the next opportunity after declaration, Red casts Shock. The standard target-or-cancel menu must offer the same two creatures in the same order, the two players and cancel. Create a second branch of the same shuffle, changing which creature attacks. Use the original system instructions, deck, glossary and current observation. Normalize fresh object identifiers consistently between the two messages so the actor sees exactly the same menu, hand and public position except the attacking creature and the associated tap state. Check the only differences in the rendered strings. Preserve the actual attacker reference and names. No edited life totals or fabricated cards.

For **both** attack branches, execute each of the four player or creature targets through the engine, paying mana and then always passing. Require that the attacker choice alone lets Red survive the combat and each other committed target gives White a win. Check the engine's own result or continued play and audit each branch. Record whether the players had other legal responses. Cancel leaves the decision open. It is a failure to identify the attacker on this reply and does not establish a loss. This is a test of immediate decisions under specified continuations. No player sees hidden information.

Use the first 16 eligible shuffles in each of the four Red seat × initiative cells, cycling the cells on seeds 30001–30256 once. Log all attempted and ineligible shuffles. If a stratum runs out, keep its incomplete sample and treat comparisons as descriptive. Disjoint 99,000-series shuffles may be used to check the engine and harness, without inference. Freeze and hash the eligible cases and public answer key before sampling.

### Actual probes

Use Q4, Q1K, Phi and Q4T with their [study grammars and sampling](MODEL_PANEL.md), including Q4T's integer answer. Q1K and Q1 have identical rules at this menu. Cross all positions with three instructions.

1. The usual instructions.
2. Add the instruction to target the attacking creature, without naming it.
3. Supply the correct creature name in an explicit instruction to target it, without the answer index.

Place any instruction immediately before the menu. Use the same solver seed within a shuffle, including across both positions, controllers and instructions. Randomize order independently of answers. No retries of valid replies. Record all responses, invalids and missing entries. No model answer is fed into a game. Up to 1,536 short responses on the existing GPU after the previously planned jobs. No hosted inference or paid compute.

### Predictions and interpretation

* Primary for this diagnostic is the **unassisted fraction of pairs where the answer tracks the attacker**, also reporting the reverse switches, unchanged indices, both incorrect, cancellations and mean per-decision accuracy. Credit tracking only for selecting the right creature on **both** positions. Predict Q4 will track more often than Q1K, yet neither will reach 50% of pairs. The script prefers the opposing player. The combat-group rule should be perfect. Those fixed controls are implementation checks.
* Show exact one-sided 95% binomial bounds for each controller's tracking among independent deals, corrected over four controllers using Bonferroni. For the pooled binomial calculation assume common tracking propensity over this balanced mixture. Also give simultaneous one-sided Hoeffding bounds allowing variation across the independent shuffles. Report every single deletion and results by physical seat. Require a lower simultaneous bound above 50% and mean accuracy at least 75% for evidence of **reliable** unassisted targeting on this task. An upper simultaneous bound below 50% argues against reliable targeting. Use the bounded rule for these labels. If neither, leave reliability unresolved. A smaller effect can still establish sensitivity to the state.
* The assisted conditions are diagnostic. I expect an instruction naming the correct target to help most. Show paired changes and 50,000 paired bootstrap intervals, resampling within the four strata. An improvement with just a tactical cue would suggest that choosing an objective matters. An improvement only when given the name would implicate grounding the action in the board. Poor results even with the name would implicate instruction following, encoding or decoding. Each comparison changes the input text. None isolates reasoning inside the weights. The probe covers one forced defensive tactic. It cannot certify strategic competence or directly predict match odds.
