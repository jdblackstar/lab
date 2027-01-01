"""Right and wrong phrasings for each train scenario's claim patterns.

Train scenarios feed reward, so a wrong diagnosis that passes and a right one that fails
are both reward noise. Each case scores root cause, fix, models, and forbidden claims,
without evidence."""

from __future__ import annotations

import pytest

from dbt_debugger.scoring import score_diagnosis
from dbt_debugger.toolset import load_scenario_spec

TIE = "train_window_tie_ticket_status"
UTC = "train_no_bug_utc_local_day"
TOMB = "train_incremental_hard_delete_tombstone"
UNION = "train_union_positional_payment_columns"

CASES = [
    # -- window tie: row_number has no tie-breaker for equal updated_at ---------------
    (
        TIE,
        True,
        "int_latest_ticket_status orders the row_number window only by updated_at, and "
        "T100's pending and resolved events share the same timestamp, so the pick is "
        "nondeterministic.",
        ["int_latest_ticket_status"],
        "Add event_id desc as a tie-breaker after updated_at in int_latest_ticket_status.",
        True,
    ),
    (
        TIE,
        True,
        "Two T100 events are tied on updated_at, so the window in "
        "int_latest_ticket_status can return either one on each rebuild.",
        ["int_latest_ticket_status"],
        "Make the order by deterministic with a second sort on the unique event_id.",
        True,
    ),
    (
        TIE,
        True,
        "The latest-status window in int_latest_ticket_status has no tie-breaker for "
        "events at the same timestamp; it is not a duplicate API delivery.",
        ["int_latest_ticket_status"],
        "Order the window by updated_at desc, event_id desc so the tie breaks stably.",
        True,
    ),
    (
        TIE,
        True,
        "The window in int_latest_ticket_status can pick either T100 event at the "
        "same timestamp.",
        ["int_latest_ticket_status"],
        "Sort by updated_at desc, event_id desc.",
        True,
    ),
    (
        TIE,
        True,
        "The window in int_latest_ticket_status can pick either T100 event at the "
        "same timestamp.",
        ["int_latest_ticket_status"],
        "Keep the existing sort by updated_at and log the event id for diagnostics.",
        False,
    ),
    (
        TIE,
        True,
        "int_latest_ticket_status's row_number sees a duplicate API delivery of T100 "
        "with the same timestamp.",
        ["int_latest_ticket_status"],
        "Dedupe the duplicated event_id rows in int_latest_ticket_status.",
        False,
    ),
    (
        TIE,
        True,
        "int_latest_ticket_status's row_number window ties T100's events on the same "
        "timestamp.",
        ["int_latest_ticket_status"],
        "Add random() to the order by as a tiebreaker.",
        False,
    ),
    (
        TIE,
        True,
        "The backlog report counts resolved tickets as open.",
        ["rpt_support_backlog"],
        "Change the backlog status filter.",
        False,
    ),
    # -- UTC vs local day: no dbt bug -------------------------------------------------
    (
        UTC,
        False,
        "No bug: the mart reports UTC dates and operations uses America/Los_Angeles "
        "local dates, so starts just after midnight UTC fall on the prior local day.",
        [],
        "No fix needed; document the mart as UTC and align the operations report.",
        True,
    ),
    (
        UTC,
        False,
        "Nothing is wrong in dbt; the two reports bucket the same UTC timestamps into "
        "different time zones, and the refresh was not broken.",
        [],
        "Label the mart as UTC days and add a separate local-day metric if needed.",
        True,
    ),
    (
        UTC,
        False,
        "The pipeline is working as designed: UTC calendar days versus Los Angeles "
        "local days explains the gap.",
        [],
        "No change needed; do not convert int_subscription_starts, just document UTC.",
        True,
    ),
    (
        UTC,
        True,
        "The warehouse refresh shifted timestamps when converting UTC to local time.",
        ["int_subscription_starts"],
        "Convert int_subscription_starts to local time.",
        False,
    ),
    (
        UTC,
        False,
        "No bug in reporting, but the refresh shifted some UTC rows to the local day.",
        [],
        "No fix needed; document UTC versus local.",
        False,
    ),
    (
        UTC,
        False,
        "UTC versus local days explains it; there is no dbt bug.",
        [],
        "Rewrite fct_subscription_starts_daily to convert to Los Angeles time.",
        False,
    ),
    # -- tombstone: deletes never reach the incremental merge ------------------------
    (
        TOMB,
        True,
        "int_current_inventory excludes the newest tombstone from its merge output, so "
        "the incremental merge never deletes the product-warehouse row.",
        ["int_current_inventory"],
        "Change int_current_inventory to propagate tombstones into the merge with an "
        "is_deleted flag.",
        True,
    ),
    (
        TOMB,
        True,
        "In int_current_inventory the where clause removes the delete event, so the "
        "incremental merge never sees the tombstone.",
        ["int_current_inventory"],
        "Stop filtering tombstones in int_current_inventory; carry them through as "
        "is_deleted.",
        True,
    ),
    (
        TOMB,
        True,
        "The is_deleted = false filter in int_current_inventory drops tombstones before "
        "the merge on unique_key.",
        ["int_current_inventory"],
        "Keep tombstone rows in int_current_inventory and add a post-merge delete.",
        True,
    ),
    (
        TOMB,
        True,
        "int_current_inventory filters out tombstones before the incremental merge.",
        ["int_current_inventory", "fct_inventory_available"],
        "Keep tombstones in int_current_inventory and filter out is_deleted rows in "
        "fct_inventory_available. Do not include event_id in the merge key.",
        True,
    ),
    (
        TOMB,
        True,
        "int_current_inventory filters out tombstones before the incremental merge.",
        ["int_current_inventory"],
        "Keep tombstones in int_current_inventory and include event_id in the merge key.",
        False,
    ),
    (
        TOMB,
        True,
        "int_current_inventory's incremental merge uses the wrong unique_key, so the "
        "delete event is dropped.",
        ["int_current_inventory"],
        "Change the unique_key in int_current_inventory to include event_id so the "
        "delete event is retained.",
        False,
    ),
    (
        TOMB,
        True,
        "The tombstone event never arrived from the source feed.",
        [],
        "Ask the source team to resend the removal.",
        False,
    ),
    (
        TOMB,
        True,
        "rpt_low_stock's threshold is too high.",
        ["rpt_low_stock"],
        "Lower the low-stock threshold.",
        False,
    ),
    # -- union by position: wallet fee and gross swap --------------------------------
    (
        UNION,
        True,
        "int_all_payments unions select * branches with union all, which aligns by "
        "position, so wallet fee_amount and gross_amount swap.",
        ["int_all_payments"],
        "In int_all_payments, select the same explicit ordered column list in both "
        "branches.",
        True,
    ),
    (
        UNION,
        True,
        "stg_wallet_payments has a different column order, and int_all_payments' union "
        "all matches columns by position, so gross_amount gets the fee.",
        ["int_all_payments"],
        "List the columns explicitly, in the same order, in both selects of "
        "int_all_payments.",
        True,
    ),
    (
        UNION,
        True,
        "The positional union in int_all_payments swaps fee_amount and gross_amount "
        "for wallet rows.",
        ["int_all_payments"],
        "Use union all by name in int_all_payments.",
        True,
    ),
    (
        UNION,
        True,
        "int_all_payments unions with select *, aligned by position, so fee_amount and "
        "gross_amount swap.",
        ["stg_wallet_payments"],
        "In stg_wallet_payments reorder the columns to gross_amount, fee_amount.",
        False,
    ),
    (
        UNION,
        True,
        "Wallet source values are negative.",
        [],
        "Take the absolute value of wallet amounts.",
        False,
    ),
    (
        UNION,
        True,
        "fct_daily_payment_net computes net wrong for wallet rows.",
        ["fct_daily_payment_net"],
        "Change the net formula in fct_daily_payment_net.",
        False,
    ),
]


@pytest.mark.parametrize(
    ("scenario_id", "has_bug", "root_cause", "buggy_models", "fix", "passes"),
    CASES,
    ids=[f"{c[0]}-{'right' if c[5] else 'wrong'}-{i}" for i, c in enumerate(CASES)],
)
def test_train_claim_patterns(
    scenario_id: str,
    has_bug: bool,
    root_cause: str,
    buggy_models: list[str],
    fix: str,
    passes: bool,
) -> None:
    audit = score_diagnosis(
        {
            "has_bug": has_bug,
            "root_cause": root_cause,
            "buggy_models": buggy_models,
            "fix": fix,
        },
        load_scenario_spec(scenario_id),
    )
    assert (
        audit.has_bug_match and audit.diagnosis_variant_ok and audit.forbidden_ok
    ) is passes
