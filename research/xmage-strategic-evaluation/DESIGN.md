# Heuristic design addendum · 2026-12-29 07:29 UTC

Written after infrastructure smokes on 99001, 99002 and 99011 and archive reanalysis, before any calibration, validation, or search on analysis seeds. The code in this commit defines the policies exactly. This plan supplements [Protocol 1](PROTOCOL.md).

## Agents and data

All six alternatives are deterministic conditional on the delivered seat view and last own selection, aside from engine ordering. None reads seed, opponent identity, files, the other hand or the environment's internal state. They share rough one-on-one combat arithmetic (including the two natural fliers and first strikers), public-target and card-priority rules. They can miss combined blocks, protection colors, legality subtleties, damage or lethal. Even an apparently stronger rule can harm performance. No lookahead, hand model, extra payoff signal or retrospective changes to the policies. Scripted is the unmodified advance_action. Exclude perfect-information MAD from this equal-information panel, and use the recorded random-vs-scripted series as a floor check only.

| Focal name in pair order | Attacks | Blocks | Burn | Tricks | Keep lands | Curve |
|---|---|---|---|---|---|---|
| Race | All | Lethal defense | Face | Early | All | Small |
| Raid | All | Trade | Kill then reach | Combat | 1–5 | Large |
| Guard | Safe | All | Hold for kills | Combat | 2–4 | Large |
| Trade | Accept trades | Trade | Kill then reach | Early | All | Small |
| Tempo | Press a lead | Safe | Hold for kills | Combat | 1–5 | Large |
| Swarm | Go wide | Lethal defense | Face | Combat | 2–4 | Small |
| scripted_v1 | Host script | Host script | Host script | Host script | All | First offered |

An earlier named policy occupies player_a for the 21 unordered pairs. Every seed gives that player White/play, White/draw, Red/play, Red/draw. The calibration mirror uses scripted on both sides. All 21 edges get opposite physical seats on the first 16 validation seeds (2001–2016), with the same named deck and play order, for sensitivity only. Store factor, audit, score, length and behavioral counters per game, retain representative recordings privately, discard fresh bulk files only after a successful projection audit. Failed cases leave diagnostics and a ledger and may be resumed. A finite safety limit of 8,000 prompts is an error. Do not sample until a preferred outcome occurs.

## Predictions and tests

* Expect Raid and Tempo to outperform the script. Expect a positive star Brier gain from role conditioning, and expect dense scalar forecasts to improve marginal predictions over a single anchor. No quantitative matchup forecasts from intuition beyond .5 as a neutral reference. Freeze fitted probabilities after calibration before test. Per-forecast uncertainty is conditional on these policies. Calibration bins have fixed width .2. For the primary comparison use the paired t on seed means of the 60 within-seed losses, two-sided, plus bootstrap resampling the two panels independently. Use conservative .025 as well as the preplanned Holm test if model play is feasible.
* Conditioned star uses the four deck × order strata, one virtual draw per training cell, a scripted mirror symmetrized across complementary roles (White/play ↔ Red/draw, White/draw ↔ Red/play), and the formula in common.role_star. Compare with a coin, mirror only, marginal star and role-averaged star. For a second shared-opponent design fit logit strengths from every calibration edge except the predicted one. Use one virtual draw per non-anchor vs scripted. With roles, use one strength per player and role, subtract the adversary in the complementary role, and shrink logits with an L2 penalty of 0.5 times their sum of squares. Add a separate matchup alternative with the same role terms plus antisymmetric interactions of policy traits (attack × block, burn × block, timing × attack, one-hot levels, script its own level). Fix an L2 penalty of 16 times the sum of squared interaction coefficients. These are structured extrapolations. Estimate direct repeat performance from that pair's training data as a separate seen-pair comparison only.
* On test data use two-sided t intervals with Bonferroni across all 21 balanced edges to qualify majority directions. Inspect conditional cycles as secondary, with a correct complementary-role interpretation. Check for stability under seat reversal, and avoid calling a balanced cycle universal across decks. Other residuals, mixtures, edge subgroups and simple Nash calculations are exploratory.
* Analyze a complete prefix if resources force it. Any technical faults affecting a specific controller systematically require explicit discussion, even when replacements succeed.

## Fixed-target selection

Start is a distinct observation-only policy with trade attacks, all blocks, face burn, early tricks, no mulligan and large curve. Optimize against scripted alone on 32 common training seeds 3001–3032. At each of the following stages compare every candidate changing only that field with the incumbent on the same four games per seed. Reuse exact duplicates. Maximize mean score. Keep incumbent on ties, then prefer the first option listed. Retain all scores. No optimization on the reference population or validation seeds.

1. Keep rule in loose, normal, strict.
2. Attack in trade, all, safe, wide, lead.
3. Burn in face, kill, hold.
4. Blocks in all, trade, safe, lethal.
5. Trick timing in early, combat.
6. Curve in large, small.

Freeze the resulting trajectory before 4001–4128. If a change exactly matches a reference policy, use that self-play edge and flag it. Equal references are Race, Guard, Raid, Swarm. Put the checkpoint in seat A against each and the script, and put the later checkpoint in A against each earlier one. An unchanged incumbent is the same policy, so use its earlier results, with .5 for a structural self-comparison. Test active harm with paired seed t bounds, one-sided .05 for target gain and reference drop jointly, and bootstrap the gap. Use the same familywise standard for checkpoint cycles as for panel cycles, with the actual number of distinct checkpoint pairs. This is one specified optimizer on one training panel, not an estimate across training histories.
