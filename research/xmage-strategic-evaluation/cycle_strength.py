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


def upper_cycles():
    """Post hoc check over all directions, including both unobserved outcomes
    of a stop or replay, and all allowed common-prefix choices.
    """
    import json
    import botfit as bot
    import localfit as loc
    import rematch
    from common import DATA, csv_rows
    from panels import field

    # Two seven-policy tables, plus both score rules for the four script
    # comparisons and six controller pairs at three possible durations.
    count = 2 * 42 + 2 * (8 + 3 * 12)
    bands, paths, omissions = [], [], []

    def inspect(tag, names, pairs, games, unknown, adversarial=False):
        upper = np.full((len(names), len(names)), np.nan)
        if tag.startswith("local"):
            n = len(games[0])
            # Each column omits one *entire* direct seed on all six pairs.
            keep = np.array([np.delete(np.arange(n), k) for k in range(n)]).T
            sub = np.full((n, len(names) - 1, len(names) - 1), np.nan)
        for (a, b), sample, flag in zip(pairs, games, unknown, strict=True):
            for i, j, x in ((a, b, sample), (b, a, 1 - sample)):
                z = np.where(flag, 1, x) if adversarial else x
                comp = 1 - z.mean(-1)
                u = 1 - rematch.lower(comp[:, None], 0.05 / count)[0]
                if tag.startswith("local") and loc.SCRIPT not in (i, j):
                    sub[:, names.index(i), names.index(j)] = 1 - rematch.lower(
                        comp[keep], 0.05 / count
                    )
                upper[names.index(i), names.index(j)] = u
                bands.append(
                    dict(
                        panel=tag,
                        adverse=int(adversarial),
                        left=i,
                        right=j,
                        n=len(x),
                        mean=x.mean(),
                        uncertain_games=int(np.sum(flag)),
                        max_mean=z.mean(),
                        upper=u,
                    )
                )
        assert np.isfinite(upper).sum() == len(names) * (len(names) - 1)
        assert names[-1] == loc.SCRIPT
        if tag.startswith("local"):
            start = loc.PLANS[loc.DIRECT[0]][2]
            for s, table in enumerate(sub):
                omissions.append(
                    dict(
                        panel=tag,
                        adverse=int(adversarial),
                        omitted=start + s,
                        upper=strongest(table)[0],
                    )
                )
        for incl, scores in ((1, upper), (0, upper[:-1, :-1])):
            q, route = strongest(scores)
            paths.append(
                dict(
                    panel=tag,
                    adverse=int(adversarial),
                    script=incl,
                    directions=count,
                    upper=q,
                    path=" > ".join(names[k] for k in (*route, route[0])),
                )
            )

    plan = json.loads(rematch.LOCK.read_text())
    assert [list(pair) for pair in bot.PAIRS] == plan["pairs"]
    for tag, b in [
        ("validation", bot.panel("test", 2001, 128, bot.PAIRS)),
        ("rematch", rematch.sample(plan)[..., None]),
    ]:
        inspect(
            tag, bot.POOL, bot.PAIRS, b.transpose(1, 0, 2), [False] * len(bot.PAIRS)
        )

    pairs = loc.PAIRS + [(k, loc.SCRIPT) for k in loc.NAMES]
    local = []
    for key in loc.DIRECT + loc.CAL:
        records = loc.games([key], keep=True)[:, 0]
        flag = field(records, "forfeit").astype(bool)
        restart = DATA / f"{key}_interrupted.csv"
        if restart.exists():
            for row in csv_rows(restart):
                s = int(row["seed"]) - int(records[0, 0]["seed"])
                r = int(row["role"])
                assert 0 <= s < len(records) and 0 <= r < 4
                assert (records[s, r]["seed"], records[s, r]["role"]) == (
                    row["seed"],
                    row["role"],
                )
                flag[s, r] = True
        local.append((field(records, "score"), flag))
    direct, spokes = local[: len(loc.DIRECT)], local[len(loc.DIRECT) :]
    for n in (32, 48, 64):
        if min(len(x) for x, _ in direct) < n:
            continue
        sample = [(x[:n], f[:n]) for x, f in direct] + spokes
        y, flags = zip(*sample, strict=True)
        for worst in (False, True):
            inspect(f"local{n}", [*loc.NAMES, loc.SCRIPT], pairs, y, flags, worst)
    write_csv(OUT / "cycle_arrows.csv", bands)
    write_csv(OUT / "cycle_upper.csv", paths)
    write_csv(OUT / "cycle_loo.csv", omissions)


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
    upper_cycles()


if __name__ == "__main__":
    main()
