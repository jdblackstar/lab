from itertools import permutations, combinations

import numpy as np
from scipy.special import expit, logit
from scipy.optimize import linprog
import pytest

from ordering import distances, additive, audit, shape_distances, completions, region


def trio(ab, bc, ac):
    return np.array([[0.5, ab, ac], [1 - ab, 0.5, bc], [1 - ac, 1 - bc, 0.5]])


def test_nested_models_and_boundary_cases():
    tests = [
        (trio(0.8, 0.8, 0.8), 0, 0),
        (trio(0.8, 0.6, 0.7), 0, 0.05),
        (trio(0.7, 0.7, 0.3), 0.2, 0.2),
        (trio(1, 1, 1), 0, 0),
        (trio(1, 1, 0), 0.5, 0.5),
    ]
    for graph, majority, strong in tests:
        for cover in (False, True):
            d = distances(graph, graph, cover=cover)
            assert d["majority"] == pytest.approx(majority)
            assert d["strong"] == pytest.approx(strong)
    assert distances(tests[0][0], tests[0][0])["bradley_terry"] > 0.04
    s = np.array([2, 1.2, 0.1, -0.2, -0.3, -1.0, -1.5])
    q = expit(s[:, None] - s)
    assert max(distances(q, q).values()) == 0


def test_box_lower_and_upper_contain_samples():
    rng = np.random.default_rng(92)
    for n in (3, 4, 5):
        for _ in range(6):
            x = rng.random((n, n))
            q = (x + 1 - x.T) / 2
            lo = np.maximum(0, q - 0.08)
            np.fill_diagonal(lo, 0.5)
            hi = 1 - lo.T
            d = distances(lo, hi)
            h = distances(lo, hi, cover=True)
            for _ in range(5):
                y = rng.uniform(lo, hi)
                p = (y + 1 - y.T) / 2
                values = distances(p, p)
                for k, v in values.items():
                    assert d[k] - 1e-10 <= v <= h[k] + 1e-10


def test_additive_agrees_with_linear_program():
    rng = np.random.default_rng(5)
    for n in (3, 5, 7):
        raw = rng.uniform(0.05, 0.95, (n, n))
        q = (raw + 1 - raw.T) / 2
        d = additive(q)
        e = np.eye(n)
        for radius, feasible in [(d + 1e-5, True), (d - 1e-5, False)]:
            ab = [(i, j) for i, j in permutations(range(n), 2) if q[i, j] > radius]
            A = [e[j] - e[i] for i, j in ab]
            b = [-logit(q[i, j] - radius) for i, j in ab]
            out = linprog(np.zeros(n), A, b, bounds=(None, None))
            assert bool(out.success) == feasible


def test_sst_recurrence_matches_all_nested_constraints():
    rng = np.random.default_rng(897)
    x = rng.random((5, 5))
    low = (x + 1 - x.T) / 2 - 0.1
    high = 1 - low.T
    majority, strong = shape_distances(low, high)
    for k, seq in enumerate(permutations(range(5))):
        m, s = 0.0, 0.0
        for i, j in combinations(range(5), 2):
            u = high[seq[i], seq[j]]
            m = max(m, 0.5 - u)
            for a, b in combinations(range(i, j + 1), 2):
                s = max(s, (low[seq[a], seq[b]] - u) / 2)
        assert majority[k] == m and strong[k] == max(s, m)


def test_multi_panel_with_constant_edge():
    rng = np.random.default_rng(980)
    cases = rng.binomial(1, 0.6, (32, 3, 4))
    cases[:, 0] = 1
    out, meta = audit(
        "synthetic",
        list("ABC"),
        [([("A", "B"), ("C", "B")], cases[:24, :2]), ([("C", "A")], cases[:, 2:])],
    )
    assert len(out) == 3
    assert meta["simultaneous_lower"]["t"][0, 1] < 1
    assert meta["orders_examined"] == 6


def test_any_completion_contains_every_synthetic_winner_assignment():
    from itertools import product

    # A and B play S on different numbers of blocks from their own meeting.
    rng = np.random.default_rng(15814)
    cells = []
    for pair, size in [(("A", "S"), 10), (("B", "S"), 10), (("B", "A"), 6)]:
        y = rng.binomial(1, 0.45, size=(size, 4))
        flags = np.zeros_like(y)
        # Stops on different seeds let a mixed assignment increase dispersion.
        flags[0, 0] = flags[1, 1] = 1
        cells.append((pair, y, flags))
    result = completions(list("ABS"), cells)["bounds"]
    box = result["sample"]
    (row,) = box["direct_errors"]
    assert (row["left"], row["right"]) == ("B", "A")
    errors = []
    for fillings in product((0, 1), repeat=6):
        for k, (_, y, flags) in enumerate(cells):
            y[flags.astype(bool)] = fillings[2 * k : 2 * k + 2]
        _, limits = region(
            [([pair], y[:, None, :]) for pair, y, _ in cells], list("ABS")
        )
        for method, lower in limits.items():
            # Both orientations together check the lower and upper endpoints.
            assert np.all(result[method]["lower"] <= lower + 1e-12)
        a, b, direct = (y.mean() for _, y, _ in cells)
        errors.append(direct - expit(logit(b) - logit(a)))
        q = trio(1 - direct, b, a)
        for k, x in distances(q, q).items():
            assert box["minimum"][k] - 1e-11 <= x <= box["sufficient"][k] + 1e-11
    assert row["lower"] == pytest.approx(min(errors))
    assert row["upper"] == pytest.approx(max(errors))
    for key in ["t", "bounded"]:
        assert np.all(result[key]["lower"] <= box["lower"])


def test_phi_mixed_completion_is_inside_exported_t_bounds():
    import json
    from scipy.stats import t
    from common import DATA, OUT, csv_rows

    rows = csv_rows(DATA / "directpk.csv")
    totals = {}
    for row in rows:
        seed = int(row["seed"])
        score = (seed == 6024) if int(row["forfeit"]) else float(row["score"])
        totals[seed] = totals.get(seed, 0) + score / 4
    assert len(totals) == 48 and totals[6024] == 1
    y = np.array(list(totals.values()))
    lower = y.mean() - t.ppf(1 - 0.025 / 20, 47) * y.std(ddof=1) / np.sqrt(48)
    assert lower == pytest.approx(0.09090087)
    saved = json.loads((OUT / "completion_bounds.json").read_text())
    i, j = (saved["order"].index(name) for name in ("Phi", "Q1K"))
    assert saved["bounds"]["t"]["lower"][i][j] <= lower


def test_caps_make_total_separation_uninformative():
    y = np.ones((4, 4))
    edges = [(p, y, y) for p in combinations("ABS", 2)]
    for r in completions(list("ABS"), edges)["bounds"].values():
        assert r["direct_errors"][0]["lower"] == -1
        assert r["direct_errors"][0]["upper"] == 1
        assert max(r["minimum"].values()) == 0
        assert min(r["sufficient"].values()) == 0.5


def test_only_a_mixed_fill_can_trigger_constant_sample_fallback():
    y = np.tile([0, 0, 1, 1], (48, 1))
    stop = np.zeros_like(y, dtype=bool)
    stop[0, 0] = stop[1, 2] = True
    pair = ("A", "S")
    box = completions(list("AS"), [(pair, y, stop)])["bounds"]
    _, constant = region([([pair], y[:, None, :])], list("AS"))
    assert np.all(box["t"]["lower"] <= constant["bounded"] + 1e-12)


def test_longer_cycles_and_inconsistent_upper_edges():
    from cycle_strength import strongest

    rng = np.random.default_rng(85)
    for n in range(3, 7):
        for _ in range(8):
            # Simultaneous upper limits need not be complementary.
            q = rng.random((n, n))
            np.fill_diagonal(q, np.nan)
            brute = max(
                min(q[i, j] for i, j in zip(p, (*p[1:], p[0]), strict=True))
                for length in range(3, n + 1)
                for p in permutations(range(n), length)
            )
            level, route = strongest(q)
            assert level == brute and len(set(route)) == len(route)
            assert min(q[route, np.roll(route, -1)]) == brute
    q = np.full((4, 4), 0.5)
    np.fill_diagonal(q, np.nan)
    i = np.arange(4)
    q[i, (i + 1) % 4], q[(i + 1) % 4, i] = 0.8, 0.2
    level, route = strongest(q)
    assert level == 0.8 and len(route) == 4


def test_off_diagonal_six_cycle_with_fixed_roles():
    from cycle_strength import analyze

    labels = "abc"
    edges = []
    for i, j in combinations(range(3), 2):
        x = np.full((20, 4), 0.5)
        x[:, 0] = x[:, 3] = float((j - i) % 3 == 1)
        edges.append(((labels[i], labels[j]), x))
    rows = list(analyze("example", labels, edges, 0.05 / 15))
    by_graph = {(r["graph"], r["estimate"]): r for r in rows}
    assert by_graph["white-draw", "point"]["weakest"] == 0.5
    row = by_graph["white-play", "point"]
    assert row["weakest"] == 1 and row["path"].count(" > ") == 6
    assert "a red-draw" in row["path"] and "a white-play" in row["path"]
    assert by_graph["balanced", "point"]["weakest"] == 0.75
    assert 0 < by_graph["white-play", "t_low"]["weakest"] < 1
    assert (
        by_graph["white-play", "t_low"]["weakest"]
        == by_graph["white-play", "bounded_low"]["weakest"]
    )


def test_all_simple_cycles_bounded_by_the_reported_limit():
    from common import OUT, csv_rows

    arrows = csv_rows(OUT / "cycle_arrows.csv")
    claims = csv_rows(OUT / "cycle_upper.csv")
    assert len(claims) == 12
    for claim in claims:
        limits = {
            (r["left"], r["right"]): float(r["upper"])
            for r in arrows
            if r["panel"] == claim["panel"] and r["adverse"] == claim["adverse"]
        }
        nodes = {i for i, j in limits}
        if not int(claim["script"]):
            nodes.remove("scripted_v1")
        # Exhaust all lengths and rotations independently of the graph search.
        value = max(
            min(limits[u, v] for u, v in zip(p, p[1:] + p[:1], strict=True))
            for size in range(3, len(nodes) + 1)
            for p in permutations(nodes, size)
        )
        assert int(claim["directions"]) == 172
        assert value == float(claim["upper"])
        if claim["panel"].startswith("local") and not int(claim["script"]):
            assert (value < 0.5) == (claim["adverse"] == "0")


def test_betting_limits_with_missing_or_restarted_cells_from_ledgers():
    import math
    from common import DATA, OUT, csv_rows
    from localfit import CAL, DIRECT

    # Read the recorded score once per original cell. Don't reuse the
    # analysis panel loader, restart mask, or probability inversion code.
    limits = csv_rows(OUT / "cycle_arrows.csv")
    raw = {}
    for phase in CAL + DIRECT:
        cells = csv_rows(DATA / (phase + ".csv"))
        series = (cells[0]["left"], cells[0]["right"])
        failed = DATA / (phase + "_interrupted.csv")
        ids = (
            {(r["seed"], r["role"]) for r in csv_rows(failed)}
            if failed.exists()
            else set()
        )
        raw[series] = cells, ids
    checks = 0
    for band in limits:
        if not band["panel"].startswith("local"):
            continue
        key = (band["left"], band["right"])
        rows, ids = raw[key if key in raw else key[::-1]]
        n = int(band["n"])
        start = min(int(r["seed"]) for r in rows)
        totals = np.zeros(n)
        unknown = 0
        for r in rows:
            i = int(r["seed"]) - start
            if i >= n:
                continue
            score = float(r["score"])
            if key not in raw:
                score = 1 - score
            if int(r["forfeit"]) or (r["seed"], r["role"]) in ids:
                unknown += 1
                if int(band["adverse"]):
                    score = 1.0
            totals[i] += score / 4
        assert unknown == int(band["uncertain_games"])
        assert totals.mean() == float(band["max_mean"])
        den = 1 - float(band["upper"])
        evidence = (
            sum(
                math.prod(1 - w + w * (1 - s) / den for s in totals)
                for w in (0.25, 0.50, 0.75, 0.90)
            )
            / 4
        )
        assert evidence == pytest.approx(172 / 0.05, rel=1e-9)
        checks += 1
    assert checks == 80
