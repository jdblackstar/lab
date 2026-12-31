"""How much of the observed score did a table of menu indices reproduce?"""

from collections import Counter
import json

import numpy as np

from common import (
    OUT,
    RNG,
    block_test,
    block_weights,
    ci,
    csv_rows,
    write_csv,
    write_json,
)
from localfit import DIRECT, PAIRS, SCRIPT, games
from menu_matches import PAIRS as TABLE_PAIRS, key, plan
from menu_policy import tables
from menu_stalls import FILE as FAILURES, ledger
from panels import panel


def metrics(rows, field):
    return np.array([float(r[field]) for r in rows.flat]).reshape(rows.shape)


def classify(lo, hi, diff):
    if not np.isfinite(lo):
        return "inconclusive"
    if lo > -0.1 and hi < 0.1:
        return "agreement"
    return "gap" if abs(diff) >= 0.1 and lo * hi > 0 else "inconclusive"


def compare(a, b, ca, cb, alpha, w, *, unresolved=None):
    """Games indexed by deal x role x draw. The original has one draw."""
    assert a.shape[:2] == b.shape[:2] and a.shape == ca.shape and b.shape == cb.shape
    assert a.shape[1:] == (4, 1)
    n = len(a)
    delta = a.mean(-1) - b.mean(-1)
    d = delta.mean(1)
    m, low, high, p = block_test(d, alpha=alpha)
    limits = ci(w @ d) if np.ptp(d) else ("", "")
    deletions = (d.sum() - d) / (n - 1)
    if unresolved is None:
        unresolved = np.zeros_like(b, dtype=bool)
    assert unresolved.shape == b.shape
    unknown = np.logical_or(cb, unresolved)
    joint = (1 - ca) * (1 - unknown)
    contrasts = delta[:, 2:].mean(1) - delta[:, :2].mean(1)
    cci = ci(w @ contrasts) if np.ptp(contrasts) else ("", "")
    stats = dict(
        deals=n,
        real_games=a.size,
        control_games=b.size - int(unresolved.sum()),
        unresolved=int(unresolved.sum()),
        real_stops=int(ca.sum()),
        control_stops=int(cb.sum()),
        real=a.mean(),
        control=b.mean(),
        difference=m,
        real_white=a[:, :2].mean(),
        control_white=b[:, :2].mean(),
        real_red=a[:, 2:].mean(),
        control_red=b[:, 2:].mean(),
        gap_white=delta[:, :2].mean(),
        gap_red=delta[:, 2:].mean(),
        red_minus_white=contrasts.mean(),
        color_low=cci[0],
        color_high=cci[1],
        alpha=alpha,
        t_low=low if np.isfinite(low) else "",
        t_high=high if np.isfinite(high) else "",
        p=p if np.isfinite(low) else "",
        decision=classify(low, high, m),
        bootstrap_low=limits[0],
        bootstrap_high=limits[1],
        omit_low=deletions.min(),
        omit_high=deletions.max(),
        worst=(a * (1 - ca)).mean() - (b * (1 - unknown) + unknown).mean(),
        best=(a * (1 - ca) + ca).mean() - (b * (1 - unknown)).mean(),
        both_finished=int(joint.sum()),
        difference_both_finished=((a - b) * joint).sum() / joint.sum()
        if joint.sum()
        else "",
    )
    return stats, deletions


def scenarios(b):
    """Only for analysis. Never put a constructed result into the observations."""
    missing = np.isnan(b)
    if missing.any():
        yield "control_loss", np.where(missing, 0, b), missing
        yield "control_win", np.where(missing, 1, b), missing
    else:
        yield "complete", b, missing


def cross_fitted(x):
    """One virtual draw. Never transfer a game to its own engine seed."""
    n, e, k, d = x.shape
    assert n > 1 and k == 4
    y = x.sum((2, 3))
    return (y.sum(0) - y + 0.5) / ((n - 1) * k * d + 1)


def probabilities(real, table, star):
    """Descriptive cross-validation. Both sources omit the scoring shuffle."""
    p = cross_fitted(table)
    assert star.shape == p.shape[1:]
    results = []
    for target, y in (("real", real), ("table", table)):
        for method, q in (
            ("table", p),
            ("star", np.broadcast_to(star, p.shape)),
            ("coin", np.full_like(p, 0.5)),
        ):
            q = q[:, :, None, None]
            sq = (y - q) ** 2
            ll = -y * np.log(q) - (1 - y) * np.log1p(-q)
            for name, ids in (
                ("all", slice(None)),
                *(("-".join(k), j) for j, k in enumerate(PAIRS)),
            ):
                results.append(
                    dict(
                        target=target,
                        forecast=method,
                        edge=name,
                        brier=sq[:, ids].mean(),
                        log_loss=ll[:, ids].mean(),
                    )
                )
    return results


def paired_gain(real, table, star):
    """Delete one deal across all edges and redo the remaining cross-fit."""
    from scipy.stats import t

    def score(x, z):
        p = cross_fitted(z)[:, :, None, None]
        q = star[None, :, None, None]
        return np.array(
            [
                np.mean((x - q) ** 2 - (x - p) ** 2),
                np.mean((x - 0.5) ** 2 - (x - p) ** 2),
                np.mean((z - 0.5) ** 2 - (z - p) ** 2),
            ]
        )

    n = len(real)
    gain = score(real, table)
    omit = np.stack(
        [score(np.delete(real, i, 0), np.delete(table, i, 0)) for i in range(n)]
    )
    radius = omit.std(0, ddof=1) * (n - 1) / np.sqrt(n) * t.ppf(0.975, n - 1)
    return {
        name: dict(gain=v, low=v - r, high=v + r, min_omit=min(u), max_omit=max(u))
        for name, v, r, u in zip(
            ("real_over_star", "real_over_half", "table_over_half"),
            gain,
            radius,
            omit.T,
            strict=True,
        )
    }


def with_cap_scores(control, failures, start):
    """Separate sensitivity. Only a verified earlier cap has an operational result."""
    known = {key(r): r["stop"] for r in failures if r["stop"]}
    x = control.copy()
    for s, e, r, d in np.argwhere(np.isnan(x)):
        side = known.get((*PAIRS[e], s + start, r, d))
        if side:
            assert side in ("a", "b")
            x[s, e, r, d] = int(side == "b")
    return x


def direct_metrics(real, control, star, start, filename):
    clean = np.isfinite(control).all(axis=(1, 2, 3))
    real, control = real[clean], control[clean]
    write_csv(OUT / filename, probabilities(real, control, star))
    m = real.mean((0, 2, 3))
    est = control.mean((0, 2, 3))
    return dict(
        complete_seeds=int(clean.sum()),
        omitted_seeds=(np.flatnonzero(~clean) + start).tolist(),
        descriptive_gains=paired_gain(real, control, star),
        mean_abs_error=abs(m - est).mean(),
        same_sign=np.sum(np.sign(m - 0.5) == np.sign(est - 0.5)),
        largest_abs_error=abs(m - est).max(),
        gaps_at_least_ten=np.sum(abs(m - est) >= 0.1),
    )


def main():
    frequencies = tables()
    rows = ledger()
    lookup = {key(r): r for r in rows}
    assert tuple(PAIRS) == TABLE_PAIRS
    estimates, loo, restricted = [], [], []
    scalars = json.loads((OUT / "local_forecasts.json").read_text())
    assert scalars["direct_order"] == [list(p) for p in PAIRS]
    star = np.asarray(scalars["probabilities"]["star"])
    assert star.shape == (6, 4) and (star == star[:, :1]).all()

    def group(pairs, start, actual, draws, kind):
        n, e, k = actual.shape
        assert k == 4 and len(pairs) == e
        matches = np.array(
            [
                lookup.pop((a, b, s, r, d), None)
                for s in range(start, start + n)
                for a, b in pairs
                for r in range(4)
                for d in range(draws)
            ]
        ).reshape(n, e, k, draws)
        real = metrics(actual, "score")[..., None]
        caps = metrics(actual, "forfeit")[..., None]
        control = np.array(
            [float(r["score"]) if r is not None else np.nan for r in matches.flat]
        ).reshape(matches.shape)
        stops = np.array([bool(r and r["stop"]) for r in matches.flat]).reshape(
            matches.shape
        )
        w = block_weights(n, 50000, RNG + start)
        for j, (a, b) in enumerate(pairs):
            header = dict(group=kind, left=a, right=b)
            for label, values, missing in scenarios(control[:, j]):
                stats, drops = compare(
                    real[:, j],
                    values,
                    caps[:, j],
                    stops[:, j],
                    0.05 / e,
                    w,
                    unresolved=missing,
                )
                if kind == "priority" or missing.any():
                    stats.update(decision="descriptive", p="")
                estimates.append(dict(**header, scenario=label, **stats))
                loo.extend(
                    dict(**header, scenario=label, omitted=start + i, difference=value)
                    for i, value in enumerate(drops)
                )
            clean = np.isfinite(control[:, j]).all(axis=(1, 2))
            if not clean.all():
                stats, _ = compare(
                    real[clean, j],
                    control[clean, j],
                    caps[clean, j],
                    stops[clean, j],
                    0.05 / e,
                    block_weights(int(clean.sum()), 50000, RNG + start),
                )
                stats.update(decision="descriptive", p="")
                omitted = " ".join(str(i + start) for i in np.flatnonzero(~clean))
                restricted.append(dict(**header, omitted=omitted, **stats))
        if kind == "pairs":
            scores = direct_metrics(real, control, star[:, 0], start, "menu_brier.csv")
            if scores["omitted_seeds"] and FAILURES.is_file():
                adjusted = with_cap_scores(control, csv_rows(FAILURES), start)
                if np.isfinite(adjusted).sum() > np.isfinite(control).sum():
                    scores["operational_sensitivity"] = direct_metrics(
                        real, adjusted, star[:, 0], start, "menu_operational.csv"
                    )
            return scores

    original = panel("formatB", 8101, 128, [("Q4", SCRIPT)], keep=True)
    group([("Q4", SCRIPT)], 8101, original, 4, "script")
    group([("Priority", SCRIPT)], 8101, original, 1, "priority")
    direct = group(PAIRS, 6001, games(DIRECT, keep=True), 4, "pairs")
    assert not lookup
    if restricted:
        write_csv(OUT / "menu_complete_deals.csv", restricted)
    totals = Counter()
    for r in rows:
        for who, side in ((r["left"], "a"), (r["right"], "b")):
            if who not in frequencies:
                continue
            totals[who, "calls"] += int(r[side + "_calls"])
            totals[who, "fallbacks"] += int(r[side + "_fallback"])
            totals[who, "stops"] += int(r["stop"] == side)
    write_json(
        OUT / "menu_controls.json",
        dict(
            direct=direct,
            games=len(rows),
            scheduled=len(plan()),
            unresolved=len(plan()) - len(rows),
            actions=sum(int(r["decisions"]) for r in rows),
            tables={
                a: dict(
                    lists=len(f),
                    training_calls=sum(sum(x.values()) for x in f.values()),
                    **{k: totals[a, k] for k in ("calls", "fallbacks", "stops")},
                )
                for a, f in frequencies.items()
            },
        ),
    )
    write_csv(OUT / "menu_comparisons.csv", estimates)
    write_csv(OUT / "menu_loo.csv", loo)


if __name__ == "__main__":
    main()
