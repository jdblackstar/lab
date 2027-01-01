"""Check the boundary between observations and controlled replays."""

from copy import deepcopy
from types import SimpleNamespace

import pytest

import redirect
from redirect import SEATS, execute, projection


class Session:
    def __init__(self, messages):
        self.messages = iter(messages)
        self.process = SimpleNamespace(wait=lambda timeout: 0)
        self.sent = []

    def receive(self):
        return next(self.messages)

    def send(self, o, idx):
        self.sent.append((o["player"], idx))


def move(i, side, damage=0, extra=False):
    a, b = SEATS[side], SEATS[1 - side]
    zones = dict(handCount=3, libraryCount=44, battlefield={}, graveyard={})
    # Keep the engine's actor order unmodified even when Red is in B.
    players = [
        dict(name=s, life=(10 - damage if s == a else 2), **zones) for s in SEATS
    ]
    if i == 1:
        menu = [
            dict(kind="target", label=name, index=j, value=name)
            for j, name in enumerate(SEATS)
        ]
    else:
        menu = [dict(kind="pass", label="Pass", index=0)]
        if extra:
            menu.append(dict(kind="cast", label="Cast", index=1))
    seat = b if i == 3 else a
    return dict(
        type="decision",
        observation=dict(
            decision=i,
            player=seat,
            player_id=seat,
            query_type="SELECT",
            actions=menu,
            view=dict(turn=3, step="PRECOMBAT_MAIN", players=players),
        ),
    )


def terminal(n, winner):
    return dict(
        type="result",
        decisions=n,
        players=[dict(name=s, won=s == winner) for s in SEATS],
    )


@pytest.mark.parametrize("side", [0, 1])
@pytest.mark.parametrize("response", [False, True])
def test_control_then_change_only_one_target(side, response, monkeypatch):
    hit = dict(
        decision="1",
        mana="0",
        spell="Viashino Pyromancer",
        before_self="10",
        before_other="2",
    )
    original = [
        move(i, side, 2 if i >= 4 else 0, response and i == 3) for i in range(1, 5)
    ]
    steps = [
        (projection(m["observation"], side), side if j == 0 else 0)
        for j, m in enumerate(original)
    ]

    def check(seq, altered=True):
        game = Session(seq)
        monkeypatch.setattr(
            redirect,
            "verify",
            lambda _: dict(privacy_passed=True, decisions=len(game.sent)),
        )
        return execute(game, None, steps, side, hit if altered else None), game.sent

    ctrl, moves = check(original + [terminal(4, SEATS[1 - side])], False)
    assert (ctrl["status"], ctrl["score"], ctrl["audit"]) == ("terminal", 0, 1)
    result, changed = check(original[:3] + [terminal(3, SEATS[side])])
    assert result == dict(
        status="terminal", score=1, sent=3, audit=1, opponent_forced=int(not response)
    )
    assert moves[0] == (SEATS[side], side)
    assert changed == [(SEATS[side], 1 - side), *moves[1:3]]
    seq = deepcopy(original)
    # The old totals are expressly *not* the expected totals after redirection.
    assert check(seq)[0]["status"] == "life"
    for p in seq[-1]["observation"]["view"]["players"]:
        p["life"] += 2 if p["name"] == SEATS[side] else -2
    assert check(seq + [move(5, side)])[0]["status"] == "exhausted"
    seq[-1]["observation"]["actions"][0]["label"] = "Unexpected"
    assert check(seq)[0]["status"] == "projection"
    assert check(seq[:2] + [terminal(2, SEATS[side])])[0]["status"] == "early"


def test_summary_checks_each_control_and_separates_reused_games(monkeypatch):
    k = ("seatBK", 12001, 2)
    games = {k: (1, 0, 90)}
    hits = {k: {30: dict(mana=0), 60: dict(mana=1)}}
    monkeypatch.setattr(redirect, "cohort", lambda: (games, hits, {}))
    base = dict(
        phase=k[0],
        seed=k[1],
        role=k[2],
        original=0,
        length=90,
        status="terminal",
        audit=1,
        opponent_forced=1,
    )
    rows = [
        dict(**base, decision=i, sent=n, score=int(i > 0))
        for i, n in [(0, 90), (30, 32), (60, 85)]
    ]
    result = redirect.summarize(rows)
    assert result["original_losses"] == 1
    assert result["outcomes"]["gain"] == dict(decisions=2, games=1)
    assert result["outcomes"]["forced_immediate_gain"] == dict(decisions=1, games=1)
    for bad in [rows[1:], rows + [rows[0]], [dict(rows[0], score=1), *rows[1:]]]:
        with pytest.raises(AssertionError):
            redirect.summarize(bad)
    rows[2].update(status="exhausted", score="", sent=90, audit=0)
    assert redirect.summarize(rows)["outcomes"]["unresolved"]["games"] == 1


def test_only_persistent_public_references_ignore_allocation_ids():
    from redirect import action_labels

    def board(sigil, owner=0):
        obs = move(1, 0)["observation"]
        obs["query_type"] = "MULTI_AMOUNT"
        ids = [sigil + str(i) + "-0123-4567-89ab-0123456789ab" for i in range(2)]
        for p in obs["view"]["players"]:
            p["battlefield"] = {}
        obs["view"]["players"][owner]["battlefield"] = {
            oid: dict(name="Soldier", power=2, toughness=2) for oid in ids
        }

        def label(i):
            return (
                "<font color='#F0E68C' object_id='"
                + ids[i]
                + "'>Soldier</font> ["
                + ids[i][:3]
                + "]"
            )

        obs["actions"] = [
            dict(
                kind="allocation",
                label=label(0) + ": " + str(i) + "; " + label(1) + ": " + str(2 - i),
            )
            for i in range(3)
        ]
        return obs

    a, b = board("0123456"), board("89abcde")
    assert action_labels(a, False) != action_labels(b, False)
    assert action_labels(a, True) == action_labels(b, True)
    for c in (board("89abcde", 1),):
        assert action_labels(a, True) != action_labels(c, True)
    changed = deepcopy(b)
    changed["actions"].reverse()
    assert action_labels(a, True) != action_labels(changed, True)
    for old, new in (
        ("[89a]", "[bbb]"),
        ("Soldier", "Knight"),
        ("89abcde0", "89abcde1"),
        (": 2", ": 1"),
    ):
        bad = deepcopy(b)
        bad["actions"][0]["label"] = bad["actions"][0]["label"].replace(old, new)
        assert action_labels(a, True) != action_labels(bad, True)
    next(iter(b["view"]["players"][0]["battlefield"].values()))["power"] = 5
    assert action_labels(a, True) != action_labels(b, True)
    a["query_type"] = "SELECT"
    assert action_labels(a, True) == action_labels(a, False)
