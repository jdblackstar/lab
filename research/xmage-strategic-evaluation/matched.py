"""Fit a common-difficulty conditional logit on the matched script spokes."""

import argparse
from itertools import product
import json

import numpy as np
from scipy.special import expit, softmax

from common import OUT, RNG, block_weights, ci, losses, star, write_json


def sufficient(x):
    """Win totals and size histogram by seed. A draw contributes both possibilities."""
    n, k, roles = x.shape
    hist = np.ones((n, roles, 1))
    for p in x.transpose(1, 0, 2):
        new = np.zeros((n, roles, hist.shape[-1] + 1))
        new[..., 1:] = hist * p[..., None]
        new[..., :-1] += hist * (1 - p[..., None])
        hist = new
    return x.sum(-1), hist.sum(1)


def strengths(wins, count):
    """Newton solve with unit precision on each strength. Rows are independent fits."""
    k = wins.shape[1]
    subsets = np.array(list(product([0.0, 1.0], repeat=k)))
    groups = [subsets[subsets.sum(1) == h] for h in range(1, k)]
    s = np.zeros_like(wins, dtype=float)
    for _ in range(40):
        score = wins - count[:, -1:] - s
        info = np.tile(np.eye(k), (len(s), 1, 1))
        for h, x in enumerate(groups, 1):
            probs = softmax(s @ x.T, axis=1)
            mean = probs @ x
            second = probs @ (x[:, :, None] * x[:, None, :]).reshape(len(x), -1)
            cov = second.reshape(info.shape) - mean[:, :, None] * mean[:, None, :]
            score -= count[:, h, None] * mean
            info += count[:, h, None, None] * cov
        if np.max(abs(score)) < 1e-9:
            return s
        step = np.linalg.solve(info, score[..., None])[..., 0]
        s += step / np.maximum(1, abs(step).max(axis=1, keepdims=True))
    raise ArithmeticError("Conditional strengths did not converge")


def estimates(x, names, pairs):
    i, j = np.array([(names.index(a), names.index(b)) for a, b in pairs]).T
    n = len(x)
    w = np.vstack((np.ones(n), n * block_weights(n, 20000, RNG + 811)))
    wins, count = sufficient(x)
    observed = w @ wins
    s = strengths(observed, w @ count)
    p = expit(s[:, i] - s[:, j])
    base = star(observed / (4 * n), 4 * n)[:, i, j]
    result = dict(
        blocks=n,
        agents=names,
        pairs=pairs,
        strengths=s[0],
        informative=count[:, 1:-1].sum(),
        cells=n * 4,
        size_counts=count.sum(0),
        forecast=p[0],
        fit95=ci(p[1:]),
        star=base[0],
    )
    return result, p, base


def compare(x, p, base):
    """Use identical seeds for both predictors. No calibration games here."""
    y = x.mean(-1)
    w = block_weights(len(y), 20000, RNG + 812)
    z = w @ y
    res = dict(
        blocks=len(y),
        actual=y.mean(0),
        mae=np.mean(abs(y.mean(0) - p[0])),
        star_mae=np.mean(abs(y.mean(0) - base[0])),
    )
    for i, name in enumerate(("brier", "log")):

        def loss(a, b):
            return losses(a, b)[i].mean(-1)

        d = loss(y, base[0]) - loss(y, p[0])
        res[name] = dict(
            matched=loss(y, p[0]).mean(),
            star=loss(y, base[0]).mean(),
            gain=d.mean(),
            fixed95=ci(w @ d),
            joint95=ci(loss(z, base[1:]) - loss(z, p[1:])),
        )
    return res


def main(key, freeze):
    if key == "history":
        from historical import NAMES, COMPS, load

        pairs = [(NAMES[j], NAMES[i]) for i, j in COMPS]
        x = load()[2]
        np.testing.assert_equal(x.sum((0, 2)), [73, 80, 90, 96])
        names = NAMES
    else:
        from pooled import calibration

        x, _, pairs, names = calibration(key)
    info, p, base = estimates(x, names, pairs)
    dest = OUT / f"matched_{key}_forecasts.json"
    if freeze:
        write_json(dest, info)
        return
    if key == "history":
        raise ValueError("Historical outcomes on these matchups are unavailable")
    saved = json.loads(dest.read_text())
    assert saved["pairs"] == list(map(list, pairs))
    for name, arr in [("forecast", p), ("star", base)]:
        np.testing.assert_allclose(saved[name], arr[0], atol=1e-12, rtol=0)
        arr[0] = saved[name]
    if key == "bot":
        from botfit import PAIRS, panel

        y = panel("test", 2001, 128, PAIRS)[64:, [PAIRS.index(e) for e in pairs]]
    else:
        from localfit import games, DIRECT

        y = games(DIRECT)
    write_json(OUT / f"matched_{key}.json", compare(y, p, base))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("key", choices=("history", "local", "bot"))
    parser.add_argument("--freeze", action="store_true")
    args = parser.parse_args()
    main(args.key, args.freeze)
