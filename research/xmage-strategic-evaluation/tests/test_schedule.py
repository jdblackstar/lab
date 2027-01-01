"""A terminal audit, an operational loss and an additional seed are distinct."""

import schedule
from common import OUT, csv_rows
from menu_stalls import FILE, ledger


def test_original_compact_coverage_and_menu_stalls():
    runs = csv_rows(OUT / "games.csv")
    policies = schedule.original([r for r in runs if not int(r["model_seats"])])
    models = schedule.original([r for r in runs if int(r["model_seats"])])
    controls = schedule.control(ledger() + csv_rows(FILE))
    base, live, table, all_games = schedule.census(
        dict(base=policies, models=models, menu=controls)
    )
    assert base["scheduled"] == base["ordinary"] == 84260
    assert live["scheduled"] == 5156 and live["limit_with_prefix"] == 404
    assert live["distinct_seeds"] == 297 and live["terminal_audit"] == 4752
    assert table["scheduled"] == 7168 and table["terminal_audit"] == 7160
    assert table["limit_with_prefix"] == 3 and table["unresolved"] == 5
    assert table["ordinary"] == 7158 and table["limit_with_terminal"] == 2
    assert all_games["scheduled"] == 96584 and all_games["distinct_seeds"] == 1058
    assert (
        all_games["terminal_audit"]
        + all_games["unresolved"]
        + all_games["limit_with_prefix"]
        == 96584
    )


def test_caps_in_continuations_count_once_and_stalls_stay_unscored():
    data = [
        dict(seed=7, decisions=42, stop="", score=1, audit=1),
        dict(seed=7, decisions=48, stop="a", score=0, audit=1),
        dict(seed=7, decisions=46, stop="b"),
        dict(seed=8, decisions=43, stop=""),
    ]
    a, b = schedule.census(dict(example=schedule.control(data)))
    assert a["distinct_seeds"] == 2 and b["scheduled"] == 4 and b["terminal_audit"] == 2
    assert a["decisions"] == 179
    assert (
        b["ordinary"]
        == b["unresolved"]
        == b["limit_with_terminal"]
        == b["limit_with_prefix"]
        == 1
    )


def test_census_from_individual_games():
    from collections import Counter, defaultdict

    from common import DATA

    sources = defaultdict(list)
    for row in csv_rows(OUT / "games.csv"):
        key = "local_models" if int(row["model_seats"]) else "heuristics"
        sources[key].append(row["stage"])
    sources["menu"] = ["menu_games", "menu_stalls"]
    for k in (
        "raid_fit",
        "raid_test",
        "matched",
        "layout_fit",
        "layout_test",
        "timing_games",
    ):
        tag = "timing" if k == "timing_games" else k
        sources[tag] = [k]
        if (DATA / (k + "_stalls.csv")).exists():
            sources[tag].append(k + "_stalls")
    assert len({f for names in sources.values() for f in names}) == sum(
        map(len, sources.values())
    )
    summary = {r["series"]: r for r in csv_rows(OUT / "schedule.csv")}
    assert set(summary) == set(sources) | {"all"}
    seeds = defaultdict(set)
    counts = defaultdict(Counter)
    for tag, names in sources.items():
        for name in names:
            for row in csv_rows(DATA / (name + ".csv")):
                done = int(row.get("audit", 0))
                capped = bool(row.get("stop")) or bool(int(row.get("forfeit", 0)))
                outcome = (
                    ("limit_with_terminal" if done else "limit_with_prefix")
                    if capped
                    else ("ordinary" if done else "unresolved")
                )
                for group in (tag, "all"):
                    seeds[group].add(int(row["seed"]))
                    counts[group].update(
                        {
                            "scheduled": 1,
                            "terminal_audit": done,
                            outcome: 1,
                            "decisions": int(row["decisions"]),
                        }
                    )
    for tag, row in summary.items():
        counts[tag]["distinct_seeds"] = len(seeds[tag])
        for field in row.keys() - {"series"}:
            assert counts[tag][field] == int(row[field]), (tag, field)
    assert counts["all"]["scheduled"] == 121416
    assert len(seeds["all"]) == 1250
    nonpilot = set().union(
        range(5001, 5065), range(6001, 6065), range(8101, 8229), range(12001, 12041)
    )
    assert len(nonpilot) == 296 and seeds["local_models"] == nonpilot | {99031}
