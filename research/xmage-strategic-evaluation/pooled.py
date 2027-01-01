"""A single strength with role offsets shared by all spokes, including the mirror."""

import argparse
import json

import numpy as np
from scipy.special import expit

import botfit
import localfit
from common import OUT, RNG, ROLES, block_weights, ci, losses, write_csv, write_json
from evaluate import decompose
from panels import blocks, panel

ROLE = np.array([[1, 0], [0, 1], [0, -1], [-1, 0]])


def fit(a, m, n, sides):
    """Vectorized Newton steps for one original sample or a batch of refits."""
    k = a.shape[-2]
    r = np.repeat(np.eye(k + 1)[:, :-1], 4, axis=0)
    x = np.column_stack((r, np.tile(ROLE, (k + 1, 1))))
    w = n + r.sum(1) / 4
    y = (
        n * np.concatenate((a, m[..., None, :]), axis=-2).reshape(*a.shape[:-2], -1)
        + (w - n) / 2
    )
    ridge = np.r_[np.zeros(k), 1, 1]
    beta = np.zeros((*y.shape[:-1], k + 2))
    for _ in range(30):
        p = expit(beta @ x.T)
        gradient = (w * p - y) @ x + ridge * beta
        if np.max(abs(gradient)) < 1e-9:
            break
        hessian = (x.T * (w * p * (1 - p))[..., None, :]) @ x + np.diag(ridge)
        beta -= np.linalg.solve(hessian, gradient[..., None])[..., 0]
    else:
        raise ValueError("Pooled fit has not converged")
    i, j = sides
    h = beta[..., -2:] @ ROLE.T
    return expit((beta[..., i] - beta[..., j])[..., None] + h[..., None, :]), beta


def calibration(key):
    if key == "bot":
        train = panel("train", 1001, 64, botfit.TRAIN)
        return (*botfit.anchor_scores(train), botfit.HELD, botfit.PANEL)
    return (*localfit.calibration(), localfit.PAIRS, localfit.NAMES)


def forecasts(key, a, m, weights=None):
    n = len(a)
    if weights is None:
        means, mirror = a.mean(0), m.mean(0)
    else:
        means, mirror = blocks(weights, a), weights @ m
    if key == "bot":
        others = botfit.anchored(means, mirror, n)
        sides = botfit.SIDES
    else:
        others = localfit.fit(means, mirror, n, all_models=False)
        sides = localfit.INDEX
    p = {k: others[k] for k in ("star", "common_star", "role_star")}
    p["pooled"], beta = fit(means, mirror, n, sides)
    return p, beta


def loss(y, q, metric):
    return losses(y, q)[metric].mean((-1, -2))


def analyse(key, freeze):
    a, m, pairs, names = calibration(key)
    p, beta = forecasts(key, a, m)
    file = OUT / f"pooled_{key}_forecasts.json"
    start = 2017 if key == "bot" else 6001
    if freeze:
        write_json(
            file,
            dict(
                start=start,
                pairs=pairs,
                actors=names,
                roles=ROLES,
                strengths=beta[:-2],
                offsets=ROLE @ beta[-2:],
                probabilities=p,
            ),
        )
        print(key, names, "strengths", beta[:-2], "offsets", ROLE @ beta[-2:])
        return
    saved = json.loads(file.read_text())
    assert saved["start"] == start and saved["pairs"] == list(map(list, pairs))
    for k in p:
        np.testing.assert_allclose(p[k], saved["probabilities"][k], atol=1e-12, rtol=0)
        p[k] = np.asarray(saved["probabilities"][k])
    if key == "bot":
        edges = [botfit.PAIRS.index(e) for e in pairs]
        y = panel("test", 2001, 128, botfit.PAIRS)[start - 2001 :, edges]
    else:
        y = localfit.games(localfit.DIRECT)
    train_w = block_weights(len(a), 20000, RNG + 621)
    test_w = block_weights(len(y), 20000, RNG + 622)
    # Score on the weighted means. Both proper losses are affine in the outcome.
    refits, _ = forecasts(key, a, m, train_w)
    observed = blocks(test_w, y)
    rows = []
    for k in p:
        row = dict(
            panel=key,
            model=k,
            start=start,
            blocks=len(y),
            edge_mae=np.mean(abs(y.mean((0, 2)) - p[k].mean(-1))),
            marginal_brier=losses(y, p[k].mean(-1, keepdims=True))[0].mean(),
            **decompose(y, p["star"], p[k]),
        )
        for metric, name in enumerate(("brier", "log_loss")):
            estimate = loss(y, p[k], metric)
            diff = estimate - loss(y, p["pooled"], metric)
            joint = loss(observed, refits[k], metric) - loss(
                observed, refits["pooled"], metric
            )
            row[name] = estimate.mean()
            row[name + "_pooled_gain"] = diff.mean()
            if k != "pooled":
                for tag, vals in [("fixed", test_w @ diff), ("joint", joint)]:
                    row[name + "_" + tag + "_lo"], row[name + "_" + tag + "_hi"] = ci(
                        vals
                    )
        rows.append(row)
    write_csv(OUT / f"pooled_{key}.csv", rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("key", choices=["local", "bot"])
    parser.add_argument("--freeze", action="store_true")
    args = parser.parse_args()
    analyse(args.key, args.freeze)
