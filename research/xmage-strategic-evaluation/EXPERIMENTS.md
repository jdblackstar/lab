# Experimental log

All times UTC. [Protocol 1](PROTOCOL.md) is the initial frozen design. Subsequent entries distinguish exploratory analyses, prospective tests and deviations.

### 2026-12-29 07:13–07:19 · Inventory and design

Created isolated branch research/xmage-strategic-evaluation-20261229 from clean main ef6285b. Read workspace instructions, environment and ratings source, model pilot and proxy. Checked live PRs #73–76 by GitHub CLI after the connector failed to find even known PRs. Local remote-tracking tips were stale. Did not apply or edit them. SHA-256 of the v5 JAR starts 01807a4d, build metadata 430edda4. Java 21.0.13.1 available outside PATH. Pinned prime-rl checkout exists. The only workspace eval is an OpenAI dry run. See protocol for additional local archive inventory. Inspected filenames, run settings and controller metadata only for possible holdouts. No inspection of their winners, summaries, stream status, lengths of play or ratings.

The default script is a weak single opponent with answer-order and timing biases. The game pairs repeat shuffles across seats and agents. Models may differ in settings, context, attempts and provider failures. The star cannot test additive odds. A fixed ordering of physical seats could matter, an easy opponent compresses differences, and selection on a small fixed sample can mimic improvement. These threats motivated the separate tests, independent seed sets, mirror and sensitivity analyses.

Read official pricing and model documentation. A metadata-only GET of the configured OpenAI model list confirmed access to both named candidates. No inference or new paid compute. No existing batch ledger present at inventory. Initial cumulative incremental spend $0, outstanding $0, nominal remaining $50. No Anthropic key in this project's environment. No external credentials imported.

### 07:20–07:24 · Reproduction and archive predictions

Initial protocol recorded at 07:20:33 UTC, commit a53ad0f. Offline uv could not lock its read-only cache, then could not resolve the cached matplotlib wheel. Installed isolated Python 3.12 dependencies via PyPI and locked them. First sandboxed vf-validate failed creating its runtime cache. Rerun with cache access yielded one unchecked gold and noop each, no errors, valid_rate null. This revision has no task-level checks. This is not validation of gameplay. Instead, played a v5 scripted benchmark smoke on 99001 (341 decisions, 343 snapshots, Python audit passed), then ran scripts/smoke_xmage_poc_eval.py with the pinned prime-rl runner on 99002, benchmark self_play with injected invalid replies. Its 72 local endpoint requests passed history, deck, HTTP-vs-prompt, fallback and audit assertions.

Regenerated the four published scores, one-draw anchored ratings and six direct forecasts from the CSV (historical.py, 50,000 joint resamples). One additional calibration panel was opened as planned, random vs scripted first 200 only. Scripted won 183 with no draws. Before test inspection, the scripted forecast for the next 800 is 183.5/201 = .912935, alongside the original .90. Using only the 84 games on seeds 11–31, the supplementary Haiku 5.5 and Sonnet 5.5 medium forecasts are 76.5/85 = .900000 and 80.5/85 = .947059. The 100-row 5.5 summary files have fields for auditing historical completion. They are not independent extra games.
