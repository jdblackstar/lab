"""Within-fixture prediction and sampling-corrected differences. See DEAL_MATCH.md."""

from itertools import combinations, product
import json

import numpy as np
from scipy.stats import t

from common import (
    DATA,
    OUT,
    RNG,
    block_test,
    block_weights,
    ci,
    csv_rows,
    losses,
    write_csv,
    write_json,
)
from imitation import PEERS, key, read
from model_choice import raw
from orientation import GROUPS, LOCK, START, change, register


def original():
    """Both passes on each shuffle in Q4's role. Axis order seed, seat, rival, role, pass."""
    assert register()

    def pair(i):
        a, st = raw(change.BASE if i == 0 else GROUPS[2])
        b, sb = raw(GROUPS[i])
        return np.stack((a, 1 - b[..., ::-1]), 1), np.stack((st, sb[..., ::-1]), 1)

    y, u = [np.stack(x, -1) for x in zip(pair(0), pair(1), strict=True)]
    assert y.shape == u.shape == (40, 2, 2, 4, 2)
    failed = {
        int(row["seed"])
        for group in (change.BASE, *GROUPS)
        for phase in group
        if (path := DATA / f"{phase}_interrupted.csv").is_file()
        for row in csv_rows(path)
    }
    assert failed <= set(range(START, START + len(y)))
    return y, u.astype(bool), sorted(failed)


def copies(rows):
    z = np.full((40, 2, 2, 4, 8), np.nan)
    cap = np.zeros_like(z, dtype=bool)
    for r in rows:
        a, b, seed, k, d = key(r)
        swap = int(b == "Q4")
        j = (seed - START, swap, PEERS.index(a if swap else b), 3 - k if swap else k, d)
        cap[j] = bool(r["stop"])
        if cap[j]:
            p = float(r["stop"] == "b")
        elif "score" in r:
            p = float(r["score"])
        else:
            continue
        z[j] = 1 - p if swap else p
    return z, cap


def pair_product(x):
    """Average over distinct draws only."""
    n = x.shape[-1]
    assert n >= 2
    return (x.sum(-1) ** 2 - (x**2).sum(-1)) / (n * (n - 1))


def distance(y, z):
    sy = y.mean(-1)
    sz = z.mean(-1)
    return pair_product(y) - 2 * sy * sz + pair_product(z)


def components(y, z):
    def within(x):
        return np.mean(
            [
                (x[..., i] - x[..., j]) ** 2
                for i, j in combinations(range(x.shape[-1]), 2)
            ],
            axis=0,
        )

    within_y = within(y)
    within_z = within(z)
    across = ((y[..., None] - z[..., None, :]) ** 2).mean((-2, -1))
    d = distance(y, z)
    np.testing.assert_allclose(d, across - 0.5 * (within_y + within_z), atol=1e-12)
    return dict(
        real=y.mean(-1),
        imitation=z.mean(-1),
        gap=y.mean(-1) - z.mean(-1),
        within_model=within_y,
        within_table=within_z,
        across=across,
        naive_square=(y.mean(-1) - z.mean(-1)) ** 2,
        square=d,
    )


def extremes(y, z, u, v):
    """D is linear in each individual score. The corners suffice, including for draws."""
    a, b = distance(y, z), distance(y, z)
    for j in zip(*np.where(u.any(-1) | v.any(-1)), strict=True):
        full = np.r_[y[j], z[j]]
        flag = np.r_[u[j], v[j]]
        xx = np.tile(full, (2 ** flag.sum(), 1))
        xx[:, flag] = list(product((0, 1), repeat=int(flag.sum())))
        size = y.shape[-1]
        values = distance(xx[:, :size], xx[:, size:])
        a[j], b[j] = values.min(), values.max()
    assert np.isfinite(a + b).all()
    return float(a.mean()), float(b.mean())


def average(x):
    return x.reshape(len(x), -1).mean(1)


def forecast(y, z, frozen):
    """New simulations use only T, never any model results in this sample."""
    n, _, _, _, nrep = z.shape
    per_cell = z.sum(-1)
    p = {k: np.asarray(frozen[k])[..., None] for k in ("star", "rematch")}
    p.update(
        other_shuffles=(per_cell.sum(0) - per_cell + 0.5) / ((n - 1) * nrep + 1),
        matched=(per_cell + 0.5) / (nrep + 1),
        pooled_rivals=(per_cell.sum(2, keepdims=True) + 0.5) / (2 * nrep + 1),
    )
    metrics = {}
    for name, q in p.items():
        err, ll = losses(y, q[..., None])
        metrics[name + "_brier"] = float(err.mean())
        metrics[name + "_log"] = float(ll.mean())
        if name in ("star", "rematch"):
            metrics[name + "_square"] = float(np.mean(pair_product(y - q[..., None])))
        if name != "matched":
            metrics[name + "_gain"] = float(
                err.mean() - losses(y, p["matched"][..., None])[0].mean()
            )
    a, b = y[..., 0], y[..., 1]
    cross = (a.sum(0) * b.sum(0) - (a * b).sum(0)) / (n * (n - 1))
    metrics["within_role_variance"] = float(np.mean(a * b) - np.mean(cross))
    return metrics


def jackknife(y, z, frozen, ids):
    actual = forecast(y, z, frozen)
    omitted = [
        dict(omitted=s, **forecast(np.delete(y, i, 0), np.delete(z, i, 0), frozen))
        for i, s in enumerate(ids)
    ]
    return summarize_jackknife(actual, omitted), omitted


def summarize_jackknife(actual, omitted):
    n = len(omitted)
    stats = []
    for name, x in actual.items():
        tail = np.array([r[name] for r in omitted])
        h = tail.std(ddof=1) * (n - 1) / np.sqrt(n) * t.isf(0.025, n - 1)
        stats.append(
            dict(
                metric=name,
                estimate=x,
                low=x - h if h > 1e-14 else "",
                high=x + h if h > 1e-14 else "",
                omit_min=min(tail),
                omit_max=max(tail),
            )
        )
    return stats


def decompose(y, z):
    """Post hoc. Hold seat, rival and role fixed and vary only the shuffle."""
    p, q = y.mean(-1), z.mean(-1)

    def between(a, b):
        n = len(a)
        return float((a.sum(0) * b.sum(0) - (a * b).sum(0)).mean() / (n * (n - 1)))

    total = float(distance(y, z).mean())
    systematic = between(p - q, p - q)
    model = float(pair_product(y).mean() - between(p, p))
    table = float(pair_product(z).mean() - between(q, q))
    shared = float(np.mean(p * q) - between(p, q))
    within = total - systematic
    assert np.isclose(within, model + table - 2 * shared, atol=1e-14, rtol=0)
    return dict(
        total=total,
        group_means=systematic,
        within=within,
        model_variance=model,
        table_variance=table,
        covariance=shared,
    )


def ideal_losses(y, frozen):
    """Estimate Brier risk of true conditional means at nested information levels."""
    n = len(y)
    assert y.shape == (n, 2, 2, 4, 2) and n >= 2
    assert np.isin(y, [0, 1]).all()
    # At every level except the exact fixture, use distinct shuffles to
    # estimate the squared probability. Within a shuffle the roles may covary.
    avg = y.mean()
    fixture = avg - pair_product(y).mean()
    group = avg - pair_product(np.moveaxis(y.mean(-1), 0, -1)).mean()
    by_rival = y.mean(axis=(1, 3, 4)).T
    rival = avg - pair_product(by_rival).mean()
    constant = avg - pair_product(by_rival.mean(0))
    risks = dict(
        constant=constant,
        rival=rival,
        group=group,
        fixture=fixture,
        gain_rival=constant - rival,
        gain_role_seat=rival - group,
        gain_shuffle=group - fixture,
    )
    for name in ("star", "rematch"):
        f = np.asarray(frozen[name])
        assert f.shape == (2, 2) and np.array_equal(f[0], f[1])
        # Do not clip exact binary forecasts for log loss in this identity.
        loss = np.square(y - f[None, :, :, None, None]).mean()
        gap = pair_product(by_rival - f[0, :, None]).mean()
        np.testing.assert_allclose(loss, rival + gap, atol=1e-14, rtol=0)
        risks[name + "_excess"] = gap
    return risks


def by_sample(ids, replays, statistic):
    results, deletions = [], []
    for sample, keep in (
        ("all", np.ones(len(ids), bool)),
        ("no_retry", ~np.isin(ids, replays)),
    ):
        estimate = statistic(keep)
        drops = []
        for s in ids[keep]:
            k = keep & (ids != s)
            drops.append(dict(omitted=s, **statistic(k)))
        summary = summarize_jackknife(estimate, drops)
        results.extend(dict(sample=sample, seeds=len(drops), **r) for r in summary)
        deletions.extend(dict(sample=sample, **r) for r in drops)
    return results, deletions


def contrast(x, w):
    d = average(x)
    m, low, high, _ = block_test(d)
    ok = np.isfinite(low)
    b = ci(w @ d) if ok else ("", "")
    drop = (d.sum() - d) / (len(d) - 1)
    return dict(
        estimate=m,
        t_low=low if ok else "",
        t_high=high if ok else "",
        boot_low=b[0],
        boot_high=b[1],
        omit_min=min(drop),
        omit_max=max(drop),
    )


def summarize(y, z, u, v, ids):
    n = len(y)
    w = block_weights(n, 50000, RNG + 3518)
    colors = {"White": slice(0, 2), "Red": slice(2, 4)}
    any_index = slice(None)
    defs = {"all": (...,)}
    for k, p in enumerate(PEERS):
        defs[p] = (any_index, any_index, k)
    for color, role in colors.items():
        defs[color] = (any_index, any_index, any_index, role)
    for axis, label in enumerate(("A", "B")):
        defs[label] = (any_index, axis)
        for k, p in enumerate(PEERS):
            defs[f"{label}_{p}"] = (any_index, axis, k)
            for color, role in colors.items():
                defs[f"{label}_{p}_{color}"] = (any_index, axis, k, role)
    metrics = components(y, z)
    rows = []
    for label, index in defs.items():
        for name, x in metrics.items():
            rows.append(
                dict(
                    group=label,
                    metric=name,
                    model_caps=int(u[index].sum()),
                    table_caps=int(v[index].sum()),
                    **contrast(x[index], w),
                )
            )
    diff = metrics["gap"][:, 0, 1]
    rows.append(
        dict(
            group="A_Phi",
            metric="red_minus_white",
            model_caps=int(u[:, 0, 1].sum()),
            table_caps=int(v[:, 0, 1].sum()),
            **contrast(diff[:, 2:] - diff[:, :2], w),
        )
    )
    delete = []
    for s in ids:
        keep = ids != s
        delete.append(
            dict(omitted=s, **{name: x[keep].mean() for name, x in metrics.items()})
        )
    return rows, delete


def conclusion(row, unresolved, n):
    if unresolved or n < 32 or row["t_low"] == "":
        return "inconclusive"
    if row["t_low"] > 0.01:
        return "mismatch"
    if row["t_high"] < 0.01:
        return "agreement"
    return "inconclusive"


def main():
    terminal, stalls = read("matched")
    y, u, replays = original()
    z, v = copies(terminal + stalls)
    unknown = np.isnan(z)
    ok = ~unknown.any((1, 2, 3, 4))
    ids = np.arange(START, START + len(y))
    info = dict(
        scheduled=z.size,
        terminal=len(terminal),
        stalls=len(stalls),
        unresolved=int(unknown.sum()),
        actions=sum(int(r["decisions"]) for r in terminal),
        sharp_missing_bounds=extremes(y, z, np.zeros_like(u), unknown),
        all_stop_bounds=extremes(y, z, u, v | unknown),
        replays=replays,
        omitted_seeds=ids[~ok],
    )
    y, z, u, v, ids = (x[ok] for x in (y, z, u, v, ids))
    assert len(y) >= 3
    rows, deletions = summarize(y, z, u, v, ids)
    write_csv(OUT / "deal_match.csv", rows)
    write_csv(OUT / "deal_omissions.csv", deletions)
    test = next(r for r in rows if r["group"] == "all" and r["metric"] == "square")
    d = distance(y, z)
    no_cap = ~u.any(-1) & ~v.any(-1)
    no_retry = ~np.isin(ids, replays)
    info.update(
        decision=conclusion(test, info["unresolved"], len(ids)),
        complete_seeds=len(ids),
        no_retry_seeds=int(no_retry.sum()),
        no_retry_d=d[no_retry].mean(),
        no_cap_cells=int(no_cap.sum()),
        no_cap_d=d[no_cap].mean(),
    )
    frozen = json.loads(LOCK.read_text())
    assert frozen["seats"] == ["A", "B"] and frozen["opponents"] == list(PEERS)
    scores, omitted = jackknife(y, z, frozen["predictions"], ids)
    write_csv(OUT / "deal_losses.csv", scores)
    write_csv(OUT / "deal_losses_loo.csv", omitted)
    write_json(OUT / "deal_checks.json", info)
    for name, statistic in (
        ("components", lambda k: decompose(y[k], z[k])),
        ("risks", lambda k: ideal_losses(y[k], frozen["predictions"])),
    ):
        pieces, omitted = by_sample(ids, replays, statistic)
        write_csv(OUT / f"deal_{name}.csv", pieces)
        write_csv(OUT / f"deal_{name}_loo.csv", omitted)


if __name__ == "__main__":
    main()
