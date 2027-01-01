"""Independent checks of a selected forecast error, opponent reversal and cycle."""

import argparse
from itertools import permutations
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
FROZEN = HERE / "results/confirm_forecast.json"
FIRST, N = 9001, 256


def choose(raw, prediction):
    """Only the 128 validation blocks and frozen star forecast enter selection."""
    from botfit import PAIRS, POOL, HELD, SCRIPT
    from payoffs import matrix, orientations

    m = matrix(raw.mean(0), PAIRS, POOL).mean(-1)

    def score(i, j):
        return float(m[POOL.index(i), POOL.index(j)])

    def canon(i, j):
        return tuple(sorted((i, j), key=POOL.index))

    i, j = max(HELD, key=lambda edge: abs(score(*edge) - prediction[edge]))
    gap = score(i, j) - prediction[i, j]
    star = dict(
        pair=[i, j], forecast=prediction[i, j], error=gap, sign=1 if gap >= 0 else -1
    )
    edges = {(i, j), (i, SCRIPT), (j, SCRIPT)}

    def differences(a, b, k, h):
        return [score(a, k) - score(b, k), score(b, h) - score(a, h)]

    contenders = [
        (a, b, k, h)
        for a, b in PAIRS
        for k, h in permutations([q for q in POOL if q not in (a, b)], 2)
    ]
    a, b, k, h = max(contenders, key=lambda t: min(differences(*t)))
    reversal = dict(players=[a, b], references=[k, h], gaps=differences(a, b, k, h))
    edges.update(canon(x, y) for x in (a, b) for y in (k, h))

    def excess(t):
        return [float(m[x, y] - 0.5) for x, y in zip(t, t[1:] + t[:1], strict=True)]

    t = max(orientations(len(POOL)), key=lambda v: min(excess(v)))
    cycle = dict(players=[POOL[x] for x in t], margins=excess(t))
    edges.update(canon(POOL[x], POOL[y]) for x, y in zip(t, t[1:] + t[:1], strict=True))
    return dict(
        first=FIRST,
        blocks=N,
        star=star,
        reversal=reversal,
        cycle=cycle,
        fixtures=[list(p) for p in PAIRS if p in edges],
    )


def freeze():
    from botfit import PAIRS
    from common import OUT, csv_rows
    from panels import panel

    data = panel("test", 2001, 128, PAIRS)
    p = {}
    for row in csv_rows(OUT / "bot_forecasts.csv"):
        edge = row["left"], row["right"]
        previous = p.setdefault(edge, float(row["star"]))
        assert previous == float(row["star"])
    with FROZEN.open("x") as f:
        f.write(json.dumps(choose(data, p), indent=2) + "\n")


def oriented(a, b, fixtures):
    """Map ordered pairs to (seed, actual physical seat of first agent, role)."""
    import numpy as np
    from common import OPPOSITE

    assert a.shape == b.shape == (len(a), len(fixtures), 4)
    table = {}
    for e, (i, j) in enumerate(fixtures):
        x = np.stack((a[:, e], b[:, e]), axis=1)
        table[i, j] = x
        table[j, i] = 1 - x[:, ::-1, :][:, :, OPPOSITE]
    return table


def audit(spec, games):
    import numpy as np
    from scipy.special import expit
    from scipy.stats import t

    from botfit import SCRIPT
    from common import block_weights, ci, holm, skill, RNG
    from payoffs import positive
    from transfer import log_estimate

    y = {pair: x.mean(-1) for pair, x in games.items()}
    n = len(next(iter(y.values())))
    weights = block_weights(n, 20000, RNG + 704)
    rows = []

    def record(key, v, estimate, samples, omit, p):
        rows.append(
            dict(
                name=key,
                by_seat=estimate,
                p=p,
                average=estimate.mean(),
                interval=ci(samples.mean(-1)),
                omit=[omit.mean(-1).min(), omit.mean(-1).max()],
                by_role=v.mean((0, 1)),
            )
        )

    def linear(key, v):
        d = v.mean(-1)
        mean, _, p = positive(d)
        record(key, v, mean, weights @ d, (d.sum(0) - d) / (n - 1), p)
        return max(p)

    star = spec["star"]
    i, j = star["pair"]
    s = star["sign"]
    z, u, v = y[i, j], y[i, SCRIPT], y[j, SCRIPT]
    terms = [log_estimate(x) for x in (z, u, v)]
    theta, residual = (s * (a - b + c) for a, b, c in zip(*terms, strict=True))
    se = residual.std(0, ddof=1) / np.sqrt(n)
    valid = (se > 1e-14) & np.all([np.ptp(x, axis=0) > 0 for x in (z, u, v)], axis=0)
    prob = np.where(
        valid,
        t.sf(np.divide(theta, se, out=np.zeros_like(se), where=valid), n - 1),
        1.0,
    )

    def gap(x, left, right, count=n):
        return s * (x - expit(skill(left, 4 * count) - skill(right, 4 * count)))

    signed = gap(z.mean(0), u.mean(0), v.mean(0))
    boot = gap(*(weights @ x for x in (z, u, v)))
    omitted = gap(*((x.sum(0) - x) / (n - 1) for x in (z, u, v)), count=n - 1)
    # Role splits compare the direct score with the same marginal prediction.
    direct = games[i, j]
    record(
        "signed_error",
        s * (direct - z.mean(0)[None, :, None]) + signed[None, :, None],
        signed,
        boot,
        omitted,
        prob,
    )
    fixed = z - star["forecast"]
    closure = dict(
        log_gap_signed=theta,
        se=se,
        direct=z.mean(0),
        refitted=z.mean(0) - s * signed,
        old_error=fixed.mean(),
        old_interval=ci(weights @ fixed.mean(1)),
    )
    rev = spec["reversal"]
    a, b = rev["players"]
    k, h = rev["references"]
    rev_p = max(
        linear(f"{a}-{b} vs {k}", games[a, k] - games[b, k]),
        linear(f"{b}-{a} vs {h}", games[b, h] - games[a, h]),
    )
    circle = spec["cycle"]["players"]
    cycle_p = max(
        linear(f"{x} vs {q} minus .5", games[x, q] - 0.5)
        for x, q in zip(circle, circle[1:] + circle[:1], strict=True)
    )
    union = np.array([max(prob), rev_p, cycle_p])
    adjusted = holm(union)
    minimum = np.array(
        [
            min(row["average"] for row in group)
            for group in (rows[:1], rows[1:3], rows[3:])
        ]
    )
    return dict(
        blocks=n,
        seat_order=["A", "B"],
        closure=closure,
        components=rows,
        family=["star", "reversal", "cycle"],
        p=union,
        holm=adjusted,
        minimum=minimum,
        supported=(adjusted < 0.05) & (minimum >= [0.10, 0.05, 0.05]),
    )


def star_bounds(spec, games):
    """Exploratory joint betting bounds for the direct score and its two spokes."""
    import numpy as np
    from botfit import SCRIPT
    from rematch import lower
    from transfer import raw_forecast

    i, j = spec["star"]["pair"]
    x = np.stack(
        [games[k][:, 0].mean(-1) for k in [(i, j), (i, SCRIPT), (j, SCRIPT)]], axis=1
    )
    lo, hi = lower(x, 0.05 / 6), 1 - lower(1 - x, 0.05 / 6)
    return dict(
        seat="A",
        order=[[i, j], [i, SCRIPT], [j, SCRIPT]],
        low=lo,
        high=hi,
        frozen=np.array([lo[0], hi[0]]) - spec["star"]["forecast"],
        refit=[
            lo[0] - raw_forecast(hi[1], lo[2], 1.0),
            hi[0] - raw_forecast(lo[1], hi[2], 0.0),
        ],
    )


def opponent_mix(spec, games):
    """Post hoc projection of a two-mean 95% ellipse onto every mixture."""
    import numpy as np
    from scipy.stats import f

    a, b = spec["reversal"]["players"]
    k, h = spec["reversal"]["references"]
    # Average all repeated conditions within each seed before forming a mixture.
    gaps = np.column_stack([(games[a, v] - games[b, v]).mean((1, 2)) for v in (k, h)])
    n = len(gaps)
    assert n > 2 and np.linalg.matrix_rank(np.cov(gaps.T)) == 2
    radius = np.sqrt(2 * (n - 1) / (n - 2) * f.ppf(0.95, 2, n - 2))
    w = np.linspace(0, 1, 101)
    x = gaps @ np.stack([w, 1 - w])
    width = radius * x.std(0, ddof=1) / np.sqrt(n)
    return [
        dict(
            weight=weight,
            reference=k,
            other=h,
            first=a,
            second=b,
            gap=g,
            low=g - r,
            high=g + r,
        )
        for weight, g, r in zip(w, x.mean(0), width, strict=True)
    ]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=["freeze", "a", "b", "results"])
    cli.add_argument("--workers", type=int, default=8)
    opts = cli.parse_args()
    if opts.stage == "freeze":
        freeze()
        return
    spec = json.loads(FROZEN.read_text())
    assert (spec["first"], spec["blocks"]) == (FIRST, N)
    pairs = [tuple(q) for q in spec["fixtures"]]
    if opts.stage == "results":
        from common import OUT, write_csv, write_json
        from panels import panel

        a, b = (
            panel("confirm_" + seat, FIRST, N, pairs, "player_" + seat)
            for seat in ("a", "b")
        )
        games = oriented(a, b, pairs)
        result = audit(spec, games)
        result["betting"] = star_bounds(spec, games)
        write_json(OUT / "confirm.json", result)
        write_csv(OUT / "opponent_mix.csv", opponent_mix(spec, games))
    else:
        from arena import run
        from policies import STYLES, SCRIPT

        run(
            "confirm_" + opts.stage,
            FIRST,
            N,
            pairs,
            "player_" + opts.stage,
            {**STYLES, SCRIPT: None},
            opts.workers,
        )


if __name__ == "__main__":
    main()
