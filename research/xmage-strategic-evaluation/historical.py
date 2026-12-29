"""Recompute archived outcomes and forecasts without using README numbers."""

from collections import Counter
from itertools import combinations
import sys

import numpy as np
from scipy.stats import binomtest, rankdata

from common import (
    ENV,
    OUT,
    RNG,
    ROLES,
    ROOT,
    SCALE,
    block_weights,
    ci,
    csv_rows,
    holm,
    skill,
    star,
    wilson,
    write_csv,
    write_json,
)

sys.path.insert(0, str(ROOT / "packages/ratings"))
import lab_ratings as lab  # noqa: E402

PATH = ENV / "examples/scripted-v1-100-game-results.csv"
MODELS = (
    "claude-haiku-4-5",
    "claude-sonnet-4-5",
    "claude-haiku-5-5",
    "claude-sonnet-5-5",
)
NAMES = ("H45", "S45", "H55", "S55")
SEEDS = list(range(7, 32))
PRICES = [(1, 5), (3, 15), (0.1, 0.5), (2, 10)]
COMPS = list(combinations(range(4), 2))


def load():
    rows = csv_rows(PATH)
    cells = {
        (r["model"], int(r["seed"]), r["pilot_deck"] + "-" + r["pilot_play_order"]): r
        for r in rows
    }
    if len(cells) != len(rows) or len(rows) != 400:
        raise ValueError("Need 400 unique cells")
    table = [[[cells[m, s, k] for k in ROLES] for m in MODELS] for s in SEEDS]
    y = np.array(
        [
            [[{"win": 1, "loss": 0, "draw": 0.5}[r["result"]] for r in a] for a in b]
            for b in table
        ],
        float,
    )
    return rows, table, y


def block_swap(d):
    """Exact two-sided sign flips of integer paired seed totals under exchangeability."""
    counts = Counter({0: 1})
    for v in d:
        assert v == int(v)
        nxt = Counter()
        for s, m in counts.items():
            nxt[s + int(v)] += m
            nxt[s - int(v)] += m
        counts = nxt
    return sum(m for s, m in counts.items() if abs(s) >= abs(sum(d))) / 2 ** len(d)


def reproduce(rows, y, w):
    answers = {}
    strata = {
        "overall": [0, 1, 2, 3],
        "white": [0, 1],
        "red": [2, 3],
        "play": [0, 2],
        "draw": [1, 3],
        **{k: [i] for i, k in enumerate(ROLES)},
    }
    for i, m in enumerate(MODELS):
        rr = [r for r in rows if r["model"] == m]

        def total(col):
            return sum(int(r[col]) for r in rr)

        inputs, outputs = PRICES[i]
        assert {r["pricing"] for r in rr} == {"list" if i < 2 else "batch"}
        factor = 1 if i < 2 else 0.5

        def cost(r):
            return (
                inputs * int(r["input_tokens"]) + outputs * int(r["output_tokens"])
            ) / 1e6

        deviations = [abs(cost(r) * factor - float(r["cost_usd"])) for r in rr]
        costs = sum(map(cost, rr))
        conditions = {}
        for k, idx in strata.items():
            yy = y[:, i, idx]
            a, b, draws = [int(np.sum(yy == v)) for v in (1, 0, 0.5)]
            conditions[k] = dict(
                wld=[a, b, draws],
                rate=yy.mean(),
                wilson=wilson(a, yy.size),
                cluster95=ci(w @ yy.mean(1)),
            )
        inv = [r for r in rr if int(r["invalid_replies"])]
        answers[NAMES[i]] = dict(
            conditions=conditions,
            calls=total("model_calls"),
            forced=total("auto_forced"),
            auto_pass=total("auto_passed_priority"),
            invalid=total("invalid_replies"),
            unparseable=total("unparseable_replies"),
            fallback=total("fallbacks"),
            games_with_invalid=len(inv),
            losses_with_invalid=sum(r["result"] == "loss" for r in inv),
            input=total("input_tokens"),
            output=total("output_tokens"),
            minutes=sum(float(r["minutes"]) for r in rr),
            paid_derived=costs * factor,
            list_derived=costs,
            paid_csv=sum(float(r["cost_usd"]) for r in rr),
            max_row_disagreement=max(deviations),
            max_attempts=max(int(r["model_calls"]) for r in rr),
            fisher_ratio=4 * y[:, i].mean() * (1 - y[:, i].mean()),
        )
    return answers


def pairs(y, w):
    out = []
    by_seed = y.mean(-1)
    for i, j in COMPS:
        a, b = y[:, i], y[:, j]
        both, only_a, only_b, neither = [
            int(((a == x) & (b == z)).sum())
            for x, z in [(1, 1), (1, 0), (0, 1), (0, 0)]
        ]
        diffs = by_seed[:, j] - by_seed[:, i]
        loo = (diffs.sum() - diffs) / (len(y) - 1)
        out.append(
            dict(
                first=NAMES[i],
                second=NAMES[j],
                both=both,
                only_first=only_a,
                only_second=only_b,
                neither=neither,
                mcnemar=binomtest(only_a, only_a + only_b).pvalue
                if only_a + only_b
                else 1.0,
                p_block_swap=block_swap((b - a).sum(1)),
                delta=diffs.mean(),
                lo=ci(w @ diffs)[0],
                hi=ci(w @ diffs)[1],
                seed_better=(diffs > 0).sum(),
                seed_equal=(diffs == 0).sum(),
                seed_worse=(diffs < 0).sum(),
                loo_low=loo.min(),
                loo_high=loo.max(),
            )
        )
    for r, p in zip(out, holm([r["p_block_swap"] for r in out]), strict=True):
        r["holm"] = p
    return out


def rating_check(y):
    games = []
    for si, seed in enumerate(SEEDS):
        for i, name in enumerate(NAMES):
            for j, k in enumerate(ROLES):
                games.append(
                    lab.Game(
                        "xmage-poc",
                        f"{seed}-{name}-{k}",
                        {"a": name, "b": "scripted"},
                        {1: "a", 0: "b", 0.5: None}[y[si, i, j]],
                        seed,
                    )
                )
    actual = lab.ratings(games, anchor="scripted")
    np.testing.assert_allclose(
        [actual[m] for m in NAMES], SCALE * skill(y.mean((0, 2)), 100), atol=0.001
    )
    return actual


def predict(y, w):
    rates = y.mean((0, 2))
    p = star(rates, 100)
    # Restore exact half-point totals before comparing ties. BLAS summation
    # order otherwise turns equal bootstrap counts into apparent rank changes.
    boot = np.rint((w @ y.mean(2)) * 200) / 200
    bb = star(boot, 100)
    lo, hi = ci(bb)
    ranks = rankdata(-boot, axis=1)
    ratings = rating_check(y)
    forecast = []
    sensitivity = []
    loo = []
    for n, seed in enumerate(SEEDS):
        v = np.delete(y, n, 0).mean((0, 2))
        loo.append(
            dict(
                omitted=seed,
                **dict(zip(NAMES, v, strict=True)),
                **{f"{NAMES[j]}_vs_{NAMES[i]}": star(v, 96)[j, i] for i, j in COMPS},
            )
        )
    for i, j in COMPS:
        a, b = NAMES[j], NAMES[i]
        boot_p = bb[:, j, i]
        # A future 100 independent-game interval is a model illustration only.
        fut = np.random.default_rng(RNG + i * 4 + j).binomial(100, boot_p) / 100
        forecast.append(
            dict(
                first=a,
                second=b,
                p=p[j, i],
                lo=lo[j, i],
                hi=hi[j, i],
                fraction_above_half=(boot_p > 0.5).mean(),
                fraction_tied=(boot_p == 0.5).mean(),
                iid_future100_lo=ci(fut)[0],
                iid_future100_hi=ci(fut)[1],
            )
        )
        k = f"{a}_vs_{b}"
        sub = {
            "white": [0, 1],
            "red": [2, 3],
            "play": [0, 2],
            "draw": [1, 3],
            **{x: [i] for i, x in enumerate(ROLES)},
        }
        sensitivity.append(
            dict(
                first=a,
                second=b,
                min_loo=min(x[k] for x in loo),
                max_loo=max(x[k] for x in loo),
                **{f"prior{x}": star(rates, 100, x)[j, i] for x in (0, 1, 4, 10, 25)},
                **{
                    label: star(y[:, :, ix].mean((0, 2)), 25 * len(ix))[j, i]
                    for label, ix in sub.items()
                },
            )
        )
    write_csv(OUT / "historical_predictions.csv", forecast)
    write_csv(OUT / "historical_sensitivity.csv", sensitivity)
    write_csv(OUT / "historical_loo.csv", loo)
    return {
        n: dict(
            elo=ratings[n],
            elo95=ci(SCALE * skill(boot[:, i], 100)),
            bootstrap_mean_rank=ranks[:, i].mean(),
            best_or_tied=(boot[:, i] == boot.max(1)).mean(),
            perfect_resample=(boot[:, i] >= 1 - 1e-10).mean(),
        )
        for i, n in enumerate(NAMES)
    }


def heterogeneity(y, w):
    effects = []
    for axis, a, b in (("white-red", [0, 1], [2, 3]), ("play-draw", [0, 2], [1, 3])):
        diff = y[:, :, a].mean(-1) - y[:, :, b].mean(-1)
        for i, j in COMPS:
            d = diff[:, j] - diff[:, i]
            effects.append(
                dict(
                    axis=axis,
                    first=NAMES[j],
                    second=NAMES[i],
                    effect=d.mean(),
                    low=ci(w @ d)[0],
                    high=ci(w @ d)[1],
                    p=block_swap(2 * d),
                )
            )
    for r, q in zip(effects, holm([r["p"] for r in effects]), strict=True):
        r["holm"] = q
    write_csv(OUT / "historical_interactions.csv", effects)

    # Overlap in failures, compared with breaking cross-model seed links while
    # preserving the four roles and each model's seed-level correlations.
    def overlap(m):
        f = (1 - m).sum(axis=-2)
        return (f * (f - 1) / 2).sum(axis=(-1, -2))

    def permuted(z, seed):
        rand = np.random.default_rng(seed)
        sim = []
        for _ in range(40):
            ix = rand.random((500, len(z), len(MODELS))).argsort(1)
            sim.extend(overlap(z[ix, np.arange(4)]))
        return np.array(sim)

    sim = permuted(y, RNG)
    loo = []
    for i, seed in enumerate(SEEDS):
        z = np.delete(y, i, axis=0)
        sample = permuted(z, RNG + seed)
        loo.append(
            dict(
                omitted=seed,
                pairs=overlap(z),
                null_mean=sample.mean(),
                p_upper=(1 + np.sum(sample >= overlap(z))) / (len(sample) + 1),
            )
        )
    write_csv(OUT / "historical_overlap_loo.csv", loo)
    failures = (1 - y).sum(1)
    return dict(
        failures_per_cell=np.bincount(failures.astype(int).ravel(), minlength=5),
        failures_per_seed=dict(
            zip(map(str, SEEDS), failures.sum(1).astype(int).tolist(), strict=True)
        ),
        coincident_loss_pairs=overlap(y),
        permuted_mean=np.mean(sim),
        perm95=ci(sim),
        p_upper=(1 + np.sum(np.array(sim) >= overlap(y))) / (len(sim) + 1),
        top2_same_seed_losses=np.sum((1 - y[:, 2]) * (1 - y[:, 3])),
        dependence=np.corrcoef(y.mean(2).T),
    )


def main():
    rows, _, y = load()
    w = block_weights(len(y), 50000)
    write_csv(OUT / "historical_paired.csv", pairs(y, w))
    results = dict(
        archive=reproduce(rows, y, w),
        rankings=predict(y, w),
        shared_failures=heterogeneity(y, w),
    )
    write_json(OUT / "historical.json", results)
    for i in [2, 3]:
        z = y[4:, i]
        print(NAMES[i], z.sum(), z.size, (z.sum() + 0.5) / (z.size + 1))


if __name__ == "__main__":
    main()
