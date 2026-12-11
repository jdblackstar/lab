"""Validate generated task specs against the JSON Schema and the trap rules.

Run from this environment's directory:

    python -m sql_traps.validate [num_seeds]

Each spec is checked against ``task.schema.json`` first; the checks below assume the
schema passed and verify what a schema cannot: that rows use declared columns, that
the gold and naive queries run, that the naive query gets a different answer (the trap
is live on this warehouse), and that the gold answer is not trivial. The pattern
follows ``environments/dbt_debugger/validation/validate_scenarios.py``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from sql_traps.scoring import is_trivial, rows_match, run_specs
from sql_traps.warehouse import COLUMNS, TRAPS, build_spec

SCHEMA = Draft202012Validator(
    json.loads(
        (Path(__file__).resolve().parent / "task.schema.json").read_text("utf-8")
    )
)


def _schema_errors(spec: dict[str, Any]) -> list[str]:
    errors = sorted(
        (".".join(str(part) for part in error.absolute_path), error.message)
        for error in SCHEMA.iter_errors(spec)
    )
    return [f"schema {loc}: {msg}" if loc else f"schema: {msg}" for loc, msg in errors]


def validate_spec(spec: dict[str, Any]) -> list[str]:
    """Return a list of error strings for one task spec."""
    errors = _schema_errors(spec)
    if errors:
        return errors
    if spec["trap"] not in TRAPS:
        errors.append(f"unknown trap {spec['trap']!r}")
    if spec["task_id"] != f"{spec['trap']}-{spec['seed']}":
        errors.append(f"task_id {spec['task_id']!r} must be '<trap>-<seed>'")
    tables = spec["warehouse"]["tables"]
    if sorted(tables) != sorted(COLUMNS):
        errors.append(f"tables {sorted(tables)} must be {sorted(COLUMNS)}")
    for name, table in tables.items():
        columns = {column["name"] for column in table["columns"]}
        for i, row in enumerate(table["rows"]):
            if unknown := sorted(set(row) - columns):
                errors.append(f"{name}.rows[{i}] has unknown keys {unknown!r}")
    if "```" in spec["question"]:
        errors.append("question must not contain triple-backtick fences")
    if errors:
        return errors

    also_wrong = {
        f"also_wrong[{i}]": sql for i, sql in enumerate(TRAPS[spec["trap"]].also_wrong)
    }
    result = run_specs(
        [spec], {"gold": spec["gold_sql"], "naive": spec["naive_sql"], **also_wrong}
    )[0]
    gold, naive = result["gold"], result["naive"]
    for name, query in (("gold", gold), ("naive", naive)):
        if query.rows is None:
            errors.append(f"{name}_sql failed: {query.error}")
    if errors:
        return errors
    if rows_match(gold.rows, naive.rows):
        errors.append("naive_sql gets the gold answer, so the trap is not live")
    for name in also_wrong:
        if result[name].rows is None:
            errors.append(f"{name} failed: {result[name].error}")
        elif rows_match(gold.rows, result[name].rows):
            errors.append(f"{name} gets the gold answer")
    if is_trivial(gold.rows):
        errors.append(f"gold answer is trivial: {gold.rows!r}")
    return errors


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    num_seeds = int(args[0]) if args else 10
    failures = []
    for trap in TRAPS:
        for seed in range(num_seeds):
            failures += [
                f"{trap}-{seed}: {e}" for e in validate_spec(build_spec(trap, seed))
            ]
    if failures:
        print("Validation failed:", file=sys.stderr)
        for line in failures:
            print(f"  - {line}", file=sys.stderr)
        return 1
    print(f"OK: {len(TRAPS)} traps x {num_seeds} seeds")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
