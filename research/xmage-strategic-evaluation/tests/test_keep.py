import pytest

from keep_probe import ACTORS, BASE, CONDITIONS, MARKER, SEEDS, render, summarize


def test_counterfactual_keeps_hand_and_checks_original():
    messages = [
        {"role": "system", "content": "Choose one"},
        {"role": "user", "content": "Original hand" + BASE},
    ]
    assert render(messages, "verbatim", 1) == messages
    for question, yes in CONDITIONS:
        system, user = render(messages, question, yes)
        assert system == messages[0]
        prefix, actions = user["content"].rsplit(MARKER, 1)
        assert prefix.startswith("Original hand\nQuery ASK: ")
        lines = actions.splitlines()
        assert lines[yes].startswith(f"  {yes}: yes | Yes")
        assert lines[1 - yes].startswith(f"  {1 - yes}: no | No")
        if question != "verbatim":
            assert "mulligan" in lines[yes ^ (question == "keep")]
    messages[1]["content"] = "Another decision"
    with pytest.raises(AssertionError):
        render(messages, "keep", 0)


def data():
    # Always select yes on Q1, always select the second option on Q4.
    return {
        k: [
            dict(
                seed=s,
                question=q,
                yes=i,
                index=i if k == "Q1" else 1,
                rng=s,
                finish="stop",
            )
            for s in SEEDS
            for q, i in CONDITIONS
        ]
        for k in ACTORS
    }


def test_measure_question_and_semantic_position_separately():
    counts, effects = summarize(data())
    assert len(counts) == 12
    assert [x["change"] for x in effects] == [1, 0, 0, 1]
    assert effects[0]["joint_low"] < 1 == effects[0]["joint_high"]
    assert effects[1]["joint_low"] < 0 < effects[1]["joint_high"]
    assert all(row["boot_low"] == "" for row in effects)
    rows = data()
    rows["Q1"][3]["index"] = 0
    _, effects = summarize(rows)
    assert effects[0]["change"] == 1 - 1 / 128
    assert effects[0]["boot_low"] < effects[0]["boot_high"]


@pytest.mark.parametrize("change", ["missing", "duplicate", "sampling", "length"])
def test_incomplete_or_unpaired_hands_fail(change):
    rows = data()
    x = rows["Q1"]
    if change == "missing":
        x.pop()
    elif change == "duplicate":
        x.append(x[0])
    elif change == "sampling":
        x[0]["rng"] = 13
    else:
        x[0]["finish"] = "length"
    with pytest.raises(AssertionError):
        summarize(rows)
