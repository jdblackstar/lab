"""Design calculations for support of practical agreement and low anchor rates.

Secondary planning extension. These are simulations alone. The 95% t intervals
use the delta scale and do not replicate a percentile bootstrap's exact coverage.
"""

import numpy as np
from scipy.special import expit
from scipy.stats import norm, t

from common import OUT, RNG, write_csv
from power import BLOCK, cal_sample, cost, log_stats, marginal, transfer

SCENARIOS = [
    (0.60, 0.60),
    (0.65, 0.50),
    (0.80, 0.65),
    (0.90, 0.90),
    (0.96, 0.90),
    (0.35, 0.10),
    (0.20, 0.05),
    (0.05, 0.05),
    (0.10, 0.02),
]
TARGET = 0.1


def efficient(a, b, rho=0.2, paired=0.5, epsilon=TARGET, goal=0.8):
    """Balanced cost per block between arms, homogeneous synthetic win rates."""
    va, vb = a * (1 - a), b * (1 - b)
    q = a * (1 - b) / (a * (1 - b) + (1 - a) * b)
    scale = (1 + 3 * rho) / 4
    # Common shocks give correlated seed means. See power.joint().
    cov = rho * paired * (min(a, b) - a * b)
    calibration = (q * (1 - q)) ** 2 * (scale * (1 / va + 1 / vb) - 2 * cov / (va * vb))
    test = q * (1 - q) * scale
    z = norm.ppf(0.975) + norm.ppf((1 + goal) / 2)
    total = (np.sqrt(calibration) + np.sqrt(test)) ** 2 * (z / epsilon) ** 2
    share = np.sqrt(calibration) / (np.sqrt(calibration) + np.sqrt(test))
    return (
        q,
        calibration,
        test,
        int(np.ceil(total * share)),
        int(np.ceil(total * (1 - share))),
    )


def agreement(rng, reps, a, b, rho, n, m, q, shift, epsilon=TARGET):
    """Require both ends of the two-sided 95% interval inside [-epsilon,+epsilon]."""
    c, vc, ok = cal_sample(rng, reps, n, a, b, rho)
    p = expit(c)
    freq = rng.multinomial(m, marginal(q + shift, rho), size=reps)
    _, var, grad, observed = log_stats(freq, BLOCK)
    # Recover the raw variance on the probability scale.
    se = np.sqrt(var / grad**2 + (p * (1 - p)) ** 2 * vc)
    error = observed - p
    width = t.ppf(0.975, min(n, m) - 1) * se
    valid = ok & (var > 1e-14)
    success = (valid & (np.abs(error) + width < epsilon)).mean()
    return dict(
        agreement=success,
        invalid_rate=(~valid).mean(),
        mcse=np.sqrt(success * (1 - success) / reps),
        coverage_over_planned=(valid & (np.abs(error - shift) <= width)).mean(),
    )


def main(reps=20000):
    r = np.random.default_rng(RNG + 781)
    rho = 0.2
    rows, boundary = [], []
    for a, b in SCENARIOS:
        q, vc, vd, c, d = efficient(a, b, rho)
        for name, n, m in [("equal_64", 64, 64), ("planned_80", c, d)]:
            for shift in [0.0, -0.1]:
                results = agreement(r, reps, a, b, rho, n, m, q, shift)
                rows.append(
                    dict(
                        a=a,
                        b=b,
                        rho=rho,
                        q=q,
                        shift=shift,
                        design=name,
                        calibration=n,
                        test=m,
                        cal_var=vc,
                        test_var=vd,
                        se_null=np.sqrt(vc / n + vd / m),
                        per_model_games=4 * (n + m),
                        price_scenario_usd=cost(n, m, 180000, 6000)["usd"],
                        **results,
                    )
                )
        if min(a, b) < 0.5:
            for n in (32, 64, 96, 128, 192, 256, 384, 512, 768, 1024, 1536, 2048):
                boundary.extend(transfer(r, reps, n, n, a, b, rho))
    write_csv(OUT / "precision.csv", rows)
    write_csv(OUT / "power_floor.csv", boundary)


if __name__ == "__main__":
    main()
