# menu-taste

Can a model tell how a menu was composed? Each question shows a real catering menu with
one dish removed and asks which of four dishes was the one taken out. The three wrong
options are dishes of the same course from the caterer's *other* menus, so every option
is written in the same voice. What separates the right answer is fit: balance, pacing,
season, and service style.

- **Environment id:** `menu-taste`
- **Type:** single turn, multiple choice
- **Reward:** `correct_choice` (1 if the letter in `<answer>` tags is right); metric
  `answered` (a valid letter was given)
- **Data:** the real menu corpus and its question sets are private, shared under an
  NDA, and not in this repository. The package bundles a sample of 13 synthetic menus
  (93 questions) so the eval runs end to end; scores on it mean nothing.
- **Results:** none published. See [Results](#results).

Built on verifiers 0.4 (`verifiers.v1`): the package exports `MenuTasteTaskset` and
`MenuTasteEnv`. The env pins a plain chat: the `null` harness with no tools, the local
subprocess runtime, and one reply per question (`max_turns` 1). It refuses harnesses
that execute code, since a shell on the evaluator host could read the answer key.

## Install

Install from a clone of this repository, from its root, then check the bundled answer
keys without a model:

```bash
git clone https://github.com/jdblackstar/lab.git
cd lab
uv venv --python 3.12 && source .venv/bin/activate
uv tool install prime    # if the Prime CLI is not installed yet
prime env install menu-taste
menu-taste-validate      # valid_rate 1.0 in the run's summary.json
```

`prime env install` resolves the bare name `menu-taste` to `environments/menu_taste` and
installs into the active virtual environment. To work on the environment itself,
`cd environments/menu_taste && uv sync --extra dev` instead. To evaluate a model, see
[Reproduction](#reproduction).

## What the key is, and what it isn't

The prompt asks for the dish that "fits this menu's balance, flavors, season, and
service best." The key is the dish this caterer actually served. Those agree only when
the served dish was also the best fit. They differ whenever the client took the safe
option, the kitchen pushed a house staple, or two desserts were interchangeable. A model
that picks a better-fitting dish than the one served is marked wrong.

So accuracy measures agreement with one caterer's choices, not taste in general, and
it's bounded by how often a skilled person can recover those choices. That human
ceiling hasn't been measured yet. Until it is, an accuracy score can't tell a model
that is short on judgment from questions that have no fair answer. To measure the
ceiling, see [Measuring the human ceiling](#measuring-the-human-ceiling).

## Results

No model has been scored on the real question set yet, so there is no table here.
Scores on the bundled synthetic sample mean nothing; it exists for smoke tests. To make
the table, freeze a question set (next section), then run every model on it from
`environments/menu_taste`:

```bash
uv run menu-taste-results private/questions-v1.jsonl -m <model> -m <model> -r 3
```

This runs each model through the environment with prime-rl's eval (`-r` answers per
question, `-c 8` at a time, Prime Inference with `PRIME_API_KEY` by default),
decompresses the traces, scores all runs together, and writes
`private/results/questions-v1/results.md`. That file is the section to paste here. It
holds:

- accuracy with 95% intervals resampled by menu, next to the question set's stored
  no-taste baselines, with the bar to clear first;
- accuracy by course;
- accuracy on questions where the "most words shared with the menu" rule picks the
  answer, picks another option, or ties, and on questions whose answer shares no words
  with the menu, so a score can't come from that cue alone;
- which letters each model favors, and how often each pair of models chose the same
  dish.

The eval exits 0 even when rollouts fail. `menu-taste-results` counts failed rollouts
instead of scoring them, and exits 1 if any rollout errored or a run is incomplete.
Running it again reuses complete runs and repeats only the failed ones. Arguments after
`--` go to the eval unchanged, for example `-- --client.base-url <url>
--client.api-key-var <VAR>` for another OpenAI-compatible endpoint. Runs and traces stay
next to the question set, under `private/`.

To score Claude models at half price, send the calls through Anthropic's Message Batches
API with [`scripts/anthropic_batch_proxy.py`](../../scripts/anthropic_batch_proxy.py),
which serves chat completions from batches. Each answer waits for its batch, usually a
few minutes, so run many questions at once:

```bash
uv run ../../scripts/anthropic_batch_proxy.py --log private/batches.jsonl \
  --extra-params '{"thinking": {"type": "disabled"}}' &   # Haiku 5.5 thinks by default
uv run menu-taste-results private/questions-v1.jsonl -m claude-haiku-5-5 -r 3 -c 64 -- \
  --client.base-url http://127.0.0.1:8787/v1 --client.api-key-var ANTHROPIC_API_KEY \
  --client.skip-model-check --sampling.max-tokens 2048
```

`private/batches.jsonl` gets one line per batch with its token usage, for cost. Prime
Inference has no batch API yet, so models served there run at list price.

Scores from coding agents answering batches (see the appendix) come from a different
setup and don't belong in this table.

### Question difficulty

Each scored rollout records a match between the model and its question in the trace's
`info["match"]`: the model wins with the right letter, and the question wins with a
wrong or missing one. A failed rollout records none. Each match carries its menu as its
`cluster`, so rating intervals resample menus rather than questions cut from the same one. [`lab-ratings`](../../packages/ratings)
fits models and questions on one Elo scale, so each question gets a difficulty that
accounts for which models answered it:

```bash
uv run --project ../../packages/ratings lab-ratings private/evals \
  --anchor menu-taste=<model> --output private/question-difficulty.json
```

There is no `random` player here, so anchor on a model. A question's rating is the
level at which a model gets it right half the time. The fit ignores the 1-in-4 chance
of guessing right, so the hardest questions rate a little easier than they are, and
a question every model gets right or wrong is held near the anchor only by `--prior`.
Ratings carry no menu text, but keep them under `private/` with the rest of the run.

## How questions are built

Evals read a **frozen question set**, so every model and every run gets the same
questions, and which menus leave the machine is decided once. `menu-taste-questions
build` is the only way to make one:

```bash
cd environments/menu_taste
uv run menu-taste-questions build private/menus.jsonl -o private/questions-v1.jsonl
```

It also writes `questions-v1.meta.json`: the corpus hash, the build settings, and the
no-taste baselines for exactly these questions, which the score report shows next to
each model. The questions are deterministic. Rebuilding on a different day changes the
`created` date in the meta file.

| Option | Default | Meaning |
| --- | --- | --- |
| `--num-options` | `4` | Choices per question, including the right one |
| `--courses` | food courses | Which courses to hide, e.g. `--courses main dessert` |
| `--include-drinks` | off | Also hide cocktails, wine, and other drinks |
| `--max-per-menu` | none | Cap questions per menu |
| `--min-menu-items` | `4` | Don't ask about menus with fewer dishes (they still supply wrong options) |
| `--max-menus` | all | Ask about a seeded sample of menus; bounds how much of the corpus one run shows a provider |
| `--max-per-dish` | `2` | How many questions one dish can answer; house staples would otherwise dominate (`0` for no cap) |
| `--no-match-surface` | matching on | Stop matching wrong options to the answer's surface (description, dietary tags, popularity) |
| `--eval-fraction` | none | Write `<stem>-train` and `<stem>-eval` sets split by menu family (see [Training on this](#training-on-this)) |
| `--seed` | `0` | Option order and distractor choice |

The rules:

- Only `event` and `sample` menus become questions or supply wrong options. Packages and
  catalogs ("choose three of the following") list options rather than a composed meal.
- Wrong options are dishes of the same course from the same caterer, so in a pooled
  corpus, questions about one caterer's menus never show another's dishes. Unlabeled
  questions say the options come from "the same caterer"; labeled ones say "this
  menu's caterer". They never come from the target menu, from a near-identical
  version of it (half of the larger menu's dishes shared), or from dishes that resemble anything
  already on the menu.
- Wrong options match the answer's surface: whether it has a description, which dietary
  tags it carries, and how many menus serve it. When too few share its tags, the draw
  avoids leaving any one option alone with its tag set (one "(vegetarian)" among three
  "(vegan)"). A single dish answers at most two questions.
- Sections in `host_choice` mode, dietary alternates, kids' meals, and upgrades are never
  hidden.
- Menus are rendered the same way no matter the source format, and section headings are
  replaced with standard course labels. A verbatim heading like "Cheese Board" would give
  the answer away without any judgment.

### Building a corpus from raw menus

`menu-taste-ingest` turns a folder of menus in any format into one JSONL corpus. It
detects files by content, not extension, and handles PDFs (designed or scanned), phone
photos (rotation applied, HEIC supported), Word, PowerPoint, Excel event orders, CSV,
HTML, RTF, plain text, `.eml` emails with attachments, and ZIP archives. Legacy `.doc`
and `.xls` files work when LibreOffice is installed. Claude reads each document once and
returns structured menus.

```bash
cd environments/menu_taste
uv sync --extra ingest

uv run menu-taste-ingest inspect ~/menus/            # what was found; no API calls
uv run menu-taste-ingest run ~/menus/ -o private/menus.jsonl
uv run menu-taste-ingest stats private/menus.jsonl            # counts + question yield
uv run menu-taste-ingest render private/menus.jsonl           # read them back as text
```

Spreadsheets where each row is a menu of (title, description) column pairs, with
section headers written into the dish cells, import without any model:

```bash
uv run menu-taste-ingest layout private/raw/menus.xlsx --headers   # shows the first label row per sheet; check before sharing
uv run menu-taste-ingest import-grid private/raw/menus.xlsx -o private/menus.jsonl \
  --scrub-file private/scrub.txt --pairs 20
```

The importer reads headers ("FAMILY STYLE MAINS", "Passed Canapés") as course and
service, splits "SALAD COURSE: Frisée Salad" cells, reads dietary tags like "(VG/GF)",
reads "*GF" tags, treats "Ramen Station" as a sub-header when its dishes are listed
after it (and as the dish when nothing is), moves house bread and sides listed with
entrées into their own courses, moves boards and platters listed under a "passed"
heading to a display section, and stations and bars there to their own stations
section. Dishes the export filed under the wrong header move to their course: a dessert
station after the mains, a dessert in the bites, pasta or a late-night station after
the desserts, and the dish under a numbered course ("FOURTH COURSE"). A tart, cake, or
pie with savory words ("Onion & Comté Tart") isn't a dessert, and an "(AF)" dish is the
allergy-friendly alternate. Service notes stay out of the dishes: "Olive Oil on Each Table",
"CANAPÉS - PASSED", event times, guest counts, and "accompaniments" lines. It
leaves out vendor and staff meals, items the client provided, placeholders ("TBD",
"tasting only"), and exact duplicate rows. "Choose 4"
over a longer list marks a proposal (catalog). `--scrub-file` lists business, supplier,
and venue names to remove, one per line; it identifies the caterer, so keep it in
`private/`.

`run` is resumable and skips files it has already processed (matched by content hash),
so you can add files and re-run it. Raw model output is cached in
`private/.extract-cache/`. `run --batch` sends only documents that need model extraction
to Anthropic's Message Batches API at half price. It splits them into batches as needed
and waits for them (usually under an hour, at most 24). Batches don't support
server-side fallbacks, so a refused document fails and is listed in the review
file. Read `private/menus.review.md` before using a corpus: it lists
files that failed and menus flagged for possible client details.

By default it calls the Anthropic API (`claude-opus-5-5`, `ANTHROPIC_API_KEY`, with
server-side refusal fallbacks). Any Anthropic-compatible endpoint also works, for
example Prime Inference:

```bash
uv run menu-taste-ingest run ~/menus -o private/menus.jsonl \
  --base-url https://api.pinference.ai/api --api-key-env PRIME_API_KEY \
  --model anthropic/claude-opus-5.5 --no-fallbacks
```

### The menu format

Defined in `menu_taste/schema.py`. A menu is an ordered list of sections. Each section
records its role in the meal (`course`) and how it reaches guests (`service`), so one
record can describe passed hors d'oeuvres and a raw bar display, a family-style main
course, dessert stations, and a bar.

```text
Menu
  menu_id     string; required
  kind        event | sample | package | catalog | unknown
  title       generic title such as "Autumn Wedding Dinner", never a client or person name; optional
  service     plated | family_style | buffet | stations | passed | display |
              reception | drop_off | mixed | unknown
  event       event_type, meal_period, month, season, guest_count (banded)
  sections[]  course     hors_doeuvres, raw_bar, display, bread, soup, salad, appetizer,
                         pasta, intermezzo, main, side, cheese, dessert, late_night,
                         kids, cocktail, wine, beer, spirits, non_alcoholic, coffee_tea,
                         bar_service, other
              heading    the section heading as written, if any
              service    overrides the menu's (passed bites at a plated dinner)
              selection  all | guest_choice (entrée choice) | host_choice (pick 3 of 8)
              select_count  host_choice only: how many items the client picks
              items[]    name, description, dietary tags, role, pairing
  caterer     opaque label for the business that wrote it ("c1"); optional
  notes, source (sha256 content hash, media type, index, extractor model), warnings
```

There are no fields for price or client. `caterer` is only a label: menus without
one count as one caterer, which is how the current corpus and v1 question set load.
To pool a second caterer's corpus, label both and concatenate them:

```bash
jq -c '.caterer = "c1"' private/menus.jsonl > private/pooled.jsonl
jq -c '.caterer = "c2"' private/menus-c2.jsonl >> private/pooled.jsonl
```

## What it measures, and what it doesn't

It measures whether a model can pick, among same-course dishes in the same caterer's
voice, the one that fits a given menu. It does not measure writing or composing menus,
and a score only means something next to the no-taste baselines for the same questions.

`menu-taste-baselines` answers the questions with cues that need no taste (words shared
with the menu, description length, writing style, how common a dish is, ingredients tied
to the menu's stated season, the one option whose dietary tags differ, and how often the
corpus serves each option with the dishes shown) and with a model trained to combine
them, scored on held-out menus. Co-occurrence counts leave out the question's own menu
and its versions. A small menu wholly contained in one more than twice its size isn't a
version of it, so those counts can include the larger menu. The season rule only answers menus with a stated season and the
dietary-tag rule only questions with one odd tag set; the report says how many it covered when it leaves some
out. It runs locally and sends nothing anywhere.

```bash
uv run menu-taste-baselines private/menus.jsonl
uv run menu-taste-baselines private/menus.jsonl --no-surface-matching --max-per-dish 0  # the leaks
```

The best of these should stay near chance. Sharing words with the menu always helps a
little, because real menus repeat a theme (a summer menu uses watermelon twice).

The bar a model has to clear is the higher of the best single cue scored on every
question and the held-out combination; the report states it on top, and
`menu-taste-score` shows both rows with the bar first. Neither alone is enough: with few
questions the combination can't learn its weights and scores below the best cue, and
with many it can find what single cues miss. The best cue is chosen after scoring every
cue on the same questions, so the bar leans slightly high. The combination picks its
ridge penalty by cross-validation within its training menus, so its score stays held
out.

Season is different: it is part of what the task asks a model to judge, so wrong options
are not matched for it. The season row is a floor instead. Picking the option with the
most ingredients of the menu's stated season scores about 43% on the bundled sample, so
a model has to beat that to show judgment beyond knowing what is in season. A second
row infers the season from the shown dishes (at least two ingredients of one season,
more than any other), so it also covers menus with no stated season.

`menu-taste-score` splits each run by season cue: questions where the season (stated,
or else inferred) picks out one option by its ingredients and it is the answer, where
it picks out a wrong option, and where it picks out none. A model that only knows
produce scores well on the first row and at chance on the third; the third row is the
cleanest read on composition. The split reads the question text, so it works on frozen
v1 as is.

Option position can also carry a score: compare runs with different `rotation` values
(see [Reproduction](#reproduction)) to see how much.

## Measuring the human ceiling

To measure the human ceiling, give a person a seeded sample of questions without the
key and score their answers like any other run:

```bash
uv run menu-taste-batches human private/questions-v1.jsonl -n 50 --out private/human/chef-a
# the person fills in <answer></answer> under each question in private/human/chef-a/sheet.md
uv run menu-taste-batches collect private/human/chef-a -o private/runs/chef-a.jsonl
uv run menu-taste-score private/questions-v1.jsonl private/runs/chef-a.jsonl private/runs/<model>.jsonl
```

`sheet.md` is a plain Markdown file holding only the questions, which can be printed
or opened in any editor. No two questions on it reveal each other (the rule that
batches follow), so it holds fewer than `-n` questions when the set is too small; the
13-menu sample fits 12. Two people given the same `--seed` answer the same questions,
and the score report shows how often they chose the same dish. A blank answer counts
as unparsed and wrong.

When several runs choose the same wrong dish, either the key is unfair or they all
missed something. `--agreed-wrong` (two or more runs) writes those questions with the
key and the shared choice marked, for a chef to judge:

```bash
uv run menu-taste-score private/questions-v1.jsonl private/runs/a.jsonl \
  private/runs/b.jsonl private/runs/c.jsonl --agreed-wrong private/adjudicate.md
```

## Training on this

**What a model would learn.** The corpus is one caterer. The cheapest way to raise
reward on it is to memorize that caterer's habits: which dishes it puts together,
which it serves in spring, how its dish names are written. A model that learned only
that would score well on more of the same caterer's menus and know nothing about
composing menus. Taste would be the general part: a heavy main wants a light dessert,
courses shouldn't repeat a flavor, a passed course needs finger food, a summer menu
uses summer produce. Those rules also hold for other caterers. Reward alone can't tell
the two apart, so training on the whole corpus and scoring on it measures memory.

**The split.** `build --eval-fraction` writes separate train and eval sets:

```bash
uv run menu-taste-questions build private/menus.jsonl -o private/questions-v2.jsonl \
  --eval-fraction 0.5
# -> private/questions-v2-train.jsonl, private/questions-v2-eval.jsonl (+ .meta.json)
```

`--eval-fraction` is the share of questions whose families go to eval *before* eval
questions that show a seen dish are dropped. On a corpus where many dishes recur, the
drops can remove most of them, so the eval share that results is much smaller. Read
`eval_questions` and `eval_dropped_dish_seen_in_train` in the `.meta.json` for the real
split, and raise the fraction until eval holds enough questions.

- Whole menu families (a menu and its versions, the relation behind
  `related_menu_ids`, joined transitively over every menu, including ones too small
  to ask about) go to one side, so no eval menu or version of it is trained on.
- Each side's questions, wrong options included, are built from that side's menus only.
  Every eval option, right or wrong, is a dish the model never saw in training, so
  "pick the dish training never showed" can't find the answer. Eval wrong options are
  drawn only from dishes no training question shows, on its menu or as an option,
  matched as menu families match dishes (shared words, so "Tart of Quince" is "Quince
  Tart"). A dish on a training menu that no training question shows (a catalog, a
  menu too small to ask about or left out by `--max-menus`) doesn't count as seen and
  can be an eval option. An eval question is dropped if its answer is a seen dish, or if any option
  appears by name in a training menu or option list (case and spacing ignored, a
  longer name containing it counts). A dish renamed with new words ("Plum Galette"
  for "Plum Tart") still gets through.

Each `.meta.json` has a `split` block with the seed, menus and questions per side, how
many eval questions were dropped, and the largest family's question count. Versions
chain, so one family can hold much of a corpus; if it does, the split can't be
balanced. Baselines are recomputed per side. Eval questions draw wrong options from
fewer menus than an unsplit build does, so don't compare their scores with v1 scores.

**The transfer test.** Train on the train families
([`configs/rl/menu-taste.toml`](../../configs/rl/menu-taste.toml), or GEPA with
[`configs/gepa/menu-taste.toml`](../../configs/gepa/menu-taste.toml)). Then score the trained model
and the same model untrained on the eval families, on the same questions and rotations.
The RL config's eval runs before step 0, which gives the untrained number. Report both
with `menu-taste-score`, along with the eval set's baselines.

**What would count as transfer:** the trained model beats the untrained one on the eval
families, the 95% interval of the difference (resampled by menu) excludes zero, and the
gain shows up on most courses, not one. Accuracy should rise on the train families too.
If it rises there and not on the eval families, the model learned this caterer, not
composition. That outcome is plausible: eval menus show dishes it never saw, and
whatever general rules exist may be too weak in one caterer's data to learn from
binary rewards. A trained score that doesn't clear the eval set's best shortcut
baseline, or a gain that vanishes when the options are rotated, doesn't count either.

### Hosted training

A hosted run (`prime train`) sends the menus to Prime three ways: the package on the
Hub, the prompts its GPUs serve, and the rollouts its dashboard and Prime Traces keep.
Turning off Prime Traces removes only the last of these. So a hosted run on the private
sets uploads private data, which this workspace never does: train those on your own
GPUs, which sends nothing. The steps below are only for question sets cleared for
Prime, such as ones built from the synthetic sample.

`prime env push` uploads a wheel and a source archive of this folder. Both honor only
this folder's [`.gitignore`](.gitignore), not the repository's, which is why that file
excludes `private/` and `outputs/`. A hosted run installs the wheel, so the question
sets go into the wheel alone, and only for one push:

```bash
cd environments/menu_taste
# 1. Bundle two cleared sets into the wheel. Don't commit the pyproject change.
TRAIN=<cleared train set>.jsonl EVAL=<cleared eval set>.jsonl
mkdir -p menu_taste/data/private
cp "$TRAIN" menu_taste/data/private/train.jsonl
cp "$EVAL" menu_taste/data/private/eval.jsonl
cp pyproject.toml /tmp/menu-taste-pyproject.toml
sed -i 's#^packages = \["menu_taste"\]#&\nartifacts = ["menu_taste/data/private/*.jsonl"]#' pyproject.toml

# 2. List what the push would upload. The wheel should hold sample_menus.jsonl and the
#    two sets; the source archive only sample_menus.jsonl. Stop if anything else shows.
uv build -q --wheel -o /tmp/menu-taste-push && unzip -Z1 /tmp/menu-taste-push/*.whl | grep jsonl
uvx -q --from prime python -I -c 'import tarfile, tempfile; from pathlib import Path; from prime_cli.utils.package_archive import write_source_archive as w; print(*tarfile.open(w(Path("."), Path(tempfile.mkdtemp()) / "s.tar.gz")).getnames(), sep="\n")' | grep -E 'jsonl|private|outputs'

# 3. Push as PRIVATE. The CLI warns that the wheel has files the source archive lacks
#    and that hosted runs disable editable code; that is expected.
prime env push --visibility PRIVATE

# 4. Remove the bundled copies, the change, and the built wheels. The push itself
#    empties dist/ and builds the bundled wheel there, so dist/ must go too.
rm -rf menu_taste/data/private dist /tmp/menu-taste-push
mv /tmp/menu-taste-pyproject.toml pyproject.toml
```

Then edit a copy of the RL config as its comments say: point `questions_path` at
`package:private/train.jsonl` and `package:private/eval.jsonl`,
which read from the installed package's `data/` folder.

## Known gaps

- No human ceiling yet (see [What the key is](#what-the-key-is-and-what-it-isnt)). When
  several runs choose the same wrong dish, some questions may be honest toss-ups (one
  dessert bar against another). Score a person's sample, and have a chef judge the
  `--agreed-wrong` questions, to find out how many are unfair.
- One caterer. The schema can label a second corpus, but none exists yet.
- Frozen v1 predates two fixes, so it still has their problems until v2 is rebuilt
  from the corpus (`menu-taste-questions build`): boards and platters under a "passed"
  heading stayed in the passed section (40 questions, 10 where the board is the
  answer; `import-grid` now moves them to a display section), and wrong options matched
  whether the answer had dietary tags, not which ones. Re-import, rebuild, and rerun
  `menu-taste-baselines` before trusting v2.
- Frozen v2 predates the section fixes above. A four-model review of the 147 v2
  questions where every model chose the same wrong dish found 27 wrong keys, mostly
  from section errors; a rebuild from the corpus moves 23 of those dishes out of the
  slot they were asked from. Rebuilding changes which questions are drawn, so results
  on v2 don't carry over: rerun models on the rebuilt set.
- The real corpus mostly has no stated season, so the stated-season row covers few of
  its questions; use the inferred-season row there. On the bundled sample the inferred
  season matches the stated one on 77 of the 87 questions where it makes a guess.
- Only one task so far. Natural next steps: spot the intruder dish, and real vs. generic
  menus for the same brief.

## Reproduction

Evals run through prime-rl's `uv run eval` via
[`scripts/prime_rl_eval.sh`](../../scripts/prime_rl_eval.sh). Without a question set the
taskset loads 93 questions from a bundled sample of 13 synthetic menus, for smoke
tests. From the repo root:

```bash
scripts/prime_rl_eval.sh environments/menu_taste menu-taste \
  -m deepseek/deepseek-v4-flash -n 3 -r 1 -c 3 \
  --output-dir outputs/menu-taste --run.name smoke
```

The eval exits 0 even when rollouts error, so check
`outputs/menu-taste/smoke/monitors/file/traces/stream.index.jsonl` for `"ok": true` on
every line (`num_errors` counts the episode's errors).

Check the answer keys without a model (every gold answer must score 1, an empty reply
0) with `menu-taste-validate`, which runs `vf-validate menu-taste` on the local
subprocess runtime and refuses any other. Plain `vf-validate` checks the taskset, not
the env, so it ignores the env's runtime and defaults to hosted Prime sandboxes, two per
question; verifiers 0.4 gives a taskset no way to change that. Like `vf-validate`, it
exits 0 even when checks fail, so read `valid_rate` in the run's `summary.json`.

```bash
cd environments/menu_taste
uv run menu-taste-validate
uv run pytest
```

A real eval on a frozen question set (see [How questions are built](#how-questions-are-built));
`menu-taste-results` under [Results](#results) runs these steps for several models at once:

```bash
cd environments/menu_taste
uv run menu-taste-validate \
  --taskset.questions-path private/questions-v1.jsonl --output-dir private/validate

cd ../..
scripts/prime_rl_eval.sh environments/menu_taste menu-taste -m <model> -r 1 -c 8 \
  --env.taskset.questions-path "$PWD/environments/menu_taste/private/questions-v1.jsonl" \
  --output-dir environments/menu_taste/private/evals --run.name <run>
zstd -dc environments/menu_taste/private/evals/<run>/monitors/file/traces/stream/*.jsonl.zst \
  > environments/menu_taste/private/runs/<run>.jsonl
cd environments/menu_taste
uv run menu-taste-score private/questions-v1.jsonl private/runs/<run>.jsonl
```

Use `-n N` to ask the first N questions. Add `-s` (`--select.shuffle`) to shuffle the
question set before taking N. Set the shuffle seed with `--select.seed`.
`menu-taste-score` also reads the `traces.jsonl` a verifiers `run_eval` writes.

The taskset takes two arguments (`--env.taskset.<name>` for evals, `--taskset.<name>`
for `menu-taste-validate`; use dashes):

| Argument | Default | Meaning |
| --- | --- | --- |
| `questions_path` | `$MENU_TASTE_QUESTIONS`, then the sample | Frozen question set from `menu-taste-questions build`; `package:<path>` reads it from the package's `data/` (see [Hosted training](#hosted-training)) |
| `rotation` | `0` | Shift each question's options by this many places (1–3); comparing rotations shows position bias |

`menu-taste-score` reports accuracy with 95% intervals resampled by menu (questions from
one menu aren't independent), accuracy by course and by the word-overlap cuts under
[Results](#results), which letters each run favors, and for two or more runs on the
same questions, how often they chose the same dish and the accuracy difference with an
interval.

## Privacy

Every trace contains a whole menu.

- Prices, contact details, client, host, venue and company names, and exact dates are
  left out by the extractor and scrubbed again afterward. Possible names and events
  ("The Goldberg Wedding", "in honor of …") are flagged for review, not deleted.
- `environments/menu_taste/private/` is git-ignored. Keep real corpora, question sets,
  and scrub files there.
- Eval traces and validation output contain whole menus: keep `--output-dir` under
  `private/`, never pass `--monitors.prime` (it uploads traces to the Prime platform),
  and validate with `menu-taste-validate`, not `vf-validate`, so nothing runs in a
  hosted sandbox.
- Both ingestion and evaluation send menu text to model providers. Check that whatever
  agreement covers the menus allows that before running them. Don't push an environment
  that bundles real menus to the Hub as public.

## Appendix: answering in batches with coding agents

Not part of the eval. `menu-taste-batches` splits a frozen question set into files that
an agent answers several at a time, for example Claude Code subagents on a small model:

```bash
uv run menu-taste-batches write private/questions-v1.jsonl --out private/runs/haiku-r0
# each agent reads batch-NNN.md and writes answers-NNN.md (### q-id, reasoning, <answer>)
uv run menu-taste-batches collect private/runs/haiku-r0 -o private/runs/haiku-r0.jsonl
uv run menu-taste-score private/questions-v1.jsonl private/runs/haiku-r0.jsonl
```

Two questions from the same menu (or versions of it) never share a batch, since one
shows the dish the other hides, and no question shares a batch with one whose text
contains its hidden dish. Agents that can read files could read the answer key, so
make the question set and corpus unreadable (`chmod 000`) while they run, and check
afterward that each agent only read its batch and wrote its answers. Batched answers
come from a different setup than one-question API calls (a long context, a coding-agent
system prompt), so don't compare those scores with API eval scores. Keep batches
small (the default is 15): with 25 per batch, Haiku's accuracy dropped noticeably on the last
five questions of each batch.
