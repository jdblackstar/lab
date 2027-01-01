"""Prospective design simulations. These are synthetic block counts, never XMage scores."""

from __future__ import annotations

import argparse
import math
from itertools import product

import numpy as np
from scipy.special import expit, logit
from scipy.stats import binom, norm, t

from common import OUT, RNG, write_csv, write_json

BLOCK = np.arange(5) / 4
INDEX = np.array(list(product(BLOCK, repeat=2)))


def marginal(p, rho):
    return (1 - rho) * binom.pmf(np.arange(5), 4, p) + rho * np.array(
        [1 - p, 0, 0, 0, p]
    )


def joint(a, b, rho, paired=0.5):
    """A fraction rho of seeds repeat the same Bernoulli in all roles.
    Half of those common shocks use an identical uniform variate for both agents.
    Others have independent Bernoulli draws per agent. The remaining seeds have
    four independent trials per agent. Each player's within-seed ICC is rho.
    """
    uncoupled = np.outer(marginal(a, 1), marginal(b, 1))
    coupled = np.zeros((5, 5))
    coupled[0, 0] = 1 - max(a, b)
    coupled[4, 4] = min(a, b)
    coupled[4, 0] = max(a - b, 0)
    coupled[0, 4] = max(b - a, 0)
    return (
        (1 - rho) * np.outer(marginal(a, 0), marginal(b, 0))
        + rho * (paired * coupled + (1 - paired) * uncoupled)
    ).ravel()


def moment(freq, values):
    n = freq.sum(1)
    est = (freq @ values) / n
    # Unbiased cluster estimate of variance of a mean
    var = np.maximum(0, (freq @ (values**2) / n - est**2) / (n - 1))
    return est, var


def log_stats(freq, values):
    n = freq.sum(1)
    mean, v = moment(freq, values)
    q = (4 * n * mean + 0.5) / (4 * n + 1)
    deriv = (4 * n / (4 * n + 1)) / (q * (1 - q))
    # Half-win continuity adjustment keeps the logit finite. A zero empirical
    # variance at a boundary is handled conservatively in the test itself.
    return logit(q), v * deriv**2, deriv, mean


def cal_sample(rng, reps, n, a, b, rho):
    m = rng.multinomial(n, joint(a, b, rho), size=reps)
    x, y = INDEX.T
    la, va, da, ma = log_stats(m, x)
    lb, vb, db, mb = log_stats(m, y)
    cov = (m @ (x * y) / n - ma * mb) / (n - 1)
    raw = va + vb - 2 * cov * da * db
    return la - lb, np.maximum(0, raw), (va > 1e-14) & (vb > 1e-14)


def transfer(rng, reps, mc, mt, a, b, rho, alpha=0.025):
    """Compare joint uncertainty with a test that treats the forecast as fixed."""
    c, vc, ok = cal_sample(rng, reps, mc, a, b, rho)
    q = expit(logit(a) - logit(b))
    crit = t.ppf(1 - alpha / 2, min(mc, mt) - 1)
    for shift in (0, -0.10, -0.20, 0.10, 0.20):
        if not 0 < q + shift < 1:
            continue
        fq = rng.multinomial(mt, marginal(q + shift, rho), size=reps)
        h, vh, _, direct = log_stats(fq, BLOCK)
        # This deliberately simple test is accompanied by simulated size.
        diff = h - c
        good = ok & (vh > 1e-14)
        reject = good & (np.abs(diff) > crit * np.sqrt(vh + vc))
        wrong = good & (np.abs(diff) > crit * np.sqrt(vh))
        yield dict(
            a=a,
            b=b,
            q=q,
            shift=shift,
            rho=rho,
            train=mc,
            test=mt,
            alpha=alpha,
            joint=reject.mean(),
            ignore_training=wrong.mean(),
            direct_known_q=(
                (np.abs(h - logit(q)) > crit * np.sqrt(vh)) & (vh > 1e-14)
            ).mean(),
            undefined=1 - good.mean(),
            forecast_sd=np.std(expit(c)),
            direct_sd=np.std(direct),
            total_sd=np.std(direct - expit(c)),
            mcse=np.sqrt(reject.mean() * (1 - reject.mean()) / reps),
        )


def cycle(rng, reps, n, rho, p, k):
    # One prespecified oriented triangle among k independent measured edges.
    count = rng.multinomial(n, marginal(p, rho), size=3 * reps)
    est, var = moment(count, BLOCK)
    crit = t.ppf(1 - 0.05 / (2 * k), n - 1)
    up = (est > 0.5 + np.sqrt(var) * crit) & (var > 1e-14)
    down = (est < 0.5 - np.sqrt(var) * crit) & (var > 1e-14)
    direction = up.reshape(-1, 3).all(1) | down.reshape(-1, 3).all(1)
    return dict(
        edges=k,
        seeds=n,
        games=k * 4 * n,
        rho=rho,
        p=p,
        edge_up=up.mean(),
        joint=direction.mean(),
        point_cycle=(
            (est > 0.5).reshape(-1, 3).all(1) | (est < 0.5).reshape(-1, 3).all(1)
        ).mean(),
        mcse=np.sqrt(direction.mean() * (1 - direction.mean()) / reps),
    )


def pooled_tests(rng, reps, n, k, rho=0.2):
    # Audit of a fixed predictor equal to .5. Independent pairs. Root-mean-square
    # departure is constant but its sign alternates across unrelated test edges.
    for d in (0, 0.05, 0.1, 0.2):
        hits = np.zeros(reps)
        mx = np.zeros(reps)
        selective = np.zeros(reps, dtype=bool)
        for e in range(k):
            f = rng.multinomial(n, marginal(0.5 + d * (-1) ** e, rho), size=reps)
            est, var = moment(f, BLOCK)
            # Here a known null variance is available by construction.
            z = (est - 0.5) / math.sqrt(0.25 * (1 + 3 * rho) / (4 * n))
            hits += z**2
            mx = np.maximum(np.abs(z), mx)
            selective |= (
                np.abs(est - 0.5) > t.ppf(1 - 0.025 / k, n - 1) * np.sqrt(var)
            ) & (var > 1e-14)
        from scipy.stats import chi2

        yield dict(
            k=k,
            n=n,
            games=k * n * 4,
            rho=rho,
            delta=d,
            omnibus=(hits > chi2.ppf(0.95, k)).mean(),
            any_adjusted=selective.mean(),
            any_naive=(mx > norm.ppf(0.975)).mean(),
        )


def cost(mc, mt, inputs, outputs):
    # Standard, no cache discounts. L explicit no breakpoints. N billed uncached.
    luna = (0.10 * inputs + 0.50 * outputs) / 1e6
    nano = (0.20 * inputs + 1.25 * outputs) / 1e6
    return dict(
        calibration=mc,
        direct=mt,
        games=4 * (2 * mc + mt),
        seat_games=8 * (mc + mt),
        input_seat=inputs,
        output_seat=outputs,
        l=luna,
        nano=nano,
        usd=4 * (mc + mt) * (luna + nano),
    )


def main(reps=20000):
    rng = np.random.default_rng(RNG)
    panel = [
        (12, 12),
        (24, 24),
        (32, 32),
        (40, 32),
        (48, 32),
        (56, 24),
        (64, 32),
        (64, 64),
        (96, 96),
        (128, 128),
        (192, 192),
        (256, 256),
        (384, 384),
        (512, 512),
        (768, 768),
        (1024, 1024),
    ]
    rows = []
    for a, b in ((0.60, 0.60), (0.90, 0.90), (0.96, 0.90), (0.80, 0.65), (0.65, 0.50)):
        for rho in (0, 0.2, 0.5):
            for mc, mt in panel:
                rows.extend(transfer(rng, reps, mc, mt, a, b, rho))
    write_csv(OUT / "power_transfer.csv", rows)
    write_csv(
        OUT / "power_cycles.csv",
        (
            cycle(rng, reps, n, rho, p, k)
            for n, k, rho, p in product(
                (16, 32, 48, 64, 96, 128, 192, 256, 384, 512, 768, 1024),
                (3, 21),
                (0.0, 0.2, 0.5),
                (0.5, 0.55, 0.6, 0.65, 0.7),
            )
        ),
    )
    write_csv(
        OUT / "power_edges.csv",
        (
            r
            for n, k in product((16, 32, 64, 128, 256), (1, 3, 6, 15))
            for r in pooled_tests(rng, reps, n, k)
        ),
    )
    write_csv(
        OUT / "cost_designs.csv",
        (
            cost(mc, mt, inputs, outputs)
            for mc, mt in panel
            for inputs, outputs in [
                (125000, 2000),
                (180000, 6000),
                (220000, 16000),
                (300000, 80000),
            ]
        ),
    )
    write_json(
        OUT / "power_settings.json",
        dict(
            seed=RNG,
            replicates=reps,
            max_mcse=0.5 / math.sqrt(reps),
            paired_fraction_in_common_shocks=0.5,
            cycles_and_pooled_edges_independent=True,
            seat_games_per_block=4,
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--reps", type=int, default=20000)
    main(p.parse_args().reps)
