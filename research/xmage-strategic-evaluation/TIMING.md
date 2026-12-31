# Is the right action missing from the menu, or missing its moment?

**December 31, 2026, 09:10 UTC.** One follow-up to [the imitation results](POSITIVE.md). We already know the original, imitated and priority scores against the script on these 128 shuffles. We know the [unsplit frequencies](data/raid_counts.csv) and checked the names of XMage's main steps on private examples. We have yet to extract any timing splits, run any modal imitation, or play any games with an imitation using this feature. The repeated-deal test is collecting separately. All previous outcomes and tests stand.

## Why this comparison

Raid won 78.7%, versus about 31% when sampling actions from the corresponding menu. Q4 won 43.9%, close to its sampled imitation at about 42%. The most frequent training answer can predict about 80% of actual choices for each. This result is vulnerable to two objections.

* We evaluated a *sample* in the game and a different, modal, policy in the accuracy comparison. Perhaps independently sampling actions destroys coherent choices. Could always taking the most common action make up the lost ground?
* A menu can give the same options at very different times. Raid passed 2,651/3,792 times given just cast or pass in the training sample. Its modal answer would **never cast** on this menu. A controller might recover much of what looks like sophisticated behavior with one bit about when the decision occurs.

These are tests of a surrogate, with no new model replies. Where the original model actually went and what it chose are fixed. Q4 has [1,439 cancels to 255 target choices](data/action_counts.csv) given just target and cancel. A change to timing alone cannot change the modal answer to that question.

## Lock the feature and treatments

Split a menu **only when a cast action is offered**. At those decisions give the table one public bit equal to one if the acting player's own main phase is in progress **and** the stack is empty. Use `activePlayerId == player_id`, a step of `PRECOMBAT_MAIN` or `POSTCOMBAT_MAIN` and an empty `stack`. All are in the seat view. This roughly marks a chance to play a creature. It neither requires nor guarantees one is in hand. No card names, timing history, future actions, other labels, outcomes, actual player identifiers or deck identity are supplied to the policy. If the split has no training support, back off to the original frequency row. Keep the same priority fallback for a previously unseen list.

Take the same 256 training games per actor, 5001–5064, and the 512 original test games on 8101–8228. Recover cast choices from the retained Q4 transcripts. Repeat the eight-worker, CPU-only Raid games on the same shuffles to record the missing split. Require identical retained fields, unsplit counts and results for every Raid replay. Check that removing the new bit exactly reproduces the saved training and held-out action frequencies for all cast menus in both actors. Use the training observations only to estimate new probabilities. Keep verification replays out of the count of new independent games. Any failure to recover these data blocks the affected comparison. Keep failed checks, review the cause and document any change before proceeding. Freeze the table and manifest before the new comparisons.

| Use main phase bit | How to choose | Games per controller against the script |
|---|---|---:|
| No | Sample from training | Reuse the existing 2,048, including stalled histories |
| No | Most frequent answer | 512 new |
| Yes | Sample from training | 2,048 new |
| Yes | Most frequent answer | 512 new |

Always break modal ties toward the smaller index. Use the original Q4 and Raid table pseudorandom streams in the two sampling arms, keyed by actor, role, shuffle and draw. A change in the number of options, frequency denominator or history may make later draws diverge. Cross White and Red with play and draw in A on the same 128 evaluation shuffles. Both new styles get the same cap of 256 nonautomatic choices and the same continuation and prefix audit rules as in [the previous control](MENU_ONLY.md). No hidden scores filled in for stalled games. Keep any prior operational forfeit. Retain failures and retry a technical error on the same job only, after diagnosis. No retry of a blocker loop. Use independent practice seeds 99301–99309. Budget 6,144 new games plus 768 verification replays, roughly 2½–3 CPU hours with eight workers. No paid or GPU computation. Keep test outcomes closed until the entire schedule and prefix checks have finished. The analysis and training rule are fixed before recovering the split.

## How to judge it

**Primary.** For Raid, compare win rate with and without the timing bit under the **sampled** rule. This directly addresses the earlier large loss. I expect a positive change of at least five percentage points. Call an increase material if the estimate reaches five points and the two-sided 95% paired t interval excludes zero in that direction. Use a symmetric rule for a decrease. An interval inside ±5 points supports a small effect. Require at least 120 fully scored shuffles for that contrast, observed variation among complete shuffles and the same decision under any assignments to unresolved games. Otherwise inconclusive. Inference is conditional on the two fixed frequency tables and on this outcome-motivated choice of follow-up. This is a paired intervention on a previously measured sample, with no claim of prospective transfer to new deals or other opponents.

**Diagnostics.** I expect the timing bit to improve the ability to copy Raid's actions, and its modal version to outperform the untimed modal policy by at least ten points. Expect the modal imitation alone to do worse than sampling for both controllers. I expect more Q4 limit stops with modal choices and a smaller benefit from timing for Q4 than for Raid. In each group show the four scores, actions copied on actual test paths under both rules, coverage, casting frequency among fully audited games without stops, limits and stalls. Show the modal minus sampled effect with and without the bit, timing effects with each choice rule, and main timing effect by deck. Measures of individual actions are descriptive. Some imitation errors may be helpful and some may end a game. No general claim about predicting returns from action accuracy.

Use complete shuffles as paired units. Average within each role before averaging over roles. Report both extremes for unresolved scores, envelopes on the paired t intervals as in [the seat diagnostic](LAYOUT.md), 50,000 paired shuffle resamples, a complete-shuffle analysis, every individual deletion and point bounds if every limit also went either way. A missing baseline game can affect contrasts using that baseline but cannot affect a comparison of two fully observed alternatives. The main contrast is the only decision test here. Keep the other comparisons descriptive.
