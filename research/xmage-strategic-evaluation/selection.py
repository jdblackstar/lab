"""Precommitted second decision experiment, conditional on the encountered menu."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "environments/xmage_poc"))
from optimize import FROZEN, run, validation, optimize  # noqa: E402
from policies import Style, STYLES, SCRIPT, REFERENCES  # noqa: E402

LOCK = HERE / "results/menu.json"
STYLES_TO_TEST = (SCRIPT, *REFERENCES)


def plan(n=64):
    result = json.loads(FROZEN.read_text())
    assert result == optimize()
    ids = list(result["styles"])
    _, _, alias = validation(result)
    styles = {SCRIPT: None, **{k: STYLES[k] for k in REFERENCES}}
    for k in ids:
        if k not in alias:
            styles[k] = Style(**result["styles"][k])
    pairs = [(k, s) for k in ids if k not in alias for s in STYLES_TO_TEST]
    return dict(
        candidates=ids,
        existing=alias,
        start=4001,
        seeds=n,
        pairs=[list(p) for p in pairs],
    ), styles


def load_scores(spec):
    import numpy as np
    from panels import panel

    existing, _, _ = validation(json.loads(FROZEN.read_text()))
    observed = panel("optimization", 4001, 128, existing)[: spec["seeds"]]
    extra = [tuple(p) for p in spec["pairs"]]
    other = panel("alternatives", 4001, spec["seeds"], extra)
    scores = []
    for k in spec["candidates"]:
        if k in spec["existing"]:
            actor = spec["existing"][k]
            y = observed[:, [existing.index((actor, opp)) for opp in STYLES_TO_TEST]]
        else:
            y = other[:, [extra.index((k, opp)) for opp in STYLES_TO_TEST]]
        scores.append(y.mean(-1))
    return np.stack(scores, axis=1)


def compare(scores, names):
    import numpy as np
    from common import RNG, OUT, ci, block_weights, write_csv, write_json
    from evaluate import summary

    x = np.stack(
        [
            scores[:, :, 0],
            scores[:, :, 1:3].mean(-1),
            scores[:, :, 1:].mean(-1),
            scores[:, :, 3:].mean(-1),
        ],
        axis=-1,
    )
    start, test = np.split(x, 2, axis=0)
    criteria = ["script", "race_guard", "all_four", "raid_swarm"]
    w = block_weights(len(test), 20000, RNG + 72)
    actual = []
    chosen = [0] + np.argmax(start.mean(0)[:, :3], axis=0).tolist()
    for label, idx in zip(["initial", *criteria[:3]], chosen, strict=True):
        out = dict(selector=label, chosen=names[idx])
        for j, key in enumerate(criteria):
            out["train_" + key] = start[:, idx, j].mean()
            out["test_" + key] = test[:, idx, j].mean()
            out[key + "_lo"], out[key + "_hi"] = ci(w @ test[:, idx, j])
            delta = test[:, idx, j] - test[:, chosen[1], j]
            out[key + "_vs_script"] = delta.mean()
            out[key + "_diff_lo"], out[key + "_diff_hi"] = ci(w @ delta)
        actual.append(out)
    write_csv(OUT / "menu_observed.csv", actual)
    q = test[:, chosen[2], 3] - test[:, chosen[1], 3]
    primary = summary(q)
    if np.ptp(q) < 1e-12:
        primary.update(lo=None, hi=None, p=None)
    write_json(
        OUT / "selection.json",
        dict(
            n_select=len(start),
            n_test=len(test),
            two_vs_script_on_unused=primary,
            paired95=ci(w @ q),
        ),
    )
    rng = np.random.default_rng(RNG + 71)
    table, counts = [], []
    for n in (4, 8, 16, 32):
        if n > len(start):
            continue
        weights = (
            rng.multinomial(n, np.full(len(start), 1 / len(start)), size=20000) / n
        )
        train_score = (weights @ start.reshape(len(start), -1)).reshape(
            len(weights), len(names), 4
        )
        for j, label in enumerate(criteria[:3]):
            index = train_score[:, :, j].argmax(1)
            mix = np.bincount(index, minlength=len(names)) / len(index)
            selected = train_score[np.arange(len(index)), index, j]
            unseen = np.einsum("acb,c->ab", test, mix)
            row = dict(
                blocks=n,
                selector=label,
                select_mean=selected.mean(),
                optimism=selected.mean() - unseen[:, j].mean(),
            )
            for col, key in enumerate(criteria):
                row[key] = unseen[:, col].mean()
                row[key + "_lo"], row[key + "_hi"] = ci(w @ unseen[:, col])
            table.append(row)
            counts.append(
                dict(blocks=n, selector=label, **dict(zip(names, mix, strict=True)))
            )
    write_csv(OUT / "menu_resampling.csv", table)
    write_csv(OUT / "menu_choices.csv", counts)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["freeze", "play", "results"])
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--seeds", type=int, choices=[32, 64], default=64)
    args = parser.parse_args()
    if args.phase == "freeze":
        spec, _ = plan(args.seeds)
        if not LOCK.exists():
            LOCK.write_text(json.dumps(spec, indent=2) + "\n")
        assert json.loads(LOCK.read_text()) == spec
        return
    spec = json.loads(LOCK.read_text())
    check, styles = plan(spec["seeds"])
    assert spec == check
    if args.phase == "play":
        run(
            "alternatives",
            4001,
            spec["seeds"],
            [tuple(p) for p in spec["pairs"]],
            "player_a",
            styles,
            args.workers,
        )
    else:
        compare(load_scores(spec), spec["candidates"])


if __name__ == "__main__":
    main()
