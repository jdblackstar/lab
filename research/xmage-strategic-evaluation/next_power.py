"""Operating characteristics for the single follow-up design, simulated only."""

import numpy as np
from scipy.special import expit
from scipy.stats import t

from common import OUT, RNG, write_csv
from power import INDEX, cal_sample, joint, log_stats, moment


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


if __name__ == "__main__":
    main()
