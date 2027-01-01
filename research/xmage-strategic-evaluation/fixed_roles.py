"""Additive log-odds checks that never assume physical seat exchangeability."""

import json

import numpy as np
from scipy.special import expit, logit
from scipy.stats import t

from closure import logits
from common import OUT, ROLES, holm, skill, write_csv
from payoffs import bounded


def six(g, i, j, s, r):
    """Every column is the actual A-seat game or its B winner on the same role."""

    def a(x, y):
        return g[x, y][:, 0, r]

    return np.column_stack(
        [a(i, j), a(j, s), a(s, i), 1 - a(j, i), 1 - a(s, j), 1 - a(i, s)]
    )


def implied(theta):
    return expit(-theta[..., 1:].sum(-1))


def diagnostic(panels):
    """Each panel is (first seed, aligned trials). The target comes first."""
    count = sum(x.shape[1] for _, x in panels)
    estimates, ranges, samples = [], [], []
    variance = 0.0
    minority = np.inf
    for _, x in panels:
        theta, influence = logits(x, 1)
        estimates.extend(theta)
        samples.extend(x.mean(0))
        variance += influence.sum(1).var(ddof=1) / len(x)
        minority = min(minority, x.sum(0).min(), (1 - x).sum(0).min())
        ranges.append(bounded(x, 0.05 / (8 * count)))
    low, high = np.concatenate(ranges, axis=1)
    coeff = np.asarray(estimates)
    gap = coeff.sum()
    score = samples[0]
    df = min(len(x) for _, x in panels) - 1
    valid = variance > 1e-28 and all((np.ptp(x, axis=0) > 0).all() for _, x in panels)
    p = 2 * t.sf(abs(gap) / np.sqrt(variance), df) if valid else 1.0
    row = dict(
        score=score,
        implied=implied(coeff),
        error=score - implied(coeff),
        log_gap=gap,
        se=np.sqrt(variance),
        minority=minority,
        valid=bool(valid),
        p=p if valid else "",
        kl_low=low[0] - implied(logit(low)),
        kl_high=high[0] - implied(logit(high)),
    )
    omissions = []
    col = 0
    for start, x in panels:
        n, k = x.shape
        changed = np.tile(coeff, (n, 1))
        averages = (x.sum(0) - x) / (n - 1)
        changed[:, col : col + k] = skill(averages, n - 1)
        errors = (averages[:, 0] if col == 0 else score) - implied(changed)
        omissions.extend(dict(omitted=start + i, error=e) for i, e in enumerate(errors))
        col += k
    return row, omissions


def main():
    from confirm import oriented, FIRST, N, FROZEN
    from localfit import SCRIPT, games
    from panels import panel

    spec = json.loads(FROZEN.read_text())
    i, j = spec["star"]["pair"]
    pairs = [tuple(p) for p in spec["fixtures"]]
    a, b = [panel("confirm_" + s, FIRST, N, pairs, "player_" + s) for s in "ab"]
    g = oriented(a, b, pairs)
    test = games(["direct4k", "directpk"])
    cal = games(["calp", "cal4"])
    rows, loo = [], []
    for index, role in enumerate(ROLES):

        def diff(y):
            return np.column_stack((y[:, 0, index], 1 - y[:, 1, index]))

        for label, panels in (
            ("confirmation", [(FIRST, six(g, i, j, SCRIPT, index))]),
            ("local", [(6001, diff(test)), (5001, diff(cal))]),
        ):
            stats, omit = diagnostic(panels)
            key = dict(panel=label, role=role)
            rows.append(key | stats)
            loo.extend(key | r for r in omit)
    assert len(rows) == 8
    for r, p in zip(
        rows, holm([r["p"] if r["valid"] else 1.0 for r in rows]), strict=True
    ):
        r.update(
            holm=p if r["valid"] else "",
            supported=bool(p < 0.05 and abs(r["error"]) >= 0.1),
        )
    write_csv(OUT / "fixed_roles.csv", rows)
    write_csv(OUT / "fixed_roles_loo.csv", loo)


if __name__ == "__main__":
    main()
