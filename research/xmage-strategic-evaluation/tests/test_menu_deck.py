"""Checks of the two-by-two menu change and deck forecast."""

import json
from itertools import product

import numpy as np
import pytest
from scipy.special import expit, logit

import menu_deck as d
from common import csv_rows, OUT


def test_change_alternatives_have_same_origin_and_script_mean():
    a = np.array([[[0.6, 0.3], [0.7, 0.2]], [[0.4, 0.8], [0.4, 0.8]]])
    p = d.predict(a, np.broadcast_to(a[:, :1], a.shape), 128, 128)
    assert p.shape == (2, 2, 2, 2)
    smooth = (256 * a[:, 1] + 0.5) / 257
    for i in range(2):
        np.testing.assert_allclose(p[i, 1], np.repeat(smooth[i, None], 2, axis=0))
        np.testing.assert_allclose(p[i, 0].mean(-1), smooth[i].mean())
    np.testing.assert_allclose(
        p[0, 0], np.repeat(((256 * a[0, :1] + 0.5) / 257), 2, axis=0)
    )
    np.testing.assert_allclose(p[1, 0], p[1, 1])
    b = np.array([[1, 0], [0.47, 0.16]])
    x = d.predict(a[0], b, 128, 40)
    change = logit(smooth[0]) - logit((256 * a[0, 0] + 0.5) / 257)
    np.testing.assert_allclose(x[1], expit(logit((80 * b + 0.5) / 81) + change))


def test_extreme_interaction_and_refitting_every_omission():
    rng = np.random.default_rng(95023)
    script = rng.integers(0, 2, (24, 2, 4))
    base = rng.integers(0, 2, (12, 2, 4))
    test = rng.integers(0, 2, (12, 2, 4))
    a, b, y = map(d.by_deck, (script, base, test))
    q = d.frozen(a, b)["predictions"]
    result, rows = d.assess(a, b, y, q)
    with pytest.raises(AssertionError):
        d.assess(a, b, y, q + 0.01)
    assert len(rows) == 36
    for i, r in enumerate(rows):
        if i < 24:
            aa, bb, yy = np.delete(a, i, 0), b, y
        else:
            aa, bb, yy = a, np.delete(b, i - 24, 0), np.delete(y, i - 24, 0)
        f = d.frozen(aa, bb)["predictions"]
        scores = np.array(
            [
                (
                    (test if i < 24 else np.delete(test, i - 24, 0))
                    - np.repeat(p, 2, axis=-1)
                )
                ** 2
                for p in f
            ]
        ).mean((1, 2, 3))
        assert r["brier_gain"] == pytest.approx(scores[0] - scores[1])
        diff = (yy - bb).mean((0, 1))
        assert r["interaction"] == pytest.approx(diff[0] - diff[1])
    mask = np.zeros_like(base, dtype=bool)
    mask[1, 0, 1] = mask[2, 1, 3] = True
    values = []
    for v in product((0, 1), repeat=4):
        bb, yy = base.copy(), test.copy()
        bb[mask], yy[mask] = v[:2], v[2:]
        change = (yy - bb).mean((0, 1))
        values.append(change[:2].mean() - change[2:].mean())
    np.testing.assert_allclose(
        d.extreme(base, test, mask, mask), [min(values), max(values)], atol=1e-12
    )
    assert result["interaction"]["mean"] == pytest.approx(d.interaction(b, y).mean())


def test_real_selection_and_usage_match_the_game_ledgers():
    import formats
    from localfit import games
    from panels import field

    x = games(formats.register(), keep=True)
    z = field(x, "score")[:, ::-1]
    r = d.script_diagnostic(z)
    assert r["wins"].tolist() == [[67, 71, 36, 51], [73, 77, 28, 41]]
    assert (r["only_variant"].sum(), r["only_control"].sum()) == (43, 49)
    assert r["deck"]["mean"] == 30 / 256
    assert field(x, "a_attempts").sum((0, 2)).tolist() == [21090, 26813]
    assert field(x, "a_menu_cancel").sum((0, 2)).tolist() == [0, 3033]
    assert field(x, "a_target_menus").sum((0, 2)).tolist() == [2200, 5111]
    assert field(x, "a_cast_cancel").sum((0, 2)).tolist() == [0, 2991]
    assert field(x, "audit").sum((0, 2)).tolist() == [512, 489]
    decision = json.loads((OUT / "target_choice.json").read_text())
    assert decision["training"] == z[:64].mean((0, 2)).tolist()
    assert decision["selected"] == "Q4" and decision["leave_one_changes"] == 0
    assert np.all(z[64:].sum((0, 2)) == [115, 118])
    stats = json.loads((OUT / "format_extension.json").read_text())
    assert stats["restarts"]["selection"]["high"] == -8 / 256
    assert stats["restarts"]["validation"]["low"] == -1 / 256
    assert stats["restarts"]["all"]["high"] < 0


def test_example_match_fresh_rows():
    r = csv_rows(d.DATA / "keep_order.csv")
    assert len(r) == 512 and len({v["seed"] for v in r}) == 64
    x = np.zeros((2, 2, 2), int)
    for v in r:
        x[int(v["example"]), int(v["yes"]), int(v["line"])] += v["yes"] == v["index"]
    assert x.tolist() == [[[53, 21], [11, 0]], [[8, 1], [64, 14]]]
    e = {
        v["term"]: float(v["change"]) for v in csv_rows(OUT / "keep_order_effects.csv")
    }
    assert e == dict(
        match=132 / 256, combined=53 / 64, line_first=100 / 256, index_zero=-6 / 256
    )


def test_both_forecasts_required_before_changed_peer_games(monkeypatch, tmp_path):
    random = np.random.default_rng(178)
    samples = {}
    for phases, n in [(d.change.ANCHOR, 128), (d.change.BASE, 40), (d.change.TEST, 40)]:
        y = random.integers(0, 2, (n, 2, 4))
        samples[phases] = (y.mean(-1), np.ones_like(y), y)
    seen = []

    def read(keys):
        seen.append(keys)
        return samples[keys]

    monkeypatch.setattr(d, "measure", read)
    monkeypatch.setattr(d, "DATA", tmp_path)
    monkeypatch.setattr(d, "OUT", tmp_path)
    monkeypatch.setattr(d, "LOCK", tmp_path / "second.json")
    monkeypatch.setattr(d.change, "register", lambda: True)
    monkeypatch.setattr(d.change, "LOCK", tmp_path / "first.json")
    monkeypatch.setattr(d.change, "PRIVATE", tmp_path / "raw")
    with pytest.raises(AssertionError):
        d.main("freeze")
    d.change.LOCK.touch()
    with monkeypatch.context() as context:
        context.setattr(d.change, "TEST", (d.change.BASE[0],))
        (tmp_path / "raw" / d.change.BASE[0]).mkdir(parents=True)
        with pytest.raises(FileExistsError):
            d.main("freeze")
    d.main("freeze")
    with pytest.raises(FileExistsError):
        d.main("freeze")
    assert d.change.TEST not in seen
    d.main("score")
    assert seen[-1] == d.change.TEST
    assert len(csv_rows(tmp_path / "menu_deck_loo.csv")) == 168
    saved = json.loads((tmp_path / "menu_deck.json").read_text())
    assert saved["adverse"] == [saved["interaction"]["mean"]] * 2


def test_scalar_replay_extremes_against_all_assignments():
    rng = np.random.default_rng(219)
    arms = [rng.integers(0, 2, (n, 2, 4)) for n in (8, 6, 6)]
    flags = [np.zeros_like(x, dtype=bool) for x in arms]
    flags[0][0, 0, 2] = flags[0][0, 1, 1] = flags[1][1, 1, 2] = flags[2][2, 0, 1] = True

    def residual(a, b, y):
        def strength(x):
            return logit((x.sum((0, 2)) + 0.5) / (4 * len(x) + 1))

        s = strength(a)
        return (y.mean((0, 2)) - expit(strength(b) + s[1] - s[0])).mean()

    vals = []
    for i, j, k, outcome in product((0, 1), repeat=4):
        v = [x.copy() for x in arms]
        v[0][flags[0]] = i, j
        v[1][flags[1]] = k
        v[2][flags[2]] = outcome
        vals.append(residual(*v))
    result = d.replay_check(*arms, flags)
    np.testing.assert_allclose(result["extreme"], [min(vals), max(vals)], atol=1e-12)
    assert result["blocks_kept"] == [7, 4]
    assert result["retained"] == pytest.approx(residual(*arms))
    assert result["omit"] == pytest.approx(
        residual(arms[0][1:], *[np.delete(x, [1, 2], axis=0) for x in arms[1:]])
    )
