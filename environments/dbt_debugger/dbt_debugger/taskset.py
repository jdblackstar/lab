"""dbt-debugger taskset: diagnose seeded dbt incidents with scoped tools and cited evidence.

Each task is one bundled scenario from the gold split (default) or the train split. Its
rollout gets a fresh dbt + DuckDB workspace behind ``DbtDebuggerToolset``; the agent
investigates, stores evidence, and submits a structured diagnosis, which is scored
deterministically against the scenario's ``rubric_hints`` (no LLM judge).
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any, Literal

import verifiers.v1 as vf
from dbt_debugger.scoring import Audit, project_files, score_diagnosis
from dbt_debugger.toolset import (
    SPLIT_DIRS,
    DbtDebuggerState,
    DbtDebuggerToolset,
    load_scenario_spec,
)

MAX_TURNS = 20
"""Default model-turn cap per rollout (v0's ``max_turns``)."""

AUDIT_METRICS = (
    "strict_pass has_bug_match buggy_models_match diagnosis_variant_ok root_cause_coverage "
    "fix_coverage required_evidence_coverage forbidden_ok no_bug_semantic_partial"
).split()
"""Audit fields reported as metrics (booleans as 0/1)."""

PROMPT = (
    "You are a senior analytics engineer debugging a dbt project in a local sandbox.\n"
    "You have tools to inspect project files, explore supporting debug context, run "
    "bounded dbt commands, read build artifacts under target/, and submit a structured "
    "diagnosis.\n"
    "Start by exploring the workspace with the tools rather than assuming where the "
    "issue lives.\n"
    "As you investigate, store evidence with the dedicated evidence tools:\n"
    "- add_file_evidence(path, start_line, end_line) for project SQL/YAML files\n"
    "- add_sample_rows_evidence(table, match_json, min_rows) for facts from "
    "debug_context/sample_data.json\n"
    "- add_run_history_evidence(...) for facts from debug_context/run_history.json\n"
    "- list_collected_evidence() if you want to review what is stored so far\n"
    "When you are ready, call submit_diagnosis with: has_bug (whether the dbt project "
    "has a defect), root_cause, buggy_models (models that must change to fix a real bug; "
    'use an empty list when has_bug is false), and fix (or "No fix needed — ..." when '
    "there is no dbt bug). submit_diagnosis uses the evidence you already collected.\n"
    "If an evidence tool or submit_diagnosis returns an error, correct the payload and "
    "try again.\n\n"
    "Stakeholder report:\n{message}\n"
)
"""The user prompt; ``{message}`` is the scenario's symptom (no ground truth in it)."""


class DbtDebuggerData(vf.TaskData):
    scenario_id: str
    """Stem of the scenario JSON under ``scenarios/<split>/``."""
    difficulty_tier: int
    """Scenario difficulty, 1 (easiest) to 4."""


class DbtDebuggerTaskConfig(vf.TaskConfig):
    tools: vf.ToolsetConfig = vf.ToolsetConfig()
    """Placement of the per-rollout tool server (local subprocess by default)."""


class DbtDebuggerTask(
    vf.Task[DbtDebuggerData, DbtDebuggerState, DbtDebuggerTaskConfig]
):
    @property
    def key(self) -> str:
        return self.data.scenario_id

    @property
    def spec(self) -> dict[str, Any]:
        """The full scenario, including evaluator-only fields; never sent to the model."""
        return load_scenario_spec(self.data.scenario_id)

    @classmethod
    def toolsets(cls, config: DbtDebuggerTaskConfig) -> list[vf.Toolset]:
        return [DbtDebuggerToolset(config.tools)]

    @vf.stop(priority=10)
    async def diagnosis_accepted(self, trace: vf.Trace) -> bool:
        return trace.state.submitted_diagnosis is not None

    async def finalize(self, trace: vf.Trace, runtime: vf.Runtime) -> None:
        """Persist the rollout's tool-side state on the trace for scoring and review."""
        state = trace.state
        trace.info["submitted_diagnosis"] = state.submitted_diagnosis
        trace.info["collected_evidence"] = state.collected_evidence
        trace.info["tool_trace"] = state.tool_trace
        trace.info["verification_result"] = dataclasses.asdict(self.audit(trace))

    def audit(self, trace: vf.Trace) -> Audit:
        """Deterministic audit of the persisted submission (pure, so safe to recompute)."""
        return score_diagnosis(trace.info.get("submitted_diagnosis"), self.spec)

    @vf.reward(weight=1.0)
    async def diagnosis_reward(self, trace: vf.Trace) -> float:
        """1.0 iff every deterministic check passes."""
        return self.audit(trace).strict_pass

    @vf.metric
    async def difficulty_metric(self) -> float:
        return float(self.data.difficulty_tier)

    @vf.metric
    async def audit_metrics(self, trace: vf.Trace) -> dict[str, float]:
        audit = self.audit(trace)
        return {field: float(getattr(audit, field)) for field in AUDIT_METRICS}

    async def validate(self, runtime: vf.Runtime) -> bool:
        """Gold check: collect the required evidence and submit the documented ground
        truth through the real tools; the stored diagnosis must strictly pass."""
        spec = self.spec
        async with DbtDebuggerToolset(vf.ToolsetConfig()).in_process(
            self.data
        ) as toolset:
            for requirement in spec["rubric_hints"]["required_evidence"]:
                result = await _collect_gold_evidence(toolset, requirement)
                if result.startswith("Error:"):
                    raise ValueError(f"gold evidence rejected: {result}")
            truth = spec["ground_truth"]
            result = await toolset.submit_diagnosis(
                bool(spec["has_bug"]),
                str(truth["root_cause"]),
                list(truth["affected_models"]),
                str(truth["fix"]),
            )
            if result.startswith("Error:"):
                raise ValueError(f"gold diagnosis rejected: {result}")
            audit = score_diagnosis(toolset.state.submitted_diagnosis, spec)
            return audit.strict_pass == 1.0


async def _collect_gold_evidence(
    toolset: DbtDebuggerToolset, requirement: dict[str, Any]
) -> str:
    """Store the evidence ref that satisfies one ``required_evidence`` entry."""
    if requirement["kind"] == "file_span":
        # The whole file contains every anchor the requirement names.
        path = requirement["path"]
        content = project_files(toolset.spec)[path]
        return await toolset.add_file_evidence(
            path, 1, max(1, len(content.splitlines()))
        )
    if requirement["kind"] == "sample_rows":
        return await toolset.add_sample_rows_evidence(
            requirement["table"],
            json.dumps(requirement["match"]),
            int(requirement.get("min_rows", 1)),
        )
    return await toolset.add_run_history_evidence(
        requirement["record_type"],
        *(
            str(requirement.get(key, ""))
            for key in ("model", "name", "status", "contains")
        ),
    )


class DbtDebuggerConfig(vf.TasksetConfig):
    split: Literal["gold", "train"] = "gold"
    """Scenario split to load: the 10 gold scenarios, or the 4 train scenarios (kept
    separate from gold so they can be used for practice or training)."""
    difficulty_tier: int | None = None
    """Keep only scenarios of this difficulty tier (1-4). Pick single scenarios with
    ``--select.include.ids <scenario_id>``."""
    task: DbtDebuggerTaskConfig = DbtDebuggerTaskConfig()


class DbtDebuggerTaskset(vf.Taskset[DbtDebuggerTask, DbtDebuggerConfig]):
    def load(self) -> list[DbtDebuggerTask]:
        tasks = []
        for path in sorted(SPLIT_DIRS[self.config.split].glob("*.json")):
            spec = load_scenario_spec(path.stem)
            tier = int(spec["difficulty_tier"])
            if self.config.difficulty_tier not in (None, tier):
                continue
            data = DbtDebuggerData(
                id=spec["scenario_id"],
                name=spec["title"],
                prompt=PROMPT.format(message=spec["symptom"]["message"]),
                scenario_id=spec["scenario_id"],
                difficulty_tier=tier,
            )
            tasks.append(DbtDebuggerTask(data, self.config.task))
        if not tasks:
            raise ValueError("No scenarios matched the given filters")
        return tasks


class DbtDebuggerEnvConfig(vf.SingleAgentEnvConfig):
    agent: vf.AgentConfig = vf.AgentConfig(
        harness={"id": "null"},
        runtime=vf.SubprocessConfig(),
        max_turns=MAX_TURNS,
    )
    """The tools-only ``null`` harness on the local subprocess runtime, capped at
    ``MAX_TURNS`` model turns (``--env.agent.max-turns`` to change it)."""


class DbtDebuggerEnv(vf.SingleAgentEnv, vf.Env[DbtDebuggerEnvConfig]):
    """The single-agent env with dbt-debugger's defaults pinned.

    Harnesses that execute code are refused: a shell on the evaluator host could read the
    bundled answer keys under ``scenarios/`` instead of debugging the project.
    """

    def __init__(self, config: DbtDebuggerEnvConfig) -> None:
        super().__init__(config)
        for role, harness_config in config.agent_harnesses().items():
            if vf.load_harness(harness_config).EXECUTES_CODE:
                raise ValueError(
                    f"dbt-debugger needs a tools-only harness; {role!r} uses "
                    f"{harness_config.id!r}, which executes code and could read the "
                    "scenario answer keys. Use --env.agent.harness.id null."
                )
