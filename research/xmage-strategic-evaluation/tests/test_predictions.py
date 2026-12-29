"""Estimand and data separation checks, using synthetic games only."""

from itertools import combinations

import numpy as np
from scipy.special import expit

import botfit as b
from common import OPPOSITE, block_weights, losses, role_star, skill, star
from panels import blocks, marginal_fit, offsets
from probe import DESIGN, render
from probe_results import effects
from local_models import MARKER, grammar
from optimize import winners


def test_score_and_weight_shapes():
    y = np.array([0.0, 0.5, 1.0])
    br, ll = losses(y, np.array([0.25, 0.5, 0.75]))
    np.testing.assert_allclose(br, [0.0625, 0.25, 0.0625])
    np.testing.assert_allclose(ll, [-np.log(0.75), np.log(2), -np.log(0.75)])
    w = block_weights(5, 211)
    z = np.zeros((5, 2, 4))
    z[:, 1] = np.arange(5)[:, None]
    out = blocks(w, z)
    np.testing.assert_allclose(out[:, :, 0], out[:, :, 3])
    np.testing.assert_allclose(out[:, 1, 1], w @ np.arange(5))


def test_role_inversion():
    a = np.array([0.1, 0.2, 0.3, 0.4])
    c = np.array([0.8, 0.5, 0.1, 0.2])
    m = np.array([0.3, 0.5, 0.2, 0.8])
    np.testing.assert_allclose(
        role_star(a, c, m, 7), 1 - role_star(c, a, m, 7)[OPPOSITE]
    )
    base = offsets(m, 7)
    np.testing.assert_allclose(base, -base[OPPOSITE], atol=1e-14)
    abilities = marginal_fit(np.array([0.0, 0.1, 0.9, 1.0]), base, 7)
    np.testing.assert_allclose(
        expit(abilities[:, None] + base).mean(1), expit(skill([0.0, 0.1, 0.9, 1.0], 28))
    )


def test_star_exact_anchored_odds():
    p = star([0.96, 0.90], 100)
    assert np.isclose(p[0, 1], (96.5 * 10.5) / (96.5 * 10.5 + 90.5 * 4.5))
    np.testing.assert_allclose(p + p.T, 1)


def test_antisymmetry():
    for k in b.DENSE:
        for a, d in combinations(b.POOL, 2):
            for r in range(4):
                np.testing.assert_array_equal(
                    b.vector(a, d, r, k), -b.vector(d, a, OPPOSITE[r], k)
                )


def test_no_target_edge_leakage():
    y = np.random.default_rng(361).binomial(1, 0.6, (32, len(b.TRAIN), 4)).astype(float)
    # Replace an entire target and check every extrapolator on that edge.
    target = b.HELD[5]
    altered = y.copy()
    altered[:, b.TRAIN.index(target)] = 0
    old, new = b.forecasts(y), b.forecasts(altered)
    for k in old:
        if k.startswith("seen"):
            assert not np.allclose(old[k][5], new[k][5])
        else:
            np.testing.assert_array_equal(old[k][5], new[k][5])
    assert sorted(set(b.HELD) | set(b.SPOKES)) == sorted(b.PAIRS)


def test_tiebreak():
    scores = {"b": 0.8, "c": 0.8, "a": 0.6}
    assert winners(scores, ["c", "b", "a"]) == "c"
    assert winners(scores, ["a", "b", "c"]) == "b"


def test_probe_factors_are_orthogonal():
    # Synthetic constant chooser, line chooser, example copier, semantic chooser.
    always_zero, first, copy, play = [{} for _ in range(4)]
    for key in DESIGN:
        ex, i, line, mode = key
        always_zero[key] = 0
        first[key] = i if not line else 1 - i
        copy[key] = int(ex == "1")
        play[key] = i
    np.testing.assert_allclose(effects(always_zero)[:3], [0, 1, 0])
    np.testing.assert_allclose(effects(first)[:3], [0, 0, 1])
    np.testing.assert_allclose(effects(copy)[:3], [1, 1 / 3, 0])
    np.testing.assert_allclose(effects(play)[:3], [0, 0, 0])


def test_grammar_only_excludes_undo_in_commit():
    ex = dict(
        system='<answer>{"action": 0}</answer>',
        text="state" + MARKER + "  0: remove_attacker | Remove it\n  1: pass | Done",
    )
    for e, i, line, mode in DESIGN:
        sys, user = render(ex, e, i, line)
        assert f'"action": {e}' in sys["content"]
        raw = user["content"]
        assert f"  {i}: remove_attacker" in raw.split(MARKER)[-1].splitlines()[line]
        assert grammar(raw, mode)[1] == 2
        assert "remove_attacker" in grammar(raw, "label")[0]
        assert "remove_attacker" not in grammar(raw, "commit")[0]
        assert "pass | Done" in grammar(raw, "commit")[0]


def test_keep_changes_only_mulligans():
    ordinary = "Query ASK: Use trick?"
    options = MARKER + "  0: no | No / keep\n  1: yes | Yes"
    case = "state\nQuery ASK: Mulligan down to 6 cards?" + options
    assert "yes |" in grammar(case, "commit")[0]
    assert "yes |" not in grammar(case, "keep")[0]
    assert "yes |" in grammar("state\n" + ordinary + options, "keep")[0]
    assert "No / keep" in grammar(case, "keep")[0]


def test_future_score_draws_follow_block_variance():
    from localfit import future_scores

    p = np.broadcast_to([0.0, 0.4, 0.7, 1.0], (40000, 4))
    base = p[0]
    for rho in (0.0, 0.2, 0.5, 1.0):
        scores = future_scores(np.random.default_rng(4533), p, 32, rho)
        np.testing.assert_allclose(scores.mean(0), base, atol=0.002)
        expected = (1 + 3 * rho) * base * (1 - base) / (4 * 32)
        np.testing.assert_allclose(scores.var(0), expected, rtol=0.025)
        if rho == 1:
            assert np.all(scores * 32 == np.round(scores * 32))
