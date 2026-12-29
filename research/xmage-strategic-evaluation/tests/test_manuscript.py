"""Numerical table checks against the derived data, without running games."""

import json
import re

import numpy as np

from common import HERE, OUT, csv_rows

TEXT = (HERE / "REPORT.md").read_text()


def matching(pattern):
    return [x.split("|")[1:-1] for x in TEXT.splitlines() if re.match(pattern, x)]


def test_transfer_power_table_matches_simulation():
    reported = matching(r"^\| \.\d+ / \.")
    assert len(reported) == 7
    grid = csv_rows(OUT / "power_transfer.csv") + csv_rows(OUT / "power_floor.csv")
    for ab, small, large, sizing in reported:
        a, b = map(float, ab.split("/"))
        for delta, rate, n in zip(
            (-0.10, -0.20),
            (small, large),
            sizing.replace(",", "").split("/"),
            strict=True,
        ):
            cells = {
                int(r["train"]): float(r["joint"])
                for r in grid
                if (float(r["a"]), float(r["b"]), float(r["rho"]), float(r["shift"]))
                == (a, b, 0.2, delta)
                and r["test"] == r["train"]
            }
            assert abs(cells[64] - float(rate)) <= 0.00050001
            assert int(n) == min(t for t, p in cells.items() if p >= 0.8)


def test_historical_forecasts_and_omissions():
    predicted = csv_rows(OUT / "historical_predictions.csv")
    loo = csv_rows(OUT / "historical_loo.csv")
    reported = matching(r"^\| [SH][45]5 over ")
    assert len(reported) == len(predicted) == 6
    assert len(loo) == 25
    for model, mean, interval, deletion in reported:
        a, b = model.strip().split(" over ")
        (row,) = [r for r in predicted if r["first"] == a and r["second"] == b]
        estimates = [float(r[f"{a}_vs_{b}"]) for r in loo]
        np.testing.assert_allclose(
            list(map(float, [mean, *interval.split("–"), *deletion.split("–")])),
            [
                *map(float, (row["p"], row["lo"], row["hi"])),
                min(estimates),
                max(estimates),
            ],
            atol=0.00050001,
            rtol=0,
        )


def test_historical_headlines():
    report = matching(r"^\| [SH][45]5 \| \d+ \|")
    data = json.loads((OUT / "historical.json").read_text())
    assert len(report) == 4
    for name, wins, w, b, deck, play, elo in report:
        q = name.strip()
        table = data["archive"][q]["conditions"]
        assert int(wins) == table["overall"]["wld"][0]
        for r, v in [(w, "wilson"), (b, "cluster95")]:
            assert list(map(int, re.findall(r"\d+", r))) == [
                round(100 * i) for i in table["overall"][v]
            ]
        for s, keys in [(deck, ("white", "red")), (play, ("play", "draw"))]:
            assert list(map(int, re.findall(r"\d+", s))) == [
                round(100 * table[k]["rate"]) for k in keys
            ]
        rank = data["rankings"][q]
        assert list(map(int, re.findall(r"\d+", elo))) == [
            round(x) for x in [rank["elo"], *rank["elo95"]]
        ]


def test_historical_mirror_table():
    report = matching(r"^\| [SH][45]5 \| [01]?\.\d+ \|")
    data = csv_rows(OUT / "historical_script.csv")
    assert len(report) == len(data) == 4
    for (name, win, loss), row in zip(report, data, strict=True):
        assert name.strip() == row["model"]
        assert float(win) == float(row["win_if_script_wins"])
        assert float(loss) == float(row["win_if_script_loses"])
        assert int(row["script_wins"]) == int(row["script_losses"]) == 50
    assert len(csv_rows(OUT / "historical_difficulty_loo.csv")) == 25


def test_race_guard_tutorial():
    t = (HERE / "TEACH_ME.md").read_text()
    frozen = json.loads((OUT / "pooled_bot_forecasts.json").read_text())
    edge = frozen["pairs"].index(["Race", "Guard"])
    for name, key in [
        ("Marginal rating", "star"),
        ("One strength and pooled offsets", "pooled"),
        ("Individual role profiles", "role_star"),
    ]:
        (row,) = [line for line in t.splitlines() if line.startswith(f"| {name} |")]
        p = frozen["probabilities"][key][edge]
        np.testing.assert_allclose(
            [float(x) for x in row.split("|")[2:-1]],
            [*p, np.mean(p)],
            atol=0.00050001,
            rtol=0,
        )
    odds = (56.5 / 8.5) / (24.5 / 40.5) / (72.5 / 56.5)
    np.testing.assert_allclose(
        odds / (1 + odds), frozen["probabilities"]["role_star"][edge][0]
    )


def test_follow_up_design_table_tracks_simulation_only():
    from followup import N, M

    report = (HERE / "NEXT_EXPERIMENT.md").read_text().splitlines()
    rows = [
        s.split("|")[1:-1]
        for s in report
        if re.match(r"^\| \.[25] \| (Identical|Independent)", s)
    ]
    assert len(rows) == 4
    table = csv_rows(OUT / "next_power.csv")
    for correlation, dep, size, down, up, equiv in rows:
        scenarios = {
            float(z["shift"]): z
            for z in table
            if int(z["calibration"]) == N
            and int(z["direct"]) == M
            and float(z["rho"]) == float(correlation)
            and z["peer_dependence"] == dep.lower().strip()
        }
        for v, delta in [(size, 0.0), (down, -0.1), (up, 0.1)]:
            assert abs(float(v) - float(scenarios[delta]["rejection"])) <= 0.000501
        assert (
            abs(float(equiv) - float(scenarios[0.0]["supported_agreement"])) <= 0.000501
        )


def test_bot_table_and_primary_contrast_from_rows():
    from collections import defaultdict
    from scipy.stats import ttest_1samp
    from common import DATA

    # Recompute without forecast fitting, role rotation or the panel loaders.
    forecasts = csv_rows(OUT / "bot_forecasts.csv")
    keys = [(r["left"], r["right"], i % 4) for i, r in enumerate(forecasts)]
    p = dict(zip(keys, forecasts, strict=True))
    loss = defaultdict(list)
    report = json.loads((OUT / "bot.json").read_text())
    white = starter = 0
    for r in csv_rows(DATA / "test.csv"):
        if r["right"] == "scripted_v1":
            continue
        role = int(r["role"])
        z = p[r["left"], r["right"], role]
        y = float(r["score"])
        white += y if role < 2 else 1 - y
        starter += y if role % 2 == 0 else 1 - y
        loss[r["seed"]].append(
            (y - float(z["star"])) ** 2 - (y - float(z["role_star"])) ** 2
        )
    assert len(loss) == 128 and {len(v) for v in loss.values()} == {60}
    d = np.array([np.mean(v) for v in loss.values()])
    stated = report["primary"]
    t = ttest_1samp(d, 0)
    np.testing.assert_allclose(
        [d.mean(), t.pvalue, *t.confidence_interval()],
        [stated["mean"], stated["p"], stated["lo"], stated["hi"]],
        atol=1e-12,
        rtol=0,
    )
    for name, total in (("white", white), ("starting", starter)):
        assert report["held_out_roles"][name]["mean"] == total / 7680
    table = TEXT.split("| Heuristic forecast |")[1].split("\n\n")[0].splitlines()[2:]
    metrics = {r["model"]: r for r in csv_rows(OUT / "bot_metrics.csv")}
    labels = [
        "star",
        "common_star",
        "role_star",
        "dense_scalar",
        "dense_common",
        "dense_role",
        "dense_traits",
        "seen_pair",
    ]
    for row, key in zip(table, labels, strict=True):
        _, brier, log, mean, worst, wins = row.split("|")[1:-1]
        vals = metrics[key]
        np.testing.assert_allclose(
            [
                float(brier),
                float(log),
                float(mean.split()[0]) / 100,
                float(worst.split()[0]) / 100,
            ],
            [
                float(vals[k])
                for k in ["brier", "log_loss", "edge_mae", "max_abs_edge_error"]
            ],
            atol=0.00005001,
            rtol=0,
        )
        assert int(wins) == int(vals["correct"])


def test_tutorial_fresh_roles_and_losses():
    from common import DATA

    text = (HERE / "TEACH_ME.md").read_text()
    inputs = json.loads((OUT / "pooled_bot_forecasts.json").read_text())
    idx = inputs["pairs"].index(["Race", "Guard"])
    cells = [
        r
        for r in csv_rows(DATA / "test.csv")
        if [r["left"], r["right"]] == ["Race", "Guard"] and int(r["seed"]) >= 2017
    ]
    y = np.array(
        [[float(r["score"]) for r in cells if int(r["role"]) == i] for i in range(4)]
    ).T
    assert y.shape == (112, 4) and y.sum(0).tolist() == [82, 80, 22, 19]
    assert "82, 80, 22 and 19 of 112" in text
    rows = text.split("| Forecast on 2017–2128 |")[1].split("\n\n")[0].splitlines()[2:]
    for row, key in zip(rows, ["star", "pooled", "role_star"], strict=True):
        p = np.array(inputs["probabilities"][key][idx])
        np.testing.assert_allclose(
            [float(x) for x in row.split("|")[2:-1]],
            [np.mean((y - p) ** 2), p.mean() - y.mean()],
            atol=0.00005001,
            rtol=0,
        )


def test_local_calibration_by_role_and_seed_uncertainty():
    from common import block_weights, ci, RNG
    from localfit import games, CAL, NAMES
    from panels import field

    table = matching(r"^\| (Q1K?|Q4|Phi) \| \d+ \| \d+ \| \d+ \| \d+ \| \.")
    assert len(table) == len(NAMES)
    raw = games(CAL, keep=True)
    s = field(raw, "score")
    f = field(raw, "forfeit")
    bands = ci(block_weights(len(s), 50000, RNG + 31) @ s.mean(-1))
    for name, *fields in table:
        j = NAMES.index(name.strip())
        assert list(map(int, fields[:4])) == list(s[:, j].sum(0))
        got = [float(v) for v in re.findall(r"\.\d+", fields[4])]
        np.testing.assert_allclose(
            got, [s[:, j].mean(), *bands[:, j]], atol=0.00050001, rtol=0
        )
        assert int(fields[5]) == f[:, j].sum()
        assert (
            abs(float(fields[6]) - s[:, j].sum() / (s[:, j].size - f[:, j].sum()))
            < 0.00050001
        )
    assert np.all(field(raw, "a_mulligans")[:, NAMES.index("Q1")] == 7)
    assert np.all(field(raw, "a_putback")[:, NAMES.index("Q1")] == 27)


def test_opening_conditions_respect_answer_polarity():
    from common import DATA
    from keep_probe import summarize

    raw = {name: csv_rows(DATA / f"keep{name[1]}.csv") for name in ("Q1", "Q4")}
    counts, effects = summarize(raw)
    assert sum(r["index"] == r["yes"] for r in raw["Q1"]) == 383
    observed = {(r["question"], r["model"], r["yes"]): r["mulligans"] for r in counts}
    table = matching(
        r"^\| (Mulligan down to 6 cards\? Original labels|Same question, both actions explicit|Keep this 7-card hand\? Both explicit) \|"
    )
    for row, q in zip(table, ("verbatim", "mulligan", "keep"), strict=True):
        assert [int(v) for v in row[1:]] == [
            observed[q, name, yes] for name in raw for yes in (1, 0)
        ]
    for r in effects:
        sign = "+" if r["change"] >= 0 else "−"
        assert f"{sign}{abs(r['change']) * 100:.1f} pp" in TEXT


def test_heuristic_actions_from_original_rows():
    from common import DATA

    lines = (
        TEXT.split("| Policy | Distinguishing rule |")[1]
        .split("\n\n")[0]
        .splitlines()[2:]
    )
    assert len(lines) == 7
    cells = csv_rows(DATA / "test.csv")
    for line in lines:
        agent, _, attacks, blocks = [v.strip() for v in line.split("|")[1:-1]]
        if agent == "Script":
            agent = "scripted_v1"
        observed = [
            [int(r[f"{side}_{kind}"]) for kind in ("attacks", "blocks")]
            for r in cells
            for side in ("left", "right")
            if r[side] == agent
        ]
        assert len(observed) == 6 * 4 * 128
        np.testing.assert_allclose(
            np.mean(observed, axis=0),
            [float(attacks), float(blocks)],
            rtol=0,
            atol=0.005,
        )
