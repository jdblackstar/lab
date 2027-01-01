"""Separate repeatability from seat sensitivity on the same 16 shuffles."""

from itertools import product

import numpy as np

from botfit import PAIRS
from common import OUT, RNG, block_weights, ci, write_csv
from panels import field, panel
from payoffs import bounded


def contrasts(a1, b1, a2, b2):
    a1, b1, a2, b2 = (np.asarray(a, float) for a in (a1, b1, a2, b2))
    same = ((a1 != a2).astype(float) + (b1 != b2)) / 2
    cross = np.mean([x != y for x, y in product((a1, a2), (b1, b2))], 0)
    return dict(
        gap=((a1 - b1) + (a2 - b2)) / 2,
        same=same,
        cross=cross,
        excess=cross - same,
        square=((a1 - b1) * (a2 - b2) + (a1 - b2) * (a2 - b1)) / 2,
    )


def summarize(d):
    weights = block_weights(len(d["gap"]), 50000, RNG + 601)
    # The support is fixed by the contrast, including when all sampled gaps
    # happen to be nonnegative. Disagreement rates alone have lower bound 0.
    signed = {"gap", "square", "excess", "first_gap", "repeat_gap", "repeat_change"}
    rows = []
    for k, x in d.items():
        omit = (x.sum() - x) / (len(x) - 1)
        low = -1 if k in signed else 0
        region = low + (1 - low) * np.array(bounded((x - low) / (1 - low)))
        lo, hi = ci(weights @ x) if np.ptp(x) > 1e-14 else ("", "")
        rows.append(
            dict(
                statistic=k,
                estimate=x.mean(),
                lo=lo,
                hi=hi,
                bounded_lo=region[0],
                bounded_hi=region[1],
                loo_min=omit.min(),
                loo_max=omit.max(),
            )
        )
    return rows


def main():
    games = [
        panel(k, 2001, n, PAIRS, seat="player_" + s, keep=True)[:16]
        for k, s, n in [
            ("test", "a", 128),
            ("seats", "b", 16),
            ("repeat_a", "a", 16),
            ("repeat_b", "b", 16),
        ]
    ]
    m = contrasts(*(field(g, "score") for g in games))
    for j, label in enumerate("ab"):
        x, y = games[j], games[j + 2]
        m["score_" + label] = (field(x, "score") != field(y, "score")).astype(float)
        m["decisions_" + label] = (
            field(x, "decisions") != field(y, "decisions")
        ).astype(float)
        # Keys, scores, lengths, audit and every recorded action count.
        m["any_field_" + label] = (x != y).astype(float)
    by_seed = {k: v.mean((1, 2)) for k, v in m.items()}
    write_csv(
        OUT / "repeat_blocks.csv",
        [
            dict(seed=2001 + i, **{k: v[i] for k, v in by_seed.items()})
            for i in range(16)
        ],
    )
    write_csv(
        OUT / "repeat_edges.csv",
        [
            dict(left=a, right=b, **{k: v[:, e].mean() for k, v in m.items()})
            for e, (a, b) in enumerate(PAIRS)
        ],
    )
    write_csv(OUT / "repeat_summary.csv", summarize(by_seed))


if __name__ == "__main__":
    main()
