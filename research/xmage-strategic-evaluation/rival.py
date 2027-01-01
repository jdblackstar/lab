"""Seat-balanced retest of a choice against the same rival. See RIVAL.md."""

import argparse
from datetime import datetime, timezone
import json
import shutil

import numpy as np

from common import (
    DATA,
    OUT,
    RNG,
    block_weights,
    ci,
    csv_rows,
    losses,
    star,
    write_csv,
    write_json,
)
from local_models import KEEP, PHI, PLANS, PRIVATE, STUDY
import orientation as seat

N = 32
LATEST = datetime(2026, 12, 31, 2, 55, 44, tzinfo=timezone.utc)
CLOCK = DATA / "rival_time.json"
LOCK = OUT / "rival_forecasts.json"
PHASES = ("rivalA", "rivalB")
FORWARD = (*seat.change.BASE, PHASES[0])
REVERSE = (*seat.GROUPS[0], PHASES[1])


def forecast():
    """The 5000-series spokes and original 48 common direct shuffles only."""
    from localfit import games
    from scipy.stats import nct, t

    anchor = games(["cal4", "calk", "calp"])
    old = games(["direct4k", "direct4p", "directpk"]).mean(-1)
    old[:, 2] = 1 - old[:, 2]
    order = np.triu_indices(3, 1)
    script = star(anchor.mean((0, 2)), 4 * len(anchor))[order]
    smoothed = (4 * old.sum(0) + 0.5) / (4 * len(old) + 1)
    gap = old[:, 1] - old[:, 2]
    sd = gap.std(ddof=1)
    crit = t.ppf(0.975, N - 1)
    planning = []
    for rho in (0, 0.5, 1):
        se = sd * np.sqrt((1 + rho) / (2 * N))
        nc = np.array([0.05, 0.1]) / se
        power = nct.sf(crit, N - 1, nc) + nct.cdf(-crit, N - 1, nc)
        planning.append(dict(rho=rho, se=se, power5_10=power))
    return dict(
        pairs=["Q4-Q1K", "Q4-Phi", "Q1K-Phi"],
        script=script,
        rematch=smoothed,
        phi=star(old.mean(0)[1:], 4 * len(old))[0, 1],
        old_gap=gap.mean(),
        old_sd=sd,
        planning=planning,
    )


def eligible(at, free, first):
    assert at.tzinfo
    return at <= LATEST and free >= 60 * 2**30 and first >= N


def register():
    if not CLOCK.is_file():
        return []
    d = json.loads(CLOCK.read_text())
    seat.register()
    first = json.loads(seat.CLOCK.read_text())["blocks"]
    assert eligible(datetime.fromisoformat(d["at"]), d["free"], first) == d["run"]
    if not d["run"]:
        return []
    for key, actors in zip(PHASES, [(KEEP, PHI), (PHI, KEEP)], strict=True):
        PLANS[key] = (*actors, seat.START, N, 4)
    return list(PHASES)


def check_time():
    assert LOCK.is_file() and seat.CLOCK.is_file()
    assert all((DATA / (key + ".csv")).is_file() for key in seat.register())
    at = datetime.now(timezone.utc)
    free = shutil.disk_usage(STUDY).free
    run = eligible(at, free, json.loads(seat.CLOCK.read_text())["blocks"])
    with CLOCK.open("x") as f:
        f.write(
            json.dumps(dict(at=at.isoformat(), free=free, run=run), indent=2) + "\n"
        )
    print("Play in order", register())


def sample():
    from integrity import totals
    from model_choice import raw

    # Axes are shuffle, pairing, physical seat of the focal player and focal role.
    scores = np.empty((N, 3, 2, 4))
    stops = np.zeros_like(scores, bool)
    retry = np.zeros_like(scores, bool)
    for s, phases in enumerate((FORWARD, REVERSE)):
        for j, key in enumerate(phases):
            totals(key)
            assert PLANS[key][2] == seat.START and PLANS[key][3] >= N
            y, f = [x[:N, 0] for x in raw([key])]
            scores[:, j, s] = 1 - y[:, ::-1] if s else y
            stops[:, j, s] = f[:, ::-1] if s else f
            extra = DATA / (key + "_interrupted.csv")
            if extra.is_file():
                for row in csv_rows(extra):
                    i = int(row["seed"]) - seat.START
                    assert 0 <= i < PLANS[key][3]
                    if i < N:
                        r = int(row["role"])
                        retry[i, j, s, 3 - r if s else r] = True
    return scores, stops, retry


def analyze(y, stops, retry, frozen):
    n = len(y)
    assert y.shape == stops.shape == retry.shape == (n, 3, 2, 4)
    w = block_weights(n, 50000, RNG + 1930)
    z = y.mean((2, 3))
    delta = z[:, 1] - z[:, 2]
    test = seat.compare(delta, w)
    decision = "inconclusive"
    if test["t95"] is not None:
        lo, hi = test["t95"]
        if test["mean"] <= -0.05 and hi < 0:
            decision = "cost"
        elif test["mean"] >= 0.05 and lo > 0:
            decision = "benefit"
        elif lo > -0.05:
            decision = "excludes_5pp_cost"

    def bounds(mask):
        low = np.where(mask, 0, y)
        high = np.where(mask, 1, y)
        return [(a[:, 1] - b[:, 2]).mean() for a, b in ((low, high), (high, low))]

    def miss(x, count):
        return x[..., 0] - star(x[..., 1:], 8 * count)[..., 0, 1]

    # For a constant forecast, scoring wins and losses separately is linear
    # in the observed block mean. Preserve that property in the Brier loss.
    fixed = {}
    for rule in ["script", "rematch", "phi"]:
        active = z[:, :1] if rule == "phi" else z
        fixed[rule] = np.stack(losses(active, np.asarray(frozen[rule])), -1)
    levels = y.mean((0, 3))
    keep = ~retry[:, 1:].any((1, 2, 3))
    omitted = (z.sum(0) - z) / (n - 1)
    loo = [
        dict(omitted=seat.START + i, gap=row[1] - row[2], closure=e)
        for i, (row, e) in enumerate(zip(omitted, miss(omitted, n - 1), strict=True))
    ]
    result = dict(
        blocks=n,
        pairs=frozen["pairs"],
        seats=["A", "B"],
        scores=z.mean(0),
        scores95=ci(w @ z),
        by_seat=levels,
        caps=stops.sum((0, 3)),
        retries=retry.sum((0, 3)),
        primary=test,
        decision=decision,
        matched=levels[1] - levels[2],
        crossed=levels[1] - levels[2, ::-1],
        caps_range=bounds(stops),
        adverse=bounds(stops | retry),
        clean_blocks=int(keep.sum()),
        omit_retries=delta[keep].mean() if keep.any() else None,
        closure=miss(z.mean(0), n),
        closure95=ci(miss(w @ z, n)),
        brier_log={k: v.mean(0) for k, v in fixed.items()},
        rematch_brier_gain={
            k: seat.compare(v[:, 0, 0] - fixed["rematch"][:, 0, 0], w)
            for k, v in fixed.items()
            if k != "rematch"
        },
    )
    return result, loo


def results():
    if register():
        result, loo = analyze(*sample(), json.loads(LOCK.read_text()))
        write_json(OUT / "rival.json", result)
        write_csv(OUT / "rival_loo.csv", loo)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=["freeze", "check", "play", "extract", "results", "rebuild"]
    )
    parser.add_argument("phase", nargs="?", choices=PHASES)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if (args.action in ("play", "extract")) != bool(args.phase) or (
        args.resume and args.action != "play"
    ):
        parser.error(
            "Supply phase only for play or extract. Resume applies only to play."
        )
    if args.action in ("freeze", "rebuild"):
        if args.action == "rebuild":
            assert not PRIVATE.exists()
        if LOCK.exists() or (
            args.action == "freeze"
            and any(
                (PRIVATE / k).exists() or (DATA / (k + ".csv")).exists() for k in PHASES
            )
        ):
            raise FileExistsError("Freeze only once, before either rival pairing")
        write_json(LOCK, forecast())
    if args.action in ("results", "rebuild"):
        results()
    elif args.action == "check":
        check_time()
    elif args.phase:
        if not LOCK.is_file() or args.phase not in register():
            parser.error(
                "Use the locked forecasts and check schedule eligibility first"
            )
        if args.action == "play":
            from local_models import run

            run(args.phase, resume=args.resume)
        else:
            from trace_data import convert

            convert(args.phase)
