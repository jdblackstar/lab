import pytest
from xmage_poc.transport import deck_context


def decision(number, player):
    return {
        "type": "decision",
        "observation": {
            "decision": number,
            "player": player,
            "player_id": player,
            "query_type": "SELECT",
            "message": "Play spells and abilities",
            "view": {"stack": {}},
            "actions": [
                {"index": 0, "kind": "cast", "label": "cast"},
                {"index": 1, "kind": "pass", "label": "pass"},
            ],
        },
    }


@pytest.mark.parametrize(
    "opponent,winner,bots,pinned",
    [
        ("self_play", "player_b", {}, True),
        ("self_play", "player_b", {}, False),
        ("scripted", "player_a", {"player_b": "scripted_v1"}, True),
    ],
)
def test_each_seat_is_rewarded_for_its_own_win_and_the_match_is_recorded(
    play, opponent, winner, bots, pinned
):
    messages = [decision(1, "player_a")]
    if opponent == "self_play":
        messages.append(decision(2, "player_b"))
    messages.append(
        {
            "type": "result",
            "ended": True,
            "players": [
                {"name": seat, "won": seat == winner}
                for seat in ("player_a", "player_b")
            ],
        }
    )

    class Session:
        def __init__(self, output, *args, **kwargs):
            self.output = output
            output.mkdir(parents=True)
            self.deck_contexts = {
                seat: deck_context(["60 Plains"], seat)
                for seat in ("player_a", "player_b")
            }
            self.pending = iter(messages)

        def receive(self):
            return next(self.pending)

        def send(self, observation, action):
            pass

        def close(self):
            pass

    # A pinned rival uses its own model and settings for its requests.
    rival = {"model": "rival-model", "sampling": {"temperature": 0.0}}
    episode, _ = play(
        Session,
        lambda _: '{"action": 1}',
        taskset={"pilot_seat": "player_a"},
        opponent=opponent,
        rival=rival if pinned else {},
    )
    assert episode.ok, episode.errors
    traces = {t.info["seat"]: t for t in episode.traces}
    assert set(traces) == ({"player_a", "player_b"} if not bots else {"player_a"})
    reward = "seat_win" if opponent == "self_play" else "pilot_win"
    for seat, trace in traces.items():
        assert trace.rewards[reward].score == float(seat == winner)
        assert trace.rewards["recording_validity"].weight == 0.0
        assert trace.info["match"] == {
            "eval": "xmage-poc",
            "id": trace.info["recording_path"],
            "bots": bots,
            "finished": True,
            "winner": winner,
            "cluster": trace.info["seed"],
        }
    # Only the policy trains: a pinned rival is a fixed opponent.
    assert traces["player_a"].agent.trainable
    assert {c.model for c in traces["player_a"].calls} == {"local"}
    if opponent == "self_play":
        rival = traces["player_b"]
        assert rival.agent.trainable is not pinned
        model = "rival-model" if pinned else "local"
        assert rival.agent.config.model == model
        assert {c.model for c in rival.calls} == {model}
        if pinned:
            assert rival.agent.config.sampling.temperature == 0.0
