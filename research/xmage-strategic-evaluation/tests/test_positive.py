"""Positive control. Preserve all endpoint assignments and the original role counts."""

from itertools import product

import numpy as np
import pytest

import positive as p
from common import OUT


def test_old_comparison_recovered_under_either_assignment():
    x, v = p.panels(p.ledger() + p.csv_rows(p.FAILURES), True)
    assert x[:, :, 0].sum() == 225
    assert np.nansum(x[:, :, 1:]) == 859 and np.isnan(x).sum() == 5
    assert v.sum() == 23
    assert p.coverage(x, v)["all_stop_bounds"] == pytest.approx(
        [0.017578125, 0.06494140625]
    )
    result = p.classify(x)
    assert result["assignments"] == 32 and result["complete_seeds"] == 123
    rows, omitted = p.summaries(x, x)
    keep = [r for r in rows if r["group"] == "Q4" and r["deck"] == "both"]
    original = (
        p.csv_rows(OUT / "menu_comparisons.csv")[:2]
        + p.csv_rows(OUT / "menu_complete_deals.csv")[:1]
    )
    for r in keep:
        j = {"high": 0, "low": 1, "complete": 2}[r["scenario"]]
        before = original[j]
        assert r["gap"] == pytest.approx(float(before["difference"]))
        assert (r["t_low"], r["t_high"]) == pytest.approx(
            [float(before[k]) for k in ("t_low", "t_high")]
        )
    assert (
        min(
            r["gap"]
            for r in rows
            if r["group"] == "difference" and r["scenario"] == "low"
        )
        < 0
    )
    assert (
        sum(
            r["scenario"] == "low" and r["group"] == "Raid" and r["deck"] == "both"
            for r in omitted
        )
        == 128
    )
    assert all(
        r["gap"] == 0
        for r in omitted
        if r["group"] == "difference" and r["scenario"] == "complete"
    )


def test_unknown_policy_and_imitation_scores_propagated_separately():
    a = np.zeros((128, 4, 5))
    a[:100, :, 0] = 1
    a[5, 1, 0] = np.nan
    a[6, 1, 1:4] = np.nan
    out = p.classify(a)
    assert out["decision"] == "large_drop" and out["assignments"] == 16
    endpoints = []
    for values in product([0, 1], repeat=4):
        b = a.copy()
        b[np.isnan(b)] = values
        d = p.differences(b).mean(1)
        avg, lwr, upr, _ = p.block_test(d)
        endpoints.append((avg, lwr, upr))
    assert out["min_low"] == pytest.approx(min(r[1] for r in endpoints))
    assert out["max_high"] == pytest.approx(max(r[2] for r in endpoints))
    assert [p.differences(x).mean() for x in p.extremes(a)] == [
        min(r[0] for r in endpoints),
        max(r[0] for r in endpoints),
    ]
    a[:15, 0, 1] = np.nan
    assert p.classify(a)["decision"] == "inconclusive"


def test_positive_comparison_conservative_on_ties_and_missingness():
    a = np.zeros((128, 4, 5))
    assert p.classify(a)["decision"] == "inconclusive"
    a[:6, 1, 0] = 1
    assert p.classify(a)["decision"] == "agreement"
    a[10:128, 3, 0] = 1
    assert p.classify(a)["decision"] == "large_drop"
    assert p.classify(a[:119])["decision"] == "inconclusive"


def test_script_and_imitation_deletion_contrasts_are_paired():
    a = np.zeros((125, 4, 5))
    b = a.copy()
    a[:25, :, 0] = 1
    b[:25, :, 0] = 1
    a[22, 1, 1] = 1
    rows, drops = p.summaries(a, b)
    pair = next(r for r in rows if r["group"] == "difference" and r["deck"] == "both")
    assert pair["gap"] == pytest.approx(-1 / (125 * 4 * 4))
    assert pair["omit_max"] == 0
    assert (
        next(
            r
            for r in drops
            if r["group"] == "difference"
            and r["deck"] == "both"
            and r["omitted"] == 8123
        )["gap"]
        == 0
    )


def test_common_questions_weight_each_policy_equally_and_preserve_fallback():
    # At these menus both training modes are at index zero.
    a = (0, ("target", "target", "cancel"))
    b = (0, ("cast", "pass"))
    rare = (1, ("no", "yes"))
    train = {"Raid": {a: {0: 3, 1: 1}, b: {0: 6}}, "Q4": {a: {0: 3, 1: 1}}}
    test = {"Raid": {a: {0: 9}, b: {1: 1}, rare: {0: 10}}, "Q4": {a: {0: 1}, b: {1: 3}}}
    rows = p.common_menus(test, train)
    group = {(r["group"], r["actor"]): r for r in rows}
    # In each shared stratum the policy accuracy is the same. Only the weights differ.
    for name in train:
        r = group["all", name]
        assert r["common_mode"] == pytest.approx((0.9 + 0.25) / 2)
        assert r["common_draw"] == pytest.approx(0.75 * (0.9 + 0.25) / 2)
        assert group["multiple_targets", name]["common_draw"] == 0.75
        assert group["multiple_targets", name]["mode"] == 1.0
        assert r["included"] == (10 if name == "Raid" else 4)
        assert r["mode"] == (0.95 if name == "Raid" else 0.25)
    assert group["all", "Raid"]["calls"] == 20
