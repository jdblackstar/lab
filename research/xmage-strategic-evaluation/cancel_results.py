"""A paired decision experiment with a random number of menus per shuffle."""

import numpy as np
from scipy.stats import t

from cancel_probe import DESIGN, REPLIES, SAMPLE
from common import OUT, RNG, block_weights, ci, csv_rows, holm, write_json

CONTRASTS = {
    "label_minus_index_original": np.array([-1, 0, 1, 0]),
    "position_index_minus_label": np.array([-1, 1, 1, -1]),
}


def result(sample, replies):
    ids = {(int(r["seed"]), int(r["role"])): r for r in sample}
    assert len(sample) == len(ids)
    eligible = {k: int(r["choices"]) for k, r in ids.items() if int(r["eligible"])}
    assert all(int(ids[k]["audited"]) == 1 and num > 1 for k, num in eligible.items())
    seeds = sorted({s for s, _ in eligible})
    cells = sorted(eligible)
    seen = {}
    by_seed = np.zeros((len(seeds), len(cells)))
    y = np.full((len(cells), 4), np.nan)
    action = np.full_like(y, np.nan)
    for index, (s, r) in enumerate(cells):
        by_seed[seeds.index(s), index] = 1
    for r in replies:
        k = int(r["seed"]), int(r["role"])
        n = eligible[k]
        assert int(r["choices"]) == n
        first = int(r["first"])
        j = DESIGN.index((r["mode"], first))
        assert (k, j) not in seen
        seen[k, j] = int(r["rng"])
        if r["finish"] == "stop" and r["index"] != "" and 0 <= int(r["index"]) < n:
            index = int(r["index"])
            original = n - 1 - index if first and index in (0, n - 1) else index
            action[cells.index(k), j] = original
            y[cells.index(k), j] = original == n - 1
    assert len(seen) == len(cells) * 4
    assert all(len({seen[k, j] for j in range(4)}) == 1 for k in cells)
    counts = by_seed.sum(1)
    weights = block_weights(len(seeds), 50000, RNG + 680)
    low, high = np.nan_to_num(y, nan=0.0), np.nan_to_num(y, nan=1.0)

    def bounds(m):
        return [
            np.minimum(low * m, high * m).sum(1).mean(),
            np.maximum(low * m, high * m).sum(1).mean(),
        ]

    info = dict(
        total=len(sample),
        omitted_audit=sum(not int(x["audited"]) for x in sample),
        eligible=len(cells),
        blocks=len(seeds),
        original_chosen=sum(int(ids[k]["observed_cancel"]) for k in eligible),
        requests=len(replies),
        bad=int(np.isnan(y).sum()),
        tokens={f: sum(int(r[f]) for r in replies) for f in ("input", "output")},
        rates={},
        contrasts={},
    )
    for j, (mode, first) in enumerate(DESIGN):
        name = mode + ("_first" if first else "_last")
        info["rates"][name] = dict(
            cancelled=int(low[:, j].sum()), bounds=bounds(np.eye(4)[j])
        )
    # Post hoc. A model that never cancels could still change which target it chooses.
    if not info["bad"]:
        size = np.array([eligible[k] for k in cells])
        info["by_size"] = {}
        for n in np.unique(size):
            ids = size == n
            info["by_size"][str(n)] = dict(
                count=int(ids.sum()),
                cancel_counts=low[ids].sum(0).astype(int),
                same_index_mode=int((action[ids, 0] == action[ids, 1]).sum()),
                same_label_mode=int((action[ids, 2] == action[ids, 3]).sum()),
            )
    p = []
    for label, m in CONTRASTS.items():
        r = info["contrasts"][label] = dict(bounds=bounds(m))
        used = m != 0
        if np.isnan(y[:, used]).any():
            p.append(1.0)
            continue
        totals = by_seed @ (y[:, used] @ m[used])
        theta = totals.sum() / counts.sum()
        influence = (totals - theta * counts) / counts.mean()
        se = influence.std(ddof=1) / np.sqrt(len(seeds))
        loo = (totals.sum() - totals) / (counts.sum() - counts)
        r.update(
            mean=theta,
            bootstrap=ci((weights @ totals) / (weights @ counts)),
            leave_one=[loo.min(), loo.max()],
        )
        if se > 1e-14:
            r.update(se=se, p=2 * t.sf(abs(theta / se), len(seeds) - 1))
        p.append(r.get("p", 1.0))
    for row, adjusted in zip(info["contrasts"].values(), holm(p), strict=True):
        if "p" in row:
            row["holm"] = adjusted
    return info


if __name__ == "__main__":
    sample = csv_rows(SAMPLE)
    assert sorted((int(r["seed"]), int(r["role"])) for r in sample) == [
        (s, c) for s in range(5001, 5065) for c in range(4)
    ]
    write_json(OUT / "cancel.json", result(sample, csv_rows(REPLIES)))
