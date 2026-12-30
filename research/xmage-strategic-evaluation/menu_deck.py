"""Prospective test on peers after seeing an exploratory script interaction."""

import argparse
import json

import numpy as np
from scipy.special import expit

import change
from common import (
    DATA,
    OUT,
    RNG,
    block_weights,
    ci,
    csv_rows,
    losses,
    skill,
    write_csv,
    write_json,
)
from evaluate import summary
from followup import measure
from opening_shift import by_deck
from panels import blocks, marginal_fit

LOCK = OUT / "menu_deck_forecasts.json"


def predict(a, b, n, m):
    """Axes are script arm or peer, then color. Return common and separate shifts."""
    base = skill(a[..., 0, :], 2 * n)
    new = a[..., 1, :]
    shared = marginal_fit(new.mean(-1, keepdims=True), base, n / 2)
    by_color = skill(new, 2 * n) - base
    peer = skill(b, 2 * m)
    return np.stack(
        [expit(peer + d[..., None, :]) for d in (shared, by_color)], axis=-3
    )


def script_diagnostic(x):
    control, variant = x[:, 0], x[:, 1]
    g = variant - control
    deck = by_deck(g)
    return dict(
        wins=x.sum(0),
        only_control=(control * (1 - variant)).sum(0),
        only_variant=(variant * (1 - control)).sum(0),
        deck=summary(deck[:, 0] - deck[:, 1]),
        initiative=summary((g[:, ::2] - g[:, 1::2]).mean(-1)),
    )


def frozen(a, b):
    q = predict(a.mean(0), b.mean(0), len(a), len(b))
    return dict(
        peers=["Q1K", "Phi"],
        decks=["White", "Red"],
        rules=["common", "separate"],
        peer_baseline=b.mean(0),
        predictions=q,
    )


def metrics(q, y):
    # Loss of a random game is linear in its observed win fraction.
    return np.stack([t.mean((-2, -1)) for t in losses(y[..., None, :, :], q)], -1)


def interaction(b, y):
    diff = y - b
    return (diff[..., 0] - diff[..., 1]).mean(-1)


def extreme(b, y, stop_b, stop_y):
    """Return worst and best White-minus-Red gains over censored role scores."""
    return [
        interaction(
            by_deck(np.where(stop_b, 1 - side, b)), by_deck(np.where(stop_y, side, y))
        ).mean()
        for side in [np.array([0, 0, 1, 1]), np.array([1, 1, 0, 0])]
    ]


def assess(a, b, y, q, *, starts=(8101, change.START)):
    n, m = len(a), len(b)
    np.testing.assert_allclose(q, frozen(a, b)["predictions"], atol=1e-12, rtol=0)
    d = interaction(b, y)
    wa = block_weights(n, 20000, RNG + 943)
    wb = block_weights(m, 20000, RNG + 944)

    def gain(x, z, t, na, nb):
        loss = metrics(predict(x, z, na, nb), t)
        return loss[..., 0, 0] - loss[..., 1, 0]

    def omit(x):
        return (x.sum(0) - x) / (len(x) - 1)

    boot = gain(blocks(wa, a), blocks(wb, b), blocks(wb, y), n, m)
    omitted = [
        dict(
            panel=label,
            omitted=start + i,
            brier_gain=value,
            interaction=omit(d)[i] if label == "peer" else d.mean(),
        )
        for label, start, series in (
            ("script", starts[0], gain(omit(a), b.mean(0), y.mean(0), n - 1, m)),
            ("peer", starts[1], gain(a.mean(0), omit(b), omit(y), n, m - 1)),
        )
        for i, value in enumerate(series)
    ]
    result = dict(
        controls=b.mean(0),
        variants=y.mean(0),
        gaps=(y - b).mean(0),
        gaps95=ci(blocks(wb, y - b)),
        peer_mean=(y - b).mean((0, 1)),
        peer_mean95=ci(blocks(wb, (y - b).mean(1))),
        interaction=summary(d),
        bootstrap95=ci(wb @ d),
        losses=metrics(q, y.mean(0)),
        brier_gain=gain(a.mean(0), b.mean(0), y.mean(0), n, m),
        gain95=ci(boot),
    )
    return result, omitted


def flags(phases, done):
    x = done == 0
    for i, key in enumerate(phases):
        path = DATA / f"{key}_interrupted.csv"
        if path.is_file():
            for row in csv_rows(path):
                s = int(row["seed"]) - change.PLANS[key][2]
                assert 0 <= s < len(x)
                x[s, i, int(row["role"])] = True
    return x


def replay_check(script, base, test, mask):
    """Refit the original scalar change for adversarial replay results only."""
    from followup import project

    def miss(a, b, y):
        if len(a) == 0 or len(b) == 0:
            return None
        q = project(a.mean((0, 2)), b.mean((0, 2)), len(a), len(b))
        return y.mean() - q.mean()

    u, v, w = mask
    # Higher Q4 script scores reduce the inferred gain, increasing the
    # residual. A higher baseline peer score has the opposite effect.
    ends = [
        miss(
            np.where(u, np.array([side, 1 - side])[:, None], script),
            np.where(v, 1 - side, base),
            np.where(w, side, test),
        )
        for side in (0, 1)
    ]
    keep_script = ~u.any((1, 2))
    keep_peer = ~(v | w).any((1, 2))
    return dict(
        cells=[r.sum() for r in mask],
        retained=miss(script, base, test),
        extreme=ends,
        blocks_kept=[keep_script.sum(), keep_peer.sum()],
        omit=miss(script[keep_script], base[keep_peer], test[keep_peer]),
    )


def bootstrap_precision(script, base, test):
    """Monte Carlo check of the pilot's borderline percentile. No new games."""
    from followup import project

    n, m = len(script), len(base)
    a, b, y = [x.mean(-1) for x in (script, base, test)]
    sampling = []
    for i in range(50):
        wa = block_weights(n, 10000, RNG + 2100 + 2 * i)
        wb = block_weights(m, 10000, RNG + 2101 + 2 * i)
        sampling.append((wb @ y - project(wa @ a, wb @ b, n, m)).mean(-1))
    z = np.concatenate(sampling)
    fraction = np.mean(z <= 0)
    return dict(
        draws=len(z),
        interval=ci(z),
        nonpositive=fraction,
        mcse=np.sqrt(fraction * (1 - fraction) / len(z)),
    )


def main(action):
    if not change.register():
        return
    assert change.LOCK.is_file()
    script = measure(change.ANCHOR)[2]
    _, done_b, base = measure(change.BASE)
    a, b = by_deck(script), by_deck(base)
    if action in ("freeze", "rebuild"):
        if LOCK.exists() or (
            action == "freeze"
            and any(
                (change.PRIVATE / k).exists() or (DATA / f"{k}.csv").exists()
                for k in change.TEST
            )
        ):
            raise FileExistsError("Commit both forecasts before Q4T faces a peer")
        if action == "rebuild":
            assert not change.PRIVATE.exists()
        write_json(LOCK, frozen(a, b))
        if action == "freeze":
            return
    _, done_y, variant = measure(change.TEST)
    q = np.asarray(json.loads(LOCK.read_text())["predictions"])
    result, loo = assess(a, b, by_deck(variant), q)
    result["adverse"] = extreme(
        base, variant, flags(change.BASE, done_b), flags(change.TEST, done_y)
    )
    result["script_diagnostic"] = script_diagnostic(script)
    mask = [
        flags(phases, np.ones_like(x))
        for phases, x in (
            (change.ANCHOR, script),
            (change.BASE, base),
            (change.TEST, variant),
        )
    ]
    result["scalar_replay_check"] = replay_check(script, base, variant, mask)
    result["scalar_bootstrap_precision"] = bootstrap_precision(script, base, variant)
    write_json(OUT / "menu_deck.json", result)
    write_csv(OUT / "menu_deck_loo.csv", loo)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["freeze", "score", "rebuild"])
    main(parser.parse_args().action)
