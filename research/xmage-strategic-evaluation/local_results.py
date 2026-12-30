"""Blind evaluation of the local-model forecasts, with operational sensitivities."""

from __future__ import annotations

from itertools import combinations, product
import json

import numpy as np
from scipy.special import expit

from common import (
    DATA,
    OUT,
    ROLES,
    RNG,
    block_weights,
    ci,
    csv_rows,
    holm,
    losses,
    skill,
    write_csv,
    write_json,
)
from evaluate import comparison, evaluate, summary
from localfit import (
    CAL,
    DIRECT,
    NAMES,
    PAIRS,
    INDEX,
    SCRIPT,
    calibration,
    draws,
    fit,
    games,
)
from local_models import PLANS
from panels import blocks, field
from payoffs import graph, matrix
from transfer import paired_resample, transfer_rows

PILOTS = [k for k in PLANS if k.startswith(("smoke", "label", "commit"))]


def phase_stats(phases, tag):
    """Use one row per actual seat. Role is always the actor's own role."""
    totals = []
    strata = []
    for key in phases:
        data = games([key], keep=True)[:, 0]
        for side in ["a", "b"]:
            if side == "b" and not PLANS[key][1]:
                continue
            actor, other = ("left", "right") if side == "a" else ("right", "left")
            actual = field(data, "score")
            scored = actual if side == "a" else 1 - actual
            unresolved = field(data, "forfeit").astype(bool)
            attempts = field(data, side + "_attempts")
            if len(scored) > 1:
                weights = block_weights(
                    len(scored), 50000, RNG + (31 if key in CAL else 32)
                )
                bounds = ci(weights @ np.column_stack([scored, scored.mean(-1)]))

            def row(values):
                return np.nan if len(values) == 0 else values.mean()

            for role in [None, 0, 1, 2, 3]:
                subset = np.ones_like(scored, bool)
                if role is not None:
                    subset[:, :] = False
                    subset[:, role if side == "a" else 3 - role] = True
                mask = subset & ~unresolved
                s = scored[subset]
                f = unresolved[subset]
                info = dict(
                    phase=key,
                    side=side,
                    agent=data[0, 0][actor],
                    opponent=data[0, 0][other],
                    role=ROLES[role] if role is not None else "balanced",
                    games=len(s),
                    score=s.mean(),
                    wins=(s == 1).sum(),
                    losses=(s == 0).sum(),
                    draws=(s == 0.5).sum(),
                    by_forfeit=((s == 1) & f).sum(),
                    forfeited=((s == 0) & f).sum(),
                    audited=(~f).sum(),
                    finished_only=row(scored[mask]),
                    if_all_loss=s[~f].sum() / len(s),
                    if_all_win=(s[~f].sum() + f.sum()) / len(s),
                    turns=field(data, "turn")[subset].mean(),
                    calls=attempts[subset].sum(),
                )
                for k in (
                    "invalid",
                    "fallback",
                    "zero",
                    "attack",
                    "attack_all",
                    "cast",
                    "land",
                    "block",
                    "pass",
                    "undo",
                    "undo_offered",
                    "would_force",
                    "cancel",
                    "cast_cancel",
                    "target_menus",
                    "menu_cancel",
                    "both_players",
                    "self",
                    "other",
                    "mulligans",
                    "putback",
                    "input",
                    "output",
                    "unsent",
                    "develop_offered",
                    "develop_pass",
                    "unique",
                ):
                    info[k] = field(data, side + "_" + k)[subset].sum()
                info["to_zero"] = (field(data, side + "_mulligans")[subset] == 7).sum()
                streak = field(data, side + "_longest_repeat")[subset]
                info.update(
                    longest_repeat=int(streak.max()),
                    at_least_5=int((streak >= 5).sum()),
                    at_least_20=int((streak >= 20).sum()),
                    forfeited_with_5=int(((streak >= 5) & (s == 0) & f).sum()),
                    pair_call_share=(
                        2 * info["cast_cancel"] / info["calls"] if info["calls"] else ""
                    ),
                )
                info["always_forced"] = (
                    info["would_force"] + int(info["agent"] == "Q1K") * len(s)
                    if not key.startswith(("smoke", "label"))
                    else 0
                )
                if len(scored) > 1:
                    r = 4 if role is None else role if side == "a" else 3 - role
                    info["boot_low"], info["boot_high"] = bounds[:, r]
                (totals if role is None else strata).append(info)
    write_csv(OUT / (tag + "_summary.csv"), totals)
    write_csv(OUT / (tag + "_roles.csv"), strata)
    return totals


def censoring(c, d, rows, indices=INDEX):
    def bounds(data):
        y = field(data, "score")
        gone = field(data, "forfeit").astype(bool)
        low = (y * (1 - gone)).mean((0, 2))
        high = low + gone.mean((0, 2))
        # Retain the complete-case denominator to refit the smoothed predictor.
        valid = (~gone).sum((0, 2))
        mean = np.divide(
            (y * (1 - gone)).sum((0, 2)),
            valid,
            out=np.full(len(valid), np.nan),
            where=valid != 0,
        )
        return low, high, mean, valid

    a, b, ca, n = bounds(c)
    x, z, da, _ = bounds(d)
    i, j = indices
    observed = skill(ca, n)
    p = expit(observed[i] - observed[j])
    high_pred = expit(skill(b[i], 4 * len(c)) - skill(a[j], 4 * len(c)))
    low_pred = expit(skill(a[i], 4 * len(c)) - skill(b[j], 4 * len(c)))
    for e, row in enumerate(rows):
        row.update(
            finished_score=da[e],
            finished_prediction=p[e],
            finished_error=da[e] - p[e],
            adverse_low=x[e] - high_pred[e],
            adverse_high=z[e] - low_pred[e],
        )


def opening(y, test):
    a, b = NAMES.index("Q1K"), NAMES.index("Q1")
    i, j = DIRECT.index("direct41"), DIRECT.index("direct4k")
    raw = [y[:, a] - y[:, b], test[:, i] - test[:, j]]
    rows = []
    for label, x in zip(
        ["K_minus_Q1_vs_script", "Q4_vs_Q1_minus_Q4_vs_K"], raw, strict=True
    ):
        w = block_weights(len(x), 50000, RNG + 50 + len(rows))
        d = x.mean(-1)
        result = summary(d)
        rows.append(
            dict(
                contrast=label,
                **result,
                boot_lo=ci(w @ d)[0],
                boot_hi=ci(w @ d)[1],
                **dict(zip(ROLES, x.mean(0), strict=True)),
            )
        )
    for r, p in zip(rows, holm([v["p"] for v in rows]), strict=True):
        r["holm"] = p
    write_csv(OUT / "opening.csv", rows)


def leave_out(anchors, test):
    from common import csv_rows

    calibration_loo = csv_rows(OUT / "local_forecasts_loo.csv")
    q = fit(anchors.mean(0), np.full(4, 0.5), len(anchors))["star"][:, 0]
    d = [x.mean(-1) for x in test]
    out = []
    for ix, r in enumerate(calibration_loo):
        out.append(
            dict(
                panel="calibration",
                omitted=int(r["omitted"]),
                **{k: d[j].mean() - float(r[k]) for j, k in enumerate(DIRECT)},
            )
        )
    errors = [(z.sum() - z) / (len(z) - 1) - p for z, p in zip(d, q, strict=True)]
    for ix in range(max(map(len, d))):
        out.append(
            dict(
                panel="test",
                omitted=6001 + ix,
                **{
                    k: z[ix] if ix < len(z) else ""
                    for k, z in zip(DIRECT, errors, strict=True)
                },
            )
        )
    write_csv(OUT / "local_loo.csv", out)


def interrupted_sensitivity(a, m):
    """Refit only on calibration data. Keep the Q1 choice evaluation half separate."""
    cells = []
    for k in CAL:
        path = DATA / f"{k}_interrupted.csv"
        if path.exists():
            for r in csv_rows(path):
                cells.append((int(r["seed"]) - 5001, CAL.index(k), int(r["role"])))
    if not cells:
        return []
    assert len(set(cells)) == len(cells) <= 8
    result = []

    def row(label, data, omit=()):
        use = ~np.isin(np.arange(len(data)), omit)
        y = data[use & (np.arange(len(data)) >= 32)]
        q1, q1k = [y[:, NAMES.index(name)].mean() for name in ("Q1", "Q1K")]
        p = fit(data[use].mean(0), m[use].mean(0), int(use.sum()), all_models=False)
        result.append(
            dict(
                case=label,
                blocks=use.sum(),
                heldout=len(y),
                Q1=q1,
                Q1K=q1k,
                gain=q1k - q1,
                **{k: p["star"][i, 0] for i, k in enumerate(DIRECT)},
                **{k + "_role": p["role_star"][i].mean() for i, k in enumerate(DIRECT)},
            )
        )

    row("retained", a)
    for x in product(range(2), repeat=len(cells)):
        scenario = a.copy()
        for cell, score in zip(cells, x, strict=True):
            scenario[cell] = score
        row(
            " ".join(
                f"{NAMES[i]}-{s + 5001}={v}"
                for (s, i, _), v in zip(cells, x, strict=True)
            ),
            scenario,
        )
    seeds = sorted({s for s, _, _ in cells})
    for s in seeds:
        row(f"omit-{s + 5001}", a, [s])
    if len(seeds) > 1:
        row("omit-all", a, seeds)
    return result


def rankings(anchor, direct, bc, bd):
    """Population rankings with separate resampling of the two panels."""
    d = matrix(direct.mean(0), PAIRS, NAMES).mean(-1)
    boot = matrix(bd[..., None].repeat(4, -1), PAIRS, NAMES)[..., 0]
    # Every non-script player faces all other actors and the script equally.
    all_members = (*NAMES, SCRIPT)
    head = np.r_[(d.sum(1) - 0.5) / (len(NAMES) - 1), 1 - anchor.mean()]
    fixed = anchor.mean((0, 2))
    mixed = np.r_[(d.sum(1) - 0.5 + fixed) / len(NAMES), 1 - anchor.mean()]
    bm = np.column_stack(((boot.sum(2) - 0.5 + bc) / len(NAMES), 1 - bc.mean(1)))
    lo, hi = ci(bm)
    rows = []
    for k, name in enumerate(all_members):
        rows.append(
            dict(
                name=name,
                script=fixed[k] if name != SCRIPT else 0.5,
                vs_other_models=head[k],
                uniform_others=mixed[k],
                lo=lo[k],
                hi=hi[k],
            )
        )
    write_csv(OUT / "local_rankings.csv", rows)


def common_rivals(anchor, raw):
    """Exploratory cost of following the script order against a common rival."""
    from common import block_test
    from rematch import lower

    order = sorted(NAMES, key=lambda k: -anchor[:, NAMES.index(k)].mean())
    n = min(map(len, raw))
    seat, score, low, high = {}, {}, {}, {}
    for (a, b), sample in zip(PAIRS, raw, strict=True):
        y = field(sample[:n], "score")[:, 0]
        done = field(sample[:n], "audit")[:, 0]
        for pair, side, x in (((a, b), "A", y), ((b, a), "B", 1 - y)):
            seat[pair] = side
            score[pair] = x.mean(-1)
            low[pair] = (x * done).mean()
            high[pair] = low[pair] + 1 - done.mean()
    keys, changes = [], []
    for i, j in combinations(order, 2):
        for k in order:
            if k in (i, j):
                continue
            left, right = (i, k), (j, k)
            keys.append(
                dict(
                    preferred=i,
                    other=j,
                    rival=k,
                    blocks=n,
                    seats=seat[left] + seat[right],
                    cap_lo=low[left] - high[right],
                    cap_hi=high[left] - low[right],
                )
            )
            changes.append(score[left] - score[right])
    # Only the seed means are independent. Cover all candidate choices and
    # both common opponents, so any fixed mixture is covered by interpolation.
    g = np.column_stack(changes)
    alpha = 0.05 / len(keys)
    mean, lo, hi, _ = block_test(g, alpha=alpha)
    bound_lo = 2 * lower((1 + g) / 2, alpha / 2) - 1
    bound_hi = 1 - 2 * lower((1 - g) / 2, alpha / 2)
    omitted = (g.sum(0) - g) / (n - 1)
    return [
        dict(
            **entry,
            gap=mean[e],
            t_lo=lo[e],
            t_hi=hi[e],
            bounded_lo=bound_lo[e],
            bounded_hi=bound_hi[e],
            omit_lo=omitted[:, e].min(),
            omit_hi=omitted[:, e].max(),
        )
        for e, entry in enumerate(keys)
    ]


def restricted(y, f, p, trial, refits):
    """Post hoc change to the roster, preserving all scores and frozen forecasts."""
    rosters = {
        "all": set(NAMES),
        "without_Q1": set(NAMES) - {"Q1"},
        "without_Phi": set(NAMES) - {"Phi"},
        "Q4_Q1K": {"Q4", "Q1K"},
    }
    rows = []
    for group, roster in rosters.items():
        keep = [j for j, pair in enumerate(PAIRS) if set(pair) <= roster]
        obs, cap = y[:, keep], f[:, keep].astype(bool)
        for name in ("star", "role_star", "common_star", "mirror"):
            q = p[name][keep]
            score = losses(obs, q)[0]
            best = np.minimum(q, 1 - q) ** 2
            worst = np.maximum(q, 1 - q) ** 2
            gap = []
            for pred in (q, refits[name][:, keep]):
                brier = losses(trial[:, keep], pred)[0]
                gap.extend(ci(0.25 - brier.mean((1, 2))))
            rows.append(
                dict(
                    roster=group,
                    forecast=name,
                    edges=len(keep),
                    blocks=len(obs),
                    games=obs.size,
                    stops=int(cap.sum()),
                    brier=score.mean(),
                    gain=0.25 - score.mean(),
                    fixed_low=gap[0],
                    fixed_high=gap[1],
                    joint_low=gap[2],
                    joint_high=gap[3],
                    finished=score[~cap].mean(),
                    cap_best=np.where(cap, best, score).mean(),
                    cap_worst=np.where(cap, worst, score).mean(),
                    # Empirical lower limit on loss using one constant per matchup.
                    hindsight=np.mean(obs.mean((0, 2)) * (1 - obs.mean((0, 2)))),
                )
            )
    return rows


def main():
    phase_stats(PILOTS, "pilots")
    phase_stats(CAL + DIRECT, "local")
    a, m = calibration()
    retries = interrupted_sensitivity(a, m)
    if retries:
        write_csv(OUT / "local_retry_sensitivity.csv", retries)
    raw = [games([key], keep=True) for key in DIRECT]
    scores = [field(r, "score")[:, 0] for r in raw]
    n = min(map(len, scores))
    y = np.stack([z[:n] for z in scores], axis=1)
    saved = json.loads((OUT / "local_forecasts.json").read_text())
    assert [list(k) for k in PAIRS] == saved["direct_order"]
    assert saved["agent_order"] == NAMES and saved["roles"] == list(ROLES)
    p = {k: np.array(v) for k, v in saved["probabilities"].items()}
    for k, v in fit(a.mean(0), m.mean(0), len(a)).items():
        np.testing.assert_allclose(p[k], v, rtol=0, atol=1e-12)
    evaluate("local", y, PAIRS, p)
    evaluate(
        "primary", scores[0][:, None, :], PAIRS[:1], {k: v[:1] for k, v in p.items()}
    )
    dist = draws(a, m)
    w = block_weights(len(y), 50000, RNG + 32)
    direct = blocks(w, y)
    stops = np.concatenate([field(r, "forfeit")[:n] for r in raw], axis=1)
    write_csv(OUT / "local_rosters.csv", restricted(y, stops, p, direct, dist))
    observed = direct.mean(-1)
    c = games(CAL, keep=True)
    tr = []
    for size in sorted(set(map(len, scores)), reverse=True):
        ids = [e for e, z in enumerate(scores) if len(z) == size]
        pairs = [PAIRS[e] for e in ids]
        arms = np.concatenate([raw[e] for e in ids], axis=1)
        t = field(arms, "score").mean(-1)
        wt = w if size == n else block_weights(size, 50000, RNG + 32)
        rows = transfer_rows(
            pairs, a.mean(-1), t, INDEX[:, ids], wt @ t, dist["star"][:, ids, 0]
        )
        censoring(c, arms, rows, INDEX[:, ids])
        for row in rows:
            row["test_blocks"] = size
        tr.extend(rows)
    assert [(r["first"], r["second"]) for r in tr] == PAIRS
    for row, adj in zip(
        tr, holm([r["p"] if r["valid"] else 1 for r in tr]), strict=True
    ):
        row["holm"] = adj if row["valid"] else ""
    write_csv(OUT / "local_transfer.csv", tr)
    opening(a, y)
    leave_out(a, scores)
    rankings(a, y, block_weights(len(a), 50000, RNG + 31) @ a.mean(-1), observed)
    write_csv(OUT / "local_common_rivals.csv", common_rivals(a, raw))
    # t/Bonferroni directions are marginal, each edge uses only its own blocks.
    # Do not pair these different seed panels for contrasts or bootstraps.
    combined = scores + list(np.moveaxis(a, 1, 0))
    edges = PAIRS + [(n, SCRIPT) for n in NAMES]
    first = [0, len(PAIRS) + NAMES.index("Q4"), len(PAIRS) + NAMES.index("Q1")]
    triangle = graph(
        "local_triangle",
        [combined[e] for e in first],
        [edges[e] for e in first],
        ["Q4", "Q1", SCRIPT],
        strata=False,
    )
    full = graph("local", combined, edges, [*NAMES, SCRIPT])
    write_json(
        OUT / "local.json",
        dict(
            common_blocks=n,
            triangle=triangle,
            graph=full,
            conditional=summary(comparison(y, p["star"], p["role_star"])),
            joint=paired_resample(direct, dist["star"], dist["role_star"]),
        ),
    )


if __name__ == "__main__":
    main()
