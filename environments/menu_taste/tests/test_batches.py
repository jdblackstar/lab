"""Answering a question set in batches. All data invented."""

import json
import re

from menu_taste.batches import (
    _norm,
    collect,
    make_batches,
    split_answers,
    write_batches,
    write_sheet,
)
from menu_taste.cloze import cloze_questions
from menu_taste.schema import load_menus, sample_corpus_path
from menu_taste.questions import build, load_question_set, record, to_row
from menu_taste.scoring import report


def _full_text(rec: dict) -> str:
    return rec["menu_text"] + " " + " ".join(rec["options"])


def test_batches_never_pair_questions_that_reveal_each_other():
    menus = load_menus(sample_corpus_path())
    records = [record(q) for q in cloze_questions(menus)]
    batches = make_batches(records, size=6)
    assert sorted(r["id"] for b in batches for r in b) == sorted(
        r["id"] for r in records
    )
    for batch in batches:
        for a in batch:
            for b in batch:
                if a is b:
                    continue
                assert b["info"]["menu_id"] not in a["related_menu_ids"]
                # make_batches forbids the pair when either hidden dish appears in
                # the other question's whole prompt text (menu + options), whitespace
                # normalized; assert the same contract, both directions.
                assert _norm(a["info"]["target"]) not in _norm(_full_text(b))
                assert _norm(b["info"]["target"]) not in _norm(_full_text(a))


def test_two_questions_from_one_menu_never_share_a_batch():
    """The same-menu clause on its own: same-menu questions whose hidden dishes reveal
    nothing must still land in different batches."""
    def question(qid, text, options, target):
        return {
            "id": qid,
            "menu_text": text,
            "options": options,
            "answer_index": 0,
            "related_menu_ids": ["menu-syn"],
            "info": {"menu_id": "menu-syn", "target": target},
        }

    a = question(
        "q-syn-a",
        "Catered dinner: zorble soup, lentil stew.",
        ["Zorble Soup", "Lentil Stew", "Market Greens"],
        "Zorble Soup",
    )
    b = question(
        "q-syn-b",
        "Catered lunch: glorpberry tart, quince fool.",
        ["Glorpberry Tart", "Quince Fool", "Almond Cake"],
        "Glorpberry Tart",
    )
    # The reveal check alone would let them share a batch.
    assert _norm(a["info"]["target"]) not in _norm(_full_text(b))
    assert _norm(b["info"]["target"]) not in _norm(_full_text(a))
    batches = make_batches([a, b], size=2, seed=0)
    placed = [r["id"] for batch in batches for r in batch]
    assert sorted(placed) == ["q-syn-a", "q-syn-b"]
    assert not any(
        {"q-syn-a", "q-syn-b"} <= {r["id"] for r in batch} for batch in batches
    )


def test_batch_limit_preserves_links_through_unsampled_versions(tmp_path):
    # Seed 0 samples A and D. Only the unsampled B and C link their families.
    menus = ["A", "B", "C", "D"]
    records = [
        {
            "id": f"q-{i:010}",
            "info": {"menu_id": m, "target": f"Tart {m}"},
            "related_menu_ids": menus[max(0, i - 1) : i + 2],
            "menu_text": "- Toast",
            "options": [f"Tart {m}", "Cake"],
            "answer_index": 0,
        }
        for i, m in enumerate(menus)
    ]
    questions = tmp_path / "questions.jsonl"
    questions.write_text("".join(json.dumps(r) + "\n" for r in records))
    paths = write_batches(str(questions), str(tmp_path), 2, rotation=0, limit=2, seed=0)
    assert len(paths) == 2


def _run_rows(text):
    """The ``| Run | ...`` table as {label: {column: cell}}, keyed by header."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells and cells[0] == "Run" and "---" not in cells:
            header, rows = cells, {}
            for row in lines[i + 2 :]:
                if not row.startswith("|"):
                    break
                rc = [c.strip() for c in row.strip().strip("|").split("|")]
                if set(rc) <= {"---"}:
                    continue
                rows[rc[0]] = dict(zip(header, rc))
            return rows
    raise AssertionError("no Run table in report")


def test_answers_written_per_batch_are_collected_and_scored(tmp_path):
    question_set = tmp_path / "questions.jsonl"
    build(str(sample_corpus_path()), str(question_set))
    run_dir = tmp_path / "run"
    paths = write_batches(
        str(question_set), str(run_dir), 5, rotation=1, limit=None, seed=0
    )
    recs = {r["id"]: r for r in load_question_set(question_set)}
    manifest = json.loads((run_dir / "manifest.json").read_text())
    ids = manifest["batches"][paths[0].name]
    # The first batch answers everything right; the rest are never answered.
    text = "".join(
        f"### {i}\nfits\n<answer>{to_row(recs[i], 1)['answer']}</answer>\n" for i in ids
    )
    (run_dir / paths[0].name.replace("batch-", "answers-")).write_text(text)
    assert "answer_index" not in paths[0].read_text()

    out = tmp_path / "run.jsonl"
    assert collect(str(run_dir), str(out)) == {
        "answered": len(ids),
        "missing": len(recs) - len(ids),
    }
    text = report(str(question_set), [str(out)], ["run"])
    run = _run_rows(text)["run"]
    assert run["Answered"] == f"{len(ids)} of {len(recs)}"
    assert run["Accuracy"] == "100.0%"
    assert run["Unparsed"] == "0"
    assert run["Errored"] == "0"
    assert "100.0%" in run["95% interval (by menu)"]


def test_split_answers_cuts_at_the_next_heading():
    text = (
        "preamble\n### q-0123456789\nfoo\n<answer>B</answer>\n"
        "### q-fedcba9876 trailing words\nbar\n"
    )
    assert split_answers(text) == {
        "q-0123456789": "foo\n<answer>B</answer>",
        "q-fedcba9876": "bar",
    }
    assert split_answers("no headings here") == {}


def test_human_sheet_is_written_without_the_key_and_collect_reads_it_back(tmp_path):
    question_set = tmp_path / "questions.jsonl"
    build(str(sample_corpus_path()), str(question_set))
    recs = {r["id"]: r for r in load_question_set(question_set)}
    run_dir = tmp_path / "human"
    sheet, n = write_sheet(str(question_set), str(run_dir), 4, rotation=1, seed=0)
    manifest = json.loads((run_dir / "manifest.json").read_text())
    ids = manifest["batches"][sheet.name]
    assert len(ids) == n
    text = sheet.read_text()
    assert text.count("Your answer: <answer></answer>") == n  # written without the key
    assert "answer_index" not in text
    # A person fills the sheet in place; collect reads it back through the manifest.
    answers = [to_row(recs[i], 1)["answer"] for i in ids]
    filled = re.sub(
        r"Your answer: <answer></answer>",
        lambda m, it=iter(answers): f"Your answer: <answer>{next(it)}</answer>",
        text,
    )
    sheet.write_text(filled)
    out = tmp_path / "human.jsonl"
    assert collect(str(run_dir), str(out)) == {"answered": n, "missing": 0}
    rows = [json.loads(line) for line in out.read_text().splitlines()]
    assert [r["id"] for r in rows] == ids
    assert all(r["rotation"] == 1 for r in rows)
    assert all(
        f"<answer>{a}</answer>" in r["completion"] for r, a in zip(rows, answers)
    )
