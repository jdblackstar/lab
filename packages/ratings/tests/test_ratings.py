import math

import pytest
import json

from lab_ratings import Game, games, main, player, ratings


def episode(
    seats, *, bots=None, finished=True, winner="player_a", stops=None, errors=None
):
    """A prime-rl episode record in the shape xmage_poc writes."""
    match = {
        "eval": "game",
        "id": "g1",
        "bots": bots or {},
        "finished": finished,
        "winner": winner,
    }
    return {
        "ok": True,
        "traces": [
            {
                "agent": {"config": config},
                "info": {"seat": seat, "match": match},
                "stop_condition": (stops or {}).get(seat),
                "errors": (errors or {}).get(seat, []),
            }
            for seat, config in seats.items()
        ],
    }


A = {"model": "model-a", "sampling": {"max_tokens": 64, "temperature": None}}
B = {
    "model": "model-b",
    "sampling": {"temperature": 0.0, "thinking": {"type": "disabled"}},
}


def test_player_is_the_model_plus_temperature_and_thinking_only():
    assert player(A) == "model-a"
    assert player(B) == 'model-b [temperature=0.0, thinking={"type": "disabled"}]'
    assert player({"model": "m", "sampling": {"reasoning_effort": "low"}}) == (
        "m [reasoning_effort=low]"
    )


def test_finished_games_name_models_and_bots_by_seat():
    vs_model = episode({"player_a": A, "player_b": B}, winner="player_b")
    vs_bot = episode({"player_b": A}, bots={"player_a": "scripted_v1"}, winner=None)
    vs_bot["traces"][0]["info"]["match"]["id"] = "g2"
    bot_only = {
        "match": {
            "eval": "game",
            "id": "g3",
            "bots": {"player_a": "random", "player_b": "scripted_v1"},
            "finished": True,
            "winner": "player_b",
        }
    }
    rated, skipped = games([vs_model, vs_bot, bot_only])
    assert skipped == 0
    assert rated == [
        Game("game", "g1", {"player_a": "model-a", "player_b": player(B)}, "player_b"),
        Game("game", "g2", {"player_a": "scripted_v1", "player_b": "model-a"}, None),
        Game(
            "game", "g3", {"player_a": "random", "player_b": "scripted_v1"}, "player_b"
        ),
    ]


def test_a_model_that_hits_its_limit_forfeits_but_errors_are_skipped():
    seats = {"player_a": A, "player_b": B}
    forfeit = episode(
        seats, finished=False, winner=None, stops={"player_b": "max_turns"}
    )
    assert games([forfeit]) == (
        [
            Game(
                "game", "g1", {"player_a": "model-a", "player_b": player(B)}, "player_a"
            )
        ],
        0,
    )
    against_bot = episode(
        {"player_a": A},
        bots={"player_b": "scripted_v1"},
        finished=False,
        winner=None,
        stops={"player_a": "max_output_tokens"},
    )
    assert games([against_bot])[0][0].winner == "player_b"
    skipped = [
        # A provider failure says nothing about strength, even next to a limit.
        episode(
            seats, finished=False, winner=None, stops={"player_a": "provider_error"}
        ),
        episode(
            seats,
            finished=False,
            winner=None,
            stops={"player_b": "max_turns"},
            errors={"player_a": [{"type": "ProviderError"}]},
        ),
        episode(
            seats,
            finished=False,
            winner=None,
            stops={"player_a": "max_turns", "player_b": "max_turns"},
        ),
        episode(seats, finished=False, winner=None),
        episode({"player_a": A, "player_b": A}),  # a mirror match
        {"ok": False, "traces": []},
    ]
    assert games(skipped) == ([], len(skipped))


def game(a, b, winner):
    return Game("game", f"{a}-{b}-{winner}", {"player_a": a, "player_b": b}, winner)


def test_single_opponent_rating_is_the_shrunk_log_odds():
    played = (
        [game("model", "anchor", "player_a")] * 7
        + [game("anchor", "model", "player_a")] * 2
        + [game("model", "anchor", None)]
    )
    # 7 wins, 2 losses, 1 draw, plus one virtual draw with the anchor.
    assert ratings(played, anchor="anchor") == pytest.approx(
        {"anchor": 0.0, "model": 400 * math.log10(8 / 3)}
    )


def test_ratings_solve_the_score_equations():
    played = (
        [game("a", "b", "player_a")] * 5
        + [game("a", "b", "player_b")] * 2
        + [game("b", "c", "player_a")] * 3
        + [game("c", "b", None)] * 2
        + [game("c", "anchor", "player_a")] * 4
        + [game("anchor", "c", "player_a")] * 3
        + [game("a", "a", "player_a")] * 9  # a mirror match carries no information
    )
    prior = 0.5
    rating = ratings(played, anchor="anchor", prior=prior)
    assert rating["anchor"] == 0.0

    def expected(x, y):
        return 1 / (1 + 10 ** ((rating[y] - rating[x]) / 400))

    # At the maximum, each player's actual score equals its expected score.
    surplus = dict.fromkeys(rating, 0.0)
    pairs = [
        (g.players["player_a"], g.players["player_b"], g.winner, 1.0)
        for g in played
        if g.players["player_a"] != g.players["player_b"]
    ] + [(p, "anchor", None, prior) for p in ("a", "b", "c")]
    for x, y, winner, weight in pairs:
        actual = 0.5 if winner is None else float(winner == "player_a")
        surplus[x] += weight * (actual - expected(x, y))
        surplus[y] -= weight * (actual - expected(x, y))
    assert surplus == pytest.approx(dict.fromkeys(rating, 0.0), abs=1e-6)
    assert rating["a"] > rating["b"] > rating["c"] > rating["anchor"]


def test_each_eval_is_rated_on_its_own_scale_with_its_own_anchor(tmp_path, capsys):
    def record(eval_name, i, winner, opponent):
        match = {
            "eval": eval_name,
            "id": str(i),
            "bots": {"other": opponent},
            "finished": True,
            "winner": winner,
        }
        return {
            "traces": [{"agent": {"config": A}, "info": {"seat": "me", "match": match}}]
        }

    # model-a always beats random at the game but always misses question q1.
    lines = [record("game", i, "me", "random") for i in range(5)]
    lines += [record("quiz", i, "other", "q1") for i in range(5)]
    path = tmp_path / "games.jsonl"
    path.write_text("\n".join(map(json.dumps, lines)) + "\n")
    out = tmp_path / "ratings.json"
    main(
        [str(path), "--anchor", "quiz=model-a", "--samples", "20", "--output", str(out)]
    )
    report = json.loads(out.read_text())
    win_rate = 1 / (1 + 10 ** (-report["game"]["model-a"]["rating"] / 400))
    assert win_rate == pytest.approx(5.5 / 6)  # 5 wins plus the prior's half win
    assert report["game"]["random"]["rating"] == 0.0
    assert report["quiz"]["model-a"]["rating"] == 0.0
    assert report["quiz"]["q1"]["rating"] == pytest.approx(400 * math.log10(5.5 / 0.5))
    assert "quiz: 5 games; model-a = 0" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        main([str(path)])  # random never played the quiz
