"""Run train scenarios through native dbt: every bundled project builds, and the no-bug
timezone case's gap comes from the report's timezone alone."""

from __future__ import annotations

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
def _workspace(scenario_id: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    monkeypatch.setenv("DBT_SEND_ANONYMOUS_USAGE_STATS", "false")
    root = materialize_workspace(load_scenario_spec(scenario_id))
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


def _query(root: Path, sql: str) -> list[tuple[Any, ...]]:
    # dbtRunner keeps a read/write adapter connection open; open the file the same way.
    with duckdb.connect(str(root / ".internal" / "rollout.duckdb")) as con:
        return con.execute(sql).fetchall()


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
