"""Post hoc stability of the Q4–Q1 empirical bootstrap agreement interval."""

from collections import Counter
from functools import lru_cache

import numpy as np

from common import OUT, write_csv


def pmf(counts):
    """Sum n independent draws from the empirical distribution of n vectors."""
    n = len(counts)
    empirical = Counter(map(tuple, counts))
    shape = np.max(counts, axis=0)
    prob = np.ones((1,) * len(shape))
    for k in range(1, n + 1):
        update = np.zeros(tuple(1 + k * shape))
        for offset, count in empirical.items():
            window = tuple(
                slice(i, i + s) for i, s in zip(offset, prob.shape, strict=True)
            )
            update[window] += (count / n) * prob
        prob = update
    np.testing.assert_allclose(prob.sum(), 1, atol=1e-12, rtol=0)
    return prob


def probability(w, v, n, prior):
    half = prior / 2
    a = (w + half) * (4 * n - v + half)
    b = (v + half) * (4 * n - w + half)
    return a / (a + b)


def estimates(anchor, direct, *, priors=(1, 4, 10)):
    """Win totals per seed. Half scores, if any, use half-point lattice units."""
    assert anchor.shape == (len(anchor), 2) and direct.ndim == 1
    values = np.r_[anchor.ravel(), direct]
    assert (
        (values >= 0).all()
        and (values <= 4).all()
        and np.equal(2 * values % 1, 0).all()
    )
    factor = 2 if (values % 1).any() else 1

    def omit(x, row):
        if row is None:
            return x
        i = np.flatnonzero((x == row).all(axis=1))[0]
        return np.delete(x, i, axis=0)

    @lru_cache
    def calibration(row, prior):
        x = omit(anchor, row)
        mass = pmf((factor * x).astype(int))
        i, j = np.nonzero(mass)
        estimates = probability(i / factor, j / factor, len(x), prior)
        return probability(*x.sum(0), len(x), prior), estimates, mass[i, j]

    @lru_cache
    def observed(row):
        x = omit(direct[:, None], row)
        mass = pmf((factor * x).astype(int))
        return x.mean() / 4, 4 * len(x) * factor, np.r_[0, np.cumsum(mass)]

    @lru_cache
    def result(a, b, prior):
        p, implied, weights = calibration(a, prior)
        score, den, cdf = observed(b)

        def quantile(level):
            # Condition on each calibration count and look up the independent
            # direct CDF. The search returns the left-continuous quantile.
            lo, hi = -1.0, 1.0
            for _ in range(52):
                mid = (lo + hi) / 2
                k = (np.floor((mid + implied) * den).astype(int) + 1).clip(
                    0, len(cdf) - 1
                )
                if weights @ cdf[k] >= level:
                    hi = mid
                else:
                    lo = mid
            return hi

        low, high = quantile(0.025), quantile(0.975)
        return dict(
            prior=prior,
            forecast=p,
            observed=score,
            error=score - p,
            low=low,
            high=high,
            inside=int(low > -0.10 and high < 0.10),
        )

    for prior in priors:
        yield dict(panel="full", omitted="", **result(None, None, prior))
    for i, r in enumerate(anchor):
        yield dict(panel="calibration", omitted=5001 + i, **result(tuple(r), None, 1))
    for i, v in enumerate(direct):
        yield dict(panel="test", omitted=6001 + i, **result(None, (v,), 1))


if __name__ == "__main__":
    from localfit import games

    write_csv(
        OUT / "primary_sensitivity.csv",
        estimates(games(["cal4", "cal1"]).sum(-1), games(["direct41"])[:, 0].sum(-1)),
    )
