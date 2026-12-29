"""Log-odds closure on complete graphs. Separate magnitude from majority cycles."""

from __future__ import annotations

from itertools import combinations

import numpy as np
from scipy.special import expit
from scipy.stats import t

from common import OPPOSITE, OUT, RNG, ROLES, skill, write_csv
from payoffs import rectangles


def contrast(a, b, role, pairs):
    """Unit coefficient vector for a directed logit in stored coordinates."""
    d = 1 if role is None else 4
    x = np.zeros((len(pairs), d))
    if (a, b) in pairs:
        x[pairs.index((a, b)), role or 0] = 1
    else:
        x[pairs.index((b, a)), 0 if role is None else OPPOSITE[role]] = -1
    return x.ravel()


def design(pairs, names, strata):
    """Closures and the underlying additive subspace."""
    d = 4 if strata else 1
    covariates = np.zeros((len(pairs), d, len(names), d))
    for e, (p, q) in enumerate(pairs):
        for r in range(d):
            covariates[e, r, names.index(p), r] = 1
            covariates[e, r, names.index(q), OPPOSITE[r] if strata else 0] = -1
    labels, contrasts = [], []
    if not strata:
        s = names[-1]
        for a, b in combinations(names[:-1], 2):
            labels.append(dict(first=a, second=b, via=s))
            contrasts.append(
                contrast(a, b, None, pairs)
                - contrast(a, s, None, pairs)
                + contrast(b, s, None, pairs)
            )
    else:
        for i, k, j, h, c in rectangles(len(names)):
            a, b, x, z = (names[idx] for idx in (i, k, j, h))
            labels.append(dict(white1=a, white2=b, red1=x, red2=z, role=ROLES[c]))
            contrasts.append(
                contrast(a, x, c, pairs)
                - contrast(a, z, c, pairs)
                - contrast(b, x, c, pairs)
                + contrast(b, z, c, pairs)
            )
    X = covariates.reshape(len(pairs) * d, -1)
    H = np.array(contrasts)
    assert not (H @ X).any()
    return X, H, labels


def logits(y, trials):
    n = len(y) * trials
    mean = y.mean(0)
    theta = skill(mean, n)
    p = expit(theta)
    grad = (n / (n + 1)) / (p * (1 - p))
    return theta, (y - mean) * grad


def diagnostics(H, theta, score, seed=RNG, draws=20000):
    """Seed delta method. Multiply all centered influences by the same noise."""
    n = len(score)
    effect = H @ theta
    influence = score @ H.T
    norm = np.linalg.norm(influence, axis=0)
    se = norm / np.sqrt(n * (n - 1))
    valid = (se > 1e-14) & (abs(H) @ (np.ptp(score, axis=0) < 1e-14) == 0)
    if not valid.any():
        return effect, se, valid, np.ones(len(effect)), np.ones(len(effect))
    observed = np.divide(abs(effect), se, out=np.zeros(len(effect)), where=valid)
    rng = np.random.default_rng(seed)
    normalized = influence[:, valid] / norm[None, valid]
    maxima = []
    for start in range(0, draws, 1000):
        g = rng.normal(size=(min(1000, draws - start), n))
        maxima.extend(np.max(abs(g @ normalized), axis=1))
    count = draws - np.searchsorted(np.sort(maxima), observed, side="left")
    return effect, se, valid, 2 * t.sf(observed, n - 1), (1 + count) / (draws + 1)


def projection(theta, X):
    strength, _, _, _ = np.linalg.lstsq(X, theta, rcond=None)
    residual = theta - X @ strength
    return strength, residual


def audit(prefix, y, pairs, names, training=None, *, strata=False):
    X, H, labels = design(pairs, names, strata)

    def reshape(z):
        return z.reshape(len(z), -1) if strata else z.mean(-1)

    trials = 1 if strata else 4
    theta, score = logits(reshape(y), trials)
    effect, se, ok, p, adj = diagnostics(H, theta, score)
    for k, row in enumerate(labels):
        row.update(
            logit=effect[k],
            se=se[k],
            defined=int(ok[k]),
            p_t=p[k] if ok[k] else "",
            p_max=adj[k] if ok[k] else "",
            bonferroni=min(1, p[k] * len(effect)) if ok[k] else "",
        )
    tag = prefix + ("_roles" if strata else "_marginal")
    write_csv(OUT / (tag + "_closures.csv"), labels)
    beta, resid = projection(theta, X)
    result = dict(
        logits=len(theta),
        rank=int(np.linalg.matrix_rank(X)),
        contrast_count=len(effect),
        defined=int(ok.sum()),
        global_max_test_p=float(adj.min()) if ok.any() else None,
        multiplier_discoveries=int((adj < 0.05).sum()),
        bonferroni_discoveries=int((p < 0.05 / len(p)).sum()),
        strengths=beta,
        energy_fraction=resid @ resid / (theta @ theta) if theta @ theta else None,
    )
    if training is not None:
        train, _ = logits(reshape(training), trials)
        _, r0 = projection(train, X)
        result.update(
            calibration_dot_validation=float(r0 @ resid),
            total_dot=float(train @ theta),
            aligned_fraction=r0 @ resid / (train @ theta) if train @ theta else None,
            calibration_residual_norm=np.linalg.norm(r0),
            validation_residual_norm=np.linalg.norm(resid),
        )
    rows = []
    for e, (a, b) in enumerate(pairs):
        for j in range(4 if strata else 1):
            k = 4 * e + j if strata else e
            rows.append(
                dict(
                    first=a,
                    second=b,
                    role=ROLES[j] if strata else "balanced",
                    logit=theta[k],
                    additive=theta[k] - resid[k],
                    residual=resid[k],
                    probability_error=expit(theta[k]) - expit(theta[k] - resid[k]),
                )
            )
    write_csv(OUT / (tag + "_projection.csv"), rows)
    return result
