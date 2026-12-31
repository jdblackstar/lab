"""Compare Raid and its menu imitation to the identical Q4 schedule. POSITIVE.md."""

from itertools import product

import numpy as np

from common import (
    DATA,
    OUT,
    RNG,
    block_test,
    block_weights,
    ci,
    csv_rows,
    write_csv,
    write_json,
)
from imitation import COPY, SCRIPT, TEACHER, TRAINING, counts, frequencies, key, read
from menu_agreement import scores
from menu_policy import tables
from menu_stalls import FILE as FAILURES, ledger


def panels(rows, original):
    """Axis 2 holds the original decision policy once and four control draws."""
    result = np.full((128, 4, 5), np.nan)
    cap = np.zeros_like(result, dtype=bool)
    seen = set()
    for r in rows:
        a, b, s, k, d = key(r)
        if b != SCRIPT or (original and a != "Q4"):
            continue
        assert a in (("Q4",) if original else (TEACHER, COPY))
        j = (s - 8101, k, 0 if a == TEACHER else d + 1)
        assert j not in seen and 0 <= j[0] < len(result)
        seen.add(j)
        if r["stop"]:
            assert r["stop"] == "a"
            cap[j] = True
            result[j] = 0
        elif "score" in r:
            result[j] = float(r["score"])
    if original:
        for r in csv_rows(DATA / "formatB.csv"):
            j = (int(r["seed"]) - 8101, int(r["role"]), 0)
            assert r["left"] == "Q4" and r["right"] == SCRIPT and j not in seen
            seen.add(j)
            result[j] = float(r["score"])
            cap[j] = bool(int(r["forfeit"]))
    assert seen == set(np.ndindex(result.shape))
    assert np.all(result[cap] == 0)
    return result, cap


def extremes(x, cap=None):
    """Endpoint assignments that minimize and maximize the original-minus-table gap."""
    unknown = np.isnan(x)
    if cap is not None:
        unknown = unknown | cap
    below = (np.arange(x.shape[2]) > 0).astype(float)
    return np.where(unknown, below, x), np.where(unknown, 1 - below, x)


def differences(x):
    return x[:, :, 0] - x[:, :, 1:].mean(2)


def classify(x):
    """Re-estimate the paired standard error at every missing-score corner."""
    n = len(x)
    clean = np.isfinite(x).all((1, 2))
    missing = np.isnan(x)
    k = int(missing.sum())
    base = dict(complete_seeds=int(clean.sum()), missing=k, decision="inconclusive")
    if k > 12 or clean.sum() < 120:
        return base
    candidates = np.broadcast_to(x, (2**k, *x.shape)).copy()
    if k:
        candidates[:, missing] = list(product((0, 1), repeat=k))
    d = (candidates[:, :, :, 0] - candidates[:, :, :, 1:].mean(-1)).mean(2)
    assert d.shape == (2**k, n)
    _, lo, hi, _ = block_test(d.T)
    if not np.isfinite(lo).all():
        return base
    low = float(lo.min())
    high = float(hi.max())
    base.update(assignments=len(d), min_low=low, max_high=high)
    if low > 0.1:
        base["decision"] = "large_drop"
    elif low > -0.1 and high < 0.1:
        base["decision"] = "agreement"
    return base


def summaries(a, b):
    ids = np.arange(len(a)) + 8101
    good_a = np.isfinite(a).all((1, 2))
    good_b = np.isfinite(b).all((1, 2))
    full = np.ones(len(a), dtype=bool)
    low_a, high_a = extremes(a)
    low_b, high_b = extremes(b)
    comparisons = []
    omissions = []
    for tag, x, y, keep, groups in (
        ("low", low_a, high_b, full, ("Raid", "difference")),
        ("high", high_a, low_b, full, ("Raid", "difference")),
        ("low", low_a, low_b, full, ("Q4",)),
        ("high", high_a, high_b, full, ("Q4",)),
        ("complete", a, b, good_a, ("Raid",)),
        ("complete", a, b, good_b, ("Q4",)),
        ("complete", a, b, good_a & good_b, ("difference",)),
    ):
        n = int(keep.sum())
        if n < 2:
            continue
        w = block_weights(n, 50000, RNG + 3560)
        for who in groups:
            first, second = x[keep, :, 0], x[keep, :, 1:].mean(-1)
            if who == "Q4":
                first, second = y[keep, :, 0], y[keep, :, 1:].mean(-1)
            elif who == "difference":
                # The first term is the teacher gap, the second the Q4 gap.
                first, second = differences(x[keep]), differences(y[keep])
            for deck, index in [
                ("both", slice(None)),
                ("white", slice(0, 2)),
                ("red", slice(2, 4)),
            ]:
                d = (first - second)[:, index].mean(1)
                m, lo, hi, _ = block_test(d)
                ok = np.isfinite(lo)
                interval = ci(w @ d) if ok else ("", "")
                drop = (d.sum() - d) / (n - 1)
                header = dict(group=who, scenario=tag, deck=deck)
                comparisons.append(
                    dict(
                        **header,
                        seeds=n,
                        first=first[:, index].mean(),
                        second=second[:, index].mean(),
                        gap=m,
                        t_low=lo if ok else "",
                        t_high=hi if ok else "",
                        boot_low=interval[0],
                        boot_high=interval[1],
                        omit_min=drop.min(),
                        omit_max=drop.max(),
                    )
                )
                omissions.extend(
                    dict(**header, omitted=s, gap=v)
                    for s, v in zip(ids[keep], drop, strict=True)
                )
    return comparisons, omissions


def coverage(x, stops):
    lo, hi = extremes(x, stops)
    return dict(
        total=x.size,
        policy_caps=int(stops[:, :, 0].sum()),
        imitation_caps=int(stops[:, :, 1:].sum()),
        missing=int(np.isnan(x).sum()),
        all_stop_bounds=[differences(lo).mean(), differences(hi).mean()],
    )


def common_menus(tests, training):
    """Descriptive agreement holding the distribution of menu types fixed."""
    output = []
    for group in ("all", "multiple_targets"):
        totals = {
            name: {
                k: sum(v.values())
                for k, v in table.items()
                if group == "all" or k[1].count("target") >= 2
            }
            for name, table in tests.items()
        }
        shared = sorted(set.intersection(*(set(d) for d in totals.values())))
        mass = {a: sum(t[k] for k in shared) for a, t in totals.items()}
        assert shared and all(mass.values())
        weights = np.mean(
            [[t[k] / mass[a] for k in shared] for a, t in totals.items()], axis=0
        )
        assert np.isclose(weights.sum(), 1)
        for a, t in totals.items():
            own = scores({k: tests[a][k] for k in t}, training[a], a, False)
            local = [scores({k: tests[a][k]}, training[a], a, False) for k in shared]
            entry = dict(
                group=group,
                actor=a,
                signatures=len(t),
                common=len(shared),
                calls=sum(t.values()),
                included=mass[a],
            )
            for metric in ("mode", "draw"):
                entry[metric] = own[metric]
                entry["common_" + metric] = np.dot(weights, [r[metric] for r in local])
            output.append(entry)
    return output


def main():
    fit, fit_stalls = read("raid_fit")
    training = counts(fit + fit_stalls)
    assert csv_rows(TRAINING) == [{k: str(v) for k, v in r.items()} for r in training]
    taught = frequencies(training)
    played, stalled = read("raid_test")
    bodies = played + stalled
    test = counts(bodies)
    measured = frequencies(test)
    raid, u = panels(bodies, False)
    q4, v = panels(ledger() + csv_rows(FAILURES), True)
    decision = classify(raid)
    strengths = scores(measured, taught, TEACHER, False)
    calls = sum(int(r["a_calls"]) for r in bodies if r["left"] == COPY)
    fallback = sum(int(r["a_fallback"]) for r in bodies if r["left"] == COPY)
    assert strengths["calls"] == sum(
        int(r["a_calls"]) for r in bodies if r["left"] == TEACHER
    )
    audit = dict(
        fit_games=len(fit),
        fit_stalls=len(fit_stalls),
        fit_calls=sum(r["count"] for r in training),
        fit_caps=sum(bool(r["stop"]) for r in fit + fit_stalls),
        fit_menus=len(taught),
        test_menus=len(measured),
        test_games=len(played),
        test_stalls=len(stalled),
        copy_calls=calls,
        copy_fallback=fallback,
        engine_actions=sum(int(r["decisions"]) for r in fit + played),
        agreement=strengths,
        raid=coverage(raid, u),
        q4=coverage(q4, v),
        decision=decision,
    )
    rows, omit = summaries(raid, q4)
    write_json(OUT / "raid_summary.json", audit)
    write_csv(OUT / "raid_comparisons.csv", rows)
    write_csv(OUT / "raid_omissions.csv", omit)
    write_csv(OUT / "raid_choices.csv", test)
    held_out = frequencies(
        r
        for r in csv_rows(DATA / "action_counts_test.csv")
        if r["group"] == "script" and r["actor"] == "Q4"
    )
    comparison = common_menus(
        {TEACHER: measured, "Q4": held_out},
        {TEACHER: taught, "Q4": tables()["Q4"]},
    )
    write_csv(OUT / "raid_agreement.csv", comparison)


if __name__ == "__main__":
    main()
