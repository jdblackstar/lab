"""Grading through the task's real finalize and score hooks, plus generation."""

from __future__ import annotations

import asyncio
from copy import deepcopy

import pytest
import verifiers.v1 as vf

from sql_traps import scoring
from sql_traps.scoring import run_specs
from sql_traps.taskset import (
    SqlTrapsConfig,
    SqlTrapsEnv,
    SqlTrapsEnvConfig,
    SqlTrapsTask,
    SqlTrapsTaskset,
)
from sql_traps.validate import validate_spec
from sql_traps.warehouse import TRAPS, build_spec, generate_warehouse

TASKS = list(
    SqlTrapsTaskset(SqlTrapsConfig(id="sql-traps", seeds_per_trap=1, base_seed=5))
)


def _score(task: SqlTrapsTask, reply: str) -> vf.Trace:
    """Finalize and score *reply* as the task's rollout would."""
    trace = vf.Trace(
        task=vf.TraceTask(
            type="SqlTrapsTask", data=task.data, key=task.key, hash=task.hash
        ),
        agent=vf.AgentInfo(config=vf.AgentConfig(), name="test", trainable=False),
        root_reply=reply,
    )

    async def _run() -> None:
        await task.finalize(trace, None)
        await task.score(trace)

    asyncio.run(_run())
    return trace


def _reply(sql: str) -> str:
    return f"Here is the query.\n\n```sql\n{sql}\n```\n"


def _task(trap: str) -> SqlTrapsTask:
    return next(t for t in TASKS if t.data.trap == trap)


def _literal(rows: list[tuple]) -> str:
    """A query that returns *rows* as constants."""

    def value(v):
        return "NULL" if v is None else f"'{v}'" if isinstance(v, str) else repr(v)

    return (
        "SELECT * FROM (VALUES "
        + ", ".join("(" + ", ".join(value(v) for v in row) + ")" for row in rows)
        + ")"
    )


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t.key)
def test_gold_query_scores_one(task: SqlTrapsTask) -> None:
    trace = _score(task, _reply(TRAPS[task.data.trap].gold_sql))
    assert trace.reward == 1.0
    assert set(trace.rewards) == {"execution_match"}
    assert {
        k: trace.metrics[k] for k in ("sql_error", "timeout", "trap_hit", "trivial")
    } == {
        "sql_error": 0.0,
        "timeout": 0.0,
        "trap_hit": 0.0,
        "trivial": 0.0,
    }


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t.key)
def test_naive_query_scores_zero_and_hits_the_trap(task: SqlTrapsTask) -> None:
    trace = _score(task, _reply(TRAPS[task.data.trap].naive_sql))
    assert trace.reward == 0.0
    assert trace.metrics["trap_hit"] == 1.0
    assert trace.metrics["sql_error"] == 0.0


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t.key)
def test_literal_gold_answer_scores_zero(task: SqlTrapsTask) -> None:
    """The gold answer hard-coded for the prompt's warehouse fails on the check one."""
    spec = build_spec(task.data.trap, task.data.seed)
    gold = run_specs([spec], {"gold": spec["gold_sql"]})[0]["gold"].rows
    trace = _score(task, _reply(_literal(gold)))
    assert trace.info["sql_traps"]["matches_gold"] == [1.0, 0.0]
    assert trace.reward == 0.0


@pytest.mark.parametrize(
    ("reply", "metric"),
    [
        ("The answer is 42.", "sql_error"),
        (_reply("SELECT revenue FROM no_such_table"), "sql_error"),
        (_reply("DROP TABLE orders"), "sql_error"),
        (_reply("SELECT * FROM read_csv('/etc/passwd')"), "sql_error"),
        (_reply("SELECT count(*) FROM range(10000000000) a, range(10) b"), "timeout"),
        (_reply("SELECT NULL"), "trivial"),
        (_reply("SELECT 1; SELECT 2"), "sql_error"),
    ],
)
def test_failed_or_trivial_answers_score_zero(
    monkeypatch, reply: str, metric: str
) -> None:
    monkeypatch.setattr(scoring, "QUERY_TIMEOUT_S", 0.5)
    trace = _score(_task("fanout_revenue"), reply)
    assert trace.reward == 0.0
    assert trace.metrics[metric] == 1.0


def test_memory_hungry_answer_hits_the_cap() -> None:
    sql = "SELECT max(length(s)) FROM (SELECT list(range(i)) s FROM range(200000) t(i))"
    info = _score(_task("fanout_revenue"), _reply(sql)).info["sql_traps"]
    assert info["sql_error"] == 1.0
    assert "Out of Memory" in info["error"]


def test_rows_compare_as_sets_with_normalized_numbers() -> None:
    gold = [("2026-11-01", 7.0), ("2026-11-02", 4.0)]
    assert scoring.rows_match(
        [("2026-11-02", 4.0), ("2026-11-01", 7.0), ("2026-11-01", 7.0)], gold
    )
    assert scoring.rows_match([(24.505,)], [(24.51,)])
    assert not scoring.rows_match([(24.49,)], [(24.51,)])
    assert not scoring.rows_match([(7.0, "2026-11-01")], [("2026-11-01", 7.0)])


def test_generation_is_deterministic_per_seed() -> None:
    assert generate_warehouse(11) == generate_warehouse(11)
    assert generate_warehouse(11) != generate_warehouse(12)
    first, again = (
        list(SqlTrapsTaskset(SqlTrapsConfig(id="sql-traps", seeds_per_trap=2)))
        for _ in range(2)
    )
    assert [t.data for t in first] == [t.data for t in again]
    trap = TASKS[0].data.trap
    sql = TRAPS[trap].gold_sql
    assert scoring.grade(sql, trap, 5)["seeds"] == scoring.grade(sql, trap, 5)["seeds"]


@pytest.mark.parametrize("trap", sorted(TRAPS))
def test_validator_accepts_generated_specs(trap: str) -> None:
    assert validate_spec(build_spec(trap, 0)) == []


def test_validator_flags_a_dead_trap_and_schema_drift() -> None:
    spec = deepcopy(build_spec("null_average", 0))
    spec["naive_sql"] = spec["gold_sql"]
    assert any("trap is not live" in e for e in validate_spec(spec))
    spec["unexpected"] = 1
    spec["warehouse"]["tables"]["orders"]["columns"][0]["type"] = "money"
    errors = validate_spec(spec)
    assert any("schema:" in e and "unexpected" in e for e in errors)
    assert any("schema warehouse.tables.orders.columns.0.type" in e for e in errors)


@pytest.mark.parametrize(
    "task", [t for t in TASKS if TRAPS[t.data.trap].also_wrong], ids=lambda t: t.key
)
def test_other_plausible_wrong_answers_score_zero(task: SqlTrapsTask) -> None:
    """A fixed New York offset (ignoring DST) and a period-based refund total miss."""
    for sql in TRAPS[task.data.trap].also_wrong:
        assert _score(task, _reply(sql)).reward == 0.0


def test_env_refuses_harnesses_that_run_code() -> None:
    SqlTrapsEnv(SqlTrapsEnvConfig(taskset={"id": "sql-traps"}))
    with pytest.raises(ValueError, match="can't run code"):
        SqlTrapsEnv(
            SqlTrapsEnvConfig(
                taskset={"id": "sql-traps"}, agent={"harness": {"id": "bash"}}
            )
        )
