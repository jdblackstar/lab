"""Analyze the target-only search path without reselecting a checkpoint."""

from __future__ import annotations

import json
import sys

import numpy as np

from common import (
    DATA,
    ENV,
    OUT,
    RNG,
    ROLES,
    block_test,
    block_weights,
    ci,
    csv_rows,
    holm,
    skill,
    write_csv,
    write_json,
)
from historical import block_swap
from panels import blocks, panel
from payoffs import graph, positive

sys.path.insert(0, str(ENV))
from optimize import FROZEN, SEARCH, optimize, validation  # noqa: E402
from policies import SCRIPT, REFERENCES  # noqa: E402


def path_stability(result):
    # Stop at first deviation. Later counterfactual candidates were never played.
    train = {}
    for i in range(1, len(SEARCH) + 1):
        for r in csv_rows(DATA / f"search{i}.csv"):
            if r["left"] not in train:
                train[r["left"]] = np.zeros(32)
            train[r["left"]][int(r["seed"]) - 3001] += float(r["score"]) / 4
    out = []
    for i in range(32):
        found = "unchanged"
        choice = result["timeline"][-1]["selected"]
        for stage in result["timeline"][1:]:
            scores = {k: np.delete(train[k], i).mean() for k in stage["options"]}
            winner = max(scores, key=scores.__getitem__)
            if winner != stage["selected"]:
                found, choice = stage["field"], winner
                break
        out.append(dict(seed=i + 3001, first_changed=found, winner_at_that_step=choice))
    write_csv(OUT / "search_loo.csv", out)
    return sum(r["first_changed"] == "unchanged" for r in out)


def contrast(target, reference, w):
    """Two positive improvements would be generalization, not active harm."""
    d = np.column_stack([target, reference, target - reference])
    mean, _, _, p = block_test(d)
    gain = np.column_stack([target, -reference])
    _, lower, oned = positive(gain)
    # Discreteness sensitivity. Unit = seed, not individual role.
    signs = []
    for k in range(3):
        units = d[:, k] * 32
        np.testing.assert_allclose(units, np.rint(units), atol=1e-12)
        signs.append(block_swap(np.rint(units)))
    return dict(
        changes=mean,
        interval=ci(w @ d),
        two_sided=p,
        sign_flip_two_sided=signs,
        gain_lower=[v if np.isfinite(v) else None for v in lower],
        gain_p=oned,
        intersection_union=oned.max(),
        magnitude=bool(mean[0] >= 0.05 and mean[1] <= -0.05),
    )


def change_fit(means, n, *, conditional):
    """Same logit improvement over baseline on the script and on each peer."""
    from scipy.special import expit

    # [..., start and final, script and four peers, roles]
    x = means if conditional else means.mean(-1, keepdims=True)
    z = skill(x, n if conditional else 4 * n)
    shift = z[..., 1, :1, :] - z[..., 0, :1, :]
    implied = expit(z[..., 0, 1:, :] + shift).mean(-1)
    observed = x[..., 1, 1:, :].mean(-1)
    return implied, observed - implied


def scale_check(raw, w):
    n = len(raw)
    rows = []
    boot = blocks(w, raw)
    omitted = (raw.sum(0) - raw) / (n - 1)

    def include_average(values):
        return np.concatenate([values, values.mean(-1, keepdims=True)], axis=-1)

    for cond in (False, True):
        p, error = change_fit(raw.mean(0), n, conditional=cond)
        _, draws = change_fit(boot, n, conditional=cond)
        _, loo = change_fit(omitted, n - 1, conditional=cond)
        lower, upper = ci(include_average(draws))
        loo = include_average(loo)
        for i, name in enumerate([*REFERENCES, "mean"]):
            rows.append(
                dict(
                    method="by_role" if cond else "balanced",
                    opponent=name,
                    implied=include_average(p)[i],
                    observed=include_average(p + error)[i],
                    error=include_average(error)[i],
                    error_low=lower[i],
                    error_high=upper[i],
                    omit_low=loo[:, i].min(),
                    omit_high=loo[:, i].max(),
                )
            )
    write_csv(OUT / "checkpoint_shift.csv", rows)


def deck_changes(codes, base, weights):
    """Compare each actual edit, then the end point, on both decks separately."""
    rows = []
    changes = [(i - 1, i) for i in range(1, len(codes)) if codes[i - 1] != codes[i]]
    if len(changes) > 1:
        changes.append((0, len(codes) - 1))
    for i, j in changes:
        delta = base[:, j] - base[:, i]
        for label, d in [("script", delta[:, 0]), ("reference", delta[:, 1:].mean(1))]:
            white, red = d.reshape(len(d), 2, 2).mean(-1).T
            for condition, x in (
                ("White", white),
                ("Red", red),
                ("Red minus White", red - white),
            ):
                low, high = ci(weights @ x) if np.ptp(x) > 0 else ("", "")
                rows.append(
                    dict(
                        before=codes[i],
                        after=codes[j],
                        population=label,
                        condition=condition,
                        gain=x.mean(),
                        low=low,
                        high=high,
                    )
                )
    if rows:
        write_csv(OUT / "checkpoint_decks.csv", rows)


def analyze(result, games, pairs, alias):
    stages = result["timeline"]
    codes = [s["selected"] for s in stages]
    ids = list(dict.fromkeys(codes))
    refs = [SCRIPT, *REFERENCES]
    base = np.array(
        [[games[:, pairs.index((alias[k], q))] for q in refs] for k in codes]
    ).transpose(2, 0, 1, 3)
    scored = base.mean(-1)
    target = scored[:, :, 0]
    reference = scored[:, :, 1:].mean(2)
    w = block_weights(len(games), 50000, RNG + 211)
    scale_check(base[:, [0, -1]], w)
    deck_changes(codes, base, w)
    trajectory = []
    distance = []
    intervals = []
    for i, (name, stage) in enumerate(zip(codes, stages, strict=True)):
        row = dict(
            step=i,
            field=stage["field"],
            policy=name,
            changed=int(i > 0 and name != codes[i - 1]),
            training=stage["options"][name],
        )
        measures = {
            "target": target[:, i],
            "reference": reference[:, i],
            "target_minus_reference": target[:, i] - reference[:, i],
            "gain_target": target[:, i] - target[:, 0],
            "gain_reference": reference[:, i] - reference[:, 0],
            "gain_gap": target[:, i] - target[:, 0] - reference[:, i] + reference[:, 0],
        }
        for k, x in measures.items():
            value = x.mean()
            lo, hi = ci(w @ x)
            row[k] = value
            row[k + "_lo"] = lo
            row[k + "_hi"] = hi
        trajectory.append(row)
        for j, opp in enumerate(refs):
            current = scored[:, i, j]
            delta = current - scored[:, 0, j]
            lo, hi = ci(w @ current)
            low, high = ci(w @ delta)
            intervals.append(
                dict(
                    step=i,
                    policy=name,
                    opponent=opp,
                    score=current.mean(),
                    lo=lo,
                    hi=hi,
                    delta=delta.mean(),
                    low=low,
                    high=high,
                    **dict(zip(ROLES, base[:, i, j].mean(0), strict=True)),
                )
            )
        for j in range(i):
            same = name == codes[j]
            x = (
                np.full(len(games), 0.5)
                if same
                else games[:, pairs.index((alias[name], alias[codes[j]]))].mean(1)
            )
            lo, hi = ci(w @ x)
            distance.append(
                dict(
                    later=i,
                    earlier=j,
                    actor=name,
                    opponent=codes[j],
                    structural=int(same),
                    score=x.mean(),
                    lo=lo,
                    hi=hi,
                )
            )
    write_csv(OUT / "trajectory.csv", trajectory)
    write_csv(OUT / "checkpoint_references.csv", intervals)
    write_csv(OUT / "checkpoint_previous.csv", distance)
    before_after = scored[:, -1, :] - scored[:, 0, :]
    mean, lo, hi, p = block_test(before_after, alpha=0.05 / len(refs))
    rows = []
    for i, k in enumerate(refs):
        rows.append(
            dict(
                opponent=k,
                difference=mean[i],
                sim_lo=lo[i],
                sim_hi=hi[i],
                p=p[i],
                holm=holm(p)[i],
            )
        )
    write_csv(OUT / "checkpoint_changes.csv", rows)
    actual = contrast(
        target[:, -1] - target[:, 0], reference[:, -1] - reference[:, 0], w
    )
    omit = []
    values = np.column_stack(
        [target[:, -1] - target[:, 0], reference[:, -1] - reference[:, 0]]
    )
    for i, g in enumerate((values.sum(0) - values) / (len(values) - 1)):
        omit.append(
            dict(
                omitted=4001 + i,
                gain_target=g[0],
                gain_reference=g[1],
                gain_gap=g[0] - g[1],
            )
        )
    write_csv(OUT / "optimization_loo.csv", omit)
    prior = [(p, q) for i, p in enumerate(ids) for q in ids[:i]]
    if prior:
        sub = games[:, [pairs.index((alias[a], alias[b])) for a, b in prior]]
        g = graph("checkpoints", sub, prior, ids, strata=False)
    else:
        g = None
    return dict(
        checkpoint_codes=codes,
        aliases=alias,
        distinct=len(ids),
        edges=len(pairs),
        n_games=games.size,
        primary=actual,
        graph=g,
    )


def main():
    result = json.loads(FROZEN.read_text())
    assert result == optimize()
    pairs, _, aliases = validation(result)
    games = panel("optimization", 4001, 128, pairs)
    output = analyze(result, games, pairs, aliases)
    output["same_path_leave_one_out"] = path_stability(result)
    write_json(OUT / "optimization.json", output)


if __name__ == "__main__":
    main()
