import json
import math
from collections import Counter

import pytest

from lab_ratings import Game, games, intervals, main, player, ratings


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


def test_player_is_the_model_plus_host_temperature_and_thinking_only():
    assert player(A) == "model-a"
    assert player(B) == 'model-b [temperature=0.0, thinking={"type": "disabled"}]'
    assert player({"model": "m", "sampling": {"reasoning_effort": "low"}}) == (
        "m [reasoning_effort=low]"
    )
    # The same model through two providers is two players; the path and key are not.
    via = [
        {"model": "m", "client": {"base_url": url, "api_key_var": key}}
        for url, key in (
            ("https://api.pinference.ai/api/v1", "PRIME_API_KEY"),
            ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
            ("http://localhost:8000/v1", "EMPTY"),
            ("http://127.0.0.1:8787/v1", "ANTHROPIC_API_KEY"),
            ("http://127.0.0.1:8790/v1", "ANTHROPIC_API_KEY"),
        )
    ]
    # A local proxy moved to another port stays one player.
    assert [player(c) for c in via] == [
        "m [host=api.pinference.ai]",
        "m [host=openrouter.ai]",
        "m [host=localhost]",
        "m [host=127.0.0.1]",
        "m [host=127.0.0.1]",
    ]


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
    assert skipped == Counter()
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
                "game",
                "g1",
                {"player_a": "model-a", "player_b": player(B)},
                "player_a",
                forfeit=True,
            )
        ],
        Counter(),
    )
    against_bot = episode(
        {"player_a": A},
        bots={"player_b": "scripted_v1"},
        finished=False,
        winner=None,
        stops={"player_a": "max_output_tokens"},
    )
    assert games([against_bot])[0][0].winner == "player_b"
    # An episode that errored before seating its model has no seat to rate.
    unseated = episode(
        {"player_a": A},
        bots={"player_b": "scripted_v1"},
        finished=False,
        winner=None,
        errors={"player_a": [{"type": "ProviderError"}]},
    )
    del unseated["traces"][0]["info"]["seat"]
    skipped = {
        # A provider failure says nothing about strength, even next to a limit.
        "error": [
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
            unseated,
        ],
        # Nor does a deadline, even when the other seat hit its turn limit.
        "timeout": [
            episode(
                seats,
                finished=False,
                winner=None,
                stops={"player_a": "agent_timeout", "player_b": "max_turns"},
            )
        ],
        "unfinished": [
            episode(
                seats,
                finished=False,
                winner=None,
                stops={"player_a": "max_turns", "player_b": "max_turns"},
            ),
            episode(seats, finished=False, winner=None),
        ],
        "mirror": [episode({"player_a": A, "player_b": A})],
        "no_match": [{"ok": False, "traces": []}],
    }
    assert games(r for rs in skipped.values() for r in rs) == (
        [],
        Counter({k: len(rs) for k, rs in skipped.items()}),
    )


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


def test_intervals_resample_clusters_not_games():
    # One seed the model won ten times, another it lost ten times. Resampling games
    # would see a near-even record every time; resampling seeds sees either seed
    # twice a quarter of the time each, so the tails reach both one-sided records.
    played = [
        Game("game", f"{c}{i}", {"a": "model", "b": "anchor"}, w, cluster=c)
        for c, w in (("won", "a"), ("lost", "b"))
        for i in range(10)
    ]
    clustered = intervals(played, anchor="anchor")["model"]
    for bound, cluster in zip(clustered, ("lost", "won")):
        both = [g for g in played if g.cluster == cluster] * 2
        assert bound == pytest.approx(ratings(both, anchor="anchor")["model"])
    unclustered = [Game(g.eval, g.id, g.players, g.winner) for g in played]
    low, high = intervals(unclustered, anchor="anchor")["model"]
    assert clustered[0] < 2 * low < 0 < 2 * high < clustered[1]


def test_a_resample_that_leaves_a_player_out_rates_it_at_the_prior():
    # A question asked only on one of five menus is missing from about a third of
    # the resamples. Those draws carry no evidence, so they rate it 0 and the
    # interval must reach 0 instead of reflecting only the draws that include it.
    played = [
        Game("quiz", f"{m}{i}", {"me": "model", "q": "anchor"}, "me", cluster=m)
        for m in range(5)
        for i in range(4)
    ] + [
        Game("quiz", f"hard{i}", {"me": "model", "q": "hard"}, "q", cluster=0)
        for i in range(4)
    ]
    assert ratings(played, anchor="anchor")["hard"] > 300
    low, high = intervals(played, anchor="anchor")["hard"]
    assert low == 0.0 < high


def test_forfeits_and_skips_are_reported_apart(tmp_path, capsys):
    seats = {"player_a": A, "player_b": B}
    lines = [
        episode(seats, winner="player_a"),
        episode(seats, finished=False, winner=None, stops={"player_b": "max_turns"}),
        episode(
            seats, finished=False, winner=None, stops={"player_a": "agent_timeout"}
        ),
        episode({"player_a": A}, bots={"player_b": "random"}, winner="player_a"),
    ]
    for i, line in enumerate(lines):
        for trace in line["traces"]:
            trace["info"]["match"] = {**trace["info"]["match"], "id": str(i)}
    path = tmp_path / "games.jsonl"
    path.write_text("\n".join(map(json.dumps, lines)) + "\n")
    out = tmp_path / "ratings.json"
    main([str(path), "--samples", "20", "--output", str(out)])
    report = json.loads(out.read_text())
    assert report["skipped"] == {
        "error": 0,
        "timeout": 1,
        "unfinished": 0,
        "mirror": 0,
        "no_match": 0,
    }
    rows = report["evals"]["game"]
    counts = ("wins", "losses", "draws", "forfeit_wins", "forfeits")
    assert [rows["model-a"][k] for k in counts] == [2, 0, 0, 1, 0]
    assert [rows[player(B)][k] for k in counts] == [0, 1, 0, 0, 1]
    printed = capsys.readouterr().out
    assert "3 games rated; skipped: 1 timeout" in printed
    assert "W / L / D   forfeit W / L" in printed


def test_last_rateable_copy_wins_in_argument_order(tmp_path, capsys):
    original, corrected = tmp_path / "z.jsonl", tmp_path / "a.jsonl"
    seats, bots = {"player_a": A}, {"player_b": "random"}
    original.write_text(json.dumps(episode(seats, bots=bots)) + "\n")
    corrected.write_text(
        json.dumps(episode(seats, bots=bots, winner="player_b")) + "\n{\n"
    )
    out = tmp_path / "ratings.json"
    main([str(original), str(corrected), "--samples", "1", "--output", str(out)])
    row = json.loads(out.read_text())["evals"]["game"]["random"]
    assert (row["wins"], row["losses"]) == (1, 0)
    assert "skipped 1 malformed" in capsys.readouterr().err


@pytest.mark.parametrize("prior", ["0", "nan", "inf"])
def test_bad_prior_is_rejected_before_reading_games(tmp_path, capsys, prior):
    with pytest.raises(SystemExit):
        main([str(tmp_path), "--prior", prior])
    assert "--prior must be" in capsys.readouterr().err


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
    win_rate = 1 / (1 + 10 ** (-report["evals"]["game"]["model-a"]["rating"] / 400))
    assert win_rate == pytest.approx(5.5 / 6)  # 5 wins plus the prior's half win
    assert report["evals"]["game"]["random"]["rating"] == 0.0
    assert report["evals"]["quiz"]["model-a"]["rating"] == 0.0
    assert report["evals"]["quiz"]["q1"]["rating"] == pytest.approx(
        400 * math.log10(5.5 / 0.5)
    )
    assert "quiz: 5 games; model-a = 0" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        main([str(path)])  # random never played the quiz
    assert not capsys.readouterr().out  # don't print partial results for the game


def test_a_bare_model_anchor_names_its_only_player(tmp_path, capsys):
    def record(i, url):
        config = {"model": "m", "client": {"base_url": url}}
        match = {
            "eval": "quiz",
            "id": str(i),
            "bots": {"q": "q1"},
            "finished": True,
            "winner": "me",
        }
        return {
            "traces": [
                {"agent": {"config": config}, "info": {"seat": "me", "match": match}}
            ]
        }

    path = tmp_path / "games.jsonl"
    path.write_text(json.dumps(record(0, "https://a.example/v1")) + "\n")
    main([str(path), "--anchor", "quiz=m", "--samples", "5"])
    assert "quiz: 1 games; m [host=a.example] = 0" in capsys.readouterr().out
    # Through two providers, m is two players, so the anchor must pick one.
    with path.open("a") as f:
        f.write(json.dumps(record(1, "https://b.example/v1")) + "\n")
    with pytest.raises(SystemExit):
        main([str(path), "--anchor", "quiz=m"])
    assert "m [host=b.example]" in capsys.readouterr().err
    # A failed menu-taste run has no matches. Its override must stay scoped,
    # while the '=' in the global player's host label is part of its name.
    with path.open("a") as f:
        f.write(json.dumps({"ok": False, "traces": []}) + "\n")
    main(
        [
            str(path),
            "--anchor",
            "m [host=b.example]",
            "--anchor",
            "menu-taste=m",
            "--samples",
            "5",
        ]
    )
    assert "quiz: 2 games; m [host=b.example] = 0" in capsys.readouterr().out
