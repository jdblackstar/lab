"""Largest minimum score on a simple cycle, allowing missing comparisons."""

from collections import deque

import numpy as np

from common import OUT, ROLES, block_test, write_csv
from payoffs import bounded


def strongest(scores):
    """Return the highest threshold at which a simple cycle has >=3 vertices.

    At each threshold try every possible first arc i→j. A return path from j
    to i exists iff breadth-first search can find one. Skip the direct return
    arc, since using both directions of one comparison is inadmissible.
    """
    assert np.isnan(np.diag(scores)).all()
    for q in np.unique(scores[np.isfinite(scores)])[::-1]:
        graph = [np.flatnonzero(row >= q).tolist() for row in scores]
        for i, targets in enumerate(graph):
            for j in targets:
                seen = {i, j}
                todo = deque([(i, j)])
                while todo:
                    path = todo.popleft()
                    for k in graph[path[-1]]:
                        if k == i and len(path) > 2:
                            return q, path
                        if k not in seen:
                            seen.add(k)
                            todo.append((*path, k))
    raise ValueError("Graph has no comparison cycle")


def graphs(values, names):
    """A balanced graph and two graphs on complementary roles. No self-play."""
    yield "balanced", values[:, :, 0], names
    for k in (1, 2):
        missing = np.full(values.shape[:2], np.nan)
        q = np.block([[missing, values[:, :, k]], [values[:, :, 5 - k], missing]])
        labels = [f"{name} {ROLES[r]}" for r in (k - 1, 4 - k) for name in names]
        yield ROLES[k - 1], q, labels


def analyze(tag, names, edges, alpha):
    n = len(names)
    estimates = np.full((5, n, n, 5), np.nan)
    for (a, b), y in edges:
        x = np.column_stack([y.mean(-1), y])
        p, left, right, _ = block_test(x, alpha=alpha)
        lo, hi = bounded(x, alpha=alpha)
        left = np.where(np.isfinite(left), left.clip(0, 1), lo)
        right = np.where(np.isfinite(right), right.clip(0, 1), hi)
        i, j = names.index(a), names.index(b)
        assert i != j and np.isnan(estimates[:, i, j]).all()
        estimates[:, i, j] = [p, left, right, lo, hi]
        estimates[:, j, i] = 1 - estimates[[0, 2, 1, 4, 3], i, j][:, [0, 4, 3, 2, 1]]
    assert np.isfinite(estimates).sum() == 25 * n * (n - 1)
    for stat, table in zip(
        ("point", "t_low", "t_high", "bounded_low", "bounded_high"),
        estimates,
        strict=True,
    ):
        for label, graph, actors in graphs(table, names):
            q, route = strongest(graph)
            yield dict(
                panel=tag,
                graph=label,
                estimate=stat,
                weakest=q,
                path=" > ".join(actors[i] for i in (*route, route[0])),
            )


def main():
    import botfit as bot
    import localfit as loc

    b = bot.panel("test", 2001, 128, bot.PAIRS)
    bots = list(zip(bot.PAIRS, b.transpose(1, 0, 2), strict=True))
    models = list(
        zip(
            loc.PAIRS + [(k, loc.SCRIPT) for k in loc.NAMES],
            [loc.games([k])[:, 0] for k in loc.DIRECT + loc.CAL],
            strict=True,
        )
    )
    total = 5 * (len(bots) + len(models))
    assert total == 155
    write_csv(
        OUT / "cycle_strength.csv",
        [
            *analyze("heuristic", bot.POOL, bots, 0.05 / total),
            *analyze("local", (*loc.NAMES, loc.SCRIPT), models, 0.05 / total),
        ],
    )


if __name__ == "__main__":
    main()
