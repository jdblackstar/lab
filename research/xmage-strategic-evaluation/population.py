"""Calibration-only selections, then independent tests against common opponents."""

from __future__ import annotations

from itertools import permutations, combinations
import json

import numpy as np
from scipy.optimize import linprog

from common import OUT, RNG, block_test, block_weights, ci, holm, write_csv, write_json
from botfit import PAIRS, POOL, TRAIN, panel
from payoffs import orientations, matrix, positive

PLAN = OUT / "population_forecasts.json"


def minimax(m):
    """Row player's maximin in a zero-sum empirical table, retaining all actions."""
    n = len(m)
    res = linprog(
        [0.0] * n + [-1.0],
        A_ub=np.column_stack((-m.T, np.ones(n))),
        b_ub=np.zeros(n),
        A_eq=[[1.0] * n + [0.0]],
        b_eq=[1.0],
        bounds=[(0, None)] * n + [(None, None)],
        method="highs",
    )
    if not res.success:
        raise ValueError(res.message)
    w = np.maximum(res.x[:n], 0)
    w /= w.sum()
    assert np.isclose((w @ m).min(), -res.fun)
    return w


def support_bounds(m):
    # In a skew game all optimum mixtures guarantee exactly 0.5.
    n = len(m)
    out = []
    for i in range(n):
        bounds = []
        for sign in [1, -1]:
            res = linprog(
                np.eye(n)[i] * sign,
                A_ub=-m.T,
                b_ub=np.full(n, -0.5 + 1e-9),
                A_eq=np.ones((1, n)),
                b_eq=[1.0],
                method="highs",
            )
            if not res.success:
                raise ValueError(res.message)
            bounds.append(res.x[i])
        out.append(bounds)
    return np.array(out)


def difference(payoff, i, j, ref):
    return np.stack(
        [
            payoff[..., i, -1] - payoff[..., j, -1],
            (payoff[..., j, ref] - payoff[..., i, ref]).mean(-1),
        ],
        axis=-1,
    )


def cycle_margins(payoff, i, j, k):
    return (
        np.stack([payoff[..., i, j], payoff[..., j, k], payoff[..., k, i]], axis=-1)
        - 0.5
    )


def select(m, names=POOL):
    n = len(m)
    picks = {}
    for key in ("population", "specific"):
        cases = []
        for i, j in permutations(range(n - 1), 2):
            others = [z for z in range(n - 1) if z not in (i, j)]
            choices = [[z] for z in others] if key == "specific" else [others]
            for ref in choices:
                cases.append(
                    dict(
                        a=names[i],
                        b=names[j],
                        references=[names[k] for k in ref],
                        training=difference(m, i, j, ref),
                    )
                )
        picks[key] = max(cases, key=lambda r: r["training"].min())
    tri = max(orientations(n), key=lambda ijk: cycle_margins(m, *ijk).min())
    picks["cycle"] = dict(
        actors=[names[z] for z in tri], training=cycle_margins(m, *tri)
    )
    champion = np.argmax(m[:-1, -1])
    picks["designs"] = dict(
        champion=np.eye(n)[champion], uniform=np.full(n, 1 / n), maximin=minimax(m)
    )
    return picks


def freeze():
    y = panel("train", 1001, 64, TRAIN)[:, :-1]
    m = matrix(y.mean(0), PAIRS, POOL).mean(-1)
    write_json(PLAN, select(m))


def selected_test(m, plan):
    w = block_weights(len(m), 50000, RNG + 174)
    results = {}
    for key in ["population", "specific", "cycle"]:
        r = plan[key]
        out = {}
        if key == "cycle":
            series = cycle_margins(m, *(POOL.index(x) for x in r["actors"]))
        else:
            series = difference(
                m,
                POOL.index(r["a"]),
                POOL.index(r["b"]),
                [POOL.index(x) for x in r["references"]],
            )
            a, b = series.mean(0)
            draws = w @ series
            valid = (draws > 0).all(1)
            out["fraction_both_positive"] = valid.mean()
            out["script_break_even"] = b / (a + b) if min(a, b) > 0 else None
            out["break_even_given_both_positive95"] = (
                ci(draws[valid, 1] / draws[valid].sum(1)) if valid.any() else None
            )
        mean, lower, p = positive(series)
        out.update(
            mean=mean,
            lower95=[float(x) if np.isfinite(x) else None for x in lower],
            p_component=p,
            p_joint=p.max(),
            paired95=ci(w @ series),
            meaningful=bool(mean.min() >= 0.05),
        )
        results[key] = out
    for row, adjusted in zip(
        results.values(), holm([r["p_joint"] for r in results.values()]), strict=True
    ):
        row["holm"] = adjusted
    return results


def mixture(m, plan):
    rows = []
    for name, weights in plan["designs"].items():
        margins = 0.5 - np.einsum("i,sij->sj", weights, m)
        avg, lo, hi, _ = block_test(margins, 0, 0.05 / (3 * len(POOL)))
        lo = np.where(np.isfinite(lo), lo, -0.5)
        hi = np.where(np.isfinite(hi), hi, 0.5)
        # A fixed design playing a pure self-match is a structural zero.
        fixed = np.asarray(weights) == 1
        lo[fixed] = hi[fixed] = 0
        rows.append(
            dict(
                design=name,
                worst=POOL[np.argmax(avg)],
                shortfall=avg.max(),
                simultaneous_low=max(0, lo.max()),
                simultaneous_high=hi.max(),
                by_opponent=avg,
                lower=lo,
                upper=hi,
            )
        )
    return rows


def rankings(prefix, blocks, names):
    # Structural .5 on the diagonal for equally weighted population assessment.
    n = len(names)
    full = blocks.mean(2)
    fixed = blocks[:, :, -1]
    w = block_weights(len(blocks), 20000, RNG + 21)
    rows = []
    for i, key in enumerate(names):
        others = [j for j in range(n) if j != i]
        full_scores = full[:, i]
        per = (blocks[:, i, others]).mean(0)
        rows.append(
            dict(
                player=key,
                script=fixed[:, i].mean(),
                uniform=full_scores.mean(),
                uniform_lo=ci(w @ full_scores)[0],
                uniform_hi=ci(w @ full_scores)[1],
                against_others=per.mean(),
                worst_score=per.min(),
                worst_opponent=names[others[np.argmin(per)]],
                self_in_uniform=0.5 / n,
            )
        )
    write_csv(OUT / f"{prefix}_rankings.csv", rows)
    rows = []
    for i, j in combinations(range(n), 2):
        refs = [x for x in range(n) if x not in (i, j)]
        diffs = blocks[:, i, refs] - blocks[:, j, refs]
        avg, lo, hi, _ = block_test(diffs, alpha=0.05 / (n * (n - 1) * (n - 2) / 2))
        rows.append(
            dict(
                first=names[i],
                second=names[j],
                common=avg.mean(),
                best=names[refs[avg.argmax()]],
                high=avg.max(),
                worst=names[refs[avg.argmin()]],
                low=avg.min(),
                reversal=int(avg.min() < 0 < avg.max()),
                simultaneous=int(np.any(lo > 0) and np.any(hi < 0)),
            )
        )
    write_csv(OUT / f"{prefix}_reference_sensitivity.csv", rows)


def validate(y):
    plan = json.loads(PLAN.read_text())
    m = matrix(y, PAIRS, POOL).mean(-1)
    estimates = m.mean(0)
    rankings("bot", m, POOL)
    # Stability given the observed empirical game. No full-game extrapolation.
    weights = block_weights(len(m), 1000, RNG + 172)
    eq = np.array([minimax(np.tensordot(w, m, axes=1)) for w in weights])
    write_json(
        OUT / "population.json",
        dict(
            order=POOL,
            selected=selected_test(m, plan),
            mixtures=mixture(m, plan),
            test_minimax=minimax(estimates),
            optimum_weight_ranges=support_bounds(estimates),
            bootstrap_in_support=(eq > 1e-6).mean(0),
            bootstrap_mean_weight=eq.mean(0),
            bootstrap_weight95=ci(eq),
        ),
    )


if __name__ == "__main__":
    freeze()
