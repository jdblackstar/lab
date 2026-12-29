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
