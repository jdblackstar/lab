"""Reconstruct the conditional probability contrasts directly from the recorded rows."""

import json
from collections import defaultdict
from itertools import combinations, product
from statistics import mean

import pytest

from common import DATA, OUT, csv_rows


def cell(r):
    in_a = r["left"] == "Q4"
    assert in_a != (r["right"] == "Q4")
    return (
        int(r["seed"]),
        "A" if in_a else "B",
        r["right"] if in_a else r["left"],
        int(r["role"]) if in_a else 3 - int(r["role"]),
    )


def results():
    ys = defaultdict(list)
    ts = defaultdict(list)
    for label in ("targetBase", "seatA2", "seatB", "seatB2"):
        for suffix in ("K", "P"):
            rows = csv_rows(DATA / f"{label}{suffix}.csv")
            assert len(rows) == 160
            for r in rows:
                k = cell(r)
                p = float(r["score"])
                ys[k].append(p if k[1] == "A" else 1 - p)
    missing = set()
    for name in ("matched", "matched_stalls"):
        f = DATA / (name + ".csv")
        if not f.exists():
            continue
        for r in csv_rows(f):
            k = cell(r)
            if r["stop"]:
                p = int(r["stop"] == "b")
            elif "score" in r:
                p = float(r["score"])
            else:
                p = None
                missing.add(k[0])
            ts[k].append(p if p is None or k[1] == "A" else 1 - p)
    assert (
        set(ys)
        == set(ts)
        == set(product(range(12001, 12041), ("A", "B"), ("Q1K", "Phi"), range(4)))
    )
    assert {len(v) for v in ts.values()} == {8} and {len(v) for v in ys.values()} == {2}
    for k in list(ys):
        if k[0] in missing:
            del ys[k], ts[k]
    return ys, ts


def test_repeated_brier_and_squared_gap():
    ys, ts = results()
    rows = csv_rows(OUT / "deal_match.csv")
    cells = {}
    errors = defaultdict(list)
    totals = defaultdict(float)
    for k in ys:
        totals[k[1:]] += sum(ts[k])
    n = len(ys) // 16
    for k in ys:

        def disagreements(pairs):
            return mean((x - y) ** 2 for x, y in pairs)

        cross = disagreements(product(ys[k], ts[k]))
        left = disagreements(combinations(ys[k], 2))
        right = disagreements(combinations(ts[k], 2))
        cells[k] = cross - (left + right) * 0.5
        matched = (sum(ts[k]) + 0.5) / 9
        other = (totals[k[1:]] - sum(ts[k]) + 0.5) / (8 * (n - 1) + 1)
        pooled = (
            sum(ts[k[0], k[1], "Q1K", k[3]]) + sum(ts[k[0], k[1], "Phi", k[3]]) + 0.5
        ) / 17
        for tag, q in [
            ("matched", matched),
            ("other_shuffles", other),
            ("pooled_rivals", pooled),
        ]:
            errors[tag + "_brier"].extend((y - q) ** 2 for y in ys[k])
    err = {r["metric"]: float(r["estimate"]) for r in csv_rows(OUT / "deal_losses.csv")}
    for tag, losses in errors.items():
        assert err[tag] == pytest.approx(mean(losses), abs=1e-14)
    assert err["other_shuffles_gain"] == pytest.approx(
        mean(errors["other_shuffles_brier"]) - mean(errors["matched_brier"]), abs=1e-14
    )
    expected = mean(cells.values())
    summary = json.loads((OUT / "deal_checks.json").read_text())
    assert summary["complete_seeds"] == n
    assert summary["all_stop_bounds"][0] <= expected <= summary["all_stop_bounds"][1]
    assert next(
        float(r["estimate"])
        for r in rows
        if r["group"] == "all" and r["metric"] == "square"
    ) == pytest.approx(expected, abs=1e-14)
    for r in csv_rows(OUT / "deal_omissions.csv"):
        assert float(r["square"]) == pytest.approx(
            mean(x for k, x in cells.items() if k[0] != int(r["omitted"])), abs=1e-14
        )
    for a, b, deck in product(("A", "B"), ("Phi", "Q1K"), ("White", "Red")):
        subgroup = {
            k for k in cells if k[1:3] == (a, b) and (k[3] < 2) == (deck == "White")
        }
        report = {
            r["metric"]: float(r["estimate"])
            for r in rows
            if r["group"] == f"{a}_{b}_{deck}"
        }
        assert report["square"] == pytest.approx(mean(cells[k] for k in subgroup))
        assert report["real"] == pytest.approx(mean(x for k in subgroup for x in ys[k]))
        assert report["imitation"] == pytest.approx(
            mean(x for k in subgroup for x in ts[k])
        )


def test_between_and_within_by_independent_enumeration():
    y, z = results()
    rows = csv_rows(OUT / "deal_components.csv")
    failed = set(json.loads((OUT / "deal_checks.json").read_text())["replays"])
    groups = {(s, h, j, k) for s, h, j, k in y}
    for label, excluded in (("all", set()), ("no_retry", failed)):
        delta = {
            (s, h, j, k): mean(y[s, h, j, k]) - mean(z[s, h, j, k])
            for s, h, j, k in groups
            if s not in excluded
        }
        seeds = sorted(set(s for s, _, _, _ in delta))
        names = {(h, j, k) for _, h, j, k in delta}
        cross = mean(
            delta[a, *n] * delta[b, *n]
            for a, b in combinations(seeds, 2)
            for n in names
        )
        # Difference of disagreements using distinct plays on the same shuffle.
        total = mean(
            mean((a - b) ** 2 for a, b in product(y[j], z[j]))
            - 0.5 * mean((a - b) ** 2 for a, b in combinations(y[j], 2))
            - 0.5 * mean((a - b) ** 2 for a, b in combinations(z[j], 2))
            for j in delta
        )
        r = {q["metric"]: float(q["estimate"]) for q in rows if q["sample"] == label}
        assert len(names) == 16
        assert cross == pytest.approx(r["group_means"], abs=1e-14)
        assert total - cross == pytest.approx(r["within"], abs=1e-14)
        assert r["within"] == pytest.approx(
            r["model_variance"] + r["table_variance"] - 2 * r["covariance"], abs=1e-14
        )


def test_forecast_risk_from_half_disagreement():
    y, _ = results()
    report = csv_rows(OUT / "deal_risks.csv")
    failed = set(json.loads((OUT / "deal_checks.json").read_text())["replays"])
    for sample, skip in (("all", set()), ("no_retry", failed)):
        r = {
            row["metric"]: float(row["estimate"])
            for row in report
            if row["sample"] == sample
        }
        totals = defaultdict(list)
        for key, v in y.items():
            s, h, j, k = key
            if s in skip:
                continue
            for level, g in [("constant", ()), ("rival", (j,)), ("group", (h, j, k))]:
                totals[level, g, s].extend(v)
        by = defaultdict(list)
        for (level, g, _), v in totals.items():
            by[level, g].append(mean(v))
        disagreements = defaultdict(list)
        for (level, _), rates in by.items():
            for a, b in combinations(rates, 2):
                disagreements[level].append(a * (1 - b) + b * (1 - a))
        disagreements["fixture"] = [
            a != b for k, (a, b) in y.items() if k[0] not in skip
        ]
        for level, values in disagreements.items():
            assert r[level] == pytest.approx(0.5 * mean(values), abs=1e-14)
        if not skip:
            losses = {
                q["metric"]: float(q["estimate"])
                for q in csv_rows(OUT / "deal_losses.csv")
            }
            for name in ("star", "rematch"):
                assert r["rival"] + r[name + "_excess"] == pytest.approx(
                    losses[name + "_brier"], abs=1e-14
                )
                assert r["fixture"] + losses[name + "_square"] == pytest.approx(
                    losses[name + "_brier"], abs=1e-14
                )
