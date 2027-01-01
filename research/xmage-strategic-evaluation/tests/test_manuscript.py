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


def test_checkpoint_contrasts_and_scale_check_from_cells():
    from common import DATA
    from opt_results import change_fit

    rows = csv_rows(DATA / "optimization.csv")
    groups = {}
    for r in rows:
        groups.setdefault((r["left"], r["right"]), []).append(float(r["score"]))
    refs = ["scripted_v1", "Race", "Guard", "Raid", "Swarm"]
    x = np.array([[groups[p, r] for r in refs] for p in ("P00", "P12")])
    assert x.shape == (2, 5, 512)
    assert x[:, 0].sum(-1).tolist() == [371, 439]
    assert x[:, 1:].sum((1, 2)).tolist() == [911, 1319]
    assert x[0, 3].sum() == 160 and x[1, 3].sum() == 270
    ex = (HERE / "TEACH_ME.md").read_text()
    for v in ("371/512", "439/512", "911/2,048", "1,319/2,048", "160/512", "2.278"):
        assert v in ex
    gain = (x[1] - x[0]).mean(-1)
    estimate = [gain[0], gain[1:].mean(), gain[0] - gain[1:].mean()]
    primary = json.loads((OUT / "optimization.json").read_text())["primary"]
    np.testing.assert_allclose(estimate, primary["changes"])
    assert not primary["magnitude"] and primary["intersection_union"] > 0.99
    for k, policy in enumerate(("P00", "P08", "P09", "P12")):
        (line,) = matching(r"^\| " + policy + r" \| ")
        assert int(line[2].split("/")[0]) == [84, 99, 103, 106][k]
        np.testing.assert_allclose(
            [float(v) for v in line[3:]],
            [
                np.mean(groups[policy, refs[0]]),
                np.mean([groups[policy, r] for r in refs[1:]]),
            ],
            atol=0.0005001,
            rtol=0,
        )
    m = x.reshape(2, 5, 128, 4).mean(2)
    for by_role in (True, False):
        counts = m * 128 if by_role else x.sum(-1, keepdims=True)
        odds = (counts + 0.5) / ((128 if by_role else 512) + 0.5 - counts)
        ratio = odds[1, 0] / odds[0, 0]
        alt = odds[0, 1:] * ratio
        pred, miss = change_fit(m, 128, conditional=by_role)
        np.testing.assert_allclose(pred, (alt / (1 + alt)).mean(-1))
        np.testing.assert_allclose(pred + miss, x[1, 1:].mean(-1))
        label = "by_role" if by_role else "balanced"
        (row,) = [
            r
            for r in csv_rows(OUT / "checkpoint_shift.csv")
            if r["opponent"] == "mean" and r["method"] == label
        ]
        np.testing.assert_allclose(
            [float(row["implied"]), float(row["error"])], [pred.mean(), miss.mean()]
        )
    assert abs(pred.mean() - 0.641) < 0.0005
    assert abs(ratio.item() - 2.278) < 0.0005


def test_damage_choice_negative_control():
    from common import DATA
    from policies import BURN
    from common import ENV

    white = (ENV / "xmage_poc/decks/white.txt").read_text()
    assert all(card not in white for card in BURN)
    data = csv_rows(DATA / "optimization.csv")
    fixed = {"Race", "Guard", "Raid", "Swarm", "scripted_v1"}

    def collect(k):
        return {
            (r["right"], r["seed"], r["role"]): {
                key: v for key, v in r.items() if key != "left"
            }
            for r in data
            if r["left"] == k and r["right"] in fixed
        }

    first, second = collect("P00"), collect("P08")
    assert first.keys() == second.keys()
    white = [k for k in first if int(k[-1]) < 2]
    red = [k for k in first if int(k[-1]) >= 2]
    assert len(white) == len(red) == 1280
    assert all(first[k] == second[k] for k in white)
    assert sum(first[k]["score"] != second[k]["score"] for k in red) == 289
    for p, script in [("script", True), ("reference", False)]:
        gain = np.mean(
            [
                float(second[k]["score"]) - float(first[k]["score"])
                for k in red
                if (k[0] == "scripted_v1") == script
            ]
        )
        (r,) = [
            r
            for r in csv_rows(OUT / "checkpoint_decks.csv")
            if r["population"] == p and r["condition"] == "Red" and r["after"] == "P08"
        ]
        assert gain == float(r["gain"])


def test_direct_predictions_frozen_vs_raw_games():
    from localfit import DIRECT, PAIRS, games
    from panels import field

    pred = json.loads((OUT / "local_forecasts.json").read_text())
    transfer = csv_rows(OUT / "local_transfer.csv")
    table = matching(r"^\| (?:Q4|Q1K|Phi)–\w+ \| \d+/\d+ \|")
    games_count = wins_by_stop = calls = 0
    for j, (name, pair, item, entry) in enumerate(
        zip(DIRECT, PAIRS, transfer, table, strict=True)
    ):
        label, record, forecast, score, miss = entry
        assert label.strip() == "–".join(pair)
        assert tuple(pred["direct_order"][j]) == pair == (item["first"], item["second"])
        data = games([name], keep=True)
        outcome = field(data, "score")
        games_count += data.size
        wins_by_stop += field(data, "forfeit").sum()
        calls += sum(field(data, side + "_attempts").sum() for side in "ab")
        assert list(map(int, record.split("/"))) == [outcome.sum(), outcome.size]
        p = np.mean(pred["probabilities"]["star"][j])
        np.testing.assert_allclose(
            [
                float(forecast),
                float(score),
                *[
                    float(v) / 100
                    for v in re.findall(r"[-+]?\d+\.\d+", miss.replace("−", "-"))
                ],
            ],
            [
                p,
                outcome.mean(),
                outcome.mean() - p,
                float(item["joint_lo"]),
                float(item["joint_hi"]),
            ],
            atol=0.00050001,
            rtol=0,
        )
    assert (games_count, wins_by_stop, calls) == (1216, 114, 144051)


def test_common_block_losses_and_equal_seat_costs():
    from localfit import DIRECT, games

    y = games(DIRECT)
    assert y.shape == (48, 6, 4)
    p = json.loads((OUT / "local_forecasts.json").read_text())["probabilities"]
    p["pooled"] = json.loads((OUT / "pooled_local_forecasts.json").read_text())[
        "probabilities"
    ]["pooled"]
    p["matched"] = np.array(
        json.loads((OUT / "matched_local_forecasts.json").read_text())["forecast"]
    )[:, None]
    body = TEXT.split(
        "| Forecast | Game Brier | Log loss | Mean absolute balanced error |"
    )[1].split("\n\n")[0]
    keys = (
        "coin",
        "intuitive",
        "mirror",
        "star",
        "prior10",
        "common_star",
        "pooled",
        "role_star",
        "role_star_average",
        "matched",
    )
    for line, key in zip(body.splitlines()[2:], keys, strict=True):
        _, bs, ll, mae = line.split("|")[1:-1]
        x = np.array(p[key])
        loss = -np.mean(y * np.log(x) + (1 - y) * np.log1p(-x))
        np.testing.assert_allclose(
            [float(bs), float(ll)],
            [np.mean((y - x) ** 2), loss],
            atol=0.00005001,
            rtol=0,
        )
        assert (
            abs(
                float(mae.split()[0]) - 100 * np.abs(y.mean((0, 2)) - x.mean(-1)).mean()
            )
            <= 0.05001
        )
    table = matching(r"^\| [a-zA-Z ]+ \| (160|800) \| [0-9,]+ \| \.\d{5} \|")
    assert len(table) == 4
    for (_, seats, calls, bs, ll, mae), row in zip(
        table, csv_rows(OUT / "allocation.csv")[:4], strict=True
    ):
        assert int(seats) == int(row["per_target_seat_games"])
        assert abs(int(calls.replace(",", "")) - float(row["attempts"])) <= 0.5
        np.testing.assert_allclose(
            [float(bs), float(ll)],
            [float(row["brier"]), float(row["log"])],
            atol=0.00000501,
            rtol=0,
        )
        assert abs(float(mae.split()[0]) - 100 * float(row["mae"])) <= 0.05001


def test_historical_row_dominance_does_not_identify_direct_score():
    """Sharp endpoints for the illustrative *exact* script rates in the tutorial."""
    from historical import load

    p = load()[2].mean((0, 2))[::-1]
    np.testing.assert_allclose(p, [0.96, 0.90, 0.80, 0.73])
    for q in (0.499, 0.50, 0.96, 0.961):
        mat = np.full((5, 5), 0.5)
        mat[0, 1:4], mat[1:4, 0] = q, 1 - q
        mat[:4, 4], mat[4, :4] = p, 1 - p
        np.testing.assert_allclose(mat + mat.T, 1)
        assert bool((np.diff(mat, axis=0) <= 0).all()) == (0.5 <= q <= p[0])
    assert np.isclose((p[0] - 0.5) / 2, 0.23)


def test_shared_rival_costs_keep_seeds_and_both_seats():
    from common import DATA
    from localfit import DIRECT
    from collections import defaultdict
    from scipy.stats import t

    series = defaultdict(lambda: np.zeros(48))
    seats = {}
    for phase in DIRECT:
        for g in csv_rows(DATA / (phase + ".csv")):
            s = int(g["seed"]) - 6001
            if s >= 48:
                continue
            p = (g["left"], g["right"])
            seats[p], seats[p[::-1]] = "A", "B"
            series[p][s] += float(g["score"]) / 4
            series[p[::-1]][s] += (1 - float(g["score"])) / 4
    rows = csv_rows(OUT / "local_common_rivals.csv")
    assert len(rows) == len(series) == 12
    for r in rows:
        j, k = (r["preferred"], r["rival"]), (r["other"], r["rival"])
        assert r["seats"] == seats[j] + seats[k]
        d = series[j] - series[k]
        h = d.std(ddof=1) / np.sqrt(48) * t.ppf(1 - 0.025 / 12, 47)
        np.testing.assert_allclose(
            [float(r[f]) for f in ("gap", "t_lo", "t_hi", "omit_lo", "omit_hi")],
            [
                d.mean(),
                d.mean() - h,
                d.mean() + h,
                (d.sum() - d.max()) / 47,
                (d.sum() - d.min()) / 47,
            ],
            atol=1e-12,
        )
        assert float(r["cap_lo"]) <= d.mean() <= float(r["cap_hi"])
    assert [
        sum(float(r[f]) > 0 for r in rows) for f in ("gap", "t_lo", "bounded_lo")
    ] == [11, 9, 7]
    assert np.isclose(min(float(r["gap"]) for r in rows), -11 / 192)
    assert np.isclose(min(float(r["bounded_lo"]) for r in rows), -0.2264, atol=0.00005)


def test_cycle_limits_after_order_test():
    tutorial = (HERE / "TEACH_ME.md").read_text()
    arrows = csv_rows(OUT / "cycle_arrows.csv")
    limits = csv_rows(OUT / "cycle_upper.csv")
    for name in ["Q1", "Phi"]:
        bounds = [
            float(r["upper"])
            for opponent in ["Q4", "Q1K"]
            for r in arrows
            if r["panel"] == "local32"
            and r["adverse"] == "0"
            and r["left"] == name
            and r["right"] == opponent
        ]
        assert len(bounds) == 2
        assert (
            "| " + name + " | " + " | ".join(f"{x:.4f}"[1:] for x in bounds) + " |"
        ) in tutorial
    for script, adv in ((0, 0), (0, 1), (1, 0), (1, 1)):
        both = [
            float(r["upper"])
            for r in limits
            if r["panel"].startswith("local")
            and int(r["script"]) == script
            and int(r["adverse"]) == adv
        ]
        assert (
            len(both) == 2
            and ("| " + " | ".join(f"{x:.4f}"[1:] for x in both) + " |") in TEXT
        )
    deleted = csv_rows(OUT / "cycle_loo.csv")
    assert len(deleted) == 2 * (32 + 48)
    assert max(float(r["upper"]) for r in deleted if r["adverse"] == "0") < 0.5
    assert (
        sum(
            float(r["upper"]) >= 0.55
            for r in deleted
            if r["panel"] == "local48" and r["adverse"] == "1"
        )
        == 41
    )


def test_performance_after_removing_two_failure_modes():
    from common import DATA

    d = json.loads((OUT / "local_forecasts.json").read_text())
    direct = [
        csv_rows(DATA / f"direct{k}.csv") for k in ("41", "4k", "4p", "p1", "pk", "k1")
    ]
    assert [[r[0]["left"], r[0]["right"]] for r in direct] == d["direct_order"]
    subsets = {
        "all": range(6),
        "without_Q1": [1, 2, 4],
        "without_Phi": [0, 1, 5],
        "Q4_Q1K": [1],
    }
    frozen = d["probabilities"]
    for r in csv_rows(OUT / "local_rosters.csv"):
        entries = subsets[r["roster"]]
        scores = np.array(
            [[float(row["score"]) for row in direct[j][:192]] for j in entries]
        )
        cap = np.array(
            [[int(row["forfeit"]) for row in direct[j][:192]] for j in entries], bool
        )
        p = np.tile(np.array([frozen[r["forecast"]][j] for j in entries]), (1, 48))
        assert scores.size == int(r["games"]) and cap.sum() == int(r["stops"])
        lo, hi = (
            np.where(cap, f(p**2, (1 - p) ** 2), (scores - p) ** 2)
            for f in [np.minimum, np.maximum]
        )
        optimum = ((scores - scores.mean(1, keepdims=True)) ** 2).mean()
        np.testing.assert_allclose(
            [
                float(r[k])
                for k in ("brier", "finished", "cap_best", "cap_worst", "hindsight")
            ],
            [
                ((scores - p) ** 2).mean(),
                ((scores - p)[~cap] ** 2).mean(),
                lo.mean(),
                hi.mean(),
                optimum,
            ],
            atol=1e-13,
            rtol=0,
        )
    assert abs(95 * 97 / 192**2 - 0.24997) < 0.000005
    assert [
        sum(int(g["score"]) for g in direct[1] if int(g["role"]) // 2 == side)
        for side in (0, 1)
    ] == [64, 31]


def test_repeated_scores_from_physical_seats():
    """Recover the four passes by game identity from the original physical seats."""
    from scipy.stats import ttest_1samp
    from common import DATA

    passes = []
    for prefixes in [("targetBase", "seatB"), ("seatA2", "seatB2")]:
        for side, prefix in enumerate(prefixes):
            games = {}
            for peer in ("K", "P"):
                for r in csv_rows(DATA / f"{prefix}{peer}.csv"):
                    assert r["right" if side else "left"] == "Q4"
                    i = int(r["role"])
                    role = (
                        ("WP", "WD", "RP", "RD")[i]
                        if not side
                        else ("RD", "RP", "WD", "WP")[i]
                    )
                    games[int(r["seed"]), peer, role] = int(r["score"]) ^ side
            assert len(games) == 320
            passes.append(games)
    keys = sorted(passes[0])
    a, b, c, d = [
        np.array([games[k] for k in keys]).reshape(40, 2, 4) for games in passes
    ]
    stats = {
        r["statistic"]: float(r["estimate"]) for r in csv_rows(OUT / "seat_repeats.csv")
    }
    recorded = json.loads((OUT / "seat_results.json").read_text())
    gap = (a - b).mean((1, 2))
    np.testing.assert_allclose(
        ttest_1samp(gap, 0).confidence_interval(), recorded["A_minus_B"]["t95"]
    )
    assert stats["first_gap"] == gap.mean() and stats["repeat_gap"] == (c - d).mean()
    assert stats["same"] == ((a - c) ** 2 + (b - d) ** 2).mean() / 2
    cross = [(u - v) ** 2 for u in (a, c) for v in (b, d)]
    assert stats["cross"] == np.mean(cross)
    assert stats["excess"] == stats["square"] == 0.01875
    all_combinations = sum(
        (u.sum(0) * (40 - v.sum(0)) + (40 - u.sum(0)) * v.sum(0)).sum()
        for u in (a, c)
        for v in (b, d)
    )
    different = (all_combinations - np.sum(cross)) / (4 * 40 * 39 * 8)
    assert abs(different - recorded["repeats"]["cross_distinct_shuffles"]) < 1e-12


def test_self_target_counts_match_each_side_and_draw():
    from common import DATA

    table = matching(r"^\| Q(?:1K|4) \| [12] \| \d+ \| \d+ \| \d+ / \d+ \|")
    assert len(table) == 4
    for actor, draw, n_a, n_b, choices, wins in table:
        names = {1: ("targetBaseK", "seatBK"), 2: ("seatA2K", "seatB2K")}[int(draw)]
        games = [r for phase in names for r in csv_rows(DATA / f"{phase}.csv")]
        (row,) = [
            z
            for z in csv_rows(OUT / "seat_targets.csv")
            if z["actor"] == actor.strip() and z["draw"] == draw.strip()
        ]
        for j, col in enumerate("ab"):
            red = [
                r
                for r in games
                if r["right" if j else "left"] == actor.strip()
                and (int(r["role"]) >= 2) == (j == 0)
            ]
            assert len(red) == 80
            counts = [int(r[col + "_self"]) for r in red]
            assert (
                sum(bool(x) for x in counts)
                == int([n_a, n_b][j])
                == int(row[col + "_games_self"])
            )
            assert sum(counts) == int(choices.split("/")[j]) == int(row[col + "_self"])
            assert (
                sum(int(r["score"]) ^ j for r in red)
                == int(wins.split("/")[j])
                == int(row[col + "_wins"])
            )
            assert sum(int(r[col + "_other"]) for r in red) == int(row[col + "_other"])


def test_balanced_rival_rematch_from_raw_games():
    from scipy.stats import ttest_1samp
    from common import DATA

    rows = matching(r"^\| Q[41]K?–(?:Q1K|Phi) \| \d+ \| \d+ \| \.")
    report = json.loads((OUT / "rival.json").read_text())
    frozen = json.loads((OUT / "rival_forecasts.json").read_text())
    pairs = [("targetBaseK", "seatBK"), ("targetBaseP", "seatBP"), ("rivalA", "rivalB")]
    assert len(rows) == len(pairs)
    points = np.empty((3, 32, 2, 4))
    for j, (stages, summary) in enumerate(zip(pairs, rows, strict=True)):
        first, a, b, score, stops = [s.strip() for s in summary]
        total = 0
        for side, stage in enumerate(stages):
            games = [
                r for r in csv_rows(DATA / f"{stage}.csv") if int(r["seed"]) <= 12032
            ]
            assert len(games) == 128
            assert all(
                r["right" if side else "left"] == first.split("–")[0] for r in games
            )
            assert [(int(x["seed"]), int(x["role"])) for x in games] == [
                (s, r) for s in range(12001, 12033) for r in range(4)
            ]
            x = np.array([int(r["score"]) ^ side for r in games]).reshape(32, 4)
            assert int([a, b][side]) == x.sum()
            total += sum(int(r["forfeit"]) for r in games)
            points[j, :, side] = x
        assert abs(float(score) - points[j].mean()) <= 0.000500001
        assert int(stops) == total
    gap = (points[1] - points[2]).mean((1, 2))
    np.testing.assert_allclose(
        report["primary"]["t95"], ttest_1samp(gap, 0).confidence_interval()
    )
    for k in ["script", "phi", "rematch"]:
        q = np.atleast_1d(frozen[k])[0]
        brier = np.mean((points[0] - q) ** 2)
        log = -np.mean(points[0] * np.log(q) + (1 - points[0]) * np.log1p(-q))
        np.testing.assert_allclose(
            [brier, log], report["brier_log"][k][0], atol=1e-12, rtol=0
        )
    for r in csv_rows(OUT / "rival_loo.csv"):
        assert (
            abs(float(r["gap"]) - np.delete(gap, int(r["omitted"]) - 12001).mean())
            < 1e-12
        )


def test_local_counts_by_distinct_rated_game():
    from common import DATA
    from local_models import PLANS
    import rival

    rival.register()
    rows = TEXT.split("| Local study |", 1)[1].split("\n\n", 1)[0].splitlines()[2:]
    assert len(rows) == 8 and len(PLANS) == 33
    total = np.zeros((7, 4), dtype=int)
    seats = 0
    for phase, (_, other, start, _, _) in PLANS.items():
        group = (
            next(
                j
                for j, name in enumerate(
                    ("cal", "direct", "format", "target", "seat", "rival"), 1
                )
                if phase.startswith(name)
            )
            if start != 99031
            else 0
        )
        for r in csv_rows(DATA / f"{phase}.csv"):
            assert int(r["audit"]) + int(r["forfeit"]) == 1
            attempts = int(r["a_attempts"]) + int(r["b_attempts"] or "0")
            seats += 1 + int(other is not None)
            total[group] += [1, int(r["audit"]), int(r["forfeit"]), attempts]
    reported = [
        [int(v.replace(",", "").replace("*", "")) for v in row.split("|")[2:-1]]
        for row in rows
    ]
    np.testing.assert_equal(reported, np.vstack([total, total.sum(axis=0)]))
    assert seats == 8228 and f"{seats:,} model seat-games" in TEXT
    attempts = [r for path in DATA.glob("*_interrupted.csv") for r in csv_rows(path)]
    assert len(attempts) == 21 and sum(int(r["attempts"]) for r in attempts) == 1270


def test_combat_table_and_switch_null():
    reported = (
        TEXT.split("| Controller | Right / 128", 1)[1]
        .split("\n\n", 1)[0]
        .splitlines()[2:]
    )
    assert len(reported) == 4
    d = {(x["actor"], x["cue"]): x for x in csv_rows(OUT / "tactic.csv")}
    for row in reported:
        name, correct, cancel, both, upper, cued, named = (
            s.strip() for s in row.split("|")[1:-1]
        )
        s = d[name, "ordinary"]
        assert int(correct) == float(s["accuracy"]) * 128
        assert [int(cancel), int(both), int(cued), int(named)] == [
            int(s["cancel"]),
            int(s["track"]),
            int(d[name, "attacker"]["track"]),
            int(d[name, "named"]["track"]),
        ]
        assert abs(float(upper) - float(s["upper"])) < 0.000501
    assert float(d["Q1K", "ordinary"]["switch_holm"]) == 3 * 2 ** (-13)
    assert float(d["Q4T", "ordinary"]["switch_holm"]) == 4 * 2 ** (-22)
    assert float(d["Phi", "ordinary"]["switch_holm"]) == 1.0


def test_imitation_gaps_and_deck_contrasts():
    rows = matching(r"^\| (?:Q4|Q1K|Phi) vs \w+\*? \| \.")
    estimates = [
        r
        for r in csv_rows(OUT / "menu_comparisons.csv")
        if r["group"] == "pairs" and r["scenario"] != "control_loss"
    ]
    assert len(rows) == len(estimates) == 6
    for (label, x, z, gap, w, r), rec in zip(rows, estimates, strict=True):
        tag = (
            rec["left"]
            + " vs "
            + rec["right"]
            + ("*" if int(rec["unresolved"]) else "")
        )
        assert label.strip() == tag
        values = [
            float(t) / 100
            for t in re.findall(r"[-+]?\d+\.\d+", (gap + w + r).replace("−", "-"))
        ]
        np.testing.assert_allclose(
            [float(x), float(z), *values],
            [
                float(rec[f])
                for f in (
                    "real",
                    "control",
                    "difference",
                    "t_low",
                    "t_high",
                    "gap_white",
                    "gap_red",
                )
            ],
            atol=0.00050001,
            rtol=0,
        )
    summary = json.loads((OUT / "menu_controls.json").read_text())["direct"]
    for s in (summary, summary["operational_sensitivity"]):
        assert s["same_sign"] == 6 and s["gaps_at_least_ten"] == 1
    assert round(summary["operational_sensitivity"]["mean_abs_error"] * 100, 2) == 3.54


def test_paired_life_table_and_receipt_totals():
    import pytest

    source = {r["actor"]: r for r in csv_rows(OUT / "life_primary.csv")}
    table = (
        TEXT.split("| Ordinary menu | Correct decisions / 128", 1)[1]
        .split("\n\n", 1)[0]
        .splitlines()[2:]
    )
    assert len(source) == len(table) == 4
    for row in table:
        actor, *summary = [x.strip() for x in row.split("|")[1:-1]]
        answer = source[actor]
        assert list(map(int, summary)) == [
            int(answer[k]) for k in ("correct", "same", "cancellations", "win_both")
        ]
        assert (
            int(answer["deals"]) == 64
            and int(answer["track"]) == int(answer["reverse"]) == 0
        )
        assert float(answer["zero_upper"]) == pytest.approx(1 - 0.0125 ** (1 / 64))
    usage = csv_rows(OUT / "local_usage.csv")
    calls, inputs, outputs = [
        sum(int(r[k]) for r in usage) for k in ("replies", "input", "output")
    ]
    assert all(f"{n:,}" in TEXT for n in (calls, inputs, outputs, inputs + outputs))
