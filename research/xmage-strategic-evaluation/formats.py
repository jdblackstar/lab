"""Paired operational scores for the pre-specified target-menu intervention."""

import argparse
import json

from local_models import PLANS, Q4, STUDY, TARGET

LOCK = STUDY / "data/format_blocks.json"
SIZES = (8, 16, 32, 64, 128)


def register():
    """Extend the local stage registry only when a time-based sample was locked."""
    if not LOCK.is_file():
        return []
    spec = json.loads(LOCK.read_text())
    assert spec["blocks"] in SIZES and spec["start"] == 8101
    for phase, model in (("formatT", TARGET), ("formatB", Q4)):
        PLANS[phase] = (model, None, 8101, spec["blocks"], 4)
    return ["formatT", "formatB"]


def compare(data):
    """The first column uses Q4T. Keep each seed's four matched roles together."""
    import numpy as np
    from common import RNG, block_weights, ci
    from panels import field

    n = len(data)
    assert data.shape == (n, 2, 4)
    weights = block_weights(n, 50000, RNG + 720) if n > 1 else None
    info = dict(blocks=n, games_per_arm=4 * n, estimates={})

    def record(name, means, draws=None, omitted=None):
        def difference(x):
            return x[..., 0] - x[..., 1]

        item = dict(Q4T=means[0], Q4=means[1], change=difference(means))
        if n > 1:
            d = difference(draws)
            if np.ptp(d) > 1e-12:
                item["bootstrap"] = ci(d)
            loo = difference(omitted)
            item["leave_one"] = [loo.min(), loo.max()]
        info["estimates"][name] = item

    for name, key in [
        ("score", "score"),
        ("finished", "audit"),
        ("calls", "a_attempts"),
        ("input", "a_input"),
        ("output", "a_output"),
        ("menus", "a_target_menus"),
        ("cancel", "a_menu_cancel"),
        ("pairs", "a_cast_cancel"),
        ("run", "a_longest_repeat"),
    ]:
        v = field(data, key).mean(-1)
        draws, omitted = None, None
        if n > 1:
            draws = weights @ v
            omitted = (v.sum(0) - v) / (n - 1)
        record(name, v.mean(0), draws, omitted)
        if name == "calls":
            info["call_change_fraction"] = v[:, 0].sum() / v[:, 1].sum() - 1
            if n > 1:
                info["call_change_interval"] = ci(draws[:, 0] / draws[:, 1] - 1)

    menus = field(data, "a_target_menus").sum(-1)
    cancel = field(data, "a_menu_cancel").sum(-1)
    if (menus.sum(0) > 0).all():
        draws, omitted = None, None
        if n > 1:
            # Conditional on a reached menu. Use ratios of totals in every draw.
            if (
                not ((weights @ menus) > 0).all()
                or not ((menus.sum(0) - menus) > 0).all()
            ):
                raise ValueError("Insufficient support for a menu-level interval")
            draws = (weights @ cancel) / (weights @ menus)
            omitted = (cancel.sum(0) - cancel) / (menus.sum(0) - menus)
        record("cancel_rate", cancel.sum(0) / menus.sum(0), draws, omitted)
    audit = field(data, "audit")
    low = (field(data, "score") * audit).mean((0, 2))
    high = low + 1 - audit.mean((0, 2))
    info["uncapped_bounds"] = [low[0] - high[1], high[0] - low[1]]
    return info


def restart_bounds(data, phases, root):
    """Vary every replayed cell jointly. Also remove affected whole seeds."""
    import numpy as np
    from common import csv_rows
    from panels import field

    mask = np.zeros(data.shape, dtype=bool)
    for j, name in enumerate(phases):
        path = root / f"{name}_interrupted.csv"
        if path.exists():
            for row in csv_rows(path):
                seed, role = int(row["seed"]), int(row["role"])
                matches = [
                    s for s, r in enumerate(data[:, j, role]) if int(r["seed"]) == seed
                ]
                (i,) = matches
                assert int(data[i, j, role]["role"]) == role
                mask[i, j, role] = True
    out = {}
    if mask.any():
        y = field(data, "score")
        m = len(y) // 2
        for k, part in (
            ("selection", slice(m)),
            ("validation", slice(m, None)),
            ("all", slice(None)),
        ):
            unknown, x = mask[part], y[part]
            keep = ~unknown.any(axis=(1, 2))
            worst = np.where(unknown, np.array([0, 1])[None, :, None], x)
            best = np.where(unknown, np.array([1, 0])[None, :, None], x)

            def gap(scores):
                return (scores[:, 0] - scores[:, 1]).mean() if len(scores) else None

            out[k] = dict(
                cells=unknown.sum(axis=(0, 2)),
                dropped=(~keep).sum(),
                retained=gap(x),
                low=gap(worst),
                high=gap(best),
                omit=gap(x[keep]),
            )
    return out


def results():
    from common import DATA, OUT, write_json
    from integrity import totals
    from localfit import games

    for label, phases in [("pilot", ["target4", "commit4"]), ("extension", register())]:
        if not phases:
            continue
        rows = [totals(k) for k in phases]
        assert rows[0]["first_seed"] == rows[1]["first_seed"]
        sample = games(phases, keep=True)
        assert all(
            r["left"] == name
            for i, name in enumerate(("Q4T", "Q4"))
            for r in sample[:, i].flat
        )
        result = compare(sample)
        if label == "extension":
            result["restarts"] = restart_bounds(sample, phases, DATA)
        write_json(OUT / f"format_{label}.json", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["freeze", "run", "extract", "results"])
    parser.add_argument("--blocks", type=int, choices=SIZES)
    parser.add_argument("--resume", choices=["formatT", "formatB"])
    args = parser.parse_args()
    if args.action == "freeze":
        if args.blocks is None:
            parser.error("Lock a duration-based block count before collecting")
        with LOCK.open("x") as f:
            json.dump(dict(start=8101, blocks=args.blocks), f)
            f.write("\n")
    elif args.action == "results":
        results()
    else:
        phases = register()
        if not phases:
            parser.error("No locked extension")
        if args.action == "run":
            from local_models import run

            if args.resume:
                phases = phases[phases.index(args.resume) :]
            for phase in phases:
                run(phase, resume=phase == args.resume)
        else:
            from trace_data import convert

            for phase in phases:
                convert(phase)
