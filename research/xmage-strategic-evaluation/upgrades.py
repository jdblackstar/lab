"""Screen all strictly script-preferred edits and retest one on fresh seeds."""

import argparse
import json

import numpy as np

from common import DATA, OUT, block_test, holm, write_csv, write_json
from selection import FROZEN, STYLES_TO_TEST, Style, load_scores, plan, run

FIRST = 11001
CLOCK = DATA / "upgrade_time.json"
LOCK = OUT / "upgrade_choice.json"


def size(seconds):
    # Ten comparisons per seed x four games x 16.5 seconds / four workers.
    return max((n for n in (32, 64, 96, 128) if 165 * n <= seconds), default=0)


def edits(path):
    previous = path["timeline"][0]["selected"]
    for stage in path["timeline"][1:]:
        field, best, scores = stage["field"], stage["selected"], stage["options"]
        for alt, score in scores.items():
            if score < scores[best]:
                a, b = [path["styles"][key] for key in (best, alt)]
                assert {k for k in a if a[k] != b[k]} == {field}
                yield dict(
                    field=field,
                    winner=best,
                    alternative=alt,
                    training=scores[best] - score,
                    changed_incumbent=int(alt == previous),
                )
        previous = best


def measure(gains):
    """Columns are script gain and reference decline. Preserve rows by seed."""
    from payoffs import bounded, positive

    target, decline = gains[:, 0], -gains[:, 1:].mean(-1)
    d = np.column_stack([target, decline])
    mean, low, high, _ = block_test(d)
    # Each upper t limit uses the .025 tail of the two-sided 95% interval.
    upper = np.where(np.isfinite(high), np.minimum(1, high), 1)
    kl = bounded((d + 1) / 2)[1] * 2 - 1
    stats = {}
    for i, name in enumerate(("gain", "decline")):
        stats[name] = mean[i]
        stats[name + "_low"] = low[i] if np.isfinite(low[i]) else ""
        stats[name + "_high"] = high[i] if np.isfinite(high[i]) else ""
    return dict(
        **stats,
        h=mean.min(),
        p=positive(d)[2].max(),
        upper=upper.min(),
        upper_kl=kl.min(),
    )


def screen(path, names, y, n):
    rows = []
    for edit in edits(path):
        gain = (
            y[:, names.index(edit["winner"])] - y[:, names.index(edit["alternative"])]
        )
        rows.append({**edit, **measure(gain)})
    for row, p in zip(rows, holm([r["p"] for r in rows]), strict=True):
        row.update(holm=p, supported=bool(p < 0.05 and row["h"] >= 0.05))
    chosen = max(rows, key=lambda r: r["h"])
    ids = [chosen[k] for k in ("winner", "alternative")]
    spec = dict(
        start=FIRST,
        blocks=n,
        choice=chosen,
        comparisons=len(rows),
        upper=max(r["upper"] for r in rows),
        upper_kl=max(r["upper_kl"] for r in rows),
        pairs=[[k, o] for k in ids for o in STYLES_TO_TEST],
    )
    return spec, rows


def freeze(seconds):
    if seconds is not None:
        with CLOCK.open("x") as f:
            f.write(json.dumps(dict(available_seconds=seconds)) + "\n")
    usable = json.loads(CLOCK.read_text())["available_seconds"]
    panel, _ = plan()
    spec, rows = screen(
        json.loads(FROZEN.read_text()),
        panel["candidates"],
        load_scores(panel),
        size(usable),
    )
    if LOCK.exists():
        assert spec == json.loads(LOCK.read_text())
    else:
        write_json(LOCK, spec)
    write_csv(OUT / "upgrade_screen.csv", rows)
    return spec


def retest(spec):
    from panels import panel

    n = spec["blocks"]
    if not n:
        return
    pairs = [tuple(p) for p in spec["pairs"]]
    x = panel("upgrade", FIRST, n, pairs).mean(-1).reshape(n, 2, 5)
    gains = x[:, 0] - x[:, 1]
    result = measure(gains)
    _, lower, upper, _ = block_test(gains)
    result.update(
        supported=bool(result["p"] < 0.05 and result["h"] >= 0.05),
        blocks=n,
        opponents=STYLES_TO_TEST,
        winner=x[:, 0].mean(0),
        alternative=x[:, 1].mean(0),
        differences=gains.mean(0),
        difference_intervals=[
            [lo, hi] if np.isfinite(lo) else None
            for lo, hi in zip(lower, upper, strict=True)
        ],
    )
    write_json(OUT / "upgrade_retest.json", result)
    write_csv(
        OUT / "upgrade_loo.csv",
        [
            dict(omitted=FIRST + i, **measure(np.delete(gains, i, axis=0)))
            for i in range(n)
        ],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["freeze", "play", "results"])
    parser.add_argument(
        "--seconds",
        type=int,
        help="Initial lock only. Available time after the one-hour reserve.",
    )
    args = parser.parse_args()
    if args.phase == "freeze":
        print(freeze(args.seconds))
        return
    if args.seconds is not None:
        parser.error("Only freeze can lock a size")
    if args.phase == "results":
        retest(freeze(None))
        return
    spec = json.loads(LOCK.read_text())
    assert spec["blocks"] == size(json.loads(CLOCK.read_text())["available_seconds"])
    assert spec["start"] == FIRST
    if not spec["blocks"]:
        raise SystemExit("No fresh retest scheduled")
    _, styles = plan()
    path = json.loads(FROZEN.read_text())
    pairs = [tuple(p) for p in spec["pairs"]]
    for k, _ in pairs:
        styles[k] = Style(**path["styles"][k])
    run("upgrade", FIRST, spec["blocks"], pairs, "player_a", styles, 4)


if __name__ == "__main__":
    main()
