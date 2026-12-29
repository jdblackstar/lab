"""Reference identity, edge exclusion, equal cost and averaging tests."""

import numpy as np
import pytest

from botfit import POOL, HELD, PANEL
from split import predict, references, summarize


def test_each_reference_gets_ten_pairs_and_no_self_match():
    used = references()
    np.testing.assert_array_equal(np.bincount(used.ravel()), np.full(6, 10))
    for refs, edge in zip(used, HELD, strict=True):
        assert {PANEL[k] for k in refs} == set(PANEL) - set(edge)


def test_excluded_pairs_and_schedules_on_synthetic_scores():
    rng = np.random.default_rng(2354)
    x = rng.random((2, 2, len(POOL), len(POOL)))
    probs = predict(x)
    for e, edge in enumerate(HELD):
        i, j = map(POOL.index, edge)
        other = x.copy()
        other[..., i, j] = other[..., j, i] = 1
        changed = predict(other)
        for k, p in probs.items():
            np.testing.assert_array_equal(changed[k][..., e, :], p[..., e, :])
        for s in (0, 1):
            for col, peer in enumerate(references()[e]):
                a, b = [
                    (128 * np.array([x[1, s, u, -1], x[1, 1 - s, u, peer]]) + 0.5) / 129
                    for u in (i, j)
                ]
                left = sum(a * (1 - b))
                right = sum((1 - a) * b)
                assert probs["split"][1, s, e, col] == pytest.approx(
                    left / (left + right)
                )


def test_expected_losses_separately_for_each_reference():
    rng = np.random.default_rng(42)
    x = rng.random((2, 6, len(POOL), len(POOL)))
    y = rng.integers(0, 5, (24, len(HELD))) / 4
    p = predict(x.mean(1))
    result = summarize(x, y, p)
    for k, v in p.items():
        detail = result["designs"][k]
        expected = np.mean(
            y[:, None, :, None] * (1 - v) ** 2 + (1 - y[:, None, :, None]) * v**2
        )
        assert detail["brier"] == pytest.approx(expected)
        assert np.mean(list(detail["reference_brier"].values())) == pytest.approx(
            expected
        )
    assert result["p_both"] == max(
        result["designs"][k]["p"] for k in ("script", "peer")
    )
