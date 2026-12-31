"""Check the timing replay on synthetic actions and compact game ledgers."""

from collections import Counter
import json
from statistics import median
import pytest

from common import DATA, OUT, csv_rows
from timing_stops import Replay, repetitions, summarize


def question(*kinds, turn=5, card="c"):
    return dict(
        player="player_a",
        view={"turn": turn},
        actions=[
            dict(index=i, kind=k, value=card if k == "cast" else None)
            for i, k in enumerate(kinds)
        ],
    )


def test_teaching_example_and_end_of_the_actual_choice_budget():
    games = csv_rows(DATA / "action_counts.csv")
    rows = {}
    for r in games:
        if r["actor"] == "Q4" and r["opening"] == "0":
            rows[r["kinds"], int(r["index"])] = int(r["count"])
    cast = rows["cast pass", 0]
    nope = rows["target cancel", 1]
    one = (
        cast / (cast + rows["cast pass", 1]) * nope / (nope + rows["target cancel", 0])
    )
    assert one == pytest.approx(0.7440267236371132)
    assert one**5 == pytest.approx(0.22800410868652665)
    assert one**128 < 4e-17
    t = Replay(("Q4.mode", "scripted_v1", 8101, 0, 0))
    for i in range(128):
        card = "second" if i >= 63 else "first"
        assert t.choose(question("cast", "pass", card=card)) == 0
        assert t.choose(question("pass")) == 0  # Automatic action, free.
        assert t.choose(question("target", "cancel")) == 1
    assert len(t.moves) == 256 and repetitions(t.moves) == (128, 65) and not t.stop
    assert t.choose(question("target", "cancel")) == 0
    assert t.stop == "a" and len(t.moves) == 256


def test_summary_checks_job_and_pre_limit_counts():
    job = dict(left="Q4.mode", right="scripted_v1", seed="8102", role="0", draw="0")
    a = dict(
        **job, stop="a", turn="21", choices=json.dumps(dict(cast=121, pass_cast=0))
    )
    b = dict(
        **job,
        cast="121",
        cancel="120",
        passed="9",
        pairs="119",
        longest="114",
        last_turn="6",
        unique_turns="4",
    )
    (row,) = summarize([a], [b])
    assert row["run_5"] == 1 and row["last_turn_max"] == 6
    for bad in (
        dict(seed="8104"),
        dict(cast="115"),
        dict(longest="120"),
        dict(last_turn="26"),
        dict(passed="75"),
    ):
        with pytest.raises(AssertionError):
            list(summarize([a], [dict(b, **bad)]))


def test_every_capped_game_has_one_diagnostic():
    def index(r):
        return tuple(r[k] for k in ("left", "right", "seed", "role", "draw"))

    recorded = {index(r): r for r in csv_rows(DATA / "timing_games.csv") if r["stop"]}
    rows = csv_rows(DATA / "timing_stops.csv")
    assert len(recorded) == len(rows) == 711
    assert set(recorded) == {index(r) for r in rows}
    for r in rows:
        original = recorded[index(r)]
        assert int(r["cast"]) == json.loads(original["choices"])["cast"]
        assert int(original["a_calls"]) == 256 and float(original["score"]) == 0
    stats = csv_rows(OUT / "timing_stops.csv")
    assert Counter(r["left"] for r in rows) == {
        r["arm"]: int(r["stops"]) for r in stats
    }
    for s in stats:
        group = [r for r in rows if r["left"] == s["arm"]]
        assert int(s["run_5"]) == sum(int(r["longest"]) >= 5 for r in group)
        for k in (
            "pairs",
            "last_turn",
            "unique_turns",
            "passed",
            "cast",
            "longest",
            "cancel",
        ):
            vs = [int(r[k]) for r in group]
            for fn in (min, max, median):
                assert float(s[k + "_" + fn.__name__]) == fn(vs)
