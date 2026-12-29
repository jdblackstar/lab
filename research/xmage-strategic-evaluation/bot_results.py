"""Out-of-sample test of the locked heuristic forecasts and the full game."""

from __future__ import annotations

import numpy as np
from scipy.stats import t

from botfit import (
    PAIRS,
    TRAIN,
    POOL,
    HELD,
    SIDES,
    anchored,
    anchor_scores,
    forecasts,
    panel,
)
from closure import audit
from common import (
    OPPOSITE,
    OUT,
    RNG,
    ROLES,
    block_test,
    block_weights,
    ci,
    csv_rows,
    holm,
    write_csv,
    write_json,
)
from evaluate import evaluate, comparison, summary
from panels import blocks, field
from payoffs import graph
from population import validate
from transfer import paired_resample, transfer_rows


def frozen(y):
    """Verify the locked file against reconstruction, then score the file itself."""
    fitted = forecasts(y)
    saved = csv_rows(OUT / "bot_forecasts.csv")
    assert [(r["left"], r["right"], r["role"]) for r in saved] == [
        (a, b, role) for a, b in HELD for role in ROLES
    ]
    p = {
        k: np.array([float(r[k]) for r in saved]).reshape(len(HELD), 4) for k in fitted
    }
    for k in p:
        np.testing.assert_allclose(p[k], fitted[k], rtol=0, atol=1e-6)
    return p


def losses_and_intervals(y, train, p):
    a, m = anchor_scores(train)
    w = block_weights(len(y), 20000, RNG + 103)
    v = block_weights(len(train), 20000, RNG + 102)
    observed = blocks(w, y)
    boot = anchored(blocks(v, a), v @ m, len(train), full=False)
    rows = transfer_rows(
        HELD, a.mean(-1), y.mean(-1), SIDES, observed.mean(-1), boot["star"][..., 0]
    )
    write_csv(OUT / "bot_transfer.csv", rows)
    diff = comparison(y, p["star"], p["role_star"])
    logdiff = comparison(y, p["star"], p["role_star"], 1)
    fixed = summary(diff)
    fixed.update(
        bootstrap=ci(w @ diff),
        conditional_log=summary(logdiff),
        conditional_log_bootstrap=ci(w @ logdiff),
        joint=paired_resample(observed, boot["star"], boot["role_star"]),
    )
    # Omit *one shared seed* from every affected input. Log each edge as well.
    reduced = anchored(
        (a.sum(0) - a) / (len(a) - 1),
        (m.sum(0) - m) / (len(m) - 1),
        len(a) - 1,
        full=False,
    )
    omit_training = comparison(y.mean(0), reduced["star"], reduced["role_star"])
    omit_test = (diff.sum() - diff) / (len(y) - 1)
    obs = y.mean(-1)
    values = []
    for case, start, gains, r in [
        ("calibration", 1001, omit_training, obs.mean(0) - reduced["star"][..., 0]),
        (
            "validation",
            2001,
            omit_test,
            (obs.sum(0) - obs) / (len(obs) - 1) - p["star"][:, 0],
        ),
    ]:
        for ix, g in enumerate(gains):
            values.append(
                dict(
                    panel=case,
                    omitted=start + ix,
                    gain=g,
                    **{
                        a + "_vs_" + b: x for (a, b), x in zip(HELD, r[ix], strict=True)
                    },
                )
            )
    write_csv(OUT / "bot_loo.csv", values)
    return fixed


def positions(valid, other):
    """Keep the named deck and order fixed while swapping the physical seats."""
    a = valid[: len(other)]
    d = a - other
    avg, lo, hi, p = block_test(d.mean(2))
    _, sim_lo, sim_hi, _ = block_test(d.mean(2), alpha=0.05 / len(PAIRS))
    rows = []
    for e, (left, right) in enumerate(PAIRS):
        rows.append(
            dict(
                left=left,
                right=right,
                seat_a=a[:, e].mean(),
                seat_b=other[:, e].mean(),
                a_minus_b=avg[e],
                lo=lo[e],
                hi=hi[e],
                sim_lo=sim_lo[e],
                sim_hi=sim_hi[e],
                p=p[e],
                changed=np.mean(a[:, e] != other[:, e]),
            )
        )
    write_csv(OUT / "bot_seats.csv", rows)
    return dict(
        blocks=len(d),
        seat_gap=summary(d.mean((1, 2))),
        changed=summary((a != other).mean((1, 2))),
        reversed=int(np.sum((a.mean((0, 2)) - 0.5) * (other.mean((0, 2)) - 0.5) < 0)),
    )


def increments(y, p):
    """Post hoc loss comparisons, conditional on the same frozen training sample."""
    questions = [
        ("dense_scalar", "dense_common"),
        ("dense_common", "dense_role"),
        ("dense_role", "dense_traits"),
        ("dense_role", "seen_pair"),
        ("role_star", "dense_role"),
        ("dense_scalar", "dense_role_average"),
    ]
    rows = []
    for a, b in questions:
        gain = comparison(y, p[a], p[b])
        mean, low, high, _ = block_test(gain, alpha=0.05 / len(questions))
        rows.append(
            dict(
                baseline=a,
                candidate=b,
                brier_gain=mean,
                simultaneous_lo=low,
                simultaneous_hi=high,
                log_gain=comparison(y, p[a], p[b], 1).mean(),
            )
        )
    write_csv(OUT / "bot_increments.csv", rows)

    def score(indices):
        # The other deck or initiative gets the complementary score on each game.
        rates = np.where(np.isin(np.arange(4), indices), y, 1 - y).mean((1, 2))
        return summary(rates, null=0.5)

    return dict(
        white=score([0, 1]), starting=score([0, 2]), draws=int((y == 0.5).sum())
    )


def stability(train, valid):
    x, y = train.mean(-1), valid.mean(-1)
    se = np.sqrt(x.var(0, ddof=1) / len(x) + y.var(0, ddof=1) / len(y))
    diff = y.mean(0) - x.mean(0)
    p = 2 * t.sf(
        np.divide(abs(diff), se, out=np.zeros_like(diff), where=se > 1e-14),
        min(len(x), len(y)) - 1,
    )
    rows = []
    for k, (a, b) in enumerate(PAIRS):
        rows.append(
            dict(
                left=a,
                right=b,
                calibration=x[:, k].mean(),
                validation=y[:, k].mean(),
                difference=diff[k],
                se=se[k],
                p=p[k],
                holm=holm(p)[k],
            )
        )
    write_csv(OUT / "bot_repeat.csv", rows)


def behavior(games):
    rows = []
    for k in POOL:
        part = []
        values = {name: [] for name in ("attacks", "blocks", "casts", "mull")}
        for i, pair in enumerate(PAIRS):
            if k not in pair:
                continue
            flip = pair[1] == k
            cells = games[:, i][:, OPPOSITE] if flip else games[:, i]
            part.append(1 - field(cells, "score") if flip else field(cells, "score"))
            for name in values:
                values[name].append(
                    field(cells, ("right_" if flip else "left_") + name)
                )
        for c, role in enumerate(ROLES):
            rows.append(
                dict(
                    policy=k,
                    role=role,
                    score=np.stack(part)[..., c].mean(),
                    **{
                        name: np.stack(data)[..., c].mean()
                        for name, data in values.items()
                    },
                )
            )
    write_csv(OUT / "bot_behavior.csv", rows)


def main():
    train = panel("train", 1001, 64, TRAIN)
    p = frozen(train)
    raw = panel("test", 2001, 128, PAIRS, keep=True)
    full = field(raw, "score")
    test = full[:, [PAIRS.index(k) for k in HELD]]
    evaluate("bot", test, HELD, p)
    primary = losses_and_intervals(test, train, p)
    stability(train[:, :-1], full)
    behavior(raw)
    validate(full)
    seats = panel("seats", 2001, 16, PAIRS, "player_b")
    write_json(
        OUT / "bot.json",
        dict(
            primary=primary,
            held_out_roles=increments(test, p),
            seats=positions(full, seats),
            graph=graph("bot", full, PAIRS, POOL),
            marginal=audit("bot", full, PAIRS, POOL, train[:, :-1]),
            role=audit("bot", full, PAIRS, POOL, train[:, :-1], strata=True),
        ),
    )


if __name__ == "__main__":
    main()
