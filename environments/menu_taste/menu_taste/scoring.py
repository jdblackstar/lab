"""Read answers and score a run against a frozen question set.

    menu-taste-score private/questions-v1.jsonl private/runs/haiku-r0.jsonl [more runs]
    menu-taste-score private/questions-v1.jsonl run-a.jsonl run-b.jsonl \\
        --agreed-wrong private/adjudicate.md

A run is the episode JSONL of a verifiers v1 eval on the question set (``traces.jsonl``,
or prime-rl's ``monitors/file/traces/stream/*.jsonl.zst`` once decompressed), or a
JSONL of ``{id, rotation, completion}`` (what ``menu-taste-batches collect`` writes).
A run may answer each question several times (``-r``). Intervals are bootstrapped by
menu, since questions from one menu aren't independent. Rollouts that errored (the
model call failed) are counted, not scored.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from .baselines import bar, infer_season, season_pick, words
from .cloze import LETTERS, MISSING_MARKER
from .questions import load_meta, load_question_set, rotate
from .schema import Season

_ANSWER = re.compile(r"<answer>(.*?)</answer>", re.IGNORECASE | re.DOTALL)
# Match a choice marker, never a stray article in prose or a dish description.
_LETTER = re.compile(
    r"^[\s*_`\"'(\[]*(?:I\s+(?:think|choose|pick)\s+)?"
    r"(?:(?:(?:the|my)\s+)?(?:options?|choices?|answers?)\b(?:\s+is)?\s*:?)?"
    r"[\s*_`\"'(\[]*([a-z])(?=\s*(?:$|[.)\]:,*_`\"'–-]))",
    re.IGNORECASE,
)


_SEASON_LINE = re.compile(r"^Season: (\w+)$", re.MULTILINE)
SEASON_CUES = (
    "season points to the answer",
    "season points to a wrong option",
    "season singles out no option",
)


def season_cue(rec: dict) -> str:
    """Whether the menu's season (stated, or else inferred from the shown dishes) picks
    out one option by its ingredients, and whether that option is the answer."""
    menu_text = rec.get("menu_text") or ""
    m = _SEASON_LINE.search(menu_text)
    try:
        season = Season(m.group(1)) if m else infer_season(words(menu_text))
    except ValueError:  # a Season: line that isn't one of ours: infer from the dishes
        season = infer_season(words(menu_text))
    pick = season_pick(season, [words(o) for o in rec.get("options") or []])
    if pick is None:
        return SEASON_CUES[2]
    return SEASON_CUES[0] if pick == rec.get("answer_index") else SEASON_CUES[1]


def extract_letter(text: str, num_options: int = 4) -> str | None:
    """The letter in the last <answer> tag: "B", "(B)", "**B**", "B) Plum tart",
    "Option B", "Options B", "The answer is B" all read as B. No tag, or no valid
    letter in it, is no answer."""
    tags = _ANSWER.findall(text or "")
    if not tags:
        return None
    m = _LETTER.match(tags[-1])
    letter = m.group(1).upper() if m else None
    return letter if letter and letter in LETTERS[:num_options] else None


def _content_parts(content) -> list[str]:
    if content is None:
        return []
    if isinstance(content, str):
        return [content]
    if isinstance(content, dict):
        return _content_parts(content.get("text") or content.get("content"))
    if isinstance(content, (list, tuple)):
        out: list[str] = []
        for part in content:
            out.extend(_content_parts(part))
        return out
    return [str(content)]


def completion_text(completion) -> str:
    if completion is None:
        return ""
    if isinstance(completion, str):
        return completion
    if isinstance(completion, dict):
        messages = completion.get("messages")
        if isinstance(messages, list):
            completion = messages
        else:
            completion = [completion]
    if not isinstance(completion, (list, tuple)):
        return str(completion)
    texts: list[str] = []
    for m in completion:
        if not isinstance(m, dict):
            continue
        if m.get("role") not in (None, "assistant"):
            continue
        texts.extend(_content_parts(m.get("content")))
    return "\n".join(t for t in texts if t)


def load_run(path: str | Path) -> list[dict]:
    """[{id, rotation, completion, error}] from a verifiers v1 traces.jsonl (one
    episode per line) or from a JSONL of ``{id, rotation, completion}``. ``error`` is
    true for a rollout that failed (e.g. the provider refused the request); evals exit
    0 even then."""
    rows, _skipped = _read_run(path)
    return rows


def _read_run(path: str | Path) -> tuple[list[dict], int]:
    """The run's rows and how many lines or traces were skipped as malformed."""
    if str(path).endswith(".zst"):
        raise ValueError(
            f"{path} is compressed; prime-rl writes its traces as zstd. Run "
            "`zstd -dc <out>/<run>/monitors/file/traces/stream/*.jsonl.zst > run.jsonl` "
            "and score run.jsonl."
        )
    rows: list[dict] = []
    skipped = 0
    with open(path) as f:
        for line in f:
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                skipped += 1
                continue
            if not isinstance(r, dict):
                skipped += 1
                continue
            if "traces" in r and "task" in r:  # verifiers v1 episode
                try:
                    part, bad = _episode_rows(r)
                except (KeyError, TypeError, AttributeError):
                    skipped += 1
                    continue
                rows.extend(part)
                skipped += bad
            elif "completion" in r:
                rows.append(
                    {
                        **r,
                        "completion": completion_text(r["completion"]),
                        "error": False,
                    }
                )
            else:
                skipped += 1
    valid = [
        r
        for r in rows
        if isinstance(r.get("id"), str)
        and r["id"]
        and type(r.get("rotation", 0)) is int
    ]
    return valid, skipped + len(rows) - len(valid)


def _episode_rows(episode: dict) -> tuple[list[dict], int]:
    """The episode's answer rows, and how many of its traces were skipped as malformed."""
    import verifiers.v1 as vf

    data = episode["task"]["data"]
    failed = episode.get("ok") is False or bool(episode.get("errors"))
    row = {"id": data.get("id"), "rotation": data.get("rotation", 0)}
    rows: list[dict] = []
    skipped = 0
    for trace in episode.get("traces") or []:
        if not isinstance(trace, dict):
            skipped += 1
            continue
        try:
            trace_failed = trace.get("ok") is False or bool(trace.get("errors"))
            rows.append(
                {
                    **row,
                    "completion": vf.Trace.model_validate(trace).last_reply,
                    "error": failed or trace_failed,
                }
            )
        except ValueError:
            skipped += 1
    if not episode.get("traces"):
        rows = [{**row, "completion": "", "error": True}]
    return rows, skipped


def grade(records: dict[str, dict], run: list[dict]) -> list[dict]:
    """Per answer: which option (in the question set's original order) was chosen.

    Run rows the question set doesn't know, or that are malformed, are skipped."""
    out = []
    for r in run:
        if not isinstance(r, dict):
            continue
        try:
            rec = records.get(r.get("id"))
            if rec is None:
                continue
            rotation = r.get("rotation", 0)
            options, answer = rotate(rec, rotation)
            letter = extract_letter(r.get("completion") or "", len(options))
            chosen = None
            if letter is not None:
                shown = LETTERS.index(letter)
                chosen = (shown + rotation) % len(options)  # back to stored order
            out.append(
                {
                    "id": r["id"],
                    "menu_id": rec["info"]["menu_id"],
                    "course": rec["info"]["course"],
                    "letter": letter,
                    "chosen": chosen,
                    "correct": chosen == rec.get("answer_index"),
                    "answer_letter": LETTERS[answer],
                }
            )
        except (KeyError, TypeError, IndexError, ZeroDivisionError):
            continue
    return out


def bootstrap(values: dict[str, list[float]], reps: int = 2000, seed: int = 0):
    """Mean with a 95% interval, resampling whole menus."""
    groups = list(values)
    sums = np.array([sum(values[g]) for g in groups])
    counts = np.array([len(values[g]) for g in groups])
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(groups), size=(reps, len(groups)))
    stats = sums[idx].sum(1) / counts[idx].sum(1)
    return sums.sum() / counts.sum(), *np.percentile(stats, [2.5, 97.5])


RULE = "most words shared with the menu"
CUTS = [
    "answer shares the most words with the menu (rule right)",
    "another option shares more words (rule wrong)",
    "answer tied for the most shared words",
    "answer shares no words with the menu",
]


def word_cuts(rec: dict) -> list[str]:
    """The sensitivity cuts a question falls in, by the no-taste cue "most words shared
    with the menu", computed on the dish lines and options the model is shown."""
    menu = set().union(
        *(
            words(line[2:])
            for line in (rec.get("menu_text") or "").splitlines()
            if line.startswith("- ") and line[2:] != MISSING_MARKER
        )
    )
    options = rec.get("options") or []
    shared = [len(words(o) & menu) for o in options]
    index = rec.get("answer_index")
    if not isinstance(index, int) or not 0 <= index < len(shared):
        return []
    answer, best = shared[index], max(shared)
    if answer < best:
        cuts = [CUTS[1]]
    elif shared.count(best) == 1:
        cuts = [CUTS[0]]
    else:
        cuts = [CUTS[2]]
    return cuts + [CUTS[3]] * (answer == 0)


def _accuracy(graded: list[dict], fmt="{:.1%} ({:.1%}–{:.1%})", empty="–") -> str:
    if not graded:
        return empty
    by_menu = defaultdict(list)
    for g in graded:
        by_menu[g["menu_id"]].append(float(g["correct"]))
    return fmt.format(*bootstrap(by_menu))


def _accuracy_pair(graded: list[dict]) -> tuple[str, str]:
    """The accuracy cell and the interval cell, built separately."""
    if not graded:
        return "–", "–"
    by_menu = defaultdict(list)
    for g in graded:
        by_menu[g["menu_id"]].append(float(g["correct"]))
    p, lo, hi = bootstrap(by_menu)
    return f"{p:.1%}", f"{lo:.1%}–{hi:.1%}"


def agreed_wrong(graded: dict[str, list[dict]]) -> dict[str, int]:
    """Questions every run answered where every answer, across all of each run's
    rollouts, chose the same wrong dish: {id: the option (stored order) chosen}."""
    by_run = []
    for g in graded.values():
        picks = defaultdict(set)
        for x in g:
            picks[x["id"]].add((x["chosen"], x["correct"]))
        by_run.append(picks)
    shared = set.intersection(*(set(r) for r in by_run)) if by_run else set()
    out = {}
    for qid in sorted(shared):
        picks = set().union(*(r[qid] for r in by_run))
        if len(picks) == 1:
            ((chosen, correct),) = picks
            if chosen is not None and not correct:
                out[qid] = chosen
    return out


ADJUDICATION_HEADER = """# Questions every run got wrong the same way

Runs: {runs}.

The key is the dish this caterer actually served; the prompt asks for the dish that
fits the menu best. For each question, judge whether the key is clearly
the better fit (`key`), both fit about equally (`either`), or the runs' choice fits
better (`chosen`), and write it after "Verdict:".
"""


def adjudication_sheet(records: dict[str, dict], wrong: dict[str, int], runs) -> str:
    parts = [ADJUDICATION_HEADER.format(runs=", ".join(runs))]
    for qid, chosen in wrong.items():
        rec = records.get(qid) or {}
        options = []
        for i, option in enumerate(rec.get("options") or []):
            mark = (
                " (key: served)"
                if i == rec.get("answer_index")
                else " (all runs chose)"
                if i == chosen
                else ""
            )
            options.append(f"{LETTERS[i]}. {option}{mark}")
        course = (rec.get("info") or {}).get("course")
        parts.append(
            f"\n---\n\n### {qid} ({course})\n\n"
            f"{rec.get('menu_text')}\n\nOptions:\n" + "\n".join(options) + "\n\nVerdict:\n"
        )
    return "".join(parts)


def scoring_questions(questions: str | Path) -> tuple[dict[str, dict], int]:
    """Questions with a usable answer key and menu cluster, plus the number skipped."""
    records: dict[str, dict] = {}
    skipped_questions = 0
    for r in load_question_set(questions):
        if not isinstance(r, dict):
            skipped_questions += 1
            continue
        info, options, index = r.get("info"), r.get("options"), r.get("answer_index")
        if (
            isinstance(r.get("id"), str)
            and r["id"]
            and isinstance(info, dict)
            and all(
                isinstance(info.get(k), str) and info[k] for k in ("menu_id", "course")
            )
            and isinstance(r.get("menu_text"), str)
            and isinstance(options, list)
            and 2 <= len(options) <= len(LETTERS)
            and all(isinstance(option, str) for option in options)
            and type(index) is int
            and 0 <= index < len(options)
        ):
            records[r["id"]] = r
        else:
            skipped_questions += 1
    return records, skipped_questions


def report(
    questions: str,
    runs: list[str],
    labels: list[str] | None = None,
    agreed_wrong_out: str | None = None,
) -> str:
    records, skipped_questions = scoring_questions(questions)
    if not records:
        if skipped_questions:
            raise ValueError(
                f"question set {questions} holds no valid questions with 2..26 options"
            )
        raise ValueError(f"question set {questions} holds no questions")
    k = len(next(iter(records.values()))["options"])
    labels = labels or [Path(r).stem for r in runs]
    if len(labels) != len(runs) or len(set(labels)) != len(labels):
        raise ValueError(
            f"need one unique label per run: {len(runs)} run(s), labels {labels}"
        )
    graded: dict[str, list[dict]] = {}
    errored: dict[str, int] = {}
    skipped_rows: dict[str, int] = {}
    for label, path in zip(labels, runs):
        rows, skipped = _read_run(path)
        graded[label] = grade(records, [r for r in rows if not r["error"]])
        errored[label] = sum(r["error"] and r["id"] in records for r in rows)
        skipped_rows[label] = skipped + len(rows) - len(graded[label]) - errored[label]

    lines = [
        (
            f"Question set: {Path(questions).name}, {len(records)} questions, "
            f"{k} options (chance {1 / k:.0%})"
        ),
        "",
        "| Run | Answered | Accuracy | 95% interval (by menu) | Unparsed | Errored |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for label, g in graded.items():
        unparsed = sum(x["letter"] is None for x in g)
        asked = len({x["id"] for x in g})
        answered = f"{asked} of {len(records)}"
        if len(g) != asked:
            answered += f" ({len(g)} answers)"
        acc, interval = _accuracy_pair(g)
        lines.append(
            f"| {label} | {answered} | {acc} | {interval} | {unparsed} | {errored[label]} |"
        )
    baselines = load_meta(questions).get("baselines", {})
    skipped_baselines = 0
    if not isinstance(baselines, dict):
        skipped_baselines = 1
        baselines = {}
    base = {}
    for name, b in baselines.items():
        if isinstance(b, dict) and all(
            type(b.get(key)) in (int, float) and 0 <= b[key] <= 1
            for key in ("accuracy", "low", "high")
        ):
            base[name] = b
        else:
            skipped_baselines += 1
    for i, name in enumerate(bar(base)):
        b = base[name]
        lines.append(
            f"| baseline{' (bar)' if i == 0 else ''}: {name} | all | "
            f"{b['accuracy']:.1%} | {b['low']:.1%}–{b['high']:.1%} | | |"
        )

    def table(title, column, groups, of):
        """Rows of accuracy per group; ``of(x)`` is the group of a graded answer."""
        lines.extend(["", f"{title}:", ""])
        lines.append(f"| {column} | Questions | " + " | ".join(graded) + " |")
        lines.append("| --- | --- |" + " --- |" * len(graded))
        for group, n in groups:
            cells = []
            for g in graded.values():
                hits = [x["correct"] for x in g if of(x) == group]
                cells.append(f"{np.mean(hits):.0%} ({len(hits)})" if hits else "–")
            lines.append(f"| {group} | {n} | " + " | ".join(cells) + " |")

    courses = Counter(r["info"]["course"] for r in records.values())
    table("By course", "Course", courses.most_common(), lambda x: x["course"])
    # Season is part of what the task asks about, so this splits rather than removes it:
    # a model strong only on the first row knows produce, not composition.
    cues = {i: season_cue(rec) for i, rec in records.items()}
    counts = Counter(cues.values())
    table(
        "By season cue",
        "Season cue",
        [(c, counts[c]) for c in SEASON_CUES],
        lambda x: cues[x["id"]],
    )

    cuts = {qid: word_cuts(rec) for qid, rec in records.items()}
    lines += [
        "",
        f'Sensitivity: accuracy (95% interval) by whether the no-taste rule "{RULE}" '
        "picks the answer:",
        "",
        "| Questions where | Questions | " + " | ".join(graded) + " |",
        "| --- | --- |" + " --- |" * len(graded),
    ]
    def primary(qid: str) -> str | None:
        """The one cut row the question counts in: when the answer shares no words
        with the menu the word-sharing rule is degenerate, so the question belongs
        to that row alone; otherwise its rule cut."""
        row = cuts.get(qid) or []
        return CUTS[3] if CUTS[3] in row else (row[0] if row else None)

    for cut in CUTS:
        n = sum(primary(q) == cut for q in cuts)
        cells = [
            _accuracy([x for x in g if primary(x["id"]) == cut]) for g in graded.values()
        ]
        lines.append(f"| {cut} | {n} | " + " | ".join(cells) + " |")

    lines += ["", "Letters chosen (position bias) vs. right answers:", ""]
    for label, g in graded.items():
        chosen = Counter(x["letter"] for x in g if x["letter"])
        right = Counter(x["answer_letter"] for x in g)
        lines.append(
            f"- {label}: chose "
            + ", ".join(f"{L} {chosen[L]}" for L in LETTERS[:k])
            + "; right "
            + ", ".join(f"{L} {right[L]}" for L in LETTERS[:k])
        )

    names = list(graded)
    pairs = [(a, b) for i, a in enumerate(names) for b in names[i + 1 :]]
    if pairs:
        lines += [
            "",
            "Pairs (questions both answered; repeats matched in order):",
            "",
            "| A | B | Shared | Same dish chosen | A − B accuracy (95%) |",
            "| --- | --- | --- | --- | --- |",
        ]
    for a, b in pairs:
        ga, gb = defaultdict(list), defaultdict(list)
        for x in graded[a]:
            ga[x["id"]].append(x)
        for x in graded[b]:
            gb[x["id"]].append(x)
        shared = sorted(set(ga) & set(gb))
        if not shared:
            continue
        same = np.mean(
            [
                xa["chosen"] is not None and xa["chosen"] == xb["chosen"]
                for i in shared
                for xa, xb in zip(ga[i], gb[i])
            ]
        )
        diff = defaultdict(list)
        for i in shared:
            menu_id = records[i]["info"]["menu_id"]
            diff[menu_id].append(
                np.mean([x["correct"] for x in ga[i]])
                - np.mean([x["correct"] for x in gb[i]])
            )
        d, lo, hi = bootstrap(diff)
        lines.append(
            f"| {a} | {b} | {len(shared)} | {same:.0%} | {d:+.1%} ({lo:+.1%} to {hi:+.1%}) |"
        )
    if len(graded) > 1:
        wrong = agreed_wrong(graded)
        n_shared = len(
            set.intersection(*({x["id"] for x in g} for g in graded.values()))
        )
        lines += [
            "",
            f"All {len(graded)} runs chose the same wrong dish on {len(wrong)} of the "
            f"{n_shared} questions they all answered.",
        ]
        if agreed_wrong_out:
            Path(agreed_wrong_out).write_text(
                adjudication_sheet(records, wrong, list(graded))
            )
            lines.append(f"Wrote them for adjudication to {agreed_wrong_out}.")
    notes = []
    if skipped_questions:
        notes.append(f"{skipped_questions} malformed question record(s) skipped")
    for label, n in skipped_rows.items():
        if n:
            notes.append(f"{label}: skipped {n} rows")
    if skipped_baselines:
        notes.append(f"{skipped_baselines} malformed baseline row(s) skipped")
    if notes:
        lines += ["", "Skipped: " + "; ".join(notes) + "."]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="menu-taste-score",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("questions")
    parser.add_argument("runs", nargs="+")
    parser.add_argument("--labels", nargs="+", default=None)
    parser.add_argument(
        "--agreed-wrong",
        metavar="PATH",
        help="Write the questions every run got wrong with the same dish, with the "
        "key shown, for a person to adjudicate (needs two or more runs)",
    )
    args = parser.parse_args(argv)
    if args.agreed_wrong and len(args.runs) < 2:
        parser.error("--agreed-wrong needs two or more runs")
    try:
        text = report(args.questions, args.runs, args.labels, args.agreed_wrong)
    except ValueError as e:
        print(f"menu-taste-score: {e}", file=sys.stderr)
        return 1
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
