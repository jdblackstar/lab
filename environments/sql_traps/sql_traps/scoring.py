"""Run SQL read-only against seeded warehouses and grade an answer against gold.

The reward is 1 only when the answer's rows match the gold query's rows on two
warehouses with the same schema: the one the prompt's sample rows came from, and a
check warehouse from another seed whose gold answer differs. A literal answer read off
the sample rows or guessed therefore fails on one of them.
"""

from __future__ import annotations

import re
import tempfile
import threading
from dataclasses import dataclass
from datetime import date, datetime, time, timezone
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

import duckdb

from sql_traps.warehouse import TRAPS, build_database, build_spec

QUERY_TIMEOUT_S = 10.0
MAX_ROWS = 10_000
"""An answer returning more rows than this is an error, not a result."""
TOLERANCE = 0.005 + 1e-9
"""Numbers match within half a cent, so an answer rounded to 2 decimals matches an
unrounded one."""
CHECK_SEED_OFFSET = 1_000_000
MAX_CHECK_SEEDS = 20
_LOCK_DOWN = (
    "SET TimeZone = 'UTC'",
    "SET enable_external_access = false",
    "SET memory_limit = '512MB'",
    "SET lock_configuration = true",
)
"""TIMESTAMPTZ casts read in UTC; then no files, extensions or settings changes, and
at most 512 MB per query so concurrent graders can't exhaust the machine's memory.
TimeZone is set after connecting because ICU can't autoload during connect."""
_SQL_BLOCK = re.compile(r"```sql[^\S\n]*\n?(.*?)```", re.DOTALL | re.IGNORECASE)

Row = tuple[Any, ...]


@dataclass(frozen=True)
class QueryResult:
    rows: list[Row] | None
    """Normalized result rows; None when the query failed."""
    error: str | None = None
    timed_out: bool = False


def extract_sql(reply: str) -> str | None:
    """The first ```sql block in *reply*, or None if there is none or it is empty."""
    found = _SQL_BLOCK.search(reply or "")
    sql = found.group(1).strip() if found else ""
    return sql or None


def _normalize(value: Any) -> Any:
    """Numbers become floats (``1`` equals ``1.0``); dates and timestamps become ISO
    strings, a timestamp at midnight the same as its date. A tz-aware timestamp at
    midnight is converted to UTC wall clock first, so it equals its UTC date too;
    no trap's gold query returns a TIMESTAMPTZ."""
    if value is None or isinstance(value, str):
        return value
    if isinstance(value, (bool, int, float, Decimal)):
        return round(float(value), 6)
    if isinstance(value, datetime):
        midnight = value.time() == time()
        if midnight:
            wall = value.astimezone(timezone.utc) if value.tzinfo is not None else value
            return wall.date().isoformat()
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def run_query(path: Path, sql: str) -> QueryResult:
    """Run *sql* on a read-only connection to *path*, interrupted after
    ``QUERY_TIMEOUT_S``."""
    timeout_s = QUERY_TIMEOUT_S
    con = duckdb.connect(str(path), read_only=True, config={"threads": 1})
    for statement in _LOCK_DOWN:
        con.execute(statement)
    timer = threading.Timer(timeout_s, con.interrupt)
    timer.start()
    try:
        if len(con.extract_statements(sql)) != 1:
            return QueryResult(None, "the answer must be exactly one SQL statement")
        rows = con.execute(sql).fetchmany(MAX_ROWS + 1)
    except duckdb.InterruptException:
        return QueryResult(None, f"timed out after {timeout_s:g}s", timed_out=True)
    except duckdb.Error as exc:
        return QueryResult(None, f"{type(exc).__name__}: {exc}")
    finally:
        timer.cancel()
        con.close()
    if len(rows) > MAX_ROWS:
        return QueryResult(None, f"returned more than {MAX_ROWS} rows")
    return QueryResult([tuple(_normalize(v) for v in row) for row in rows])


def _sort_key(row: Row) -> tuple:
    return tuple(
        (0, 0.0, "")
        if v is None
        else (1, v, "")
        if isinstance(v, float)
        else (2, 0.0, str(v))
        for v in row
    )


def rows_match(a: list[Row], b: list[Row]) -> bool:
    """Compare results as sets of rows (order and duplicates ignored, column order
    kept, column names ignored), numbers within ``TOLERANCE``."""
    left, right = (sorted(set(rows), key=_sort_key) for rows in (a, b))
    return len(left) == len(right) and all(
        len(x) == len(y)
        and all(
            abs(u - v) <= TOLERANCE
            if isinstance(u, float) and isinstance(v, float)
            else u == v
            for u, v in zip(x, y)
        )
        for x, y in zip(left, right)
    )


def is_trivial(rows: list[Row]) -> bool:
    """No rows, or a single 0, 1 or NULL."""
    return not rows or (
        len(rows) == 1 and len(rows[0]) == 1 and rows[0][0] in (None, 0.0, 1.0)
    )


def run_specs(
    specs: list[dict[str, Any]], queries: dict[str, str]
) -> list[dict[str, QueryResult]]:
    """Run each named query on each spec's warehouse, built in a temporary directory."""
    with tempfile.TemporaryDirectory(prefix="sql_traps_") as tmp:
        results = []
        for spec in specs:
            path = Path(tmp) / f"{spec['seed']}.duckdb"
            build_database(spec["warehouse"], path)
            results.append(
                {name: run_query(path, sql) for name, sql in queries.items()}
            )
        return results


class NoCheckSeedError(RuntimeError):
    """No warehouse in the check window has a gold answer different from the task's."""


@lru_cache(maxsize=256)
def check_seed(trap: str, seed: int) -> int:
    """The first seed from ``seed + CHECK_SEED_OFFSET`` on whose gold answer differs
    from *seed*'s, so no single literal answer matches both warehouses. Raises
    ``NoCheckSeedError`` when none of the ``MAX_CHECK_SEEDS`` candidates differs."""
    gold_sql = TRAPS[trap].gold_sql

    def gold(s: int) -> list[Row]:
        result = run_specs([build_spec(trap, s)], {"gold": gold_sql})[0]["gold"]
        if result.rows is None:
            raise RuntimeError(f"gold query failed for {trap}-{s}: {result.error}")
        return result.rows

    first = gold(seed)
    for candidate in range(
        seed + CHECK_SEED_OFFSET, seed + CHECK_SEED_OFFSET + MAX_CHECK_SEEDS
    ):
        if not rows_match(gold(candidate), first):
            return candidate
    raise NoCheckSeedError(
        f"no check seed changes the gold answer of {trap}-{seed} within "
        f"{MAX_CHECK_SEEDS} seeds past seed + {CHECK_SEED_OFFSET}"
    )


def grade(sql: str | None, trap: str, seed: int) -> dict[str, Any]:
    """Grade one answer (None when the reply had no ```sql block) on the task's
    warehouse and its ``check_seed`` warehouse. When no check warehouse differs from
    the task's gold answer the reply is scored ``sql_error`` instead of raising."""
    try:
        check = check_seed(trap, seed)
    except NoCheckSeedError as exc:
        return {
            "sql": sql,
            "seeds": [seed],
            "execution_match": 0.0,
            "sql_error": 1.0,
            "timeout": 0.0,
            "trap_hit": 0.0,
            "trivial": 0.0,
            "matches_gold": [],
            "error": str(exc),
        }
    seeds = [seed, check]
    info: dict[str, Any] = {
        "sql": sql,
        "seeds": seeds,
        "execution_match": 0.0,
        "sql_error": 0.0,
        "timeout": 0.0,
        "trap_hit": 0.0,
        "trivial": 0.0,
        "matches_gold": [],
        "error": None,
    }
    if sql is None:
        return {**info, "sql_error": 1.0, "error": "no ```sql block in the reply"}
    t = TRAPS[trap]
    queries = {"gold": t.gold_sql, "naive": t.naive_sql, "answer": sql}
    specs = [build_spec(trap, s) for s in seeds]
    results = run_specs(specs, queries)
    for s, result in zip(seeds, results):
        if result["gold"].rows is None:
            raise RuntimeError(
                f"gold query failed for {trap}-{s}: {result['gold'].error}"
            )
    failed = next((r["answer"] for r in results if r["answer"].rows is None), None)
    if failed is not None:
        key = "timeout" if failed.timed_out else "sql_error"
        return {**info, key: 1.0, "error": failed.error}
    matches = [rows_match(r["answer"].rows, r["gold"].rows) for r in results]
    return {
        **info,
        "execution_match": float(all(matches)),
        "trap_hit": float(
            all(rows_match(r["answer"].rows, r["naive"].rows) for r in results)
        ),
        "trivial": float(is_trivial(results[0]["answer"].rows)),
        "matches_gold": [float(m) for m in matches],
    }
