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
