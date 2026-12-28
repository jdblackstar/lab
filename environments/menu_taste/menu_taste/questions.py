"""A frozen question set: built once from a corpus, then every run reads the same file.

Rebuilding questions from the corpus on every run means any parser fix changes the
questions, so scores from different days can't be compared, and every new seed shows
providers a different slice of the menus. A frozen file fixes both: the questions, and
which menus leave the machine, are known in advance.

    menu-taste-questions build private/menus.jsonl -o private/questions-v1.jsonl

Each record holds the rendered menu and options separately, so the options can be
rotated (``rotation``) to measure position bias without changing the question.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
from pathlib import Path

from .baselines import report_numbers
from .cloze import (
    LETTERS,
    ClozeQuestion,
    cloze_questions,
    format_question,
    render_item,
    render_menu,
)
from .schema import Course, Menu, load_menus

FORMAT_VERSION = 1


def record(q: ClozeQuestion) -> dict:
    """The frozen form of a question; ``to_row`` turns it into a prompt."""
    menu_text = render_menu(q.menu, missing=(q.section_idx, q.item_idx))
    options = [render_item(item) for item in q.options]
    key = json.dumps([menu_text, options], ensure_ascii=False)
    return {
        "id": "q-" + hashlib.sha256(key.encode()).hexdigest()[:10],
        "menu_text": menu_text,
        "options": options,
        "answer_index": q.answer_index,
        "related_menu_ids": list(q.related_menu_ids),
        "info": q.info(),
    }


def rotate(rec: dict, rotation: int) -> tuple[list[str], int]:
    """Options shifted left by ``rotation``; the answer moves with them."""
    k = len(rec["options"])
    r = rotation % k
    return rec["options"][r:] + rec["options"][:r], (rec["answer_index"] - r) % k


def to_row(rec: dict, rotation: int = 0) -> dict:
    """The (question, answer, info) row the environment serves."""
    options, answer = rotate(rec, rotation)
    return {
        "question": format_question(
            rec["menu_text"], options, rec["info"].get("caterer")
        ),
        "answer": LETTERS[answer],
        "info": {**rec["info"], "id": rec["id"], "rotation": rotation},
    }


def meta_path(path: str | Path) -> Path:
    path = Path(path)
    return path.with_name(path.stem + ".meta.json")


def write_question_set(path: str | Path, records: list[dict], meta: dict) -> None:
    Path(path).write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records)
    )
    meta_path(path).write_text(json.dumps(meta, indent=2) + "\n")


def load_question_set(path: str | Path) -> list[dict]:
    """The frozen records, checked: non-empty options in range, a sane answer index,
    unique ids, and (when the set has one) the format version this code reads."""
    meta = load_meta(path)
    if "format_version" in meta and meta["format_version"] != FORMAT_VERSION:
        raise ValueError(
            f"{path}: format_version {meta['format_version']!r} is not {FORMAT_VERSION}"
        )
    records = []
    seen: set[str] = set()
    with open(path) as f:
        for lineno, line in enumerate(f, 1):
            if not line.strip():
                continue
            rec = json.loads(line)
            options = rec.get("options")
            if not isinstance(options, list) or not 2 <= len(options) <= len(LETTERS):
                raise ValueError(f"{path}:{lineno}: options must be 2..{len(LETTERS)}")
            answer = rec.get("answer_index")
            if not isinstance(answer, int) or not 0 <= answer < len(options):
                raise ValueError(f"{path}:{lineno}: answer_index out of range")
            rid = rec.get("id")
            if not isinstance(rid, str) or not rid:
                raise ValueError(f"{path}:{lineno}: missing id")
            if rid in seen:
                raise ValueError(f"{path}:{lineno}: duplicate id {rid}")
            seen.add(rid)
            records.append(rec)
    return records


def load_meta(path: str | Path) -> dict:
    p = meta_path(path)
    return json.loads(p.read_text()) if p.exists() else {}


def set_meta(
    corpus: str,
    corpus_menus: int,
    params: dict,
    questions: list[ClozeQuestion],
    records: list[dict],
    menus: list[Menu],
) -> dict:
    """A set's ``.meta.json``: the corpus, the ``cloze_questions`` arguments (the
    course filter as sorted values), and the no-taste baselines on ``menus``."""
    courses = params.get("courses")
    corpus_sha256 = hashlib.sha256(Path(corpus).read_bytes()).hexdigest()
    return {
        "format_version": FORMAT_VERSION,
        # A creation date would make identical rebuilds differ byte-wise, so it is
        # derived from the corpus hash instead: same corpus, same meta.
        "created": datetime.datetime.fromtimestamp(
            int(corpus_sha256[:8], 16), tz=datetime.timezone.utc
        )
        .date()
        .isoformat(),
        "corpus_sha256": corpus_sha256,
        "corpus_menus": corpus_menus,
        "params": {
            **params,
            "courses": sorted(c.value for c in courses) if courses else None,
        },
        "questions": len(records),
        "menus_shown": len({r["info"]["menu_id"] for r in records}),
        "num_options": len(records[0]["options"]) if records else 0,
        "baselines": report_numbers(questions, menus, seed=params.get("seed", 0)),
    }


def build(corpus: str, out: str, **params) -> dict:
    menus = load_menus(corpus)
    questions = cloze_questions(menus, **params)
    records = [record(q) for q in questions]
    if len({r["id"] for r in records}) != len(records):
        raise ValueError("duplicate question ids")
    meta = set_meta(corpus, len(menus), params, questions, records, menus)
    write_question_set(out, records, meta)
    return meta


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="menu-taste-questions",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="Freeze a question set from a corpus")
    b.add_argument("corpus", help="JSONL corpus from menu-taste-ingest")
    b.add_argument("-o", "--out", required=True)
    b.add_argument(
        "--num-options",
        type=int,
        default=4,
        help="Choices per question, including the right one",
    )
    b.add_argument(
        "--courses",
        nargs="+",
        choices=[c.value for c in Course],
        default=None,
        metavar="COURSE",
        help="Courses to hide (schema.Course values); default: food courses",
    )
    b.add_argument(
        "--include-drinks",
        action="store_true",
        help="Also hide cocktails, wine, and other drinks",
    )
    b.add_argument("--max-per-menu", type=int, default=None)
    b.add_argument(
        "--min-menu-items",
        type=int,
        default=4,
        help="Don't ask about smaller menus (they still supply wrong options)",
    )
    b.add_argument(
        "--max-menus",
        type=int,
        default=None,
        help="Ask about a seeded sample of this many menus",
    )
    b.add_argument(
        "--max-per-dish",
        type=int,
        default=2,
        help="How many questions one dish can answer; 0 for no cap",
    )
    b.add_argument(
        "--match-surface",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Wrong options look like the answer (description, tags, popularity)",
    )
    b.add_argument("--seed", type=int, default=0)
    b.add_argument(
        "--eval-fraction",
        type=float,
        default=None,
        help="Write <stem>-train and <stem>-eval split by menu family (see split.py)",
    )
    args = parser.parse_args(argv)

    if not 2 <= args.num_options <= len(LETTERS):
        parser.error(f"--num-options must be between 2 and {len(LETTERS)}")
    for name, value in (
        ("--max-menus", args.max_menus),
        ("--max-per-menu", args.max_per_menu),
        ("--min-menu-items", args.min_menu_items),
        ("--max-per-dish", args.max_per_dish),
    ):
        if value is not None and value < 0:
            parser.error(f"{name} must not be negative")
    if args.max_menus == 0:
        parser.error("--max-menus must not be zero")
    if args.max_per_menu is not None and args.max_per_menu <= 0:
        parser.error("--max-per-menu must be positive")
    if args.min_menu_items <= 0:
        parser.error("--min-menu-items must be positive")

    params = dict(
        num_options=args.num_options,
        courses=frozenset(Course(c) for c in args.courses) if args.courses else None,
        include_drinks=args.include_drinks,
        max_per_menu=args.max_per_menu,
        min_menu_items=args.min_menu_items,
        max_menus=args.max_menus,
        max_per_dish=args.max_per_dish if args.max_per_dish > 0 else None,
        match_surface=args.match_surface,
        seed=args.seed,
    )
    if args.eval_fraction is None:
        meta = build(args.corpus, args.out, **params)
    else:
        from .split import build_split

        meta = build_split(args.corpus, args.out, args.eval_fraction, **params)
    print(json.dumps({k: v for k, v in meta.items() if k != "baselines"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
