import pytest

from integrity import totals, model_game


def test_known_pilots_and_control():
    assert totals("mirror")["audited"] == 256
    s = totals("smoke4")
    assert s["attempts"] == 617 and s["max_input_tokens"] == s["forfeits"] == 3
    assert totals("commit4")["audited"] == 4


def test_distinguish_forfeit_and_environment_reward():
    fields = dict(
        a_stop="user_closed",
        b_stop="max_input_tokens",
        a_reward=0,
        b_reward=0,
        audit=0,
        forfeit=1,
        score=1,
    )
    for seat in "ab":
        fields.update(
            {seat + "_attempts": 22, seat + "_fallback": 0, seat + "_invalid": 0}
        )
    assert model_game(fields) == ["b"]
    for patch in (
        dict(a_reward=1),
        dict(score=0),
        dict(a_stop="max_turns"),
        dict(b_stop="timeout"),
    ):
        with pytest.raises(AssertionError):
            model_game(fields | patch)
    finished = fields | dict(b_stop="user_closed", forfeit=0, audit=1, a_reward=1)
    assert not model_game(finished)
    assert not model_game(finished | dict(score=0.5, a_reward=0))
