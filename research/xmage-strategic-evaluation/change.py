"""Fresh pilot of the change forecast. See CHANGE.md for the enrollment rule."""

import argparse
from datetime import datetime, timezone
import json
import math
import shutil

import formats
from followup import forecast, measure, project, score_panels
from local_models import KEEP, PHI, PLANS, PRIVATE, Q4, STUDY, TARGET

DATA, OUT = STUDY / "data", STUDY / "results"
CLOCK = DATA / "change_time.json"
DECISION = OUT / "target_choice.json"
LOCK = OUT / "target_forecasts.json"
ANCHOR = ("formatB", "formatT")
BASE = ("targetBaseK", "targetBaseP")
TEST = ("targetNewK", "targetNewP")
START = 12001
UNTIL = datetime(2026, 12, 30, 18, 55, 44, tzinfo=timezone.utc)


def capacity(usable, free, times, script):
    if script < 16:
        return 0
    assert len(times) == 2 and min(times) > 0
    fits = [
        m
        for m in range(16, 65, 8)
        if 21 * sum(times) * m <= 320 * usable
        and free >= (20 * 1024 + 160 * 16 * m) * 2**20
    ]
    return max(fits, default=0)


def register():
    if not CLOCK.exists():
        return []
    formats.register()
    d = json.loads(CLOCK.read_text())
    n = PLANS[ANCHOR[0]][3]
    assert d["script"] == n
    assert d["usable"] == math.floor(
        (UNTIL - datetime.fromisoformat(d["at"])).total_seconds()
    )
    m = capacity(d["usable"], d["free"], d["times"], n)
    assert d["blocks"] == m
    if not m:
        return []
    for keys, left in ((BASE, Q4), (TEST, TARGET)):
        for key, right in zip(keys, (KEEP, PHI), strict=True):
            PLANS[key] = (left, right, START, m, 4)
    return [*BASE, *TEST]


def capture():
    assert DECISION.is_file() and formats.register()
    times = []
    for key in ("direct4k", "direct4p"):
        last = (PRIVATE / f"{key}.log").read_text().splitlines()[-1]
        assert last.startswith(
            "Planned, indexed, failed, calls, invalid, seconds 128 128 0 "
        )
        times.append(int(last.split()[-1]))
    now = datetime.now(timezone.utc)
    usable = math.floor((UNTIL - now).total_seconds())
    n = PLANS[ANCHOR[0]][3]
    free = shutil.disk_usage(STUDY).free
    d = dict(
        at=now.isoformat(),
        usable=usable,
        times=times,
        free=free,
        script=n,
        blocks=capacity(usable, free, times, n),
    )
    with CLOCK.open("x") as f:
        f.write(json.dumps(d, indent=2) + "\n")
    print(d)


def decide():
    from model_choice import select, raw

    assert formats.register()
    n = PLANS[ANCHOR[0]][3]
    # Selection cannot use the second half. Neither earlier direct play nor
    # pilot peer scores enter the choice.
    rule = select(raw(ANCHOR)[0][: n // 2], ("Q4", "Q4T"))
    if DECISION.exists():
        assert rule == json.loads(DECISION.read_text())
    else:
        with DECISION.open("x") as f:
            f.write(json.dumps(rule, indent=2) + "\n")
    return rule


def omissions(a, b, y):
    """Recompute the forecast, weights and smoothing after each seed deletion."""

    def omit(x):
        return (x.sum(0) - x) / (len(x) - 1)

    n, m = len(a), len(b)
    return [
        dict(omitted=start + i, mean_miss=g)
        for start, x in [
            (8101, y.mean(0) - project(omit(a), b.mean(0), n - 1, m)),
            (START, omit(y) - project(a.mean(0), omit(b), n, m - 1)),
        ]
        for i, g in enumerate(x.mean(-1))
    ]


def summarize(rule, a, b, y, saved):
    import numpy as np
    from model_choice import analyze
    from next_power import pilot_precision

    result = score_panels(a, b, y, saved)
    result["replication_precision"] = pilot_precision(a[0], b[0], y[0])
    second = slice(len(a[0]) // 2, None)
    result["choice"] = analyze(
        rule,
        a[2][second],
        1 - a[1][second],
        np.stack((b[2], y[2]), axis=2),
        1 - np.stack((b[1], y[1]), axis=2),
        reverse=False,
        refs=("Q1K", "Phi"),
    )
    return result


def power():
    import numpy as np
    from common import RNG, write_csv
    from next_power import scenario

    n, m = PLANS[ANCHOR[0]][3], PLANS[BASE[0]][3]
    rng = np.random.default_rng(RNG + 906)
    write_csv(
        OUT / "target_power.csv",
        (
            scenario(rng, n, m, rho, independent, shift)
            for rho in (0.2, 0.5)
            for independent in (True, False)
            for shift in (0.0, -0.1, 0.1, -0.2, 0.2)
        ),
    )


def research(action):
    from common import write_csv, write_json

    if action == "decide":
        print(decide())
        return
    if action == "lock":
        capture()
    if action == "rebuild":
        assert not PRIVATE.exists(), (
            "Use reproduce.py to replay the fitting order in scratch space"
        )
        decide()
    if not register():
        return
    if action in ("lock", "rebuild"):
        power()
    if action == "lock":
        return
    assert DECISION.is_file()
    rule = decide()
    a, b = measure(ANCHOR), measure(BASE)
    if action in ("freeze", "rebuild"):
        if LOCK.exists() or (
            action == "freeze"
            and any(
                (PRIVATE / k).exists() or (DATA / f"{k}.csv").exists() for k in TEST
            )
        ):
            raise FileExistsError(
                "Freeze once before playing either changed controller"
            )
        write_json(LOCK, forecast(a[0], b[0]))
        if action == "freeze":
            return
    y = measure(TEST)
    saved = json.loads(LOCK.read_text())
    write_json(OUT / "target_transfer.json", summarize(rule, a, b, y, saved))
    write_csv(OUT / "target_loo.csv", omissions(a[0], b[0], y[0]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=["decide", "lock", "play", "extract", "freeze", "score", "rebuild"],
    )
    parser.add_argument("phase", choices=BASE + TEST, nargs="?")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if (args.phase is not None) != (args.action in ("play", "extract")) or (
        args.resume and args.action != "play"
    ):
        parser.error(
            "Specify a phase for play and extract. Resume applies only to play."
        )
    if args.phase is None:
        research(args.action)
        return
    if args.phase not in register() or not DECISION.exists():
        parser.error("No locked enrollment and script decision")
    if args.action == "play":
        from local_models import run

        if args.phase in TEST and not LOCK.exists():
            parser.error("Freeze the baseline forecasts first")
        run(args.phase, resume=args.resume)
    else:
        from trace_data import convert

        convert(args.phase)


if __name__ == "__main__":
    main()
