"""Uniform distance to ranked, strongly transitive and logistic comparisons."""

from itertools import combinations, permutations
from functools import lru_cache

import numpy as np
from scipy.special import logit
from scipy.stats import t

from common import OUT, t_envelope, write_csv, write_json
from payoffs import bounded


@lru_cache
def orders(n):
    return np.asarray(list(permutations(range(n))))


def shape_distances(low, high, floor=0.0):
    """Each row represents an order. Strongest first. See proof in ORDER.md."""
    n = len(low)
    ix = orders(n)
    a = low[ix[:, :, None], ix[:, None, :]]
    b = high[ix[:, :, None], ix[:, None, :]]
    n_min = len(ix)
    majority = np.full(n_min, floor, dtype=float)
    strong = majority.copy()
    # 'need' records the largest lower endpoint inside each interval.
    need = np.full_like(a, -np.inf, dtype=float)
    for span in range(1, n):
        for i in range(n - span):
            j = i + span
            need[:, i, j] = np.maximum(
                a[:, i, j],
                np.maximum(need[:, i + 1, j], need[:, i, j - 1]),
            )
            majority = np.maximum(majority, 0.5 - b[:, i, j])
            strong = np.maximum(strong, (need[:, i, j] - b[:, i, j]) / 2)
    strong = np.maximum(majority, strong)
    return majority, strong


@lru_cache
def cycles(n):
    table = {}
    for k in range(3, n + 1):
        # Fix the lowest numbered member first to remove cyclic permutations.
        table[k] = np.asarray(
            [
                (group[0], *tail)
                for group in combinations(range(n), k)
                for tail in permutations(group[1:])
            ],
            dtype=int,
        )
    return table


def additive(low, floor=0.0):
    """Smallest radius with no positive cycle in the lower-bound graph.

    high is implicit (1 - low.T). At radius > 0, logit(1) is avoided. Logit(0)
    means no restriction and removes that entire cycle from consideration.
    """
    if not 0 <= floor <= 0.5:
        raise ValueError("Invalid radius")
    left, right = floor, 0.5
    n = len(low)
    routes = [(z, np.roll(z, -1, axis=1)) for z in cycles(n).values()]
    for _ in range(48):
        mid = (left + right) / 2
        terms = logit(np.maximum(0.0, low - mid))
        if any((terms[ix].sum(-1) > 0).any() for ix in routes):
            left = mid
        else:
            right = mid
    return right


def distances(low, high, *, cover=False):
    """If cover, one fit uniformly covers the whole confidence box."""
    assert (
        low.shape == high.shape
        and np.all(low <= high + 1e-12)
        and np.all(low >= 0)
        and np.all(high <= 1)
        and np.allclose(low + high.T, 1.0, rtol=0, atol=1e-12)
    )
    radius = 0.0
    if cover:
        radius = (high - low).max() / 2
        low, high = high, low
    majority, sst = shape_distances(low, high, radius)
    answer = dict(
        majority=majority.min(),
        strong=sst.min(),
        bradley_terry=additive(low, radius),
    )
    assert (
        answer["majority"]
        <= answer["strong"] + 1e-12
        <= answer["bradley_terry"] + 2e-12
    )
    return {k: 0.0 if v < 1e-12 else v for k, v in answer.items()}


def region(panels, names, alpha=0.025):
    """One row per seed per comparison, possibly different seeds on each panel."""
    n = len(names)
    m = n * (n - 1) // 2
    seen = set()
    point = np.full((n, n), 0.5)
    lower = {k: point.copy() for k in ("t", "bounded")}
    for pairs, outcomes in panels:
        y = outcomes.mean(-1)
        assert y.shape == (len(outcomes), len(pairs))
        mean = y.mean(0)
        r = (
            t.ppf(1 - alpha / (2 * m), len(y) - 1)
            * y.std(axis=0, ddof=1)
            / np.sqrt(len(y))
        )
        lo, hi = bounded(y, alpha / m)
        for e, (a, b) in enumerate(pairs):
            i, j = names.index(a), names.index(b)
            assert i != j and frozenset((a, b)) not in seen
            seen.add(frozenset((a, b)))
            point[i, j], point[j, i] = mean[e], 1 - mean[e]
            lower["bounded"][i, j], lower["bounded"][j, i] = lo[e], 1 - hi[e]
            if r[e] > 1e-14:
                lower["t"][i, j], lower["t"][j, i] = (
                    max(0, mean[e] - r[e]),
                    max(0, 1 - mean[e] - r[e]),
                )
            else:
                lower["t"][i, j], lower["t"][j, i] = lo[e], 1 - hi[e]
    assert len(seen) == m
    return point, lower


def audit(tag, names, panels):
    q, bottom = region(panels, names)
    best = distances(q, q)
    by_method = {}
    for method, a in bottom.items():
        b = 1 - a.T
        by_method[method] = (distances(a, b), distances(a, b, cover=True))
    rows = []
    for k, value in best.items():
        row = dict(panel=tag, criterion=k, estimate=value)
        for method, (lower, upper) in by_method.items():
            assert lower[k] <= value + 1e-12 and upper[k] + 1e-12 >= value
            row.update({method + "_low": lower[k], method + "_high": upper[k]})
        rows.append(row)
    rank, strong = shape_distances(q, q)
    diagnostic = dict(
        agents=names,
        point=q,
        simultaneous_lower=bottom,
        orders_examined=len(rank),
        majority_close=int((rank <= 0.10 + 1e-12).sum()),
        strong_close=int((strong <= 0.10 + 1e-12).sum()),
        best_order=[names[k] for k in orders(len(q))[strong.argmin()]],
        equally_good=int(np.isclose(strong, strong.min(), rtol=0, atol=1e-12).sum()),
    )
    return rows, diagnostic


def completions(names, edges):
    """Any continuation of stopped games. The last player is the shared reference."""
    from transfer import raw_forecast

    n = len(names)
    m = n * (n - 1) // 2
    alpha = 0.025 / m
    limits = {k: np.full((n, n), 0.5) for k in ("sample", "t", "bounded")}
    seen = set()
    for (a, b), value, stop in edges:
        i, j = names.index(a), names.index(b)
        assert i != j and frozenset((a, b)) not in seen
        seen.add(frozenset((a, b)))
        low = np.where(stop, 0.0, value).mean(-1)
        high = np.where(stop, 1.0, value).mean(-1)
        limits["sample"][i, j], limits["sample"][j, i] = low.mean(), 1 - high.mean()
        # Only the sample and Chernoff endpoints are monotone in the fills.
        left, right = bounded(np.column_stack((low, high)), alpha)
        limits["bounded"][i, j], limits["bounded"][j, i] = left[0], 1 - right[1]
        lower, upper = t_envelope(low, high, alpha)
        # Include region()'s bounded fallback if a constant fill is possible.
        if lower is None:
            lower, upper = left[0], right[1]
        elif low.max() <= high.min():
            lower, upper = min(lower, left[0]), max(upper, right[1])
        limits["t"][i, j], limits["t"][j, i] = max(0, lower), max(0, 1 - upper)
    assert len(seen) == m
    table = {}
    for method, lo in limits.items():
        hi = 1 - lo.T
        contrasts = []
        for (a, b), _, _ in edges:
            if names[-1] in (a, b):
                continue
            i, j = names.index(a), names.index(b)
            largest = raw_forecast(hi[i, -1], lo[j, -1], 1.0)
            smallest = raw_forecast(lo[i, -1], hi[j, -1], 0.0)
            contrasts.append(
                dict(
                    left=a, right=b, lower=lo[i, j] - largest, upper=hi[i, j] - smallest
                )
            )
        table[method] = dict(
            lower=lo,
            direct_errors=contrasts,
            minimum=distances(lo, hi),
            sufficient=distances(lo, hi, cover=True),
        )
    return dict(order=names, bounds=table)


def main():
    import botfit as bot
    import localfit as local
    from panels import field, panel

    b = panel("test", 2001, 128, bot.PAIRS)
    h, dh = audit("heuristics", bot.POOL, [(bot.PAIRS, b)])
    cal = local.games(local.CAL)
    direct = [
        ([pair], local.games([key]))
        for key, pair in zip(local.DIRECT, local.PAIRS, strict=True)
    ]
    m, dm = audit(
        "local",
        (*local.NAMES, local.SCRIPT),
        [([(k, local.SCRIPT) for k in local.NAMES], cal), *direct],
    )
    write_csv(OUT / "ordering.csv", h + m)
    write_json(OUT / "orders.json", dict(heuristics=dh, local=dm))
    cases = []
    for key in local.CAL + local.DIRECT:
        data = local.games([key], keep=True)[:, 0]
        pair = data[0, 0]["left"], data[0, 0]["right"]
        cases.append((pair, field(data, "score"), field(data, "forfeit")))
    write_json(
        OUT / "completion_bounds.json", completions((*local.NAMES, local.SCRIPT), cases)
    )


if __name__ == "__main__":
    main()
