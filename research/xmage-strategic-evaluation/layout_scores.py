"""Paired estimates for the two indistinguishable orders. See LAYOUT.md."""

from collections import Counter, defaultdict
from itertools import product
import json

import numpy as np
from scipy.stats import t

from common import OUT, RNG, write_csv, write_json, block_weights, ci
from layout import CHOICE, RIVALS, cell, key, read, score, selection


def groupings():
    yield "script", [0]
    yield "mixture", [1, 2, 3, 4]
    for i, name in enumerate(RIVALS[1:], 1):
        yield name, [i]


def matching(rows):
    """Take the table's perspective. Opposite seats use complementary roles."""
    games = {cell(key(r)): r for r in rows}
    assert len(games) == len(rows) == 10240
    y = np.full((128, 5, 2, 4, 2), np.nan)
    limit = np.zeros_like(y, dtype=bool)
    out = defaultdict(Counter)
    for (s, j, h, k, o), r in games.items():
        at = (s - 42001, RIVALS.index(j), h, k, o)
        y[at] = score(r)
        limit[at] = bool(r["stop"])
        if h:
            continue
        # Check the same relative choice under the other physical assignment.
        q = games[s, j, 1, k, 1 - o]
        z = out[j, "self" if o == 0 else "opponent"]
        z["pairs"] += 1
        z["stop_diff"] += int(bool(r["stop"]) != bool(q["stop"]))
        z["incomplete_audits"] += int("score" not in r or "score" not in q)
        known = score(r) is not None and score(q) is not None
        z["unknown"] += int(not known)
        z["score_diff"] += int(known and score(r) != score(q))
        z["length_diff"] += int(
            any(r[f] != q[f] for f in ("turn", "decisions", "snapshots"))
        )
        z["call_diff"] += int(r["a_calls"] != q["b_calls"])
        a, b = map(json.loads, (r["choices"], q["choices"]))
        z["target_diff"] += int(any(a[k] != b[k] for k in a if k != "b_earlier"))
    assert np.all(y[limit] == 0)
    return y, limit, [dict(rival=j, order=o, **out[j, o]) for j, o in sorted(out)]


def tallies(rows):
    out = defaultdict(Counter)
    for r in rows:
        _, rival, h, k, o = cell(key(r))
        for group in (rival, "mixture") if rival in RIVALS[1:] else ("script",):
            for deck in ("both", "White" if k < 2 else "Red"):
                z = out[group, "AB"[h], deck, "AB"[o]]
                z["games"] += 1
                z["stalls"] += int("score" not in r)
                z["unknown"] += int(score(r) is None)
                z["limits"] += int(bool(r["stop"]))
                z["points"] += score(r) or 0.0
                z["draws"] += int(score(r) == 0.5)
                c = json.loads(r["choices"])
                z["games_with_choice"] += int(c["own"] + c["opponent"] > 0)
                z["games_targeting_self"] += int(c["own"] > 0)
                z.update(c)
    return [
        dict(
            group=j,
            seat=h,
            deck=d,
            first=o,
            **z,
            rate_low=z["points"] / z["games"],
            rate_high=(z["points"] + z["unknown"]) / z["games"],
        )
        for (j, h, d, o), z in sorted(out.items())
    ]


# Coefficients on the B-first minus A-first contrast for each physical seat.
# Zeroes represent exact identity of the two compared policies, even with missing data.
WEIGHTS = {
    ("absolute", "A"): (1, 0),
    ("absolute", "B"): (0, 1),
    ("absolute", "balanced"): (0.5, 0.5),
    ("relative", "balanced"): (0.5, -0.5),
    ("opponent_minus_A", "balanced"): (0.5, 0),
    ("opponent_minus_B", "balanced"): (0, -0.5),
    ("opponent_minus_B", "B"): (0, -1),
}


def differences(values, coef):
    """Seedwise bounds. Input has axes seed, rival, seat, role, absolute order."""
    w = np.asarray(coef)[None, None, :, None, None] * np.array([-1.0, 1.0])
    a = np.nan_to_num(values) * w
    b = np.where(np.isnan(values), w, a)
    valid = np.isfinite(values) | (w == 0)

    def average(x):
        return x.sum((2, 4)).mean((1, 2))

    return average(np.minimum(a, b)), average(np.maximum(a, b)), valid.all((1, 2, 3, 4))


def intervals(lower, upper, alpha=0.05):
    """Conservative t envelope conditional on the paired sampling approximation."""
    n = len(lower)
    assert n > 1 and np.all(lower <= upper)
    center = (lower + upper).mean() / 2
    se = np.sqrt(
        np.maximum((lower - center) ** 2, (upper - center) ** 2).sum() / (n * (n - 1))
    )
    if se < 1e-14:
        return None, None
    width = t.ppf(1 - alpha / 2, n - 1) * se
    return float(lower.mean() - width), float(upper.mean() + width)


def estimates(y, limit):
    assert y.shape == limit.shape == (128, 5, 2, 4, 2)
    w = block_weights(len(y), 50000, RNG + 3705)
    stats, drops = [], []
    for (group, j), (deck, sl) in product(
        groupings(),
        [("both", slice(None)), ("White", slice(0, 2)), ("Red", slice(2, 4))],
    ):
        x = y[:, j, :, sl, :]
        unrestricted = np.where(limit[:, j, :, sl, :], np.nan, x)
        for (contrast, seat), coef in WEIGHTS.items():
            # Give detail on the individual references and decks for the absolute change.
            if contrast != "absolute" and (
                group not in ("script", "mixture") or deck != "both"
            ):
                continue
            title = dict(group=group, seat=seat, deck=deck, contrast=contrast)
            lower, upper, keep = differences(x, coef)
            a, b, _ = differences(unrestricted, coef)
            assert np.all(a <= lower) and np.all(b >= upper)
            small, large = intervals(lower, upper)
            adj = (None, None)
            if (
                group in ("script", "mixture")
                and deck == "both"
                and contrast == "absolute"
                and seat != "balanced"
            ):
                adj = intervals(lower, upper, alpha=0.05 / 4)
            clean = int(keep.sum())
            assert np.all(lower[keep] == upper[keep])
            cl, ch = intervals(lower[keep], upper[keep]) if clean > 1 else (None, None)
            loo = (lower.sum() - lower) / (len(lower) - 1)
            up = (upper.sum() - upper) / (len(upper) - 1)
            for i, (left, right) in enumerate(zip(loo, up, strict=True)):
                drops.append(dict(**title, omitted=42001 + i, low=left, high=right))
            bl, bh = None, None
            if small is not None:
                ll, hh = ci(w @ np.column_stack((lower, upper)))
                bl, bh = ll[0], hh[1]
            stats.append(
                dict(
                    **title,
                    low=lower.mean(),
                    high=upper.mean(),
                    t_low=small,
                    t_high=large,
                    adj_low=adj[0],
                    adj_high=adj[1],
                    boot_low=bl,
                    boot_high=bh,
                    complete=clean,
                    complete_gap=lower[keep].mean() if clean else None,
                    complete_low=cl,
                    complete_high=ch,
                    stop_low=a.mean(),
                    stop_high=b.mean(),
                    omit_low=loo.min(),
                    omit_high=up.max(),
                )
            )
    return stats, drops


def summary(stats, policy):
    both = {
        (r["group"], r["contrast"], r["seat"]): r for r in stats if r["deck"] == "both"
    }
    primary = both["mixture", "opponent_minus_B", "B"]
    decision = "inconclusive"
    if primary["complete"] >= 120 and primary["complete_low"] is not None:
        if primary["low"] >= 0.05 and primary["t_low"] > 0:
            decision = "opponent_first_advantage"
        elif primary["t_low"] > -0.05 and primary["t_high"] < 0.05:
            decision = "small"
    target = both["script", "absolute", "A"]

    def reversal(seat):
        rival = both["mixture", "absolute", seat]
        if policy != "b" or target["adj_low"] is None or rival["adj_high"] is None:
            return False
        return bool(
            target["low"] >= 0.05
            and target["adj_low"] > 0
            and rival["high"] <= -0.05
            and rival["adj_high"] < 0
        )

    return dict(
        selected=policy,
        primary=decision,
        same_seat_reversal=reversal("A"),
        seat_and_rival_reversal=reversal("B"),
    )


def changes(y):
    out = []
    for (j, ix), h in product(groupings(), (0, 1)):
        a, b = y[:, ix, h, :, :].reshape(-1, 2).T
        out.append(
            dict(
                group=j,
                seat="AB"[h],
                pairs=len(a),
                gained=int((b > a).sum()),
                lost=int((a > b).sum()),
                same=int((a == b).sum()),
                unknown=int((~np.isfinite(a + b)).sum()),
            )
        )
    return out


def exposures(rows):
    """Exploratory, compare whether an order could affect a choice in either game."""
    game = {cell(key(r)): r for r in rows}
    out = defaultdict(Counter)

    def status(r):
        choice = json.loads(r["choices"])
        if choice["own"] + choice["opponent"]:
            return "chose_player"
        return "other_action" if choice["offered"] else "no_offer"

    for (s, j, h, k, o), r in game.items():
        if o != h:
            continue  # start with self earlier in either physical seat
        q = game[s, j, h, k, 1 - o]
        a, b = score(r), score(q)
        z = out[
            "script" if j == RIVALS[0] else "mixture",
            "AB"[h],
            "White" if k < 2 else "Red",
            status(r),
            status(q),
        ]
        z["pairs"] += 1
        if a is None or b is None:
            z["unknown"] += 1
        elif a != b:
            z["gained" if b > a else "lost"] += 1
        else:
            z[{0: "lost_both", 0.5: "tied_both", 1: "won_both"}[a]] += 1
    fields = (
        "pairs",
        "gained",
        "lost",
        "lost_both",
        "won_both",
        "tied_both",
        "unknown",
    )
    return [
        dict(
            group=j,
            seat=h,
            deck=d,
            self_first=a,
            opponent_first=b,
            **{k: v[k] for k in fields},
        )
        for (j, h, d, a, b), v in sorted(out.items())
    ]


def main():
    train = selection(read("fit"))
    if CHOICE.exists():
        assert json.loads(CHOICE.read_text()) == train
    else:
        write_json(CHOICE, train)
    rows = read("test")
    y, cap, swaps = matching(rows)
    results, drops = estimates(y, cap)
    report = summary(results, train["selected"])
    write_csv(OUT / "layout_counts.csv", tallies(rows))
    write_csv(OUT / "layout_changes.csv", changes(y))
    write_csv(OUT / "layout_exposure.csv", exposures(rows))
    write_csv(OUT / "layout_swaps.csv", swaps)
    write_csv(OUT / "layout_contrasts.csv", results)
    write_csv(OUT / "layout_loo.csv", drops)
    write_json(OUT / "layout_summary.json", report)


if __name__ == "__main__":
    main()
