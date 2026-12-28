"""sql-traps taskset and env: answer an analytics question with one DuckDB query.

Each task is one trap on one seed's warehouse. The model sees the schema, a few sample
rows, and the question, and replies with one query in a ```sql block. ``finalize``
runs it read-only against that warehouse and a check warehouse from another seed;
the reward is 1 only if both results match gold.
"""

from __future__ import annotations

import asyncio
from typing import Any

import verifiers.v1 as vf
from pydantic import Field

from sql_traps.scoring import extract_sql, grade
from sql_traps.warehouse import TRAPS, build_spec, render_prompt

METRICS = ("sql_error", "timeout", "trap_hit", "trivial")


class SqlTrapsData(vf.TaskData):
    trap: str
    """Key in ``TRAPS``."""
    seed: int
    """Seed of the warehouse the prompt's sample rows come from."""


class SqlTrapsTask(vf.Task[SqlTrapsData]):
    @property
    def key(self) -> str:
        return f"{self.data.trap}-{self.data.seed}"

    async def finalize(self, trace: vf.Trace, runtime: vf.Runtime) -> None:
        """Grade the reply once and keep the result on the trace for scoring and review."""
        sql = extract_sql(trace.last_reply)
        trace.info["sql_traps"] = await asyncio.to_thread(
            grade, sql, self.data.trap, self.data.seed
        )

    @vf.reward(weight=1.0)
    async def execution_match(self, trace: vf.Trace) -> float:
        """1.0 iff the answer's rows match gold on both warehouses."""
        return trace.info["sql_traps"]["execution_match"]

    @vf.metric
    async def outcome(self, trace: vf.Trace) -> dict[str, float]:
        """Logged, not rewarded: ``sql_error`` (no block, or the query failed),
        ``timeout``, ``trap_hit`` (matches the naive query on both warehouses), and
        ``trivial`` (no rows, or a single 0, 1 or NULL)."""
        return {name: trace.info["sql_traps"][name] for name in METRICS}

    async def validate(self, runtime: vf.Runtime) -> bool:
        """Gold check: the spec validates, the gold query scores 1, and the naive
        query scores 0 with ``trap_hit``."""
        data = self.data
        from sql_traps.validate import validate_spec

        if errors := validate_spec(build_spec(data.trap, data.seed)):
            raise ValueError(f"invalid spec: {errors}")
        trap = TRAPS[data.trap]
        gold, naive = await asyncio.gather(
            *(
                asyncio.to_thread(grade, sql, data.trap, data.seed)
                for sql in (trap.gold_sql, trap.naive_sql)
            )
        )
        return gold["execution_match"] == 1.0 and (
            naive["execution_match"],
            naive["trap_hit"],
        ) == (0.0, 1.0)


class SqlTrapsConfig(vf.TasksetConfig):
    seeds_per_trap: int = 4
    """Tasks per trap, one per warehouse seed."""
    base_seed: int = Field(0, ge=0)
    """First warehouse seed; tasks use ``base_seed`` to ``base_seed + seeds_per_trap - 1``."""


class SqlTrapsTaskset(vf.Taskset[SqlTrapsTask, SqlTrapsConfig]):
    def load(self) -> list[SqlTrapsTask]:
        config = self.config
        tasks = []
        for trap in TRAPS.values():
            for seed in range(
                config.base_seed, config.base_seed + config.seeds_per_trap
            ):
                spec: dict[str, Any] = build_spec(trap.name, seed)
                data = SqlTrapsData(
                    id=spec["task_id"],
                    name=trap.title,
                    prompt=render_prompt(spec),
                    trap=trap.name,
                    seed=seed,
                )
                tasks.append(SqlTrapsTask(data, config.task))
        if not tasks:
            raise ValueError("seeds_per_trap must be at least 1")
        return tasks


class SqlTrapsEnvConfig(vf.SingleAgentEnvConfig):
    agent: vf.AgentConfig = vf.AgentConfig(
        harness={"id": "null"}, runtime=vf.SubprocessConfig(), max_turns=1
    )
    """A plain chat (the ``null`` harness with no tools) on the local subprocess
    runtime, one reply per question."""


class SqlTrapsEnv(vf.SingleAgentEnv, vf.Env[SqlTrapsEnvConfig]):
    """The single-agent env with sql-traps' defaults pinned.

    Harnesses that execute code are refused: a shell on the evaluator host could read
    the gold queries in this package or run SQL against a warehouse instead of
    answering from the schema.
    """

    def __init__(self, config: SqlTrapsEnvConfig) -> None:
        super().__init__(config)
        for role, harness_config in config.agent_harnesses().items():
            if vf.load_harness(harness_config).EXECUTES_CODE:
                raise ValueError(
                    f"sql-traps needs a harness that can't run code; {role!r} uses "
                    f"{harness_config.id!r}, which could read the gold queries. Use "
                    f"--env.{role}.harness.id null."
                )
