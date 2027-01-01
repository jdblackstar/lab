"""Balanced seed x edge x role score cubes and role controls."""

from __future__ import annotations

import numpy as np
from scipy.special import expit

from common import DATA, OPPOSITE, csv_rows, skill


def panel(name, start, n, pairs, seat="player_a", *, keep=False):
    """Reject missing, duplicate, unaudited, ill-scored or unexpected cells."""
    rows = csv_rows(DATA / (name + ".csv"))
    cells = {}
    for r in rows:
        key = (int(r["seed"]), (r["left"], r["right"]), int(r["role"]))
        if key in cells or r["seat"] != seat or None in r.values():
            raise ValueError(f"{name} duplicate or malformed {key}")
        if int(r["audit"]) + int(r.get("forfeit", 0)) != 1 or float(r["score"]) not in (
            0.0,
            0.5,
            1.0,
        ):
            raise ValueError(f"{name} unresolved {key}")
        cells[key] = r
    if len(cells) != n * len(pairs) * 4 or len(set(pairs)) != len(pairs):
        raise ValueError(f"Unexpected dimensions in {name}")
    cube = np.array(
        [
            [[cells[s, p, r] for r in range(4)] for p in pairs]
            for s in range(start, start + n)
        ]
    )
    if keep:
        return cube
    return field(cube, "score")


def field(cube, col):
    return np.fromiter((float(r[col]) for r in cube.flat), float).reshape(cube.shape)


def offsets(mirror, n):
    """The effective sample for each symmetrized role is 2n games in n blocks."""
    return skill((mirror + 1 - mirror[..., OPPOSITE]) / 2, 2 * n)


def marginal_fit(anchors, base, n):
    """One shared role profile, each player's strength inverts its marginal score."""
    x = np.asarray(anchors)
    q = (4 * n * x + 0.5) / (4 * n + 1)
    low, high = np.full_like(q, -32.0, dtype=float), np.full_like(q, 32.0, dtype=float)
    for _ in range(54):
        mid = (low + high) / 2
        bigger = expit(mid[..., None] + base[..., None, :]).mean(-1) > q
        high = np.where(bigger, mid, high)
        low = np.where(bigger, low, mid)
    return (low + high) / 2


def averaged(x):
    return np.broadcast_to(x.mean(-1, keepdims=True), x.shape)


def blocks(samples, x):
    """Weighted means with trailing dimensions restored, for bootstrapping."""
    return (samples @ x.reshape(len(x), -1)).reshape((len(samples), *x.shape[1:]))
