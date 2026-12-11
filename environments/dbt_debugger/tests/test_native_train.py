"""Run train scenarios through native dbt: every bundled project builds, each bug's
symptom reproduces and its documented fix removes it, and the no-bug timezone case's gap
comes from the report's timezone alone."""

from __future__ import annotations

import copy
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import duckdb
import pytest
from dbt.adapters.factory import reset_adapters
from dbt.cli.main import dbtRunner

from dbt_debugger.toolset import (
    TRAIN_DIR,
    cleanup_workspace,
    load_scenario_spec,
    materialize_workspace,
)


@contextmanager
def _workspace(
    spec: str | dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> Iterator[Path]:
    monkeypatch.setenv("DBT_SEND_ANONYMOUS_USAGE_STATS", "false")
    if isinstance(spec, str):
        spec = load_scenario_spec(spec)
    root = materialize_workspace(spec)
    try:
        yield root
    finally:
        reset_adapters()
        assert cleanup_workspace(root) is None


def _dbt_run(root: Path) -> bool:
    return (
        dbtRunner()
        .invoke(
            [
                "run",
                "--project-dir",
                str(root / "project"),
                "--profiles-dir",
                str(root / ".internal" / "profiles"),
                "--no-use-colors",
            ]
        )
        .success
    )


def _query(root: Path, sql: str, *params: Any) -> list[tuple[Any, ...]]:
    # dbtRunner keeps a read/write adapter connection open; open the file the same way.
    with duckdb.connect(str(root / ".internal" / "rollout.duckdb")) as con:
        return con.execute(sql, params).fetchall()


@pytest.mark.parametrize(
    "scenario_id", sorted(p.stem for p in TRAIN_DIR.glob("*.json"))
)
def test_train_project_builds(
    monkeypatch: pytest.MonkeyPatch, scenario_id: str
) -> None:
    with _workspace(scenario_id, monkeypatch) as root:
        assert _dbt_run(root)


def test_utc_local_gap_comes_from_report_timezone_alone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with _workspace("train_no_bug_utc_local_day", monkeypatch) as root:
        assert _dbt_run(root)
        mart = (
            "select * from main.fct_subscription_starts_daily order by started_date_utc"
        )
        source = "select * from product.subscriptions order by subscription_id"
        mart_before, source_before = _query(root, mart), _query(root, source)
        assert _query(
            root,
            "select subscription_starts from main.fct_subscription_starts_daily "
            "where started_date_utc = date '2025-04-01'",
        ) == [(4,)]
        report = """select subscription_id from main.int_subscription_starts
            where cast(timezone('{zone}', timezone('UTC', started_at_utc)) as date)
                = date '2025-04-01' order by subscription_id"""
        assert _query(root, report.format(zone="UTC")) == [
            ("s1",),
            ("s2",),
            ("s3",),
            ("s4",),
        ]
        assert _query(root, report.format(zone="America/Los_Angeles")) == [
            ("s3",),
            ("s4",),
        ]
        assert _query(root, mart) == mart_before
        assert _query(root, source) == source_before


def _with_file(
    spec: dict[str, Any], path: str, before: str, after: str
) -> dict[str, Any]:
    """A copy of *spec* with one exact substring of one project file replaced."""
    spec = copy.deepcopy(spec)
    entry = next(e for e in spec["dbt_project"]["files"] if e["path"] == path)
    assert entry["content"].count(before) == 1
    entry["content"] = entry["content"].replace(before, after)
    return spec


TOMBSTONE_FILTER = "select product_id, warehouse_id, quantity, event_at\nfrom ranked\nwhere event_rank = 1\n  and is_deleted = false\n"
TOMBSTONE_KEPT = "select product_id, warehouse_id, quantity, is_deleted, event_at\nfrom ranked\nwhere event_rank = 1\n"


@pytest.mark.parametrize("fixed", [False, True])
def test_tombstone_reaches_the_merge_only_after_the_fix(
    monkeypatch: pytest.MonkeyPatch, fixed: bool
) -> None:
    """Load the first two events, then the rest; p1's removal at w1 must take effect."""
    spec = copy.deepcopy(load_scenario_spec("train_incremental_hard_delete_tombstone"))
    if fixed:
        spec = _with_file(
            spec, "models/int_current_inventory.sql", TOMBSTONE_FILTER, TOMBSTONE_KEPT
        )
        spec = _with_file(
            spec,
            "models/fct_inventory_available.sql",
            "from {{ ref('int_current_inventory') }}\n",
            "from {{ ref('int_current_inventory') }}\nwhere not is_deleted\n",
        )
    events = spec["sample_data"]["ops_inventory_events"]["rows"]
    initial, later = events[:2], events[2:]
    spec["sample_data"]["ops_inventory_events"]["rows"] = initial
    with _workspace(spec, monkeypatch) as root:
        assert _dbt_run(root)
        for row in later:
            _query(
                root,
                'insert into "Raw Ops"."Inventory Events" values (?, ?, ?, ?, ?)',
                row["product_id"],
                row["warehouse_id"],
                row["quantity"],
                row["is_deleted"],
                row["event_at"],
            )
        assert _dbt_run(root)
        available = _query(
            root, "select * from main.fct_inventory_available order by 1"
        )
        # p1 (12 units) was removed from w1; only p2's 7 remain there.
        assert available == (
            [("w1", 7), ("w2", 30)] if fixed else [("w1", 19), ("w2", 30)]
        )


UNION_STAR = (
    "select * from {{ ref('stg_card_payments') }}\n"
    "union all\n"
    "select * from {{ ref('stg_wallet_payments') }}\n"
)
UNION_EXPLICIT = (
    "select transaction_id, gross_amount, fee_amount, paid_at "
    "from {{ ref('stg_card_payments') }}\n"
    "union all\n"
    "select transaction_id, gross_amount, fee_amount, paid_at "
    "from {{ ref('stg_wallet_payments') }}\n"
)


@pytest.mark.parametrize("fixed", [False, True])
def test_positional_union_swaps_wallet_amounts_until_columns_are_explicit(
    monkeypatch: pytest.MonkeyPatch, fixed: bool
) -> None:
    spec = load_scenario_spec("train_union_positional_payment_columns")
    card = spec["sample_data"]["card_gateway_payments"]["rows"]
    wallet = spec["sample_data"]["wallet_gateway_payments"]["rows"]
    card_net = sum(r["gross_amount"] - r["fee_amount"] for r in card)
    wallet_net = sum(r["gross_amount"] - r["fee_amount"] for r in wallet)
    if fixed:
        spec = _with_file(
            spec, "models/int_all_payments.sql", UNION_STAR, UNION_EXPLICIT
        )
    with _workspace(spec, monkeypatch) as root:
        assert _dbt_run(root)
        [(net,)] = _query(root, "select net_amount from main.fct_daily_payment_net")
        expected = card_net + (wallet_net if fixed else -wallet_net)
        assert net == pytest.approx(expected)


@pytest.mark.parametrize("reverse_source_rows", [False, True])
def test_tie_breaker_picks_the_resolved_event_in_any_load_order(
    monkeypatch: pytest.MonkeyPatch, reverse_source_rows: bool
) -> None:
    spec = load_scenario_spec("train_window_tie_ticket_status")
    rows = spec["sample_data"]["support_ticket_status_events"]["rows"]
    t100 = [r for r in rows if r["ticket_id"] == "T100"]
    assert len(t100) == 2 and len({r["updated_at"] for r in t100}) == 1
    spec = _with_file(
        spec,
        "models/int_latest_ticket_status.sql",
        "order by updated_at desc\n",
        "order by updated_at desc, event_id desc\n",
    )
    if reverse_source_rows:
        spec["sample_data"]["support_ticket_status_events"]["rows"] = rows[::-1]
    with _workspace(spec, monkeypatch) as root:
        assert _dbt_run(root)
        assert _query(
            root,
            "select status, event_id from main.int_latest_ticket_status "
            "where ticket_id = 'T100'",
        ) == [("resolved", 41)]
        assert _query(root, "select backlog from main.rpt_support_backlog") == [(2,)]
