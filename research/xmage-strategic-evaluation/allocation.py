"""Split-sample acquisition comparison on the local panel. See ALLOCATION.md."""

import numpy as np

from common import OUT, RNG, block_weights, ci, losses, write_csv, write_json
from localfit import PAIRS, NAMES, INDEX, CAL, DIRECT, games
from panels import field


def odds(a, b):
    """One virtual draw already included. Last axis indexes shared references."""
    x = (a * (1 - b)).sum(-1)
    return x / (x + ((1 - a) * b).sum(-1))


def peer_indices():
    table = {frozenset(p): i for i, p in enumerate(PAIRS)}
    selected = []
    for a, b in PAIRS:
        other = [name for name in NAMES if name not in (a, b)]
        selected.append([[table[frozenset((k, z))] for z in other] for k in (a, b)])
    ix = np.array(selected)
    # If a target occupies the second seat, it receives the complementary score.
    flip = np.array(PAIRS)[ix, 0] != np.array(PAIRS)[:, :, None]
    return ix, flip


def estimates(anchor, direct, width, *, cost=False):
    """Inputs are slice means, arrays [...,5,edge]. Outputs [...,schedule,target].

    With cost=True each entry is a resource total per four-game block. Count
    both model seats in direct games and never complement a resource.
    """
    assert anchor.shape[-2:] == (5, 4) and direct.shape[-2:] == (5, 6)
    ix, flip = peer_indices()

    def individual(x, n):
        return x * n if cost else (x * (4 * n) + 0.5) / (4 * n + 1)

    def pool(x):
        return x.sum((-1, -2)) if cost else odds(x[..., 0, :], x[..., 1, :])

    def repeat(x):
        return np.repeat(x[..., None, :], 5, -2)

    n = 5 * width
    first = anchor[..., INDEX.T, None]
    rest = direct[..., ix]
    if not cost:
        rest = np.where(flip, 1 - rest, rest)

    # [..., 5, target, member of target, reference]
    all_edges = np.concatenate((first, rest), -1)
    full = individual(all_edges.mean(-4), n)
    schedule = np.stack([np.roll(all_edges[..., k], -k, axis=-3) for k in range(3)], -1)
    return dict(
        script=repeat(pool(full[..., :1])),
        pooled=pool(individual(schedule, width)),
        pooled_5x=repeat(pool(full)),
        direct_seen=repeat(individual(direct.mean(-2), n)),
        coin=np.full_like(direct, 0.0 if cost else 0.5),
    )


def resample(x, draws, seed):
    """Independently resample seeds within a slice, jointly across targets."""
    chunks = x.reshape(5, len(x) // 5, -1)
    return np.stack(
        [block_weights(len(c), draws, seed + j) @ c for j, c in enumerate(chunks)],
        axis=1,
    )


def compare(pred, y):
    """Expected losses over schedules and targets. Draws count as split outcomes."""
    return {
        k: np.stack([v.mean((-1, -2)) for v in losses(y[..., None, :], p)], -1)
        for k, p in pred.items()
    }


def acquisition(anchor, direct, draws=25000):
    """anchor and direct are matrices of four-role means for each seed block."""
    width = min(6, len(direct) // 10)
    n = 5 * width
    assert width > 0 and n <= len(anchor)

    def slices(x):
        return x[:n].reshape(5, width, -1).mean(1)

    def forecast(a, b):
        return estimates(slices(a), slices(b), width)

    val = direct[n:]
    observed = val.mean(0)
    pred = forecast(anchor, direct)
    point = compare(pred, observed)
    loo = compare(pred, (val.sum(0) - val) / (len(val) - 1))
    test = block_weights(len(val), draws, RNG + 397) @ val
    conditional = compare(pred, test)
    joint = compare(
        estimates(
            resample(anchor[:n], draws, RNG + 398),
            resample(direct[:n], draws, RNG + 403),
            width,
        ),
        test,
    )
    rows = []
    by_edge = []
    for k, p in pred.items():
        for e, (a, b) in enumerate(PAIRS):
            for s in range(5 if k == "pooled" else 1):
                by_edge.append(
                    dict(
                        design=k,
                        first=a,
                        second=b,
                        schedule=s,
                        prediction=p[s, e],
                        actual=observed[e],
                        abs_error=abs(p[s, e] - observed[e]),
                    )
                )
        line = dict(
            design=k,
            fit_blocks=n,
            test_blocks=len(val),
            per_target_seat_games=8 * n * {"pooled_5x": 5, "coin": 0}.get(k, 1),
            mae=np.abs(p - observed).mean(),
        )
        for j, name in enumerate(("brier", "log")):
            line[name] = point[k][j]
            line[name + "_gain"] = point["script"][j] - point[k][j]
            for source, group in (
                ("conditional", conditional),
                ("joint", joint),
                ("omit", loo),
            ):
                delta = group["script"][:, j] - group[k][:, j]
                lo, hi = (delta.min(), delta.max()) if source == "omit" else ci(delta)
                line[name + "_" + source + "_lo"] = lo
                line[name + "_" + source + "_hi"] = hi
        rows.append(line)
    return rows, by_edge


def resources(a, d, n):
    def totals(records, metric, seats):
        z = sum(field(records, side + "_" + metric) for side in seats)
        return z[:n].sum(-1).reshape(5, n // 5, -1).mean(1)

    table = {}
    for metric in ("attempts", "input", "output"):
        data = estimates(
            totals(a, metric, "a"), totals(d, metric, "ab"), n // 5, cost=True
        )
        for k, cost in data.items():
            table.setdefault(k, {})[metric] = cost.mean()
    return table


def main():
    c, d = games(CAL, keep=True), games(DIRECT, keep=True)
    rows, by_edge = acquisition(field(c, "score").mean(-1), field(d, "score").mean(-1))
    n = rows[0]["fit_blocks"]
    consumption = resources(c, d, n)
    for row in rows:
        row.update(consumption[row["design"]])
    write_csv(OUT / "allocation.csv", rows)
    write_csv(OUT / "allocation_edges.csv", by_edge)
    write_json(
        OUT / "allocation_design.json",
        dict(
            anchor_first=5001,
            direct_first=6001,
            fit_blocks=n,
            slice_width=n // 5,
            test_first=6001 + n,
            draws=25000,
            opponent_order=NAMES,
            pairs=PAIRS,
        ),
    )


if __name__ == "__main__":
    main()
