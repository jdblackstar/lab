"""Run gold incidents through native dbt: each documented failure must reproduce from the
bundled project and data, and the documented repair must remove it without touching
source rows."""

from __future__ import annotations

import copy
import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import duckdb
import pytest
from dbt.adapters.factory import reset_adapters
from dbt.cli.main import dbtRunner

from dbt_debugger.toolset import (
    cleanup_workspace,
    load_scenario_spec,
    materialize_workspace,
)


@contextmanager
def _workspace(spec: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    monkeypatch.setenv("DBT_SEND_ANONYMOUS_USAGE_STATS", "false")
    root = materialize_workspace(spec)
    try:
        yield root
    finally:
        reset_adapters()
        assert cleanup_workspace(root) is None


def _dbt(root: Path, command: str = "run", *extra: str) -> bool:
    result = dbtRunner().invoke(
        [
            command,
            "--project-dir",
            str(root / "project"),
            "--profiles-dir",
            str(root / ".internal" / "profiles"),
            "--no-use-colors",
            *extra,
        ]
    )
    return result.success


def _query(root: Path, sql: str, *params: Any) -> list[tuple[Any, ...]]:
    # dbtRunner keeps a read/write adapter connection open; open the file the same way.
    with duckdb.connect(str(root / ".internal" / "rollout.duckdb")) as con:
        return con.execute(sql, params).fetchall()


def _replace_once(path: Path, before: str, after: str) -> None:
    text = path.read_text()
    assert text.count(before) == 1
    path.write_text(text.replace(before, after))


LATE_MODEL = "models/intermediate/int_orders_incremental.sql"
LATE_PREDICATE = (
    "{% if is_incremental() %}\n"
    "where ingested_at > (select max(ingested_at) from {{ this }})\n"
    "{% endif %}\n"
)


@pytest.mark.parametrize("recovery", ["predicate_repair", "one_off_full_refresh"])
def test_late_arrival_restore_is_skipped_until_recovered(
    monkeypatch: pytest.MonkeyPatch, recovery: str
) -> None:
    """Only 5003 loads first; restored 5001/5002 keep old ingested_at and are skipped."""
    spec = load_scenario_spec("incremental_late_arriving_mart")
    record = spec["run_history"]["model_results"][1]
    source_rows = spec["sample_data"]["landing_orders_snapshot"]["rows"]
    initial = copy.deepcopy(spec)
    initial["sample_data"]["landing_orders_snapshot"]["rows"] = [
        row
        for row in source_rows
        if row["order_id"] in record["initial_run"]["source_order_ids"]
    ]
    target = "select order_id, amount, ingested_at from main.int_orders_incremental order by 1"
    with _workspace(initial, monkeypatch) as root:
        assert _dbt(root)
        before = _query(root, target)
        assert before == [(5003, 90.0, "2026-03-30T02:15:00Z")]
        for row in source_rows:
            if row["order_id"] in record["restore"]["added_order_ids"]:
                assert row["ingested_at"] == record["restore"]["preserved_ingested_at"]
                _query(
                    root,
                    "insert into landing.orders_snapshot values (?, ?, ?, ?)",
                    row["order_id"],
                    row["order_date"],
                    row["amount"],
                    row["ingested_at"],
                )

        assert _dbt(root)
        assert _query(root, target) == before
        assert _query(root, "select sum(daily_amount) from main.fct_orders_daily") == [
            (90.0,)
        ]

        model = root / "project" / LATE_MODEL
        if recovery == "predicate_repair":
            _replace_once(model, LATE_PREDICATE, "")
            assert _dbt(root)
        else:
            assert _dbt(root, "run", "--full-refresh")
        assert _query(root, target) == [
            (5001, 40.0, "2026-03-20T10:00:00Z"),
            (5002, 55.0, "2026-03-20T10:00:00Z"),
            (5003, 90.0, "2026-03-30T02:15:00Z"),
        ]
        total = _query(root, "select sum(daily_amount) from main.fct_orders_daily")[0][
            0
        ]
        assert total - 90.0 == record["subsequent_run"]["missing_amount"] == 95.0


@pytest.mark.parametrize("composite_key", [False, True])
@pytest.mark.parametrize("extra_unchanged_order", [False, True])
def test_incremental_segment_refresh_drops_siblings_only_with_bad_key(
    monkeypatch: pytest.MonkeyPatch, composite_key: bool, extra_unchanged_order: bool
) -> None:
    spec = copy.deepcopy(load_scenario_spec("config_unique_key_margin_segment"))
    rows = spec["sample_data"]["erp_order_margin"]["rows"]
    rows[0]["margin_amount"] = 350.0
    rows[0]["updated_at"] = "2026-03-31 01:00:00"
    if extra_unchanged_order:
        rows.append({**rows[0], "order_id": 7004, "margin_amount": 25.0})
    if composite_key:
        for entry in spec["dbt_project"]["files"]:
            if entry["path"] == "models/marts/fct_margin_by_segment.sql":
                entry["content"] = entry["content"].replace(
                    "config(materialized='incremental')",
                    "config(materialized='incremental', "
                    "unique_key=['margin_date', 'customer_segment'])",
                )
    with _workspace(spec, monkeypatch) as root:
        assert _dbt(root)
        assert _query(root, "select count(*) from main.fct_margin_by_segment") == [(3,)]
        _query(
            root,
            "update erp.order_margin set margin_amount = 400, "
            "updated_at = timestamp '2026-04-01 01:00:00' where order_id = 7001",
        )
        assert _dbt(root)
        expected = [
            ("2026-03-30", "enterprise", 425.0 if extra_unchanged_order else 400.0)
        ]
        if composite_key:
            expected.append(("2026-03-30", "smb", 150.0))
        expected.append(("2026-03-31", "enterprise", 300.0))
        assert (
            _query(
                root,
                "select margin_date, customer_segment, margin_amount "
                "from main.fct_margin_by_segment order by 1, 2",
            )
            == expected
        )


def test_refund_sign_repair_reconciles_to_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with _workspace(load_scenario_spec("refund_sign_net_revenue"), monkeypatch) as root:
        assert _dbt(root)
        source = _query(root, "select * from billing.ledger_entries order by entry_id")
        assert _query(root, "select net_revenue from main.fct_daily_net_revenue") == [
            (240.0,)
        ]
        assert _query(root, "select sum(amount_usd) from billing.ledger_entries") == [
            (160.0,)
        ]
        _replace_once(
            root / "project/models/marts/fct_daily_net_revenue.sql",
            "abs(amount_usd)",
            "amount_usd",
        )
        assert _dbt(root)
        assert _query(root, "select net_revenue from main.fct_daily_net_revenue") == [
            (160.0,)
        ]
        assert (
            _query(root, "select * from billing.ledger_entries order by entry_id")
            == source
        )


def test_macro_constant_argument_repair_restores_segment_rates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The macro's rates are right; only the call-site constant gives enterprise 0."""
    rates = (
        "select customer_segment, discount_amount / amount "
        "from main.int_deal_discounts order by deal_id"
    )
    with _workspace(load_scenario_spec("macro_var_discount_bug"), monkeypatch) as root:
        assert _dbt(root)
        source = _query(root, "select * from crm.deals order by deal_id")
        assert _query(root, rates) == [
            ("enterprise", 0.0),
            ("smb", 0.0),
            ("consumer", 0.0),
            ("consumer", 0.0),
            ("consumer", 0.0),
            ("consumer", 0.0),
            ("consumer", 0.0),
        ]
        _replace_once(
            root / "project/models/intermediate/int_deal_discounts.sql",
            "discount_rate(\"'consumer'\",",
            "discount_rate('customer_segment',",
        )
        assert _dbt(root)
        assert _query(root, rates) == [
            ("enterprise", 0.10),
            ("smb", 0.05),
            ("consumer", 0.0),
            ("consumer", 0.0),
            ("consumer", 0.0),
            ("consumer", 0.0),
            ("consumer", 0.0),
        ]
        assert _query(root, "select * from crm.deals order by deal_id") == source


FANOUT_FIX = """with o as (
    select * from {{ ref('stg_orders') }}
),
p as (
    select order_id, string_agg(promo_code, ', ' order by promo_code) as promo_code
    from {{ ref('stg_order_promos') }}
    group by order_id
)
select o.order_id, o.customer_id, o.order_date, o.amount, p.promo_code
from o
left join p on o.order_id = p.order_id
"""


def _fanout_observed(root: Path) -> tuple[Any, ...]:
    revenue = _query(root, "select sum(daily_revenue) from fct_daily_revenue")[0][0]
    duplicated = _query(
        root, "select order_id from int_order_lines group by 1 having count(*) > 1"
    )
    missing = _query(
        root,
        "select order_id from stg_orders except select order_id from int_order_lines",
    )
    return revenue, [r[0] for r in duplicated], [r[0] for r in missing]


@pytest.mark.parametrize("include_unpromoted_order", [False, True])
def test_join_fanout_downstream_bypass_keeps_failing_grain_tests(
    monkeypatch: pytest.MonkeyPatch, include_unpromoted_order: bool
) -> None:
    """Pointing the mart at stg_orders recovers revenue but not int_order_lines' grain;
    only repairing int_order_lines passes the declared tests."""
    spec = copy.deepcopy(load_scenario_spec("join_fanout_exec_revenue"))
    if include_unpromoted_order:
        spec["sample_data"]["raw_orders"]["rows"].append(
            {
                "order_id": 1003,
                "customer_id": 1,
                "order_date": "2026-03-30",
                "amount": 50.0,
            }
        )
    revenue = 250.0 if include_unpromoted_order else 200.0
    missing = [1003] if include_unpromoted_order else []
    with _workspace(spec, monkeypatch) as root:
        project = root / "project"
        mart = project / "models/marts/fct_daily_revenue.sql"
        original_mart = mart.read_text()
        assert _dbt(root)
        assert _fanout_observed(root) == (320.0, [1001], missing)

        mart.write_text(
            original_mart.replace("ref('int_order_lines')", "ref('stg_orders')")
        )
        assert _dbt(root)
        assert _fanout_observed(root) == (revenue, [1001], missing)
        assert not _dbt(root, "test")
        results = json.loads((project / "target/run_results.json").read_text())[
            "results"
        ]
        assert any(
            "unique_int_order_lines_order_id" in r["unique_id"]
            and r["status"] == "fail"
            for r in results
        )

        mart.write_text(original_mart)
        (project / "models/intermediate/int_order_lines.sql").write_text(FANOUT_FIX)
        assert _dbt(root)
        assert _fanout_observed(root) == (revenue, [], [])
        assert _dbt(root, "test")


def test_fiscal_gap_closes_by_aligning_report_windows_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with _workspace(
        load_scenario_spec("no_bug_fiscal_vs_calendar"), monkeypatch
    ) as root:
        assert _dbt(root)
        assert _dbt(root, "compile")
        report = (
            root / "project/target/compiled/debug_project/analyses/report_windows.sql"
        ).read_text()
        mart = _query(
            root, "select * from main.fct_revenue_daily order by revenue_date"
        )
        source = _query(root, "select * from erp.invoices order by invoice_id")
        assert sorted(_query(root, report)) == [
            ("board_fiscal", 7300.0),
            ("kpi_calendar", 12300.0),
        ]
        assert _query(
            root,
            "select sum(amount_usd) from erp.invoices where invoice_date = '2026-03-28'",
        ) == [(5000.0,)]
        assert _query(
            root, "select count(*) from erp.invoices where invoice_date = '2026-03-31'"
        ) == [(0,)]

        board = (
            "where cast(revenue_date as date) >= date '2026-03-29'\n"
            "      and cast(revenue_date as date) < date '2026-04-01'"
        )
        shared = (
            "where cast(revenue_date as date) >= date '2026-01-01'\n"
            "      and cast(revenue_date as date) < date '2026-03-31'"
        )
        assert report.count(board) == 1
        aligned = report.replace(board, shared)
        assert sorted(_query(root, aligned)) == [
            ("board_fiscal", 12300.0),
            ("kpi_calendar", 12300.0),
        ]
        assert (
            _query(root, "select * from main.fct_revenue_daily order by revenue_date")
            == mart
        )
        assert _query(root, "select * from erp.invoices order by invoice_id") == source
