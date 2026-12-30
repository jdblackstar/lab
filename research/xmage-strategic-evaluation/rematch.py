"""Tests of a frozen rating table and two fixed orders. See REMATCH.md."""

import argparse
import json

import numpy as np

from common import OUT, SCALE
import confirm
import split

LOCK = OUT / "rematch_forecasts.json"
BOT_ORDER = ["Raid", "Tempo", "Trade", "Guard", "Race", "Swarm", "scripted_v1"]
MODEL_ORDER = ["Q4", "Q1K", "Phi", "Q1"]


def forecast():
    """Only earlier results and schedule files. Never read any 9000-series score."""
    from botfit import PAIRS, POOL, SCRIPT, panel
    from historical import lab
    from scipy.special import expit

    a = panel("test", 2001, 128, PAIRS)
    games = [
        lab.Game(
            "xmage-poc",
            f"{s + 2001}-{i}-{j}-{r}",
            {"a": i, "b": j},
            {0: "b", 1: "a", 0.5: None}[a[s, e, r]],
            s + 2001,
        )
        for e, (i, j) in enumerate(PAIRS)
        for s in range(len(a))
        for r in range(4)
    ]
    fits = {
        "dense": lab.ratings(games, anchor=SCRIPT),
        "star": lab.ratings(
            [g for g in games if g.players["b"] == SCRIPT], anchor=SCRIPT
        ),
    }
    prob = {
        k: [float(expit((p[i] - p[j]) / SCALE)) for i, j in PAIRS]
        for k, p in fits.items()
    }
    prob["frequency"] = ((a.sum((0, 2)) + 0.5) / (4 * len(a) + 1)).tolist()
    fixtures = json.loads(confirm.FROZEN.read_text())["fixtures"]
    extra = json.loads(split.PLAN.read_text())["missing"]
    rest = [list(p) for p in PAIRS if list(p) not in fixtures + extra]
    assert all(p[1] == SCRIPT for p in rest)
    assert set(BOT_ORDER) == set(POOL)
    panels = dict(
        confirm_a=[confirm.FIRST, confirm.N, fixtures],
        split=[confirm.FIRST, split.BLOCKS, extra],
        rematch_peers=[confirm.FIRST + split.BLOCKS, confirm.N - split.BLOCKS, extra],
        rematch_script=[confirm.FIRST, confirm.N, rest],
    )
    assert sum(4 * n * len(p) for _, n, p in panels.values()) == 21504
    return dict(
        training=[2001, 2128],
        panels=panels,
        pairs=[list(p) for p in PAIRS],
        ratings=fits,
        predictions=prob,
        bots=BOT_ORDER,
        models=MODEL_ORDER,
    )


def sample(plan):
    from panels import panel

    table = np.full((confirm.N, len(plan["pairs"])), np.nan)
    for key, (start, n, pairs) in plan["panels"].items():
        z = panel(key, start, n, [tuple(p) for p in pairs])
        at = start - confirm.FIRST
        for i, edge in enumerate(pairs):
            target = table[at : at + n, plan["pairs"].index(edge)]
            assert target.shape == (n,) and np.isnan(target).all()
            target[:] = z[:, i].mean(-1)
    assert np.isfinite(table).all()
    return table


def low_null(x, t):
    """Valid p for H0: mean <= t. Monotone in t, even for a constant sample."""
    from scipy.special import logsumexp

    assert ((x >= 0) & (x <= 1)).all()
    eta = np.array([0.25, 0.5, 0.75, 0.9])[:, None, None]
    factors = 1 - eta + eta * x / np.maximum(t, 1e-100)
    log_e = logsumexp(np.log(factors).sum(1), axis=0) - np.log(len(eta))
    p = np.exp(-np.maximum(0, log_e))
    return np.where(t <= 0, ((t == 0) & (x.max(0) == 0)).astype(float), p)


def lower(x, alpha=0.025):
    """One-sided lower limits by fixed-sample inversion."""
    lo, hi = np.zeros(x.shape[1]), np.ones(x.shape[1])
    for _ in range(48):
        mid = (lo + hi) / 2
        reject = low_null(x, mid) < alpha
        lo, hi = np.where(reject, mid, lo), np.where(reject, hi, mid)
    return lo


def check(name, x, first, pairs, order, forecast=None):
    from common import block_test, losses

    assert set(order) == {a for p in pairs for a in p}
    sign = np.array([order.index(i) < order.index(j) for i, j in pairs])
    forward = np.where(sign, x, 1 - x)
    backward = 1 - forward
    test = low_null(forward, 0.45)
    lo, hi = lower(x), 1 - lower(1 - x)
    mean, left, right, _ = block_test(x)
    result = dict(
        panel=name,
        blocks=len(x),
        worst_backward=backward.mean(0).max(),
        order_p=test.max(),
        backward_upper=(1 - lower(forward, 0.05)).max(),
    )
    edges = [
        dict(
            panel=name,
            left=i,
            right=j,
            observed=mean[k],
            low=lo[k],
            high=hi[k],
            t_low=left[k],
            t_high=right[k],
            backward=backward[:, k].mean(),
            backward_p=test[k],
        )
        for k, (i, j) in enumerate(pairs)
    ]
    if forecast is not None:
        result["fits"] = {}
        for tag, p in forecast.items():
            p = np.asarray(p)
            brier, logloss = losses(x, p)
            result["fits"][tag] = dict(
                brier=brier.mean(),
                log_loss=logloss.mean(),
                worst=abs(mean - p).max(),
                mae=abs(mean - p).mean(),
            )
            for e, v in zip(edges, p, strict=True):
                e[tag] = v
        q = np.asarray(forecast["dense"])
        miss = np.minimum(
            1, 2 * np.maximum(low_null(x, q - 0.10), low_null(1 - x, 1 - q - 0.10))
        )
        for e, v in zip(edges, miss, strict=True):
            e["agreement_p"] = v
        result.update(
            agreement_p=miss.max(),
            worst_bound=max((hi - q).max(), (q - lo).max()),
            inside=int(((hi - q < 0.1) & (q - lo < 0.1)).sum()),
        )
    omissions = []
    for s, row in enumerate((x.sum(0) - x) / (len(x) - 1)):
        d = dict(
            panel=name,
            omitted=first + s,
            worst_backward=np.where(sign, 1 - row, row).max(),
        )
        if forecast is not None:
            d["worst_dense"] = abs(row - q).max()
        omissions.append(d)
    return result, edges, omissions


def results(plan):
    import localfit as loc
    from common import holm, losses, write_csv, write_json
    from evaluate import summary

    assert forecast() == plan
    x = sample(plan)
    bots, rows, deleted = check(
        "heuristic",
        x,
        confirm.FIRST,
        plan["pairs"],
        plan["bots"],
        plan["predictions"],
    )
    # After inspecting the mean losses, quantify their uncertainty conditional
    # on the frozen fits. Pair every forecast comparison within each shuffle.
    loss = {tag: losses(x, np.asarray(p)) for tag, p in plan["predictions"].items()}
    bots["descriptive_gains"] = {
        f"{b}_over_{a}": {
            metric: summary((loss[a][i] - loss[b][i]).mean(axis=1))
            for i, metric in enumerate(("brier", "log_loss"))
        }
        for a, b in (("star", "dense"), ("dense", "frequency"))
    }
    write_csv(OUT / "rematch_edges.csv", rows)
    write_csv(OUT / "rematch_loo.csv", deleted)
    y = loc.games(loc.DIRECT).mean(-1)
    assert len(y) >= 32
    models, rows, deleted = check("local32", y[:32], 6001, loc.PAIRS, plan["models"])
    record = dict(heuristic=bots, local32=models)
    if len(y) > 32:
        extra, more, omissions = check("timed", y, 6001, loc.PAIRS, plan["models"])
        rows.extend(more)
        deleted.extend(omissions)
        record["timed"] = extra
    write_csv(OUT / "order_edges.csv", rows)
    write_csv(OUT / "order_loo.csv", deleted)
    raw = [bots["agreement_p"], bots["order_p"], models["order_p"]]
    record["holm"] = dict(
        zip(["rematch", "bot_order", "local_order"], holm(raw), strict=True)
    )
    write_json(OUT / "rematch.json", record)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["freeze", "peers", "script", "results"])
    cli.add_argument("--workers", type=int, default=8)
    opts = cli.parse_args()
    if opts.action == "freeze":
        spec = forecast()
        with LOCK.open("x") as f:
            f.write(json.dumps(spec, indent=2, allow_nan=False) + "\n")
        return
    spec = json.loads(LOCK.read_text())
    if opts.action == "results":
        results(spec)
        return
    from arena import run
    from policies import SCRIPT, STYLES

    key = "rematch_" + opts.action
    start, n, pairs = spec["panels"][key]
    run(
        key,
        start,
        n,
        [tuple(p) for p in pairs],
        "player_a",
        {**STYLES, SCRIPT: None},
        opts.workers,
    )


if __name__ == "__main__":
    main()
