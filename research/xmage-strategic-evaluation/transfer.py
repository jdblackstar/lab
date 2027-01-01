"""Independent test and calibration blocks. Never bootstrap the role cells."""

from __future__ import annotations

import numpy as np
from scipy.special import expit
from scipy.stats import t

from common import skill, ci, losses
from payoffs import bounded


def log_estimate(x):
    n = len(x)
    theta = skill(x.mean(0), 4 * n)
    p = expit(theta)
    d = (4 * n / (4 * n + 1)) / (p * (1 - p))
    return theta, (x - x.mean(0)) * d


def triangle(anchor, test, indices):
    """Marginal transfer closure and delta test as simulated in power.py.

    Inputs are four-game means. Calibration and direct seeds are independent.
    The active comparison uses both correlated anchor scores in each block.
    """
    i, j = indices
    n, m = len(anchor), len(test)
    a, va = log_estimate(anchor)
    z, vz = log_estimate(test)
    trained = a[i] - a[j]
    q = expit(trained)
    residual = z - trained
    # Difference first. The variance includes matched covariance.
    var_cal = np.var(va[:, i] - va[:, j], axis=0, ddof=1) / n
    var_test = np.var(vz, axis=0, ddof=1) / m
    se = np.sqrt(var_test + var_cal)
    ok = np.ptp(va, axis=0) > 1e-14
    valid = ok[i] & ok[j] & (np.ptp(vz, axis=0) > 1e-14)
    df = min(n, m) - 1
    crit = t.ppf(0.975, df)
    stat = np.divide(residual, se, out=np.zeros_like(se), where=valid)
    p = 2 * t.sf(abs(stat), df)
    # Descriptive probability-scale delta approximation, plus the joint
    # bootstrap and a separate finite-sample conservative bounding check.
    error = test.mean(0) - q
    v = np.var(test, axis=0, ddof=1) / m + var_cal * (q * (1 - q)) ** 2
    return dict(
        log_gap=residual,
        se=se,
        valid=valid,
        p=p,
        score=test.mean(0),
        forecast=q,
        error=error,
        delta_lo=error - crit * np.sqrt(v),
        delta_hi=error + crit * np.sqrt(v),
        train_se=np.sqrt(var_cal),
        test_se=np.sqrt(var_test),
    )


def raw_forecast(a, b, default):
    """Odds ratio in probability space, including vacuous 0/0 bounds."""
    x = a * (1 - b)
    den = x + (1 - a) * b
    return np.divide(x, den, out=np.full_like(x, default, dtype=float), where=den > 0)


def boundary_sensitivity(anchor, test, indices, alpha=0.05):
    i, j = indices
    a, b = bounded(anchor, alpha / 3)
    c, d = bounded(test, alpha / 3)
    return c - raw_forecast(b[i], a[j], 1.0), d - raw_forecast(a[i], b[j], 0.0)


def transfer_rows(pairs, anchor, test, indices, boot, star_samples):
    """Marginal probability intervals. Bootstraps are already paired by seed."""
    from common import holm

    data = triangle(anchor, test, indices)
    low, high = boundary_sensitivity(anchor, test, indices)
    direct_interval = ci(boot)
    fixed = ci(boot - data["forecast"])
    combined = ci(boot - star_samples)
    adjusted = holm(data["p"])
    output = []
    for i, (p, q) in enumerate(pairs):
        row = dict(
            first=p,
            second=q,
            **{k: x[i] for k, x in data.items()},
            holm=adjusted[i],
            direct_lo=direct_interval[0, i],
            direct_hi=direct_interval[1, i],
            fixed_lo=fixed[0, i],
            fixed_hi=fixed[1, i],
            joint_lo=combined[0, i],
            joint_hi=combined[1, i],
            kl_lo=low[i],
            kl_hi=high[i],
        )
        if not row["valid"]:
            for k in ("p", "holm", "delta_lo", "delta_hi"):
                row[k] = ""
        output.append(row)
    return output


def paired_resample(test, star_p, role_p):
    """Each bootstrap draw scores all predictions on its own resampled test mean."""
    diff = []
    for a, b in zip(losses(test, star_p), losses(test, role_p), strict=True):
        diff.append((a - b).mean(axis=(1, 2)))
    return dict(
        brier95=ci(diff[0]), log95=ci(diff[1]), fraction_positive=(diff[0] > 0).mean()
    )
