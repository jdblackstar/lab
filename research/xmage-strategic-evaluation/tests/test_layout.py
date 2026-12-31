"""Match the two identity conventions and the original random draws."""

from collections import Counter
from itertools import combinations, product
import json
import pytest

import layout as game


def job(seat, order, role=2, rival=game.SCRIPT):
    names = (game.ACTOR, rival) if not seat else (rival, game.ACTOR)
    return (*names, 42002, role if not seat else 3 - role, order)


def test_schedule_balances_every_rival_role_and_order():
    seeds = {}
    for stage, total, smoke in (("fit", 512, 8), ("test", 10240, 80)):
        schedule = game.plan(stage)
        assert len(schedule) == total and schedule == game.plan(stage)
        counts = Counter()
        for j in schedule:
            seed, rival, seat, role, order = game.cell(j)
            counts[seed, rival, seat, role, order] += 1
        if stage == "fit":
            expected = product(
                range(41001, 41065), [game.SCRIPT], [0], range(4), range(2)
            )
        else:
            expected = product(
                range(42001, 42129), game.RIVALS, range(2), range(4), range(2)
            )
        assert counts == Counter(expected)
        seeds[stage] = {k[0] for k in counts}
        smoke_jobs = game.plan(stage, True)
        assert len(smoke_jobs) == smoke
        assert min(j[2] for j in smoke_jobs) > max(seeds[stage])
    assert not seeds["fit"] & seeds["test"]
    with pytest.raises(ValueError):
        game.plan("invalid")


def menu(seat, pair):
    actions = [
        dict(index=i, kind="target", label="creature", value=f"perm{i}")
        for i in range(5)
    ]
    actions.append(dict(index=5, kind="cancel"))
    for j, i in enumerate(pair):
        actions[i].update(label=game.SEATS[j], value=f"id{j}")
    return dict(
        player=game.SEATS[seat],
        player_id=f"id{seat}",
        actions=actions,
        view=dict(
            players=[dict(playerId=f"id{j}", name=game.SEATS[j]) for j in (1, 0)]
        ),
    )


@pytest.mark.parametrize("seat,order", list(product(range(2), repeat=2)))
def test_every_two_player_permutation_preserves_every_other_action(seat, order):
    for a, b in combinations(range(5), 2):
        for pair in [(a, b), (b, a)]:
            obs = menu(seat, pair)
            f = game.Trial(job(seat, order))
            for i in range(6):

                def select(q, k):
                    assert q == 0 and k == ("target",) * 5 + ("cancel",)
                    return i

                f.policy.choose = select
                m = f.choose(obs)
                expect = pair[order] if i == a else pair[1 - order] if i == b else i
                assert m == expect
                if i in (a, b):
                    before = (order == seat) if i == a else (order != seat)
                    assert (obs["actions"][m]["value"] == obs["player_id"]) == before
            assert obs == menu(seat, pair)
            assert json.loads(f.decisions()) == dict(
                offered=6,
                b_earlier=int(pair[1] < pair[0]) * 6,
                earlier=1,
                later=1,
                own=1,
                opponent=1,
            )


def test_no_second_player_means_no_change_and_bad_alias_is_detected():
    trial = game.Trial(job(0, 1))
    o = menu(0, (0,))
    trial.policy.choose = lambda *args: 0
    assert trial.choose(o) == 0 and trial.tally["offered"] == 0
    obs = menu(0, (0, 1))
    obs["actions"][1]["label"] = "other"
    with pytest.raises(AssertionError):
        trial.choose(obs)


def test_draws_are_matched_and_table_only_sees_action_kinds():
    states = set()
    players = [game.Trial(job(s, o)) for s, o in product(range(2), repeat=2)]
    for trial in players:
        states.add(trial.policy.rng.getstate())
        assert trial.policy.table
    assert len(states) == 1
    for trial in [game.Trial(job(0, 1, role=1)), game.Trial(job(0, 1, rival="Raid"))]:
        assert trial.policy.rng.getstate() not in states
    for _ in range(256):
        indices = [t.choose(menu(t.seat, (0, 1))) for t in players]
        # Swapping A/B order only changes these outputs when a player is chosen.
        assert indices[0] == indices[2] and indices[1] == indices[3]
        assert indices[1] == ({0: 1, 1: 0}).get(indices[0], indices[0])
    for t in players:
        assert not t.stop
        t.choose(menu(t.seat, (0, 1)))
        assert t.stop == "ab"[t.seat] and t.policy.calls == 256


def entry(i, j, score, seat=0, cap=False):
    a, b, s, r, o = job(seat, j)
    out = dict(
        left=a, right=b, seed=s + i, role=r, draw=o, stop="ab"[seat] if cap else ""
    )
    if score is not None:
        out["score"] = score if seat == 0 else 1 - score
    return out


def test_selection_is_robust_to_unresolved_games_and_credits_no_cap():
    def choice(left, right):
        return game.selection(
            [
                entry(i, j, v)
                for j, arm in enumerate((left, right))
                for i, v in enumerate(arm)
            ]
        )

    assert choice([1, 0], [1, 0])["selected"] == "a"
    assert choice([1, 0], [1, None])["selected"] == "ambiguous"
    assert choice([0, None], [1, 1])["selected"] == "b"
    assert choice([1, None], [1, 0])["selected"] == "a"
    for seat in (0, 1):
        assert game.score(entry(0, 0, None, seat)) is None
        assert game.score(entry(0, 0, None, seat, True)) == 0
        for score in (0, 0.5, 1):
            assert game.score(entry(0, 1, score, seat)) == score
