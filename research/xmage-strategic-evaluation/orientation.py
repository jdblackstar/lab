"""A matched seat-swap study using two untouched forward pairings. ORIENTATION.md."""

import argparse
from datetime import datetime, timedelta, timezone
import json
import math
import shutil

import numpy as np

import change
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
from local_models import KEEP, PHI, PLANS, Q4, STUDY

LOCK = OUT / "seat_forecasts.json"
CLOCK = DATA / "seat_time.json"
START = change.START
DEADLINE = datetime(2026, 12, 30, 19, 55, 44, tzinfo=timezone.utc)
GROUPS = (("seatBK", "seatBP"), ("seatB2K", "seatB2P"), ("seatA2K", "seatA2P"))


def forecast():
    """Learn only from the original 5000 and 6000 series."""
    from scipy.optimize import brentq
    from scipy.special import expit, logit
    from localfit import calibration, DIRECT, PAIRS, draws, fit, games

    a, mirror = calibration()
    y = games(DIRECT).mean(-1)
    p = fit(a.mean(0), mirror.mean(0), len(a))["star"][:, 0]
    outcomes = y.mean(0)
    logits = logit(p)
    intercept = brentq(lambda b: (expit(logits + b) - outcomes).mean(), -30, 30)

    def gradient(c):
        return (logits * (expit(c * logits) - outcomes)).mean()

    slope = 0.0 if gradient(0) >= 0 else brentq(gradient, 0, 50)
    # Report all outputs as probabilities of a Q4 point, even in seat B.
    j = [PAIRS.index(("Q4", s)) for s in ("Q1K", "Phi")]
    target = logits[j]
    seat = expit(target + np.array([[intercept], [-intercept]]))
    repeated = (4 * len(y) * outcomes[j] + 0.5) / (4 * len(y) + 1)

    def same(x):
        return np.stack([x, x])

    probs = dict(
        seat=seat,
        flatten=same(expit(slope * target)),
        star=same(p[j]),
        rematch=same(repeated),
    )
    w = block_weights(len(y), 50000, RNG + 597)
    fitted = draws(a, mirror)["star"][:, :, 0]
    trial = w @ y
    return dict(
        calibration=len(a),
        direct=len(y),
        pairs=PAIRS,
        first_seat_observed=outcomes,
        star=p,
        first_seat_error=(outcomes - p).mean(),
        fixed95=ci((trial - p).mean(1)),
        joint95=ci((trial - fitted).mean(1)),
        initial32=y[:32].mean(0) - p,
        extra=y[32:].mean(0) - p if len(y) > 32 else None,
        intercept=intercept,
        slope=slope,
        seats=["A", "B"],
        opponents=["Q1K", "Phi"],
        predictions=probs,
        seat_difference=(seat[0] - seat[1]).mean(),
    )


def capacity(m, usable, free, times):
    assert len(times) == 2 and min(times) > 0
    count = min(
        (320 * usable) // (11 * sum(times)), (free - 20 * 2**30) // (8 * 160 * 2**20)
    )

    def take(limit):
        return 4 * (limit // 4) if limit >= 8 else 0

    n = take(min(m, count))
    return n, take(min(n, (count - n) // 2))


def seconds(at, deadline):
    assert at.tzinfo and deadline.tzinfo
    return (
        math.floor((min(deadline, DEADLINE + timedelta(hours=12)) - at).total_seconds())
        - 2700
    )


def lock(deadline):
    assert LOCK.is_file() and change.register()
    assert all((DATA / (key + ".csv")).exists() for key in change.BASE + change.TEST)
    pilot = json.loads(change.CLOCK.read_text())
    at = datetime.now(timezone.utc)
    usable = seconds(at, deadline)
    free = shutil.disk_usage(STUDY).free
    n, r = capacity(pilot["blocks"], usable, free, pilot["times"])
    spec = dict(
        at=at.isoformat(),
        deadline=deadline.isoformat(),
        usable=usable,
        free=free,
        blocks=n,
        repeats=r,
    )
    with CLOCK.open("x") as f:
        f.write(json.dumps(spec, indent=2) + "\n")
    print(spec)
    print("Play in order", register())


def register():
    if not CLOCK.is_file():
        return []
    assert change.register()
    pilot = json.loads(change.CLOCK.read_text())
    spec = json.loads(CLOCK.read_text())
    usable = seconds(*(datetime.fromisoformat(spec[k]) for k in ("at", "deadline")))
    n, r = capacity(pilot["blocks"], usable, spec["free"], pilot["times"])
    assert (n, r, usable) == (spec["blocks"], spec["repeats"], spec["usable"])
    order = []
    for i, group in enumerate(GROUPS):
        size = n if i == 0 else r
        if size:
            for key, peer in zip(group, (KEEP, PHI), strict=True):
                players = (Q4, peer) if i == 2 else (peer, Q4)
                PLANS[key] = (*players, START, size, 4)
            order.extend(group if i == 0 else group[::-1])
    return order


def compare(d, w):
    mean, lo, hi, p = block_test(d)
    active = np.isfinite(lo)
    return dict(
        mean=mean,
        t95=[lo, hi] if active else None,
        p=p if active else None,
        bootstrap95=ci(w @ d) if active else None,
    )


def evaluate(a, b, stops_a, stops_b, fit):
    """Inputs from Q4's viewpoint, seed by peer by role."""
    n = len(a)
    assert a.shape == b.shape == stops_a.shape == stops_b.shape == (n, 2, 4)
    w = block_weights(n, 50000, RNG + 1612)
    gap = (a - b).mean(-1)
    d = gap.mean(-1)
    test = compare(d, w)
    interval = test["t95"]
    decision = "inconclusive"
    if n >= 16 and interval is not None:
        if max(map(abs, interval)) < 0.10:
            decision = "agreement"
        elif abs(test["mean"]) >= 0.10 and test["p"] < 0.05:
            decision = "major"
    lo = a * (1 - stops_a) - b * (1 - stops_b)
    y = np.stack([a, b], axis=1)
    result = dict(
        blocks=n,
        order=fit["opponents"],
        Q4=y.mean((0, 3)),
        stops=np.stack([stops_a, stops_b], axis=1).sum((0, 3)),
        A_minus_B=test,
        decision=decision,
        peer_gaps=[compare(x, w) for x in gap.T],
        minus_seat_prediction=compare(d - fit["seat_difference"], w),
        adverse=[(lo - stops_b).mean(), (lo + stops_a).mean()],
        forecasts={},
    )
    scored = {}
    for name, q in fit["predictions"].items():
        metrics = losses(y, np.asarray(q)[..., None])
        scored[name] = np.stack([m.mean((2, 3)) for m in metrics], axis=-1)
    for name, values in scored.items():
        gain = (scored["seat"] - values).mean(1)
        result["forecasts"][name] = dict(
            brier_log_by_seat=values.mean(0),
            brier_log=values.mean((0, 1)),
            brier_gain_vs_seat=compare(gain[:, 0], w),
        )
    return result


def repeated(a, b, c, d):
    from repeats import contrasts, summarize

    n = len(a)
    stats = contrasts(a, b, c, d)
    stats.update(first_gap=a - b, repeat_gap=c - d, repeat_change=(c - a + d - b) / 2)
    rows = summarize({k: x.mean((1, 2)) for k, x in stats.items()})
    # Replace the shuffle but preserve the opponent, orientation and role.
    different = ~np.eye(n, dtype=bool)
    other = np.mean(
        [(x[:, None] != y[None, :])[different].mean() for x in (a, c) for y in (b, d)]
    )
    return rows, dict(
        blocks=n, cross=stats["cross"].mean(), cross_distinct_shuffles=other
    )


def results():
    from model_choice import raw
    from integrity import totals

    if not register():
        return
    fit = json.loads(LOCK.read_text())
    for k in change.BASE + tuple(register()):
        totals(k)
    n = PLANS[GROUPS[0][0]][3]
    a, u = [x[:n] for x in raw(change.BASE)]
    b, v = raw(GROUPS[0])
    b, v = 1 - b[..., ::-1], v[..., ::-1]
    record = evaluate(a, b, u, v, fit)
    d = (a - b).mean((1, 2))
    write_csv(
        OUT / "seat_loo.csv",
        [dict(omitted=START + i, gap=x) for i, x in enumerate((d.sum() - d) / (n - 1))],
    )
    failed = {
        int(row["seed"])
        for k in change.BASE + GROUPS[0]
        if (path := DATA / (k + "_interrupted.csv")).exists()
        for row in csv_rows(path)
    }
    keep = ~np.isin(START + np.arange(n), list(failed))
    if not keep.all() and keep.sum() >= 2:
        record["omit_retries"] = evaluate(a[keep], b[keep], u[keep], v[keep], fit)
    if GROUPS[2][0] in PLANS:
        c = raw(GROUPS[2])[0]
        e = 1 - raw(GROUPS[1])[0][..., ::-1]
        rows, record["repeats"] = repeated(a[: len(c)], b[: len(c)], c, e)
        write_csv(OUT / "seat_repeats.csv", rows)
    write_json(OUT / "seat_results.json", record)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=["freeze", "lock", "play", "extract", "results"]
    )
    parser.add_argument("phase", nargs="?")
    parser.add_argument("--deadline", type=datetime.fromisoformat, default=DEADLINE)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if args.action == "freeze":
        if LOCK.exists() or any((DATA / (k + ".csv")).exists() for k in change.BASE):
            raise FileExistsError("Freeze once before collecting the new baselines")
        write_json(LOCK, forecast())
    elif args.action == "lock":
        lock(args.deadline)
    elif args.action == "results":
        results()
    else:
        if not LOCK.exists() or args.phase not in register():
            parser.error("Specify a locked phase")
        if args.action == "play":
            from local_models import run

            run(args.phase, resume=args.resume)
        else:
            from trace_data import convert

            convert(args.phase)


if __name__ == "__main__":
    main()
