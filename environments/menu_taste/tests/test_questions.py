"""Frozen question sets, rotation, and reading answers. All data invented."""

import json
from pathlib import Path

import pytest
from menu_taste.batches import collect, write_sheet
from menu_taste.cloze import LETTERS
from menu_taste.schema import sample_corpus_path
from menu_taste.questions import (
    build,
    load_question_set,
    main,
    to_row,
    write_question_set,
)
from menu_taste.scoring import CUTS, extract_letter, grade, report, word_cuts


@pytest.mark.parametrize(
    "text, expected",
    [
        ("<answer>B</answer>", "B"),
        ("<answer>b.</answer>", "B"),
        ("<answer>(B)</answer>", "B"),
        ("<answer>**B**</answer>", "B"),
        ("<answer>B) Plum tart</answer>", "B"),
        ("<answer> Option B </answer>", "B"),
        ("<answer>Options: B</answer>", "B"),
        ("<answer>The answer is B</answer>", "B"),
        ("<answer>I think (C)</answer>", "C"),
        ("<answer>A</answer> no, wait: <answer>C</answer>", "C"),
        ("<answer>Plum tart</answer>", None),
        ("<answer>A plum tart</answer>", None),
        ("<answer>The menu has a dessert</answer>", None),
        ("<answer>E) a plum tart</answer>", None),
        ("<answer>E</answer>", None),
        ("The answer is B", None),
    ],
)
def test_extract_letter(text, expected):
    assert extract_letter(text, 4) == expected


@pytest.fixture(scope="module")
def question_set(tmp_path_factory):
    out = tmp_path_factory.mktemp("q") / "questions.jsonl"
    build(str(sample_corpus_path()), str(out))
    return out


def test_build_is_deterministic_and_records_baselines(question_set, tmp_path):
    again = tmp_path / "again.jsonl"
    build(str(sample_corpus_path()), str(again))
    assert again.read_text() == question_set.read_text()
    meta = json.loads(question_set.with_name("questions.meta.json").read_text())
    assert meta["questions"] == len(load_question_set(question_set))
    assert "best combination of all cues (held-out menus)" in meta["baselines"]


def test_build_cli_passes_corpus_settings_and_records_them(tmp_path):
    out = tmp_path / "desserts.jsonl"
    argv = ["build", str(sample_corpus_path()), "-o", str(out)]
    main([*argv, "--courses", "dessert", "--num-options", "3", "--max-per-dish", "0"])
    recs = load_question_set(out)
    assert recs and {r["info"]["course"] for r in recs} == {"dessert"}
    assert {len(r["options"]) for r in recs} == {3}
    params = json.loads(out.with_name("desserts.meta.json").read_text())["params"]
    assert params["courses"] == ["dessert"] and params["max_per_dish"] is None


def test_rotation_moves_the_answer_with_the_options(question_set):
    rec = load_question_set(question_set)[0]
    right = rec["options"][rec["answer_index"]]
    for r in range(4):
        row = to_row(rec, r)
        letter = row["answer"]
        assert f"{letter}. {right}" in row["question"]


def test_a_rotated_run_is_graded_against_the_original_order(question_set):
    recs = {r["id"]: r for r in load_question_set(question_set)}
    rec = next(iter(recs.values()))
    run = [
        {
            "id": rec["id"],
            "rotation": r,
            "completion": f"<answer>{to_row(rec, r)['answer']}</answer>",
        }
        for r in range(4)
    ]
    graded = grade(recs, run)
    assert all(g["correct"] for g in graded)
    assert {g["chosen"] for g in graded} == {rec["answer_index"]}


def test_an_empty_run_reports_zero_answered(question_set, tmp_path):
    empty = tmp_path / "empty.jsonl"
    empty.write_text("")
    n = len(load_question_set(question_set))
    assert f"| empty | 0 of {n} | – | – | 0 |" in report(
        str(question_set), [str(empty)]
    )


def test_report_counts_bad_rows_separately_from_failed_rollouts(question_set, tmp_path):
    rec = load_question_set(question_set)[0]
    qid = rec["id"]
    rows = [
        {"id": qid, "completion": f"<answer>{to_row(rec)['answer']}</answer>"},
        {"task": {"data": {"id": qid}}, "traces": [], "ok": False},
        {"task": {"data": {"id": "unknown"}}, "traces": [], "ok": False},
        {"id": [qid], "completion": ""},
        {"id": qid, "rotation": "bad", "completion": ""},
    ]
    run = tmp_path / "run.jsonl"
    run.write_text("".join(json.dumps(row) + "\n" for row in rows) + "{\n")
    text = report(str(question_set), [str(run)])
    assert "| 100.0% | 100.0%–100.0% | 0 | 1 |" in text
    assert "run: skipped 4 rows" in text


def test_report_excludes_invalid_questions_from_all_scores(question_set, tmp_path):
    rec = load_question_set(question_set)[0]
    questions = tmp_path / "mixed.jsonl"
    records = [
        rec,
        dict(rec, id="bad-info", info="bad"),
        dict(rec, id="no-menu", info={"course": "main"}),
        dict(rec, id="bad-course", info={"menu_id": "m", "course": ["main"]}),
    ]
    write_question_set(questions, records, {})
    run = tmp_path / "run.jsonl"
    run.write_text(
        "".join(json.dumps({"id": r["id"], "completion": ""}) + "\n" for r in records)
    )
    text = report(str(questions), [str(run)])
    assert "| run | 1 of 1 |" in text
    assert "3 malformed question record(s) skipped" in text
    assert "run: skipped 3 rows" in text


def test_report_selects_the_best_valid_baseline(question_set, tmp_path):
    questions = tmp_path / "mixed.jsonl"
    baselines = {
        "most words shared with the menu": {"accuracy": 0.4, "low": 0.3, "high": 0.5},
        "fewest words shared with the menu": {"low": 0, "high": 1},
        "most common dish in the corpus": {"accuracy": 0.9, "high": 1},
        "least common dish in the corpus": {"accuracy": 0.8, "low": "bad", "high": 1},
    }
    write_question_set(
        questions, load_question_set(question_set), {"baselines": baselines}
    )
    run = tmp_path / "empty.jsonl"
    run.write_text("")
    text = report(str(questions), [str(run)])
    assert "baseline (bar): most words shared with the menu | all | 40.0%" in text
    assert "3 malformed baseline row(s) skipped" in text


@pytest.mark.parametrize("labels", [["a"], ["a", "a"]])
def test_labels_must_be_unique_and_one_per_run(question_set, tmp_path, labels):
    run = tmp_path / "run.jsonl"
    run.write_text("")
    with pytest.raises(ValueError, match="one unique label per run"):
        report(str(question_set), [str(run), str(run)], labels)


def test_scores_are_split_by_whether_season_picks_out_an_option(tmp_path):
    spring = "Season: spring\n\nMain\n- Roast chicken\n- [MISSING DISH]"
    implied = "Main\n- Gnudi — ramp pesto\n- Halibut — morels\n- [MISSING DISH]"
    plain = "Main\n- Roast chicken\n- [MISSING DISH]"
    desserts = ["Chocolate cake", "Lemon bar", "Rice pudding"]
    cases = [  # (menu, options, answer index); every answer below is option A
        (spring, ["Asparagus tart", *desserts], 0),
        (spring, ["Pea tart", *desserts], 1),
        (implied, ["Rhubarb crisp", *desserts], 0),  # season inferred from the dishes
        (plain, ["Plum tart", *desserts], 0),
    ]
    questions = tmp_path / "q.jsonl"
    questions.write_text(
        "".join(
            json.dumps(
                {
                    "id": f"q{i}",
                    "menu_text": menu,
                    "options": options,
                    "answer_index": answer,
                    "related_menu_ids": [],
                    "info": {"menu_id": f"m{i}", "course": "dessert"},
                }
            )
            + "\n"
            for i, (menu, options, answer) in enumerate(cases)
        )
    )
    run = tmp_path / "a.jsonl"
    run.write_text(
        "".join(
            json.dumps(
                {"id": f"q{i}", "rotation": 0, "completion": "<answer>A</answer>"}
            )
            + "\n"
            for i in range(len(cases))
        )
    )
    text = report(str(questions), [str(run)], ["a"])
    assert "| season points to the answer | 2 | 100% (2) |" in text
    assert "| season points to a wrong option | 1 | 0% (1) |" in text
    assert "| season singles out no option | 1 | 100% (1) |" in text


MENU = """Service: plated
Season: summer

Salad
- Grilled peach salad — burrata, basil
- [MISSING DISH]

Dessert
- Lemon tart"""


@pytest.mark.parametrize(
    "options, answer_index, cuts",
    [
        # Only the answer shares words ("peach"); "Plated summer dessert" shares only
        # the service, season, and course labels, which aren't dishes.
        (["Peach cobbler", "Plated summer dessert", "Fig cake", "Rye loaf"], 0, [0]),
        # Another option shares more words than the answer.
        (["Peach cobbler", "Basil burrata toast", "Fig cake", "Rye loaf"], 0, [1]),
        (["Peach cobbler", "Lemon cake", "Fig cake", "Rye loaf"], 0, [2]),
        # Nothing shares a word: a four-way tie at zero.
        (["Fig cake", "Plum jam", "Rye loaf", "Oat bar"], 0, [2, 3]),
        (["Fig cake", "Lemon cake", "Rye loaf", "Oat bar"], 2, [1, 3]),
    ],
)
def test_word_cuts_read_dish_lines_only(options, answer_index, cuts):
    rec = {"menu_text": MENU, "options": options, "answer_index": answer_index}
    assert word_cuts(rec) == [CUTS[i] for i in cuts]


def test_a_person_answers_a_sampled_sheet_in_place_and_is_scored_like_a_run(
    question_set, tmp_path
):
    recs = {r["id"]: r for r in load_question_set(question_set)}
    sheet, n = write_sheet(str(question_set), str(tmp_path / "chef"), 5, rotation=1)
    again, _ = write_sheet(str(question_set), str(tmp_path / "again"), 5, rotation=1)
    assert n == 5 and sheet.read_text() == again.read_text()  # seeded
    ids = json.loads((sheet.parent / "manifest.json").read_text())["batches"][
        "sheet.md"
    ]
    sampled = [recs[i] for i in ids]
    for a in sampled:  # no question gives another away
        for b in sampled:
            if a is not b:
                assert b["info"]["menu_id"] not in a["related_menu_ids"]
                assert a["info"]["target"].lower() not in b["menu_text"].lower()
    text = sheet.read_text()
    assert "answer_index" not in text and text.count("<answer></answer>") == 2 * n

    # The person fills in the blanks: right on the first two, wrong after.
    for k, qid in enumerate(ids):
        right = to_row(recs[qid], 1)["answer"]
        letter = right if k < 2 else "ABCD"[("ABCD".index(right) + 1) % 4]
        before, after = text.split(f"### {qid}\n", 1)
        after = after.replace(
            "Your answer: <answer></answer>",
            f"Your answer: <answer>{letter}</answer>",
            1,
        )
        text = before + f"### {qid}\n" + after
    sheet.write_text(text)
    human = tmp_path / "human.jsonl"
    collect(str(sheet.parent), str(human))
    model = tmp_path / "model.jsonl"
    model.write_text(
        "".join(
            json.dumps(
                {
                    "id": i,
                    "rotation": 0,
                    "completion": f"<answer>{to_row(r, 0)['answer']}</answer>",
                }
            )
            + "\n"
            for i, r in recs.items()
        )
    )
    out = report(str(question_set), [str(human), str(model)], ["chef", "model"])
    assert f"| chef | 5 of {len(recs)} | 40.0% |" in out
    assert "| chef | model | 5 | 40% | -60.0% (" in out


def test_questions_every_run_got_wrong_the_same_way_are_written_out(
    question_set, tmp_path
):
    recs = load_question_set(question_set)
    k = len(recs[0]["options"])

    def run(name, pick):
        path = tmp_path / f"{name}.jsonl"
        rows = [
            {
                "id": r["id"],
                "rotation": 0,
                "completion": f"<answer>{LETTERS[pick(i, r)]}</answer>",
            }
            for i, r in enumerate(recs)
        ]
        path.write_text("".join(json.dumps(x) + "\n" for x in rows))
        return str(path)

    wrong = lambda r: (r["answer_index"] + 1) % k  # noqa: E731
    # Both runs pick the same wrong dish on questions 0-2; on 3 they're wrong with
    # different dishes; the rest b gets right.
    a = run("a", lambda i, r: wrong(r) if i < 4 else r["answer_index"])
    b = run(
        "b",
        lambda i, r: (
            wrong(r)
            if i < 3
            else (r["answer_index"] + 2) % k
            if i == 3
            else r["answer_index"]
        ),
    )
    # An earlier rollout of b got question 2 right, so not every answer agrees.
    r2 = recs[2]
    first = {"id": r2["id"], "rotation": 0}
    first["completion"] = f"<answer>{LETTERS[r2['answer_index']]}</answer>"
    Path(b).write_text(json.dumps(first) + "\n" + Path(b).read_text())
    sheet = tmp_path / "adjudicate.md"
    out = report(str(question_set), [a, b], agreed_wrong_out=str(sheet))
    assert f"same wrong dish on 2 of the {len(recs)} questions" in out
    text = sheet.read_text()
    assert text.count("\nVerdict:\n") == 2
    for r in recs[:2]:
        assert (
            f"{LETTERS[r['answer_index']]}. {r['options'][r['answer_index']]} (key: served)"
            in text
        )
        assert f"{LETTERS[wrong(r)]}. {r['options'][wrong(r)]} (all runs chose)" in text
    assert recs[2]["id"] not in text and recs[3]["id"] not in text
