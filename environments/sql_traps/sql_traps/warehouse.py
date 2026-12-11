"""Seeded DuckDB warehouses and the trap questions asked about them.

``generate_warehouse(seed)`` builds the same five tables (customers, orders, line
items, refunds, events) for every seed; only the rows change. Each ``Trap`` is one
analytics question with a gold query and the naive query a careless analyst writes.
``build_spec`` bundles one trap with one seed's warehouse as a JSON-able task spec,
which ``sql_traps.validate`` checks against ``task.schema.json``.
"""

from __future__ import annotations

import csv
import random
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

import duckdb

REGIONS = ("north", "south", "east", "west")
CATEGORIES = ("hardware", "software", "service")
EVENT_TYPES = ("page_view", "add_to_cart", "checkout")
N_CUSTOMERS, N_ORDERS, N_EVENTS = 40, 600, 1500
ORDERS_FROM, ORDER_DAYS = datetime(2026, 9, 1), 91
"""Orders are placed between 2026-09-01 and 2026-11-30 (UTC)."""
EVENTS_FROM, EVENT_DAYS = datetime(2026, 10, 15), 47
"""Events happen between 2026-10-15 and 2026-11-30 (UTC)."""
PINNED_ORDERS = {
    N_ORDERS - 1: datetime(2026, 11, 1, 4, 30),
    N_ORDERS: datetime(2026, 11, 7, 4, 30),
}
"""Completed orders placed at these UTC times in every warehouse. The first is 00:30
on Nov 1 in New York (still EDT), the second 23:30 on Nov 6 (EST), so a fixed UTC-5 or
UTC-4 offset puts one of them on the wrong New York day."""

COLUMNS: dict[str, list[tuple[str, str, str]]] = {
    "customers": [
        ("customer_id", "integer", "Primary key."),
        ("name", "string", "Customer display name."),
        ("region", "string", "Sales region: north, south, east or west."),
        ("signup_date", "date", "Date the customer signed up."),
    ],
    "orders": [
        ("order_id", "integer", "Primary key; one row per order."),
        ("customer_id", "integer", "References customers.customer_id."),
        ("ordered_at", "timestamp", "When the order was placed, in UTC."),
        ("status", "string", "completed or cancelled."),
        ("amount", "numeric", "Order total in USD, after any discount."),
        ("discount", "numeric", "Discount in USD; NULL when no discount was applied."),
    ],
    "line_items": [
        ("line_item_id", "integer", "Primary key; one row per product line."),
        ("order_id", "integer", "References orders.order_id; an order has 1+ lines."),
        ("category", "string", "Product category: hardware, software or service."),
        ("quantity", "integer", "Units on this line."),
        ("unit_price", "numeric", "Price per unit in USD."),
    ],
    "refunds": [
        ("refund_id", "integer", "Primary key."),
        ("order_id", "integer", "References orders.order_id; at most one per order."),
        ("refunded_at", "timestamp", "When the refund was issued, in UTC."),
        ("amount", "numeric", "Refunded amount in USD."),
    ],
    "events": [
        (
            "event_id",
            "string",
            "Identifies one real event. The pipeline delivers events at least once, "
            "so one event can appear in more than one row.",
        ),
        ("customer_id", "integer", "References customers.customer_id."),
        ("event_type", "string", "page_view, add_to_cart or checkout."),
        ("occurred_at", "timestamp", "When the event happened, in UTC."),
        ("ingested_at", "timestamp", "When this row was loaded, in UTC."),
    ],
}
"""Every table's columns as ``(name, type, description)``; the same for every seed."""

DUCKDB_TYPES = {
    "string": "VARCHAR",
    "integer": "BIGINT",
    "numeric": "DOUBLE",
    "timestamp": "TIMESTAMP",
    "date": "DATE",
    "boolean": "BOOLEAN",
}
_NULL = "\\N"


def _ts(value: datetime) -> str:
    return value.isoformat(sep=" ")


def generate_warehouse(seed: int) -> dict[str, Any]:
    """Return one seed's warehouse as ``{"tables": {name: {"columns", "rows"}}}``,
    with dates and timestamps as ISO strings so the spec stays JSON."""
    rng = random.Random(seed)
    rows: dict[str, list[dict[str, Any]]] = {name: [] for name in COLUMNS}
    for customer_id in range(1, N_CUSTOMERS + 1):
        signup = date(2025, 1, 1) + timedelta(days=rng.randrange(600))
        rows["customers"].append(
            {
                "customer_id": customer_id,
                "name": f"Customer {customer_id:03d}",
                "region": rng.choice(REGIONS),
                "signup_date": signup.isoformat(),
            }
        )
    line_id = refund_id = 0
    for order_id in range(1, N_ORDERS + 1):
        ordered_at = ORDERS_FROM + timedelta(seconds=rng.randrange(ORDER_DAYS * 86400))
        status = "cancelled" if rng.random() < 0.1 else "completed"
        if order_id in PINNED_ORDERS:
            ordered_at, status = PINNED_ORDERS[order_id], "completed"
        subtotal = 0.0
        for _ in range(rng.choice((1, 1, 2, 2, 3, 4))):
            line_id += 1
            quantity, unit_price = rng.randint(1, 5), round(rng.uniform(5, 200), 2)
            subtotal += quantity * unit_price
            rows["line_items"].append(
                {
                    "line_item_id": line_id,
                    "order_id": order_id,
                    "category": rng.choices(CATEGORIES, weights=(3, 2, 1))[0],
                    "quantity": quantity,
                    "unit_price": unit_price,
                }
            )
        discount = (
            round(subtotal * rng.choice((0.05, 0.1, 0.2)), 2)
            if rng.random() < 0.4
            else None
        )
        amount = round(subtotal - (discount or 0.0), 2)
        rows["orders"].append(
            {
                "order_id": order_id,
                "customer_id": rng.randint(1, N_CUSTOMERS),
                "ordered_at": _ts(ordered_at),
                "status": status,
                "amount": amount,
                "discount": discount,
            }
        )
        if status == "completed" and rng.random() < 0.15:
            refund_id += 1
            delay = timedelta(seconds=rng.randrange(86400, 40 * 86400))
            rows["refunds"].append(
                {
                    "refund_id": refund_id,
                    "order_id": order_id,
                    "refunded_at": _ts(ordered_at + delay),
                    "amount": round(amount * rng.choice((0.25, 0.5, 1.0)), 2),
                }
            )
    for i in range(1, N_EVENTS + 1):
        occurred = EVENTS_FROM + timedelta(seconds=rng.randrange(EVENT_DAYS * 86400))
        event = {
            "event_id": f"evt_{i:05d}",
            "customer_id": rng.randint(1, N_CUSTOMERS),
            "event_type": rng.choices(EVENT_TYPES, weights=(5, 3, 2))[0],
            "occurred_at": _ts(occurred),
            "ingested_at": _ts(occurred + timedelta(seconds=rng.randint(5, 600))),
        }
        rows["events"].append(event)
        if rng.random() < 0.15:  # a redelivery of the same event
            late = timedelta(seconds=rng.randint(601, 7200))
            rows["events"].append({**event, "ingested_at": _ts(occurred + late)})
    return {
        "tables": {
            name: {
                "columns": [
                    {"name": n, "type": t, "description": d} for n, t, d in columns
                ],
                "rows": rows[name],
            }
            for name, columns in COLUMNS.items()
        }
    }


def build_database(warehouse: dict[str, Any], path: Path) -> None:
    """Write *warehouse* to a new DuckDB file at *path*.

    The typed loader is adapted from ``_load_sample_tables`` in
    ``environments/dbt_debugger/dbt_debugger/toolset.py``."""
    con = duckdb.connect(str(path))
    try:
        for name, table in warehouse["tables"].items():
            columns = [c["name"] for c in table["columns"]]
            col_defs = ", ".join(
                f'"{c["name"]}" {DUCKDB_TYPES.get(c["type"].lower().strip(), "VARCHAR")}'
                for c in table["columns"]
            )
            con.execute(f'CREATE OR REPLACE TABLE "{name}" ({col_defs})')
            # Bulk-load through a CSV: binding Python values as parameters costs
            # about 0.1 ms each, over a second per warehouse.
            csv_path = path.with_name(f"{path.stem}.{name}.csv")
            with csv_path.open("w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(columns)
                for row in table["rows"]:
                    writer.writerow(
                        _NULL if row.get(n) is None else row[n] for n in columns
                    )
            con.execute(
                f"COPY \"{name}\" FROM '{csv_path}' (HEADER, NULLSTR '{_NULL}')"
            )
            csv_path.unlink()
    finally:
        con.close()


# -- traps ----------------------------------------------------------------------------


def _october(alias: str = "") -> str:
    """A filter for October 2026 (UTC) on ``ordered_at``."""
    col = f"{alias}ordered_at"
    return f"{col} >= TIMESTAMP '2026-10-01' AND {col} < TIMESTAMP '2026-11-01'"


@dataclass(frozen=True)
class Trap:
    name: str
    title: str
    question: str
    gold_sql: str
    naive_sql: str
    """What a careless analyst writes: it runs, and its answer is wrong."""
    also_wrong: tuple[str, ...] = ()
    """Other plausible wrong answers; the validator checks that each misses gold."""


TRAPS = {
    trap.name: trap
    for trap in (
        Trap(
            name="fanout_revenue",
            title="Join fan-out double-counts revenue",
            question=(
                "What was the total revenue (the sum of order amounts) of completed "
                "orders placed in October 2026 (UTC) that include at least one "
                "hardware line item? Round to 2 decimal places."
            ),
            gold_sql=(
                "SELECT sum(o.amount) AS revenue\n"
                "FROM orders AS o\n"
                f"WHERE o.status = 'completed' AND {_october('o.')}\n"
                "  AND EXISTS (SELECT 1 FROM line_items AS li\n"
                "              WHERE li.order_id = o.order_id AND li.category = 'hardware')"
            ),
            naive_sql=(
                "SELECT sum(o.amount) AS revenue\n"
                "FROM orders AS o JOIN line_items AS li ON li.order_id = o.order_id\n"
                f"WHERE o.status = 'completed' AND {_october('o.')}\n"
                "  AND li.category = 'hardware'"
            ),
        ),
        Trap(
            name="null_average",
            title="NULLs skew an average",
            question=(
                "What was the average discount, in USD, per completed order placed in "
                "October 2026 (UTC)? Round to 2 decimal places."
            ),
            gold_sql=(
                "SELECT avg(coalesce(discount, 0)) AS avg_discount\n"
                f"FROM orders WHERE status = 'completed' AND {_october()}"
            ),
            naive_sql=(
                "SELECT avg(discount) AS avg_discount\n"
                f"FROM orders WHERE status = 'completed' AND {_october()}"
            ),
        ),
        Trap(
            name="duplicate_events",
            title="Duplicate events need deduping",
            question="How many checkout events happened in November 2026 (UTC)?",
            gold_sql=(
                "SELECT count(DISTINCT event_id) AS checkouts FROM events\n"
                "WHERE event_type = 'checkout'\n"
                "  AND occurred_at >= TIMESTAMP '2026-11-01' "
                "AND occurred_at < TIMESTAMP '2026-12-01'"
            ),
            naive_sql=(
                "SELECT count(*) AS checkouts FROM events\n"
                "WHERE event_type = 'checkout'\n"
                "  AND occurred_at >= TIMESTAMP '2026-11-01' "
                "AND occurred_at < TIMESTAMP '2026-12-01'"
            ),
        ),
        Trap(
            name="utc_day_boundary",
            title="UTC vs local day boundary",
            question=(
                "The store reports by New York calendar day (time zone "
                "America/New_York). For each New York day from 2026-11-01 through "
                "2026-11-07, how many completed orders were placed? Return one row per "
                "day with the date and the count; days with no orders can be left out."
            ),
            gold_sql=(
                "SELECT day, count(*) AS orders FROM (\n"
                "  SELECT CAST(timezone('America/New_York', ordered_at AT TIME ZONE 'UTC')"
                " AS DATE) AS day\n"
                "  FROM orders WHERE status = 'completed')\n"
                "WHERE day BETWEEN DATE '2026-11-01' AND DATE '2026-11-07'\n"
                "GROUP BY day"
            ),
            naive_sql=(
                "SELECT CAST(ordered_at AS DATE) AS day, count(*) AS orders FROM orders\n"
                "WHERE status = 'completed'\n"
                "  AND CAST(ordered_at AS DATE) BETWEEN DATE '2026-11-01' "
                "AND DATE '2026-11-07'\n"
                "GROUP BY day"
            ),
            also_wrong=tuple(
                # A fixed offset ignores the DST change on Nov 1.
                f"SELECT day, count(*) AS orders FROM (\n"
                f"  SELECT CAST(ordered_at - INTERVAL {hours} HOUR AS DATE) AS day\n"
                "  FROM orders WHERE status = 'completed')\n"
                "WHERE day BETWEEN DATE '2026-11-01' AND DATE '2026-11-07'\n"
                "GROUP BY day"
                for hours in (4, 5)
            ),
        ),
        Trap(
            name="late_refund",
            title="Refund lands after month end",
            question=(
                "What was the net revenue of completed orders placed in October 2026 "
                "(UTC): their order amounts minus the refunds on those orders? Round "
                "to 2 decimal places."
            ),
            gold_sql=(
                "SELECT sum(o.amount) - coalesce(sum(r.amount), 0) AS net\n"
                "FROM orders AS o LEFT JOIN refunds AS r ON r.order_id = o.order_id\n"
                f"WHERE o.status = 'completed' AND {_october('o.')}"
            ),
            naive_sql=(
                "SELECT sum(o.amount) - coalesce(sum(r.amount), 0) AS net\n"
                "FROM orders AS o LEFT JOIN refunds AS r ON r.order_id = o.order_id\n"
                "  AND r.refunded_at < TIMESTAMP '2026-11-01'\n"
                f"WHERE o.status = 'completed' AND {_october('o.')}"
            ),
            also_wrong=(
                # Period instead of cohort: refunds issued in October, on any order.
                "SELECT (SELECT sum(amount) FROM orders\n"
                f"        WHERE status = 'completed' AND {_october()})\n"
                "     - (SELECT coalesce(sum(amount), 0) FROM refunds\n"
                "        WHERE refunded_at >= TIMESTAMP '2026-10-01'"
                " AND refunded_at < TIMESTAMP '2026-11-01') AS net",
            ),
        ),
    )
}


@lru_cache(maxsize=64)
def build_spec(trap: str, seed: int) -> dict[str, Any]:
    """One task: a trap plus one seed's warehouse. The cached dict is shared; do not
    mutate it."""
    t = TRAPS[trap]
    return {
        "schema_version": 1,
        "task_id": f"{trap}-{seed}",
        "trap": trap,
        "question": t.question,
        "gold_sql": t.gold_sql,
        "naive_sql": t.naive_sql,
        "seed": seed,
        "warehouse": generate_warehouse(seed),
    }


SAMPLE_ROWS = 4

PROMPT = """\
You are an analytics engineer answering a question from a DuckDB warehouse.

Tables:
{schema}

The first {n} rows of each table (the real tables have many more rows):
{samples}

Question: {question}

Reply with exactly one DuckDB SQL query in a ```sql code block. It runs read-only \
against the full warehouse, and the rows it returns are your answer.
"""


def render_prompt(spec: dict[str, Any]) -> str:
    """The model's prompt: schema, a few sample rows, and the question (no answers)."""
    schema, samples = [], []
    for name, table in spec["warehouse"]["tables"].items():
        schema.append(name)
        schema += [
            f"  {c['name']} {DUCKDB_TYPES[c['type']]} -- {c['description']}"
            for c in table["columns"]
        ]
        columns = [c["name"] for c in table["columns"]]
        samples.append(f"{name}:\n| " + " | ".join(columns) + " |")
        for row in table["rows"][:SAMPLE_ROWS]:
            values = ("NULL" if row[c] is None else str(row[c]) for c in columns)
            samples.append("| " + " | ".join(values) + " |")
    return PROMPT.format(
        schema="\n".join(schema),
        n=SAMPLE_ROWS,
        samples="\n".join(samples),
        question=spec["question"],
    )
