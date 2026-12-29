"""Payoff orientation, simultaneous direction tests and bounded-mean checks."""

from __future__ import annotations

from itertools import combinations
import math

import numpy as np
from scipy.special import rel_entr
from scipy.stats import t

from common import OPPOSITE, ROLES, OUT, block_test, write_csv


def bounded(values, alpha=0.05):
    """Two-sided KL-Chernoff interval on iid seed scores in [0, 1].

    exp(lambda*x) <= 1-x+x*exp(lambda) for 0<=x<=1. The Bernoulli mgf
    upper bound gives P_p(mean>=x) <= exp(-n*D(x||p)), x>p, and similarly
    for the lower tail. Does not exploit pairing *between* edges.
    """
    x = np.asarray(values)
    if ((x < 0) | (x > 1)).any():
        raise ValueError("Need bounded observations")
    center = x.mean(0)
    result = []
    for end in (0.0, 1.0):
        outer = np.full_like(center, end)
        inner = center
        for _ in range(55):
            candidate = (outer + inner) / 2
            d = rel_entr(center, candidate) + rel_entr(1 - center, 1 - candidate)
            outside = len(x) * d > math.log(2 / alpha)
            inner = np.where(outside, inner, candidate)
            outer = np.where(outside, candidate, outer)
        result.append(outer)
    return tuple(result)


def positive(d):
    """One-sided, paired block t against 0. No rejection with no variation."""
    d = np.asarray(d, dtype=float)
    mean = d.mean(0)
    se = d.std(axis=0, ddof=1) / np.sqrt(len(d))
    valid = se > 1e-14
    stat = np.divide(mean, se, out=np.zeros_like(mean), where=valid)
    lower = np.where(valid, mean - t.ppf(0.95, len(d) - 1) * se, np.nan)
    return mean, lower, np.where(valid, t.sf(stat, len(d) - 1), 1.0)


def matrix(y, pairs, names):
    """From focal-seat rows to ordered, complementary matchups by role.

    The result reverses *both* player and role. It imputes the unobserved
    orientation and therefore relies on the physical-seat assumption.
    """
    if len(set(names)) != len(names) or len(pairs) != math.comb(len(names), 2):
        raise ValueError("Need a round robin")
    assert {frozenset(p) for p in pairs} == {
        frozenset(p) for p in combinations(names, 2)
    }
    assert y.shape[-2:] == (len(pairs), 4)
    q = np.full((*y.shape[:-2], len(names), len(names), 4), 0.5)
    for k, (p, r) in enumerate(pairs):
        i, j = names.index(p), names.index(r)
        q[..., i, j, :] = y[..., k, :]
        q[..., j, i, :] = 1 - y[..., k, :][..., OPPOSITE]
    return q


def orientations(n):
    for i, j, k in combinations(range(n), 3):
        yield i, j, k
        yield i, k, j


def cycles(m):
    """Ordered triple for each strict directed majority triangle."""
    return [
        (i, j, k)
        for i, j, k in orientations(len(m))
        if m[i, j] > 0.5 and m[j, k] > 0.5 and m[k, i] > 0.5
    ]


def rectangles(n):
    """All distinct-controller 2 by 2 tables in the white vs red role graph."""
    for i, k in combinations(range(n), 2):
        for j, h in combinations([x for x in range(n) if x not in (i, k)], 2):
            for role in (0, 1):
                yield i, k, j, h, role


def rectangle_cycles(a, b, names):
    results = []
    for i, k, j, h, c in rectangles(len(names)):
        for u, v in [(j, h), (h, j)]:

            def span(x):
                return np.array(
                    [x[i, u, c], x[u, k, OPPOSITE[c]], x[k, v, c], x[v, i, OPPOSITE[c]]]
                )

            x = span(a)
            if np.all(x > 0.5):
                results.append(
                    dict(
                        white1=names[i],
                        red1=names[u],
                        white2=names[k],
                        red2=names[v],
                        role=ROLES[c],
                        min_score=x.min(),
                        simultaneous=int((span(b) > 0.5).all()),
                    )
                )
    return results


def graph(prefix, y, pairs, names, *, strata=True):
    """First axis of y may only be a complete seed, never a single game."""
    q = matrix(y, pairs, names)
    sample = q.mean(-1)
    n_edges = len(pairs)
    mean, lo, hi, p = block_test(sample, 0.5)
    _, sim, sup, _ = block_test(sample, 0.5, alpha=0.05 / n_edges)
    bl, bh = bounded(sample, 0.05 / n_edges)
    rows = []
    for e, (a, b) in enumerate(pairs):
        i, j = names.index(a), names.index(b)
        y0 = y[:, e]
        rows.append(
            dict(
                left=a,
                right=b,
                n=len(sample),
                score=mean[i, j],
                wins=(y0 == 1).sum(),
                draws=(y0 == 0.5).sum(),
                losses=(y0 == 0).sum(),
                lo=lo[i, j],
                hi=hi[i, j],
                sim_lo=sim[i, j],
                sim_hi=sup[i, j],
                p=p[i, j],
                kl_lo=bl[i, j],
                kl_hi=bh[i, j],
                **dict(zip(ROLES, q[:, i, j].mean(0), strict=True)),
            )
        )
    write_csv(OUT / f"{prefix}_payoffs.csv", rows)

    def translate(a):
        return [[names[x] for x in tri] for tri in cycles(a)]

    cols = dict(
        order=names,
        matrix=mean,
        point=translate(mean),
        resolved=translate(sim),
        bounded=translate(bl),
        edge_count=n_edges,
        qualified=int((sim > 0.5).sum()),
        bounded_qualified=int((bl > 0.5).sum()),
    )
    if strata:
        r, lower, _, _ = block_test(q, 0.5, alpha=0.05 / (4 * n_edges))
        rect = rectangle_cycles(r, lower, names)
        cols.update(
            roles=ROLES,
            by_role=r,
            role_rectangles=len(list(rectangles(len(names)))),
            point_role_cycles=len(rect),
            resolved_role_cycles=sum(x["simultaneous"] for x in rect),
            role_cycles=rect,
        )
    return cols
