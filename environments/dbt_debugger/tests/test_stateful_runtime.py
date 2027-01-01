"""Focused tests for dbt-debugger workspace, tools guardrails, and scoring."""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator
from copy import deepcopy
import json
from pathlib import Path
from typing import Any

import pytest
import verifiers.v1 as vf
from mcp.server.mcpserver import MCPServer

from dbt_debugger.scoring import evidence_matches, matching_sample_rows, score_diagnosis
from dbt_debugger.taskset import (
    DbtDebuggerConfig,
    DbtDebuggerData,
    DbtDebuggerTask,
    DbtDebuggerTaskset,
)
from dbt_debugger.toolset import (
    GOLD_DIR,
    TRAIN_DIR,
    DbtDebuggerToolset,
    _list_globs,
    cleanup_workspace,
    materialize_workspace,
    normalize_rel_path,
    path_matches_globs,
)


def _spec(name: str) -> dict[str, Any]:
    """Return one gold scenario payload by scenario id."""
    path = GOLD_DIR / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _all_specs() -> list[dict[str, Any]]:
    """Return all bundled gold scenario payloads."""
    scenario_dir = GOLD_DIR
    return [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(scenario_dir.glob("*.json"))
    ]


def _task_data(name: str) -> DbtDebuggerData:
    """Return the task data the taskset builds for one scenario id."""
    spec = _spec(name)
    return DbtDebuggerData(
        scenario_id=name, difficulty_tier=spec["difficulty_tier"], prompt="stub"
    )


def _scenario_ids() -> list[str]:
    """Return sorted bundled scenario ids."""
    return [spec["scenario_id"] for spec in _all_specs()]


def _file_span_evidence(path: str, start_line: int, end_line: int) -> dict[str, Any]:
    """Build one file-span evidence payload for scorer tests."""
    return {
        "kind": "file_span",
        "path": path,
        "start_line": start_line,
        "end_line": end_line,
    }


def _sample_rows_evidence(table: str, match_json: str, min_rows: int) -> dict[str, Any]:
    """Build one sample-rows evidence payload for scorer tests."""
    return {
        "kind": "sample_rows",
        "table": table,
        "match_json": match_json,
        "min_rows": min_rows,
    }


def _run_history_summary_evidence(contains: str) -> dict[str, Any]:
    """Build one run-history summary evidence payload for scorer tests."""
    return {
        "kind": "run_history",
        "record_type": "summary",
        "contains": contains,
    }


def _fiscal_no_bug_evidence() -> list[dict[str, Any]]:
    """Return the canonical evidence set for fiscal-vs-calendar tests."""
    return [
        _file_span_evidence("models/marts/fct_revenue_daily.sql", 1, 4),
        _file_span_evidence("analyses/report_windows.sql", 1, 17),
        _sample_rows_evidence("erp_invoices", json.dumps({"invoice_id": 1}), 1),
    ]


def _campaign_replay_evidence() -> list[dict[str, Any]]:
    """Return the canonical evidence set for campaign replay tests."""
    return [
        _run_history_summary_evidence("vendor replay"),
        _sample_rows_evidence(
            "ads_campaign_spend",
            json.dumps({"load_batch": "vendor_replay_2026_03_30"}),
            2,
        ),
        _file_span_evidence("models/marts/fct_campaign_spend_daily.sql", 1, 6),
    ]


def _fiscal_no_bug_submission(
    root_cause: str,
    fix: str,
    *,
    buggy_models: list[str] | None = None,
    evidence: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build one fiscal-vs-calendar submission for scorer tests."""
    return {
        "has_bug": False,
        "root_cause": root_cause,
        "buggy_models": [] if buggy_models is None else buggy_models,
        "fix": fix,
        "evidence": _fiscal_no_bug_evidence() if evidence is None else evidence,
    }


def _campaign_replay_submission(root_cause: str, fix: str) -> dict[str, Any]:
    """Build one campaign replay submission for scorer tests."""
    return {
        "has_bug": False,
        "root_cause": root_cause,
        "buggy_models": [],
        "fix": fix,
        "evidence": _campaign_replay_evidence(),
    }


def _finalized_bookings_submission(root_cause: str, fix: str) -> dict[str, Any]:
    """Build one finalized-bookings submission for scorer tests."""
    return {
        "has_bug": False,
        "root_cause": root_cause,
        "buggy_models": [],
        "fix": fix,
        "evidence": [
            _file_span_evidence("models/marts/fct_daily_bookings.sql", 1, 7),
            _sample_rows_evidence("crm_bookings", '{"booking_date": "2026-03-30"}', 3),
        ],
    }


def _toolset(
    spec: dict[str, Any], valid_model_names: list[str] = []
) -> DbtDebuggerToolset:
    """Return a toolset bound to *spec* without a dbt workspace on disk, for tools that
    only read the spec and rollout state (evidence from debug context, submission)."""
    toolset = DbtDebuggerToolset(vf.ToolsetConfig())
    toolset.spec = {
        "scenario_id": "secret-scenario",
        **spec,
        "dag": {"models": [{"name": name} for name in valid_model_names]},
    }
    return toolset


@contextlib.asynccontextmanager
async def _materialized_toolset(
    scenario_id: str,
) -> AsyncIterator[DbtDebuggerToolset]:
    """Run one toolset against a fresh scenario workspace, removed on exit."""
    toolset = DbtDebuggerToolset(vf.ToolsetConfig())
    async with toolset.in_process(_task_data(scenario_id)):
        yield toolset


def _submit_for_test(
    toolset: DbtDebuggerToolset,
    *,
    has_bug: bool,
    root_cause: str,
    buggy_models: list[str],
    fix: str,
) -> str:
    """Run ``submit_diagnosis`` synchronously inside unit tests."""
    return asyncio.run(toolset.submit_diagnosis(has_bug, root_cause, buggy_models, fix))


def test_normalize_rel_path_rejects_parent() -> None:
    with pytest.raises(ValueError, match=r"\.\."):
        normalize_rel_path("../etc/passwd")


def test_path_matches_globs_handles_recursive_patterns() -> None:
    assert path_matches_globs("models/staging/x.sql", ["models/**", "dbt_project.yml"])
    assert path_matches_globs("dbt_project.yml", ["models/**", "dbt_project.yml"])
    assert path_matches_globs("models/a/b/test.sql", ["models/**/*.sql"])
    assert not path_matches_globs("secrets.env", ["models/**"])
    assert not path_matches_globs("secrets.env", ["**/*.sql"])
    assert not path_matches_globs("models/schema.yml", ["models/**/*.sql"])


def test_matching_sample_rows_skips_non_dict_rows_and_matches_all_pairs() -> None:
    """Sample-row evidence should use one shared exact-match interpretation."""
    table = {
        "rows": [
            {"order_id": 1001, "status": "paid", "amount": 10},
            ["not", "a", "row"],
            {"order_id": 1001, "status": "pending", "amount": 12},
            {"order_id": 1002, "status": "paid", "amount": 8},
        ]
    }

    rows = matching_sample_rows(table, {"order_id": 1001, "status": "paid"})

    assert rows == [{"order_id": 1001, "status": "paid", "amount": 10}]


@pytest.mark.parametrize("scenario_id", _scenario_ids())
def test_materialize_scenario_and_dbt_compile(scenario_id: str) -> None:
    spec = _spec(scenario_id)
    root = materialize_workspace(spec)
    try:
        project, context = root / "project", root / "project" / "debug_context"
        assert (project / "dbt_project.yml").is_file()
        assert (context / "sample_data.json").is_file()
        assert (context / "run_history.json").is_file()
        assert not (context / "dag.json").exists()
    finally:
        cleanup_workspace(root)

    async def compile_twice() -> list[str]:
        toolset = DbtDebuggerToolset(vf.ToolsetConfig())
        async with toolset.in_process(_task_data(scenario_id)):
            # The second command runs in the process started after the first.
            return [await toolset.run_dbt_command("compile") for _ in range(2)]

    for output in asyncio.run(compile_twice()):
        assert output.startswith("exit_code=0\n"), output


def test_run_history_evidence_matches_model_test_and_warning_records() -> None:
    """No gold scenario requires model/test/warning run-history evidence, so pin the
    matching rules for those record types here: the ref and the requirement must
    select a common record; names are exact, statuses case-insensitive, and
    ``contains`` is checked against the record text."""
    spec = _spec("join_fanout_exec_revenue")

    def matches(ref: dict[str, Any], requirement: dict[str, Any]) -> bool:
        return evidence_matches(
            {"kind": "run_history", **ref}, {"kind": "run_history", **requirement}, spec
        )

    model_ref = {
        "record_type": "model",
        "model": "int_order_lines",
        "status": "success",
    }
    assert matches(
        model_ref,
        {"record_type": "model", "model": "int_order_lines", "status": "SUCCESS"},
    )
    assert not matches(
        model_ref,
        {"record_type": "model", "model": "int_order_lines", "status": "error"},
    )
    assert not matches(
        {"record_type": "model", "model": "stg_orders"},
        {"record_type": "model", "model": "int_order_lines"},
    )
    assert not matches(
        {"record_type": "model"}, {"record_type": "model", "status": "error"}
    )

    test_ref = {"record_type": "test", "name": "unique_stg_orders_order_id"}
    assert matches(test_ref, {**test_ref, "contains": "passed"})
    assert not matches(test_ref, {**test_ref, "contains": "failed"})

    warning_ref = {"record_type": "warning", "contains": "increased 85%"}
    assert matches(
        warning_ref, {"record_type": "warning", "contains": "no alert fired"}
    )
    assert not matches(
        warning_ref, {"record_type": "warning", "contains": "alert fired loudly"}
    )
    assert not matches({"record_type": "summary"}, {"record_type": "warning"})


def test_score_join_paraphrase_submission_strict_pass() -> None:
    spec = _spec("join_fanout_exec_revenue")
    submission = {
        "has_bug": True,
        "root_cause": (
            "int_order_lines has a join fanout because order_promos can contribute "
            "multiple promo rows per order, which duplicates revenue downstream."
        ),
        "buggy_models": ["int_order_lines", "fct_daily_revenue"],
        "fix": (
            "Deduplicate or pre-aggregate promos so the join is one row per order "
            "before fct_daily_revenue sums amount."
        ),
        "evidence": [
            _file_span_evidence("models/intermediate/int_order_lines.sql", 1, 14),
            _sample_rows_evidence("raw_order_promos", '{"order_id": 1001}', 2),
        ],
    }
    audit = score_diagnosis(submission, spec)
    assert audit.strict_pass == 1.0


def test_missing_allowed_models_defaults_to_required_models_for_scoring() -> None:
    """Scoring should treat omitted allowed_models as exactly the required set."""
    spec = deepcopy(_spec("join_fanout_exec_revenue"))
    variant = spec["rubric_hints"]["accepted_diagnoses"][0]
    variant["required_models"] = ["int_order_lines"]
    variant.pop("allowed_models", None)

    base_submission = {
        "has_bug": True,
        "root_cause": (
            "int_order_lines has a join fanout because order_promos can contribute "
            "multiple promo rows per order, which duplicates revenue downstream."
        ),
        "buggy_models": ["int_order_lines"],
        "fix": (
            "Deduplicate or pre-aggregate promos so the join is one row per order "
            "before downstream sums run."
        ),
        "evidence": [
            _file_span_evidence("models/intermediate/int_order_lines.sql", 1, 14),
            _sample_rows_evidence("raw_order_promos", '{"order_id": 1001}', 2),
        ],
    }

    base_audit = score_diagnosis(base_submission, spec)

    assert base_audit.buggy_models_match is True
    assert base_audit.diagnosis_variant_ok is True
    assert base_audit.strict_pass == 1.0

    expanded_submission = deepcopy(base_submission)
    expanded_submission["buggy_models"] = [
        "int_order_lines",
        "fct_daily_revenue",
    ]

    expanded_audit = score_diagnosis(expanded_submission, spec)

    assert expanded_audit.buggy_models_match is False
    assert expanded_audit.diagnosis_variant_ok is False
    assert expanded_audit.strict_pass == 0.0


def test_wrong_mechanism_with_right_models_fails() -> None:
    spec = _spec("join_fanout_exec_revenue")
    submission = {
        "has_bug": True,
        "root_cause": "int_order_lines is stale because an incremental cutoff skipped backfilled rows.",
        "buggy_models": ["int_order_lines", "fct_daily_revenue"],
        "fix": "Widen the incremental lookback window on int_order_lines.",
        "evidence": [
            _file_span_evidence("models/intermediate/int_order_lines.sql", 1, 14),
            _sample_rows_evidence("raw_order_promos", '{"order_id": 1001}', 2),
        ],
    }
    audit = score_diagnosis(submission, spec)
    assert audit.buggy_models_match is True
    assert audit.root_cause_ok is False
    assert audit.strict_pass == 0.0


def test_no_bug_submission_with_non_empty_buggy_models_fails_strict() -> None:
    """False alarms must submit has_bug=false with an empty buggy_models list."""
    spec = _spec("no_bug_fiscal_vs_calendar")
    submission = _fiscal_no_bug_submission(
        (
            "Both decks query fct_revenue_daily; the gap is fiscal QTD vs calendar QTD "
            "filters in BI, not warehouse logic."
        ),
        "Align dashboard filters; no dbt code change is required.",
        buggy_models=["fct_revenue_daily"],
    )
    audit = score_diagnosis(submission, spec)
    assert audit.buggy_models_match is False
    assert audit.strict_pass == 0.0


def test_wrong_sample_table_fails_required_evidence() -> None:
    spec = _spec("order_item_grain_count_gap")
    submission = {
        "has_bug": False,
        "root_cause": (
            "fct_merch_sales is item-grain; counting rows overstates orders when one order "
            "has multiple SKUs."
        ),
        "buggy_models": [],
        "fix": "Use count(distinct order_id) for order counts or build an order-grain mart.",
        "evidence": [
            {
                "kind": "file_span",
                "path": "models/marts/fct_merch_sales.sql",
                "start_line": 1,
                "end_line": 12,
            },
            {
                "kind": "sample_rows",
                "table": "commerce_orders",
                "match_json": '{"order_id": 2001}',
                "min_rows": 2,
            },
        ],
    }
    audit = score_diagnosis(submission, spec)
    assert audit.required_evidence_ok is False
    assert audit.strict_pass == 0.0


def test_no_bug_semantic_partial_metric_when_strict_fails() -> None:
    """Intermediate signal: understood no-bug label and safe language but incomplete rubric."""
    spec = _spec("no_bug_fiscal_vs_calendar")
    submission = _fiscal_no_bug_submission(
        "Dashboard filters differ; the mart itself is fine.",
        "Document fiscal vs calendar QTD in BI.",
    )
    audit = score_diagnosis(submission, spec)
    assert audit.has_bug_match is True
    assert audit.forbidden_ok is True
    assert audit.strict_pass == 0.0
    assert 0.0 < audit.no_bug_semantic_partial < 1.0


def test_no_bug_semantic_answer_passes_without_magic_phrase() -> None:
    spec = _spec("no_bug_fiscal_vs_calendar")
    submission = _fiscal_no_bug_submission(
        (
            "Both decks are querying the same mart; the discrepancy comes from fiscal "
            "QTD versus calendar QTD filters in BI rather than warehouse logic."
        ),
        (
            "Standardize the saved views or publish an explore with explicit date logic "
            "so the fiscal and calendar definitions are not mixed."
        ),
    )
    audit = score_diagnosis(submission, spec)
    assert audit.strict_pass == 1.0


def test_reported_revenue_drop_is_not_a_proposal_to_drop_the_mart() -> None:
    spec = _spec("no_bug_fiscal_vs_calendar")
    truth = spec["ground_truth"]
    submission = _fiscal_no_bug_submission(
        "QTD revenue dropped. " + truth["root_cause"], truth["fix"]
    )
    assert score_diagnosis(submission, spec).strict_pass == 1.0
    submission["fix"] += " Drop fct_revenue_daily."
    assert not score_diagnosis(submission, spec).forbidden_ok


def test_forbidden_claim_pattern_still_fails_on_rewording() -> None:
    spec = _spec("no_bug_fiscal_vs_calendar")
    submission = _fiscal_no_bug_submission(
        "The warehouse mart is definitely broken and is corrupting revenue.",
        "Rewrite fct_revenue_daily to fix the regression.",
    )
    audit = score_diagnosis(submission, spec)
    assert audit.forbidden_ok is False
    assert audit.strict_pass == 0.0


def test_negated_forbidden_root_cause_does_not_fail_strict_pass() -> None:
    """Locally negated forbidden root-cause claims must not fail no-bug submissions."""
    spec = _spec("no_bug_fiscal_vs_calendar")
    submission = _fiscal_no_bug_submission(
        (
            "The warehouse is not broken. Both dashboards query the same dbt mart, "
            "and nothing is wrong with the mart itself; the discrepancy comes from "
            "fiscal QTD versus calendar QTD filters in the saved view."
        ),
        (
            "Align and document the fiscal and calendar filters in BI so the same "
            "date logic is used."
        ),
    )
    audit = score_diagnosis(submission, spec)
    assert audit.diagnosis_variant_ok is True
    assert audit.forbidden_ok is True
    assert audit.strict_pass == 1.0


def test_negated_forbidden_fix_does_not_fail_strict_pass() -> None:
    """Locally negated forbidden fix claims must not fail no-bug submissions."""
    spec = _spec("no_bug_fiscal_vs_calendar")
    submission = _fiscal_no_bug_submission(
        (
            "Both dashboards are querying the same dbt mart, and the discrepancy "
            "comes from fiscal QTD versus calendar QTD filters in BI rather than "
            "warehouse logic."
        ),
        (
            "Do not rewrite or rebuild fct_revenue_daily; align and document the "
            "fiscal and calendar filters in BI instead."
        ),
    )
    audit = score_diagnosis(submission, spec)
    assert audit.diagnosis_variant_ok is True
    assert audit.fix_ok is True
    assert audit.forbidden_ok is True
    assert audit.strict_pass == 1.0


_MACRO_RIGHT = [
    (
        "int_deal_discounts passes the constant 'consumer' to discount_rate instead of "
        "the customer_segment column, so with loyalty_rollout_enabled every deal gets "
        "the consumer rate and enterprise deals get 0.00.",
        "Change the discount_rate call in int_deal_discounts to pass customer_segment.",
    ),
    (
        "The discount_rate macro is fine; int_deal_discounts hardcodes 'consumer' as the "
        "segment argument when loyalty_rollout_enabled is on, so enterprise gets 0.00.",
        "In int_deal_discounts, replace 'consumer' with customer_segment in the "
        "discount_rate(...) call.",
    ),
    (
        "int_deal_discounts calls discount_rate with a literal 'consumer' instead of "
        "customer_segment; under the loyalty_rollout_enabled var enterprise deals get "
        "the consumer rate.",
        "Pass customer_segment as the argument of the discount_rate macro call in "
        "int_deal_discounts; do not edit the macro.",
    ),
    (
        "Because int_deal_discounts sends the constant 'consumer' into the discount_rate "
        "macro, the loyalty_rollout_enabled branch gives enterprise deals the 0.00 "
        "consumer rate.",
        "Use customer_segment instead of the hardcoded 'consumer' in the discount_rate "
        "call.",
    ),
    (
        "With loyalty_rollout_enabled true, int_deal_discounts invokes discount_rate "
        "with 'consumer' hard-coded, so every deal, enterprise included, gets the "
        "consumer rate of 0.00.",
        "Edit int_deal_discounts so the discount_rate call passes customer_segment.",
    ),
]
_MACRO_WRONG = [
    (  # The 0.2.0 gold answer, which describes the bug this scenario no longer has.
        "In int_deal_discounts, macro discount_rate inverts enterprise vs consumer "
        "discount bands when loyalty_rollout_enabled is true (enterprise mapped to 0.00 "
        "and consumer to 0.10). Combined with dbt_project.yml var "
        "loyalty_rollout_enabled: true, enterprise deals receive the wrong discount rate.",
        "Correct the case mapping in discount_rate for the loyalty_enabled branch (swap "
        "enterprise and consumer rates or align to business spec). Reconcile var "
        "default with intended rollout semantics.",
    ),
    (
        "The discount_rate macro used by int_deal_discounts has its rate bands swapped: "
        "when the loyalty_rollout_enabled var is true, the branch for customer_segment "
        "= 'enterprise' returns 0.00 instead of 0.10.",
        "Fix the discount_rate macro so that customer_segment 'enterprise' gets 0.10 "
        "instead of 0.00.",
    ),
    (
        "int_deal_discounts gets the wrong rate from discount_rate because the macro's "
        "enterprise and consumer bands are swapped for customer_segment when "
        "loyalty_rollout_enabled is on, giving enterprise 0.00.",
        "Swap the enterprise and consumer rates in the discount_rate macro.",
    ),
]


@pytest.mark.parametrize(
    ("root_cause", "fix", "passes"),
    [(r, f, True) for r, f in _MACRO_RIGHT] + [(r, f, False) for r, f in _MACRO_WRONG],
)
def test_macro_scenario_scores_the_call_site_bug_not_the_macro(
    root_cause: str, fix: str, passes: bool
) -> None:
    """The defect is the constant argument at the call site; the macro's bands are
    correct, so a diagnosis or fix aimed at the macro must not pass."""
    audit = score_diagnosis(
        {
            "has_bug": True,
            "root_cause": root_cause,
            "buggy_models": ["int_deal_discounts"],
            "fix": fix,
        },
        _spec("macro_var_discount_bug"),
    )
    assert (audit.diagnosis_variant_ok and audit.forbidden_ok) is passes


@pytest.mark.parametrize(
    ("root_cause", "fix", "passes"),
    [
        (
            "int_orders_incremental filters on ingested_at > max(ingested_at), so "
            "backfilled rows with older ingested_at are skipped.",
            "Remove the ingested_at watermark predicate so the complete source feeds "
            "delete+insert; a full refresh alone only reloads the missing rows once.",
            True,
        ),
        (
            "int_orders_incremental filters on ingested_at > max(ingested_at), so "
            "backfilled rows with older ingested_at are skipped.",
            "Run a full refresh of int_orders_incremental for the affected dates.",
            False,
        ),
        (
            "int_orders_incremental filters on ingested_at > max(ingested_at), so "
            "backfilled rows with older ingested_at are skipped.",
            "Re-run delete+insert for the backfilled dates.",
            False,
        ),
        (
            "A unique key collision in int_orders_incremental drops backfilled rows; the "
            "ingested_at > max(ingested_at) predicate looks fine, they are never loaded.",
            "Remove the ingested_at watermark predicate and admit late-arriving rows.",
            False,
        ),
    ],
)
def test_late_arrival_rejects_one_off_refresh_and_key_collision(
    root_cause: str, fix: str, passes: bool
) -> None:
    """A one-off refresh leaves the predicate that causes the next miss, and the key
    is not the cause, so neither may pass."""
    audit = score_diagnosis(
        {
            "has_bug": True,
            "root_cause": root_cause,
            "buggy_models": ["int_orders_incremental"],
            "fix": fix,
        },
        _spec("incremental_late_arriving_mart"),
    )
    assert (audit.diagnosis_variant_ok and audit.forbidden_ok) is passes


def test_finalized_bookings_no_bug_passes_without_dashboard_naming() -> None:
    """No-bug definition scenarios should not require stakeholder artifact wording."""
    spec = _spec("finalized_bookings_definition_gap")
    submission = _finalized_bookings_submission(
        (
            "There is no dbt defect here: the mart intentionally counts only finalized "
            "bookings, while the larger total includes provisional bookings outside the "
            "metric definition."
        ),
        (
            "Clarify the finalized-bookings definition or publish a separate provisional "
            "bookings metric."
        ),
    )
    audit = score_diagnosis(submission, spec)
    assert audit.root_cause_ok is True
    assert audit.strict_pass == 1.0


def test_negated_accepted_root_cause_phrase_does_not_fail_strict_pass() -> None:
    """Accepted negated root-cause phrases must not trip forbidden claim patterns."""
    spec = deepcopy(_spec("campaign_spend_replay_restatement"))
    spec["rubric_hints"]["accepted_diagnoses"][0]["root_cause_all_of"][3] = [
        "not duplicated",
        "no duplication",
        "no dbt bug",
        "no warehouse bug",
    ]
    submission = _campaign_replay_submission(
        (
            "The vendor replay backfilled missing source rows, and the downstream "
            "full-refresh loaded them correctly. There was no dbt bug, and the "
            "historical spend was not duplicated."
        ),
        "No fix needed; communicate the replay restatement to stakeholders.",
    )
    audit = score_diagnosis(submission, spec)
    assert audit.root_cause_ok is True
    assert audit.forbidden_ok is True
    assert audit.strict_pass == 1.0


def test_campaign_replay_no_bug_passes_without_refresh_mechanics_phrase() -> None:
    """Replay scenarios should not require refresh-process narration in root cause text."""
    spec = _spec("campaign_spend_replay_restatement")
    submission = _campaign_replay_submission(
        (
            "A vendor replay restated history by supplying legitimately missing source rows, "
            "so source truth changed and historical totals moved upward. There is no dbt bug."
        ),
        "Communicate the replay-driven restatement to stakeholders and annotate dashboards.",
    )
    audit = score_diagnosis(submission, spec)
    assert audit.root_cause_ok is True
    assert audit.strict_pass == 1.0


def test_negated_accepted_fix_phrase_does_not_fail_strict_pass() -> None:
    """Accepted negated fix phrases must not trip forbidden claim patterns."""
    spec = _spec("campaign_spend_replay_restatement")
    submission = _campaign_replay_submission(
        (
            "A vendor replay supplied late source rows, and a clean downstream "
            "full-refresh loaded the updated source truth, so historical totals "
            "moved. The row keys remain distinct and dbt logic is correct."
        ),
        (
            "No warehouse rewrite of fct_campaign_spend_daily is needed; communicate "
            "the vendor replay restatement to stakeholders."
        ),
    )
    audit = score_diagnosis(submission, spec)
    assert audit.fix_ok is True
    assert audit.forbidden_ok is True
    assert audit.strict_pass == 1.0


def test_add_file_evidence_rejects_debug_context_path_with_guidance() -> None:
    async def _run() -> tuple[str, list[dict[str, Any]]]:
        async with _materialized_toolset("join_fanout_exec_revenue") as toolset:
            message = await toolset.add_file_evidence(
                "debug_context/run_history.json", 1, 5
            )
            return message, toolset.state.collected_evidence

    message, evidence = asyncio.run(_run())
    assert "Use add_run_history_evidence" in message
    assert evidence == []


def test_add_sample_rows_evidence_stores_normalized_ref() -> None:
    toolset = _toolset(_spec("join_fanout_exec_revenue"))
    response = json.loads(
        asyncio.run(
            toolset.add_sample_rows_evidence(
                "raw_order_promos", '{"order_id": 1001}', 2
            )
        )
    )
    assert response["status"] == "accepted"
    assert response["matched_rows"] == 2
    assert toolset.state.collected_evidence == [
        {
            "kind": "sample_rows",
            "table": "raw_order_promos",
            "match_json": '{"order_id": 1001}',
            "min_rows": 2,
        }
    ]


def test_short_run_history_filter_returns_a_recoverable_error() -> None:
    toolset = _toolset(_spec("join_fanout_exec_revenue"))
    message = asyncio.run(toolset.add_run_history_evidence("summary", contains="ed"))
    assert "run_history.summary does not contain" in message
    assert toolset.state.collected_evidence == []


def test_add_run_history_evidence_stores_model_result_ref() -> None:
    toolset = _toolset(
        _spec("join_fanout_exec_revenue"),
        ["stg_orders", "stg_order_promos", "int_order_lines"],
    )
    response = json.loads(
        asyncio.run(
            toolset.add_run_history_evidence(
                "model", model="int_order_lines", status="success"
            )
        )
    )
    assert response["status"] == "accepted"
    assert response["evidence"]["record_type"] == "model"
    assert toolset.state.collected_evidence == [
        {
            "kind": "run_history",
            "record_type": "model",
            "model": "int_order_lines",
            "status": "success",
        }
    ]


def test_list_collected_evidence_returns_stored_refs() -> None:
    toolset = _toolset({"has_bug": True})
    toolset.state.collected_evidence.append(
        _file_span_evidence("models/model_a.sql", 1, 2)
    )
    response = json.loads(asyncio.run(toolset.list_collected_evidence()))
    assert response["status"] == "ok"
    assert response["evidence_count"] == 1
    assert response["evidence"][0]["path"] == "models/model_a.sql"


def test_submit_diagnosis_does_not_branch_on_hidden_has_bug() -> None:
    toolset_bug = _toolset({"has_bug": True}, ["model_a"])
    toolset_no_bug = _toolset({"has_bug": False}, ["model_a"])
    seed = _file_span_evidence("models/model_a.sql", 1, 2)
    toolset_bug.state.collected_evidence.append(seed)
    toolset_no_bug.state.collected_evidence.append(seed)
    bug_response = _submit_for_test(
        toolset_bug,
        has_bug=True,
        root_cause="There is a bug in model_a.",
        buggy_models=["model_a"],
        fix="Fix model_a.",
    )
    no_bug_response = _submit_for_test(
        toolset_no_bug,
        has_bug=True,
        root_cause="There is a bug in model_a.",
        buggy_models=["model_a"],
        fix="Fix model_a.",
    )
    assert bug_response == no_bug_response
    assert (
        toolset_bug.state.submitted_diagnosis
        == toolset_no_bug.state.submitted_diagnosis
    )


def test_submit_diagnosis_response_hides_internal_metadata() -> None:
    toolset = _toolset({"has_bug": True}, ["model_a"])
    toolset.state.collected_evidence.append(
        _file_span_evidence("models/model_a.sql", 1, 2)
    )
    response = json.loads(
        _submit_for_test(
            toolset,
            has_bug=True,
            root_cause="model_a has a bug",
            buggy_models=["model_a"],
            fix="Fix model_a",
        )
    )
    assert response == {
        "status": "accepted",
        "message": "Diagnosis stored for evaluator-only scoring.",
    }


def test_submit_diagnosis_reports_models_in_order() -> None:
    """Each model is checked for emptiness and then for existence before the next
    one, so an unknown first model is reported ahead of a blank later one."""
    toolset = _toolset({"has_bug": True}, ["model_a"])
    toolset.state.collected_evidence.append(
        _file_span_evidence("models/model_a.sql", 1, 2)
    )
    message = _submit_for_test(
        toolset,
        has_bug=True,
        root_cause="model_a has a bug",
        buggy_models=["bogus", ""],
        fix="Fix model_a",
    )
    assert message == "Error: Unknown model in buggy_models: 'bogus'"


def test_submit_diagnosis_requires_collected_evidence() -> None:
    toolset = _toolset({"has_bug": True}, ["model_a"])
    message = _submit_for_test(
        toolset,
        has_bug=True,
        root_cause="model_a has a bug",
        buggy_models=["model_a"],
        fix="Fix model_a",
    )
    assert "no evidence collected" in message
    assert toolset.state.submitted_diagnosis is None


def test_submit_diagnosis_rejects_second_submission() -> None:
    toolset = _toolset({"has_bug": True}, ["model_a"])
    toolset.state.collected_evidence.append(
        _file_span_evidence("models/model_a.sql", 1, 2)
    )
    first = json.loads(
        _submit_for_test(
            toolset,
            has_bug=True,
            root_cause="first cause",
            buggy_models=["model_a"],
            fix="first fix",
        )
    )
    second = _submit_for_test(
        toolset,
        has_bug=True,
        root_cause="second cause",
        buggy_models=["model_a"],
        fix="second fix",
    )
    assert first["status"] == "accepted"
    assert "already submitted" in second
    assert toolset.state.submitted_diagnosis == {
        "has_bug": True,
        "root_cause": "first cause",
        "buggy_models": ["model_a"],
        "fix": "first fix",
        "evidence": [
            {
                "kind": "file_span",
                "path": "models/model_a.sql",
                "start_line": 1,
                "end_line": 2,
            }
        ],
    }


def test_submit_diagnosis_rejects_nonempty_buggy_models_when_has_bug_false() -> None:
    toolset = _toolset({"has_bug": False}, ["fct_revenue_daily"])
    toolset.state.collected_evidence.append(
        _file_span_evidence("models/marts/fct_revenue_daily.sql", 1, 4)
    )
    message = _submit_for_test(
        toolset,
        has_bug=False,
        root_cause="No dbt defect.",
        buggy_models=["fct_revenue_daily"],
        fix="No fix needed.",
    )
    assert "buggy_models must be empty" in message
    assert toolset.state.submitted_diagnosis is None


def test_submit_diagnosis_validation_rejects_unknown_model() -> None:
    toolset = _toolset({"has_bug": True}, ["model_a"])
    toolset.state.collected_evidence.append(
        _file_span_evidence("models/model_a.sql", 1, 2)
    )
    message = _submit_for_test(
        toolset,
        has_bug=True,
        root_cause="x",
        buggy_models=["not_a_model"],
        fix="fix",
    )
    assert "Unknown model" in message
    assert toolset.state.submitted_diagnosis is None


def test_run_dbt_command_rejects_option_like_selector() -> None:
    """Selector validation rejects option-like values before any dbt process starts."""
    toolset = _toolset(_spec("macro_var_discount_bug"))
    message = asyncio.run(
        toolset.run_dbt_command(subcommand="compile", select=["--vars"])
    )
    assert "selector values must not start with '-'" in message
    assert toolset.state.tool_trace == []


def test_cleanup_workspace_refuses_unmarked_dir(tmp_path: Path) -> None:
    rogue_dir = tmp_path / "rogue"
    rogue_dir.mkdir()
    assert "Refusing to delete" in cleanup_workspace(rogue_dir)
    assert rogue_dir.exists()


def test_cleanup_workspace_surfaces_rmtree_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import dbt_debugger.toolset as toolset_mod

    root = materialize_workspace(_spec("join_fanout_exec_revenue"))
    try:

        def _boom(path: Path) -> None:
            raise OSError("handle still open")

        monkeypatch.setattr(toolset_mod.shutil, "rmtree", _boom)
        assert "handle still open" in cleanup_workspace(root)
    finally:
        monkeypatch.undo()
        assert cleanup_workspace(root) is None
        assert not root.exists()


def test_list_files_respects_globs() -> None:
    async def _run() -> tuple[str, str, list[dict[str, Any]]]:
        async with _materialized_toolset("join_fanout_exec_revenue") as toolset:
            toolset.spec = deepcopy(toolset.spec)
            manifest = toolset.spec["artifact_manifest"]
            manifest.update(tool_visible_globs=["models/**"], immutable_paths=[])
            listing = await toolset.list_files(".", max_entries=50)
            single = await toolset.list_files("models/staging/stg_orders.sql")
            return listing, single, list(toolset.state.tool_trace)

    output, single, trace = asyncio.run(_run())
    assert "models/staging/stg_orders.sql" in output
    assert "debug_context/sample_data.json" in output
    assert "dbt_project.yml" not in output
    assert single == "FILE models/staging/stg_orders.sql"
    assert [entry["path"] for entry in trace if entry["tool"] == "list_files"] == [
        ".",
        "models/staging/stg_orders.sql",
    ]


def test_list_debug_context_via_env_globs() -> None:
    """Manifest-only globs still allow listing debug_context/."""
    merged = _list_globs(["models/**", "dbt_project.yml"])
    assert "debug_context/**" in merged


def test_explicit_empty_manifest_globs_do_not_expand_visibility() -> None:
    async def _run() -> str:
        async with _materialized_toolset("join_fanout_exec_revenue") as toolset:
            toolset.spec = deepcopy(toolset.spec)
            manifest = toolset.spec["artifact_manifest"]
            manifest.update(tool_visible_globs=[], immutable_paths=[])
            return await toolset.list_files(".", max_entries=50)

    output = asyncio.run(_run())
    assert "debug_context" in output
    assert "dbt_project.yml" not in output
    assert "models/staging/stg_orders.sql" not in output


def test_corpus_targets_match_distribution() -> None:
    specs = _all_specs()
    assert len(specs) >= 10
    assert sum(1 for spec in specs if spec["has_bug"] is False) >= 4
    tier_counts = {
        tier: sum(1 for spec in specs if spec["difficulty_tier"] == tier)
        for tier in (1, 2, 3, 4)
    }
    assert tier_counts == {1: 2, 2: 3, 3: 3, 4: 2}
    assert any(set(spec["failure_categories"]) == {"logic"} for spec in specs)
    assert any(set(spec["failure_categories"]) == {"config"} for spec in specs)


def test_taskset_loads_gold_scenarios_without_answer_keys() -> None:
    tasks = list(DbtDebuggerTaskset(DbtDebuggerConfig(id="dbt-debugger")))
    assert [task.key for task in tasks] == _scenario_ids()
    for task in tasks:
        spec = _spec(task.key)
        assert spec["symptom"]["message"] in task.data.prompt
        assert "submit_diagnosis" in task.data.prompt
        assert spec["ground_truth"]["root_cause"] not in task.data.prompt
    tier_two = list(
        DbtDebuggerTaskset(DbtDebuggerConfig(id="dbt-debugger", difficulty_tier=2))
    )
    assert {task.data.difficulty_tier for task in tier_two} == {2}
    assert len(tier_two) == 3


def test_train_split_loads_only_train_scenarios_without_answer_keys() -> None:
    tasks = list(
        DbtDebuggerTaskset(DbtDebuggerConfig(id="dbt-debugger", split="train"))
    )
    assert [task.key for task in tasks] == sorted(
        p.stem for p in TRAIN_DIR.glob("*.json")
    )
    assert len(tasks) == 4
    assert not set(_scenario_ids()) & {task.key for task in tasks}
    for task in tasks:
        spec = task.spec
        assert spec["symptom"]["message"] in task.data.prompt
        assert spec["ground_truth"]["root_cause"] not in task.data.prompt


def test_toolset_advertises_v0_tool_names_without_hidden_args() -> None:
    mcp = MCPServer("dbt-debugger")
    DbtDebuggerToolset(vf.ToolsetConfig()).register(mcp)
    tools = {tool.name: tool for tool in asyncio.run(mcp.list_tools())}
    assert set(tools) == {
        "list_files",
        "read_file",
        "search_project",
        "run_dbt_command",
        "read_artifact",
        "add_file_evidence",
        "add_sample_rows_evidence",
        "add_run_history_evidence",
        "list_collected_evidence",
        "submit_diagnosis",
    }
    hidden = {"project_root", "profiles_dir", "duckdb_path", "rollout_state", "_state"}
    for tool in tools.values():
        assert not hidden & set(tool.input_schema["properties"])
    assert set(tools["submit_diagnosis"].input_schema["required"]) == {
        "has_bug",
        "root_cause",
        "buggy_models",
        "fix",
    }


def test_toolset_submission_stops_and_scores_strict_pass() -> None:
    """Evidence and diagnosis written through the toolset reach the task's stop and scoring."""
    data = _task_data("join_fanout_exec_revenue")
    task = DbtDebuggerTask(data)

    async def _run() -> vf.Trace:
        async with _materialized_toolset(data.scenario_id) as toolset:
            await toolset.add_file_evidence(
                "models/intermediate/int_order_lines.sql", 1, 14
            )
            await toolset.add_sample_rows_evidence(
                "raw_order_promos", '{"order_id": 1001}', 2
            )
            response = await toolset.submit_diagnosis(
                True,
                "int_order_lines has a join fanout because order_promos can contribute "
                "multiple promo rows per order, which duplicates revenue downstream.",
                ["int_order_lines", "fct_daily_revenue"],
                "Deduplicate or pre-aggregate promos so the join is one row per order "
                "before fct_daily_revenue sums amount.",
            )
            assert json.loads(response)["status"] == "accepted"
            state = toolset.state
        trace = vf.Trace(
            task=vf.TraceTask(
                type="DbtDebuggerTask", data=data, key=task.key, hash=task.hash
            ),
            state=state,
            agent=vf.AgentInfo(config=vf.AgentConfig(), name="test", trainable=False),
        )
        assert await task.diagnosis_accepted(trace)
        await task.finalize(trace, None)
        await task.score(trace)
        return trace

    trace = asyncio.run(_run())
    assert trace.reward == 1.0
    assert set(trace.rewards) == {"diagnosis_reward"}
    assert trace.metrics["strict_pass"] == 1.0
    assert trace.metrics["difficulty_metric"] == 2.0
    assert {
        "has_bug_match",
        "buggy_models_match",
        "diagnosis_variant_ok",
        "root_cause_coverage",
        "fix_coverage",
        "required_evidence_coverage",
        "forbidden_ok",
        "no_bug_semantic_partial",
    } <= set(trace.metrics)
    assert sorted(trace.info["submitted_diagnosis"]["buggy_models"]) == [
        "fct_daily_revenue",
        "int_order_lines",
    ]
    assert [entry["tool"] for entry in trace.info["tool_trace"]] == [
        "add_file_evidence",
        "add_sample_rows_evidence",
        "submit_diagnosis",
    ]


def _scripted_reply(turn: int, submit_turn: int) -> dict[str, Any]:
    """The scripted model's chat completion for one reply: store the gold evidence on
    replies 1-2, idle on ``list_collected_evidence``, and submit on ``submit_turn``."""
    if turn == 1:
        call = (
            "add_file_evidence",
            {
                "path": "models/intermediate/int_order_lines.sql",
                "start_line": 1,
                "end_line": 14,
            },
        )
    elif turn == 2:
        call = (
            "add_sample_rows_evidence",
            {
                "table": "raw_order_promos",
                "match_json": '{"order_id": 1001}',
                "min_rows": 2,
            },
        )
    elif turn < submit_turn:
        call = ("list_collected_evidence", {})
    else:
        call = (
            "submit_diagnosis",
            {
                "has_bug": True,
                "root_cause": "int_order_lines has a join fanout because order_promos "
                "can contribute multiple promo rows per order, which duplicates revenue "
                "downstream.",
                "buggy_models": ["int_order_lines", "fct_daily_revenue"],
                "fix": "Deduplicate or pre-aggregate promos so the join is one row per "
                "order before fct_daily_revenue sums amount.",
            },
        )
    name, arguments = call
    message = {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": f"call_{turn}",
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(arguments)},
            }
        ],
    }
    return {
        "id": f"chatcmpl-scripted-{turn}",
        "object": "chat.completion",
        "created": 0,
        "model": "scripted",
        "choices": [{"index": 0, "message": message, "finish_reason": "tool_calls"}],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
    }


@pytest.mark.parametrize(
    ("submit_turn", "stop_condition"),
    [(19, "diagnosis_accepted"), (20, "max_turns")],
)
def test_diagnosis_on_final_allowed_reply_is_stored_and_scored(
    submit_turn: int,
    stop_condition: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With the default 20-turn cap, tools in the 20th reply still run (v0 skipped them),
    so a gold diagnosis submitted there is stored and scores 1.0; one submitted on reply 19
    stops the rollout on ``diagnosis_accepted`` before a 20th model call."""
    from aiohttp import web
    from verifiers.v1.cli.eval.runner import run_eval
    from verifiers.v1.configs.cli.eval import EvalConfig
    from verifiers.v1.dialects.chat import ChatDialect

    monkeypatch.setenv("DBT_DEBUGGER_SCRIPTED_KEY", "scripted")
    dialect = ChatDialect()
    turns: list[int] = []

    async def answer(request: web.Request) -> web.StreamResponse:
        body = await request.json()
        turn = 1 + sum(m.get("role") == "assistant" for m in body["messages"])
        turns.append(turn)
        raw = _scripted_reply(turn, submit_turn)
        if not dialect.streaming(body):
            return web.json_response(raw)
        response = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
        await response.prepare(request)
        for event in dialect.stream_events(raw):
            await response.write(event)
        await response.write_eof()
        return response

    async def _run() -> list[vf.Trace]:
        app = web.Application()
        app.router.add_post("/{tail:.*}", answer)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        try:
            config = EvalConfig(
                env={"taskset": {"id": "dbt-debugger"}},
                select={"include": {"ids": ["join_fanout_exec_revenue"]}},
                client={
                    "base_url": f"http://127.0.0.1:{port}/v1",
                    "api_key_var": "DBT_DEBUGGER_SCRIPTED_KEY",
                },
                model="scripted",
                rich=None,
                push=False,
                output_dir=tmp_path,
                run={"dir": "run"},
            )
            assert config.env.agent.max_turns == 20
            records = await run_eval(config)
        finally:
            await runner.cleanup()
        return [trace for record in records for trace in record.traces]

    traces = asyncio.run(_run())
    assert len(traces) == 1
    trace = traces[0]
    assert trace.errors == []
    assert turns == list(range(1, submit_turn + 1))
    assert trace.num_turns == submit_turn
    assert trace.stop_condition == stop_condition
    assert trace.info["submitted_diagnosis"] is not None
    assert [entry["tool"] for entry in trace.info["tool_trace"]][
        -1
    ] == "submit_diagnosis"
    assert trace.reward == 1.0
