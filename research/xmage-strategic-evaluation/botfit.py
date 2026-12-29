"""Generate and freeze out-of-edge predictions on calibration scores alone."""

from __future__ import annotations

from itertools import combinations
import sys

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit

from common import (
    ENV,
    OPPOSITE,
    OUT,
    RNG,
    ROLES,
    block_weights,
    ci,
    role_star,
    skill,
    star,
    write_csv,
)
from panels import averaged, blocks, marginal_fit, offsets, panel

sys.path.insert(0, str(ENV))
from policies import PANEL, SCRIPT, STYLES  # noqa: E402

POOL = (*PANEL, SCRIPT)
PAIRS = list(combinations(POOL, 2))
TRAIN = [*PAIRS, (SCRIPT, SCRIPT)]
HELD = list(combinations(PANEL, 2))
SPOKES = [(k, SCRIPT) for k in PANEL]
SIDES = np.array([(PANEL.index(a), PANEL.index(b)) for a, b in HELD]).T
DENSE = ("scalar", "common", "role", "traits")


def traits(p, q):
    """Fixed antisymmetric feature map. No response data determine its columns."""

    def trait(actor, field):
        return SCRIPT if actor == SCRIPT else getattr(STYLES[actor], field)

    result = []
    for a, b in [("attack", "block"), ("burn", "block"), ("timing", "attack")]:
        for u in sorted({trait(k, a) for k in POOL}):
            for v in sorted({trait(k, b) for k in POOL}):
                result.append(
                    int(trait(p, a) == u and trait(q, b) == v)
                    - int(trait(q, a) == u and trait(p, b) == v)
                )
    return result


def vector(p, q, c, model):
    i, j = POOL.index(p), POOL.index(q)
    # Exclude the script reference column from the scalar contrasts.
    if model in ("scalar", "common"):
        v = (np.eye(len(POOL))[i] - np.eye(len(POOL))[j])[:-1]
        if model == "common":
            v = np.r_[v, np.eye(4)[c, :2] - np.eye(4)[OPPOSITE[c], :2]]
    else:
        v = np.zeros((len(POOL), 4))
        v[i, c] = 1
        v[j, OPPOSITE[c]] -= 1
        v = v.ravel()
        if model == "traits":
            v = np.r_[v, traits(p, q)]
    return v


def design(model):
    return np.array([[vector(a, b, c, model) for c in range(4)] for a, b in TRAIN])


def dense(scores, model, X, edge):
    """Drop every calibration observation of the predicted unordered pair."""
    training = np.arange(len(TRAIN)) != TRAIN.index(edge)
    d = X.shape[-1]
    y = scores[:, training].sum(0).ravel()
    A = X[training].reshape(-1, d)
    weight = np.full(len(y), len(scores), float)
    ridge = np.zeros(d)
    if model in ("scalar", "common"):
        # Exactly one virtual draw per agent vs the script, split over roles.
        # Use a zero role offset for the virtual game.
        virtual = np.eye(len(PANEL), d)
        y = np.r_[y, np.full(len(virtual), 0.5)]
        weight = np.r_[weight, np.ones(len(virtual))]
        A = np.vstack((A, virtual))
        ridge[len(PANEL) :] = 1
    else:
        ridge[: 4 * len(POOL)] = 1
        ridge[4 * len(POOL) :] = 32

    def objective(beta):
        eta = A @ beta
        return (
            weight @ np.logaddexp(0, eta) - y @ eta + 0.5 * ridge @ np.square(beta),
            A.T @ (weight * expit(eta) - y) + ridge * beta,
        )

    # Convex penalized binomial objective. Check the gradient even on exit code 0.
    fit = minimize(
        objective,
        np.zeros(d),
        jac=True,
        method="L-BFGS-B",
        options=dict(ftol=1e-15, gtol=1e-8, maxiter=2000),
    )
    if np.max(abs(fit.jac)) > 1e-4:
        raise RuntimeError(str(fit.message) + " gradient " + str(max(abs(fit.jac))))
    return expit(X[TRAIN.index(edge)] @ fit.x)


def anchored(anchor, mirror, n, *, full=True):
    """Leading dimensions may index joint resamples. Output (...,pair,role)."""
    i, j = SIDES
    p = star(anchor.mean(-1), 4 * n)[..., i, j, None]
    r = role_star(anchor[..., i, :], anchor[..., j, :], mirror[..., None, :], n)
    result = dict(star=np.broadcast_to(p, r.shape), role_star=r)
    if full:
        base = offsets(mirror, n)
        s = marginal_fit(anchor.mean(-1), base, n)
        result.update(
            coin=np.full_like(r, 0.5),
            mirror=np.broadcast_to(expit(base[..., None, :]), r.shape),
            common_star=expit(s[..., i, None] - s[..., j, None] + base[..., None, :]),
        )
    return result


def anchor_scores(y):
    return y[:, [TRAIN.index(k) for k in SPOKES]], y[:, -1]


def forecasts(y):
    a, m = anchor_scores(y)
    result = anchored(a.mean(0), m.mean(0), len(y))
    for model in DENSE:
        X = design(model)
        result["dense_" + model] = np.stack([dense(y, model, X, edge) for edge in HELD])
    repeated = y[:, [TRAIN.index(k) for k in HELD]].mean(0)
    result["seen_pair"] = expit(skill(repeated, len(y)))
    # The direct marginal estimate has one virtual draw for the whole matchup.
    result["seen_marginal"] = np.broadcast_to(
        expit(skill(repeated.mean(-1, keepdims=True), 4 * len(y))), repeated.shape
    )
    for k in ("role_star", "common_star", "dense_common", "dense_role", "dense_traits"):
        result[k + "_average"] = averaged(result[k])
    return result


def main():
    y = panel("train", 1001, 64, TRAIN)
    probs = forecasts(y)
    a, m = anchor_scores(y)
    w = block_weights(len(y), 20000, RNG + 102)
    dist = anchored(blocks(w, a), w @ m, len(y), full=False)
    bounds = {k: ci(p) for k, p in dist.items()}
    rows = []
    for e, (left, right) in enumerate(HELD):
        for c, role in enumerate(ROLES):
            row = dict(
                left=left,
                right=right,
                role=role,
                **{k: float(p[e, c]) for k, p in probs.items()},
            )
            for k, (low, high) in bounds.items():
                row[k + "_lo"] = low[e, c]
                row[k + "_hi"] = high[e, c]
            rows.append(row)
    write_csv(OUT / "bot_forecasts.csv", rows)


if __name__ == "__main__":
    main()
