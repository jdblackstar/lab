"""The local model star. No direct outcome is an input to fit() or main()."""

from __future__ import annotations

import numpy as np
from scipy.special import expit

from common import (
    OUT,
    ROLES,
    RNG,
    block_weights,
    ci,
    role_star,
    star,
    write_csv,
    write_json,
)
from local_models import PLANS
from panels import blocks, marginal_fit, offsets, panel
from trace_data import SHORT

SCRIPT = "scripted_v1"
CAL = [k for k in PLANS if k.startswith("cal")]
DIRECT = [k for k in PLANS if k.startswith("direct")]
NAMES = [SHORT[PLANS[k][0]] for k in CAL]
PAIRS = [tuple(SHORT[m] for m in PLANS[k][:2]) for k in DIRECT]
INDEX = np.array([(NAMES.index(a), NAMES.index(b)) for a, b in PAIRS]).T
PRIORS = {
    "direct41": 0.60,
    "direct4k": 0.55,
    "direct4p": 0.55,
    "directp1": 0.60,
    "directpk": 0.55,
    "directk1": 0.65,
}


def games(phases, *, keep=False):
    """All blocks for one edge. Use common seeds when comparing direct edges."""
    data = []
    for k in phases:
        a, b, seed, n, _ = PLANS[k]
        data.append(panel(k, seed, n, [(SHORT[a], SHORT[b])], keep=keep))
    n = min(map(len, data))
    if any(len(x) != n for x in data):
        assert set(phases) <= set(DIRECT)
        assert len({PLANS[k][2] for k in phases}) == 1
    return np.concatenate([x[:n] for x in data], axis=1)


def fit(anchor, mirror, n, *, all_models=True):
    """Optional leading dimensions are paired bootstrap resamples."""
    i, j = INDEX
    role = role_star(anchor[..., i, :], anchor[..., j, :], mirror[..., None, :], n)

    def expand(z):
        return np.broadcast_to(z, role.shape)

    avg = anchor.mean(-1)
    fixed = star(avg, 4 * n)[..., i, j, None]
    base = offsets(mirror, n)
    s = marginal_fit(avg, base, n)
    preds = dict(
        star=expand(fixed),
        role_star=role,
        common_star=expit(s[..., i, None] - s[..., j, None] + base[..., None, :]),
        mirror=expand(expit(base[..., None, :])),
    )
    if all_models:
        preds.update(
            prior4=expand(star(avg, 4 * n, 4)[..., i, j, None]),
            prior10=expand(star(avg, 4 * n, 10)[..., i, j, None]),
            intuitive=expand(np.array([PRIORS[k] for k in DIRECT])[:, None]),
            coin=expand(0.5),
            role_star_average=expand(role.mean(-1, keepdims=True)),
            common_star_average=expand(preds["common_star"].mean(-1, keepdims=True)),
        )
    return preds


def calibration():
    y = games(CAL)
    mirror = panel("mirror", 5001, len(y), [(SCRIPT, SCRIPT)])[:, 0]
    return y, mirror


def draws(y, mirror):
    w = block_weights(len(y), 50000, seed=RNG + 31)
    return fit(blocks(w, y), w @ mirror, len(y), all_models=False)


def future_scores(rng, p, n, rho):
    """Marginal draws. Common-shock blocks plus four trials per remaining block."""
    shared = rng.binomial(n, rho, size=p.shape)
    wins = 4 * rng.binomial(shared, p) + rng.binomial(4 * (n - shared), p)
    return wins / (4 * n)


def scenarios(anchor, probabilities):
    """Freeze every feasible sample size before the throughput choice."""
    from payoffs import bounded
    from power import transfer
    from transfer import raw_forecast

    n = len(anchor)
    smoothed = (anchor.sum((0, 2)) + 0.5) / (4 * n + 1)
    lower, upper = bounded(anchor.mean(-1), alpha=0.05 / 2)
    i, j = INDEX
    low = raw_forecast(lower[i], upper[j], 0.0)
    high = raw_forecast(upper[i], lower[j], 1.0)
    inspection, power = [], []
    rng = np.random.default_rng(RNG + 271)
    for rho in (0.0, 0.2, 0.5):
        power.extend(transfer(rng, 20000, n, 64, smoothed[i[0]], smoothed[j[0]], rho))
        for m in (32, 48, 64):
            low_score, high_score = ci(future_scores(rng, probabilities, m, rho))
            for e, (left, right) in enumerate(PAIRS):
                if m != 64 and e == 0:
                    continue
                inspection.append(
                    dict(
                        first=left,
                        second=right,
                        rho=rho,
                        blocks=m,
                        fit_bounded_low=low[e],
                        fit_bounded_high=high[e],
                        future_low=low_score[e],
                        future_high=high_score[e],
                    )
                )
    write_csv(OUT / "local_future.csv", inspection)
    write_csv(OUT / "local_power.csv", power)


def main():
    y, m = calibration()
    point = fit(y.mean(0), m.mean(0), len(y))
    boot = draws(y, m)
    scenarios(y, boot["star"][..., 0])
    omit = fit((y.sum(0) - y) / (len(y) - 1), (m.sum(0) - m) / (len(y) - 1), len(y) - 1)
    loo = []
    for seed in range(len(y)):
        loo.append(
            dict(
                omitted=seed + 5001,
                **{k: omit["star"][seed, e, 0] for e, k in enumerate(DIRECT)},
                **{
                    k + "_role": omit["role_star"][seed, e].mean()
                    for e, k in enumerate(DIRECT)
                },
            )
        )
    write_csv(OUT / "local_forecasts_loo.csv", loo)
    write_json(
        OUT / "local_forecasts.json",
        dict(
            roles=ROLES,
            direct_order=PAIRS,
            agent_order=NAMES,
            calibration_blocks=len(y),
            anchor_means=y.mean((0, 2)),
            anchor_roles=y.mean(0),
            scripted_mirror=m.mean(0),
            probabilities=point,
            fit95={k: ci(v.mean(-1)) for k, v in boot.items()},
            role_fit95={k: ci(v) for k, v in boot.items()},
        ),
    )


if __name__ == "__main__":
    main()
