"""Simulated power and a separate pilot-based precision calculation."""

import numpy as np
from scipy.special import expit
from scipy.stats import t

from common import OUT, RNG, write_csv
from power import INDEX, cal_sample, joint, log_stats, moment


def pilot_precision(a, b, y):
    """Project the variance of the planned replication using pilot covariances.

    Compare three scheduling schemes at identical game counts. Evaluate the
    gradient at the pilot means but use the *new* sample sizes for shrinkage
    and for the variances of means. The pilot and replication never pool.
    """
    from common import skill
    from followup import M, N, project

    assert a.shape == (len(a), 2) and b.shape == y.shape == (len(b), 2)
    design = dict(script_blocks=N, peer_blocks=M)
    if any((np.ptp(x, axis=0) == 0).any() for x in (a, b, y)):
        return dict(**design, estimable=False)

    def derivative(x, size):
        p = expit(skill(x.mean(0), 4 * size))
        return (4 * size / (4 * size + 1)) / (p * (1 - p))

    q = project(a.mean(0), b.mean(0), N, M)
    s = q * (1 - q)
    # Influence contributions for the *mean residual*, with script columns
    # and peer columns both ordered control then intervention.
    script = a * derivative(a, N) * [1, -1] * s.mean()
    peers = np.stack((-b * derivative(b, M) * s, y), axis=2) / 2

    def variance(x):
        return x.var(axis=0, ddof=1).sum()

    def estimate(u, v):
        se = np.sqrt(u / N + v / M)
        return dict(
            script_variance=u,
            peer_variance=v,
            se=se,
            halfwidth=t.ppf(0.975, min(N, M) - 1) * se,
        )

    paired = variance(script.sum(1))
    return dict(
        **design,
        estimable=True,
        separate=estimate(variance(script), variance(peers)),
        within_opponent=estimate(paired, variance(peers.sum(2))),
        shared=estimate(paired, variance(peers.sum((1, 2)))),
    )


def scenario(rng, n, m, rho, independent, shift, reps=20000):
    """Two peers, either statistically independent or exactly duplicated.

    On script and peers the control scores .50. The variant scores .60 on
    script and .60+shift on both peers. Exact duplication has one effective
    peer even though it requires the same number of measured games.
    """
    change, variance, ok = cal_sample(rng, reps, n, 0.60, 0.50, rho)
    a, b = INDEX.T
    effects, slopes, errors = [], [], []
    for _ in range(2 if independent else 1):
        f = rng.multinomial(m, joint(0.50, 0.60 + shift, rho), size=reps)
        s, v0, derivative, x = log_stats(f, a)
        y, v1 = moment(f, b)
        prediction = expit(s + change)
        slope = prediction * (1 - prediction)
        cov = (f @ (a * b) / m - x * y) / (m - 1)
        effects.append(y - prediction)
        slopes.append(slope)
        errors.append(v1 + slope**2 * v0 - 2 * slope * derivative * cov)
        ok &= (v0 > 1e-14) & (v1 > 1e-14)
    gap = np.mean(effects, axis=0)
    var = np.mean(slopes, axis=0) ** 2 * variance + np.mean(errors, axis=0) / len(
        errors
    )
    radius = t.ppf(0.975, min(n, m) - 1) * np.sqrt(np.maximum(0, var))
    ok &= radius > 1e-14
    power = np.mean(ok & (abs(gap) > radius))
    return dict(
        calibration=n,
        direct=m,
        games=8 * n + 16 * m,
        seat_games=8 * n + 32 * m,
        rho=rho,
        peer_dependence="independent" if independent else "identical",
        shift=shift,
        rejection=power,
        supported_agreement=np.mean(ok & (abs(gap) + radius < 0.10)),
        coverage=np.mean(ok & (abs(gap - shift) <= radius)),
        reps=reps,
        mcse=np.sqrt(power * (1 - power) / reps),
    )


def covariance_check(rng, n, m, rho, shift, reps=20000):
    """Independent simulated peers with estimated vs known zero covariance.

    The planning grid uses the dependence in the data generator. The analysis
    estimates cross-peer covariance. Here both use exactly the same draws.
    """
    from common import skill

    change, variance, ok = cal_sample(rng, reps, n, 0.60, 0.50, rho)
    idx = rng.choice(len(INDEX), (reps, m, 2), p=joint(0.50, 0.60 + shift, rho))
    x, y = (v[idx] for v in INDEX.T)
    base = skill(x.mean(1), 4 * m)
    prob = expit(base)
    q = expit(base + change[:, None])
    slope = q * (1 - q)
    derivative = (4 * m / (4 * m + 1)) / (prob * (1 - prob))
    residual = y - (slope * derivative)[:, None, :] * x
    gap = (y.mean(1) - q).mean(1)
    ok &= ((np.ptp(x, 1) > 0) & (np.ptp(y, 1) > 0)).all(1)
    row = dict(calibration=n, direct=m, rho=rho, shift=shift, reps=reps)
    for label, v in (
        ("independent", residual.var(1, ddof=1).sum(1) / 4),
        ("estimated", residual.mean(2).var(1, ddof=1)),
    ):
        se = np.sqrt(slope.mean(1) ** 2 * variance + v / m)
        radius = t.ppf(0.975, min(n, m) - 1) * se
        valid = ok & (se > 1e-12)
        row[label + "_reject"] = np.mean(valid & (abs(gap) > radius))
        row[label + "_agree"] = np.mean(valid & (abs(gap) + radius < 0.10))
    return row


def main():
    rng = np.random.default_rng(RNG + 903)
    write_csv(
        OUT / "next_power.csv",
        (
            scenario(rng, 2 * m, m, r, independent, shift)
            for m in (64, 128, 192, 256, 384)
            for r in (0.2, 0.5)
            for independent in (True, False)
            for shift in (0.0, -0.1, 0.1)
        ),
    )
    check = np.random.default_rng(RNG + 907)
    write_csv(
        OUT / "next_power_covariance.csv",
        (
            covariance_check(check, n, m, rho, shift)
            for n, m in [(128, 40), (384, 192)]
            for rho in (0.2, 0.5)
            for shift in (0, -0.10, 0.10)
        ),
    )


if __name__ == "__main__":
    main()
