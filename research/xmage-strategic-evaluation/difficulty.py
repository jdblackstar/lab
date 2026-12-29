"""Extra test-time information from a *separate* script mirror on the same seed."""

from __future__ import annotations

import argparse
import json

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit

import botfit
import localfit
from common import (
    OUT,
    RNG,
    ROLES,
    block_weights,
    ci,
    holm,
    losses,
    write_csv,
    write_json,
)
from evaluate import summary
from panels import panel

MIRROR = [(botfit.SCRIPT, botfit.SCRIPT)]


def difficulty(mirror):
    return (mirror + 1 - mirror[:, ::-1]) / 2


def slope(anchor, z):
    """Control for both policy and role when estimating a single common shift."""
    shape = anchor.shape[1:]

    def objective(params):
        intercept = params[:-1].reshape(shape)
        beta = params[-1]
        x = z[:, None, :] - 0.5
        eta = intercept + beta * x
        nll = (np.logaddexp(0, eta) - anchor * eta).sum()
        penalty = (np.logaddexp(0, intercept) - 0.5 * intercept).sum() + 0.5 * beta**2
        resid = expit(eta) - anchor
        return (
            nll + penalty,
            np.r_[
                (resid.sum(0) + expit(intercept) - 0.5).ravel(),
                (resid * x).sum() + beta,
            ],
        )

    fit = minimize(
        objective,
        np.zeros(1 + np.prod(shape)),
        method="L-BFGS-B",
        jac=True,
        options=dict(ftol=1e-15, gtol=1e-9),
    )
    if abs(fit.jac).max() > 1e-4:
        raise ValueError(fit.message)
    return fit.x[-1]


def refine(anchor, calibration, base, mirror):
    x, z = difficulty(calibration), difficulty(mirror)
    beta = slope(anchor, x)
    low = np.full_like(base, -50.0)
    high = -low
    for _ in range(60):
        center = (low + high) / 2
        prediction = expit(center + beta * (x[:, None, :] - 0.5)).mean(0)
        low = np.where(prediction < base, center, low)
        high = np.where(prediction < base, high, center)
    np.testing.assert_allclose(prediction, base, atol=1e-12)
    return expit(center + beta * (z[:, None, :] - 0.5)), beta


def inputs(key):
    if key == "bot":
        data = panel("train", 1001, 64, botfit.TRAIN)
        a, m = botfit.anchor_scores(data)
        base = botfit.anchored(a.mean(0), m.mean(0), len(a), full=False)["role_star"]
        pairs = botfit.HELD
        test = panel("mirror_bots", 2001, 128, MIRROR)[:, 0]
        start = 2001
    elif key == "local":
        a, m = localfit.calibration()
        base = localfit.fit(a.mean(0), m.mean(0), len(a), all_models=False)["role_star"]
        pairs = localfit.PAIRS
        test = panel("mirror_direct", 6001, 64, MIRROR)[:, 0]
        start = 6001
    else:
        raise ValueError(key)
    return a, m, base, pairs, test, start


def freeze(key):
    a, m, base, pairs, test, start = inputs(key)
    pred, beta = refine(a, m, base, test)
    write_json(
        OUT / f"difficulty_{key}_forecasts.json",
        dict(
            start=start,
            pairs=pairs,
            roles=ROLES,
            beta=beta,
            base=base,
            predictions=pred,
            mirror_calibration=m.mean(0),
            mirror_test=test.mean(0),
            calibration_disagree=np.mean(m != 1 - m[:, ::-1]),
            test_disagree=np.mean(test != 1 - test[:, ::-1]),
        ),
    )
    print(key, "calibration slope", beta, "predictions", pred.size)


def check(key):
    a, m, base, pairs, test, start = inputs(key)
    frozen = json.loads((OUT / f"difficulty_{key}_forecasts.json").read_text())
    pred = np.array(frozen["predictions"])
    np.testing.assert_allclose(pred, refine(a, m, base, test)[0], rtol=0, atol=1e-11)
    if key == "bot":
        y = panel("test", 2001, 128, botfit.PAIRS)[
            :, [botfit.PAIRS.index(p) for p in pairs]
        ]
    else:
        y = localfit.games(localfit.DIRECT)
    assert (
        len(pred) >= len(y)
        and frozen["start"] == start
        and [list(p) for p in pairs] == frozen["pairs"]
    )
    pred = pred[: len(y)]
    scores = losses(y, pred)
    diff = [(o - n).mean((1, 2)) for o, n in zip(losses(y, base), scores, strict=True)]
    v = diff[0]
    omit = (v.sum() - v) / (len(y) - 1)
    write_csv(
        OUT / f"difficulty_{key}_loo.csv",
        (dict(seed=start + i, gain=d) for i, d in enumerate(omit)),
    )
    detail = []
    for e, (i, j) in enumerate(pairs):
        br = losses(y, base)[0][:, e]
        detail.append(
            dict(
                left=i,
                right=j,
                actual=y[:, e].mean(),
                base=base[e].mean(),
                prediction=pred[:, e].mean(),
                gain=br.mean() - scores[0][:, e].mean(),
                base_mae=abs(y[:, e].mean() - base[e].mean()),
                forecast_mae=abs(y[:, e].mean() - pred[:, e].mean()),
            )
        )
    write_csv(OUT / f"difficulty_{key}_edges.csv", detail)
    return dict(
        brier=summary(v),
        bootstrap=ci(block_weights(len(y), 50000, RNG + 256) @ v),
        baseline=losses(y, base)[0].mean(),
        with_mirror=scores[0].mean(),
        shifted=losses(y, np.roll(pred, 1, axis=0))[0].mean(),
        log_gain=summary(diff[1]),
        loo=[omit.min(), omit.max()],
    )


def results():
    tested = {k: check(k) for k in ["bot", "local"]}
    for data, adj in zip(
        tested.values(), holm([d["brier"]["p"] for d in tested.values()]), strict=True
    ):
        data["holm"] = adj
    write_json(OUT / "difficulty.json", tested)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["bot", "local", "results"])
    phase = parser.parse_args().phase
    if phase == "results":
        results()
    else:
        freeze(phase)
