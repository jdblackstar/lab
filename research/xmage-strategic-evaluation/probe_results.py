"""Within-position contrasts, averaged within seed before inference."""

from __future__ import annotations

from collections import defaultdict

import numpy as np
from scipy.stats import binomtest

from common import DATA, OUT, csv_rows, write_csv, block_weights, ci, block_test, holm
from probe import DESIGN


def cells(model):
    rows = csv_rows(DATA / f"probe{model[1]}.csv")
    available = {
        (int(r["seed"]), r["category"]): r["kind"]
        for r in csv_rows(DATA / "probe_sources.csv")
        if r["kind"]
    }
    grouped = defaultdict(dict)
    for r in rows:
        k = int(r["seed"]), r["category"]
        assert available[k] == r["kind"] and r["model"] == model
        condition = r["example"], int(r["assigned"]), int(r["line"]), r["mode"]
        assert condition in DESIGN and condition not in grouped[k]
        if r["index"] not in ("0", "1") or r["finish"] != "stop":
            raise ValueError("Missing or invalid trial. Report bounds before analysis.")
        grouped[k][condition] = int(r["index"])
    assert grouped.keys() == available.keys() and all(
        len(v) == len(DESIGN) for v in grouped.values()
    )
    return grouped


def effects(grid):
    index = [
        (e, i, j, 1 - x, int(i == x))
        for (e, i, j, m), x in grid.items()
        if m == "index"
    ]

    def delta(a, b, out, col):
        return np.mean([r[out] for r in index if r[col] == a]) - np.mean(
            [r[out] for r in index if r[col] == b]
        )

    # Both treatment groups in the final comparison use ascending indices.
    diff = np.mean(
        [
            (1 - grid["0", i, i, "index"]) - (1 - grid["0", i, i, "label"])
            for i in range(2)
        ]
    )
    return [
        delta("0", "1", 3, 0),
        delta(0, 1, 4, 1),
        delta(0, 1, 4, 2),
        delta("0", "N", 3, 0),
        delta("N", "1", 3, 0),
        diff,
    ]


def results():
    comparisons = [
        "example_0_1",
        "mapping",
        "order",
        "example_0_N",
        "example_N_1",
        "index_minus_label",
    ]
    estimates = []
    counts = []
    for model in ["Q4", "Q1"]:
        grouped = cells(model)
        for category in ["both", "develop", "undo"]:
            g = {
                k: t
                for k, t in grouped.items()
                if category == "both" or k[1] == category
            }
            for c in DESIGN:
                index = np.array([grid[c] for grid in g.values()])
                counts.append(
                    dict(
                        model=model,
                        category=category,
                        example=c[0],
                        assigned=c[1],
                        line=c[2],
                        mode=c[3],
                        n=len(index),
                        p_zero=1 - index.mean(),
                        p_nonpass=(index == c[1]).mean(),
                    )
                )
            by_seed = defaultdict(list)
            for (seed, _), grid in sorted(g.items()):
                by_seed[seed].append(effects(grid))
            values = np.array([np.mean(v, axis=0) for v in by_seed.values()])
            mean, lo, hi, p = block_test(values)
            blo, bhi = ci(block_weights(len(values), 50000) @ values)
            for j, name in enumerate(comparisons):
                pos, neg = (
                    int((values[:, j] > 1e-10).sum()),
                    int((values[:, j] < -1e-10).sum()),
                )
                estimates.append(
                    dict(
                        model=model,
                        category=category,
                        effect=name,
                        seeds=len(values),
                        mean=mean[j],
                        lo=lo[j],
                        hi=hi[j],
                        p_t=p[j] if np.isfinite(lo[j]) else "",
                        boot_lo=blo[j],
                        boot_hi=bhi[j],
                        positive=pos,
                        negative=neg,
                        p_sign=binomtest(pos, pos + neg).pvalue if pos + neg else "",
                        holm_t="",
                        holm_sign="",
                    )
                )
    family = [
        r
        for r in estimates
        if r["category"] == "both" and r["effect"] in comparisons[:3]
    ]
    for test in ("t", "sign"):
        for r, adjusted in zip(
            family,
            holm([r["p_" + test] if r["p_" + test] != "" else 1 for r in family]),
            strict=True,
        ):
            r["holm_" + test] = adjusted
    write_csv(OUT / "probe_cells.csv", counts)
    write_csv(OUT / "probe_results.csv", estimates)


if __name__ == "__main__":
    results()
