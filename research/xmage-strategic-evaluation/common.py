"""Small, shared estimators. Rows of every bootstrap input are complete seed blocks."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import numpy as np

# Collection imports the CSV helpers in the XMage project, which does not
# depend on SciPy. Load the statistical routines only for offline analysis.

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ENV = ROOT / "environments/xmage_poc"
DATA, OUT, FIG = (HERE / name for name in ("data", "results", "figures"))
ROLES = ("white-play", "white-draw", "red-play", "red-draw")
OPPOSITE = [3, 2, 1, 0]
SCALE = 400 / math.log(10)
RNG = 20261229


def csv_rows(path):
    with Path(path).open(newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows):
    rows = list(rows)
    with Path(path).open("w", newline="") as f:
        out = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        out.writeheader()
        out.writerows(rows)


def write_json(path, values):
    def default(v):
        return v.tolist() if isinstance(v, np.ndarray) else v.item()

    Path(path).write_text(
        json.dumps(values, default=default, indent=2, allow_nan=False) + "\n"
    )


def block_weights(n, draws=20000, seed=RNG):
    """Each row encodes n uniform draws with replacement, shared over all columns."""
    return np.random.default_rng(seed).multinomial(n, np.full(n, 1 / n), size=draws) / n


def ci(values, alpha=0.05):
    return np.quantile(values, [alpha / 2, 1 - alpha / 2], axis=0)


def holm(p):
    p = np.asarray(p)
    order = np.argsort(p)
    adjusted = np.empty_like(p, dtype=float)
    adjusted[order] = np.minimum(
        1, np.maximum.accumulate(p[order] * np.arange(p.size, 0, -1))
    )
    return adjusted


def block_test(values, null=0.0, alpha=0.05):
    """Two-sided t over independent seeds. A constant sample is not a CI."""
    from scipy.stats import t

    x = np.asarray(values)
    n = len(x)
    e = x.std(ddof=1, axis=0) / np.sqrt(n)
    mean = x.mean(axis=0)
    z = np.divide(mean - null, e, out=np.zeros_like(e), where=e > 1e-14)
    width = np.where(e > 1e-14, t.ppf(1 - alpha / 2, n - 1) * e, np.nan)
    return mean, mean - width, mean + width, 2 * t.sf(np.abs(z), n - 1)


def t_envelope(lower, upper, alpha=0.05):
    """Conservative t envelope conditional on the paired sampling approximation."""
    from scipy.stats import t

    n = len(lower)
    assert n > 1 and np.all(lower <= upper)
    # Centering at the sample mean minimizes squared deviations. A fixed
    # center and the farther endpoint of each range bound them for every fill.
    center = (lower + upper).mean() / 2
    se = np.sqrt(
        np.maximum((lower - center) ** 2, (upper - center) ** 2).sum() / (n * (n - 1))
    )
    if se < 1e-14:
        return None, None
    width = t.ppf(1 - alpha / 2, n - 1) * se
    return float(lower.mean() - width), float(upper.mean() + width)


def wilson(x, n):
    z = 1.959963984540054
    p = x / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    r = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0, c - r), min(1, c + r)


def skill(scores, n, prior=1.0):
    """Analytic log strength on an anchored star. scores are *means*."""
    from scipy.special import logit

    return logit((np.asarray(scores) * n + 0.5 * prior) / (n + prior))


def star(anchors, n=1, prior=1.0):
    from scipy.special import expit

    s = skill(anchors, n, prior)
    return expit(s[..., :, None] - s[..., None, :])


def role_star(left, right, mirror, n):
    """Marginalize neither opponent nor role before constructing the contrast.

    L_ij(c) = L_i0(c) - L_j0(c*) - L_00(c). Symmetrize both mirror orientations.
    n is calibration seeds per role, with one game in that role per seed.
    """
    from scipy.special import expit

    m = (mirror + 1 - mirror[..., OPPOSITE]) / 2
    return expit(skill(left, n) - skill(right[..., OPPOSITE], n) - skill(m, 2 * n))


def losses(y, p):
    """Brier and binary log loss, draw scored as half win and half loss."""
    p = np.clip(p, 1e-12, 1 - 1e-12)
    return (y * (1 - p) ** 2 + (1 - y) * p**2, -y * np.log(p) - (1 - y) * np.log1p(-p))
