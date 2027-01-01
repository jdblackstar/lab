"""Validate bundled scenario JSON files against schema and corpus rules.

Run from repo root or this directory:

    uv run python validation/validate_scenarios.py

Each file is checked against ``scenario.schema.json`` first; the checks below assume
the schema passed and only verify what a schema cannot: cross-references between
sections, that every ``required_evidence`` entry is satisfiable by the bundled
artifacts, and that the documented ground truth passes the scored contract.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from dbt_debugger.scoring import (
    allowed_models,
    claim_group_matches,
    entry_matches,
    matching_sample_rows,
    missing_anchors,
    option_is_negated_phrase,
    project_files,
    run_history_entries,
    variant_scores,
)
from dbt_debugger.toolset import GOLD_DIR, TRAIN_DIR, normalize_rel_path

SCHEMA = Draft202012Validator(
    json.loads(
        (Path(__file__).resolve().parent / "scenario.schema.json").read_text("utf-8")
    )
)
REQUIRED_CATEGORIES = "config incremental join logic macro no_bug source_schema".split()
TARGET_TIER_COUNTS = {1: 2, 2: 3, 3: 3, 4: 2}
MIN_TOTAL_SCENARIOS = 10
MIN_NO_BUG_SCENARIOS = 4


def _schema_errors(data: dict[str, Any]) -> list[str]:
    errors = sorted(
        (".".join(str(part) for part in error.absolute_path), error.message)
        for error in SCHEMA.iter_errors(data)
    )
    return [f"schema {loc}: {msg}" if loc else f"schema: {msg}" for loc, msg in errors]


def _variant_overlaps_forbidden_claim(
    variant: dict[str, Any], forbidden: list[list[str]]
) -> list[str]:
    """Return accepted negated phrases that together satisfy every group in *forbidden*.

    Scoring exempts accepted negated phrases ("no dbt bug") from forbidden-claim
    matching, so an accepted phrase that also spells out a forbidden claim would make
    that forbidden claim unenforceable.
    """

    def negated(pattern: list[list[str]], source: str) -> list[tuple[str, str]]:
        options = [option for group in pattern for option in group]
        return [
            (source, option) for option in options if option_is_negated_phrase(option)
        ]

    root_options = negated(variant["root_cause_all_of"], "root_cause_all_of")
    for idx, fix in enumerate(variant["fix_variants"]):
        phrases = root_options + negated(fix, f"fix_variants[{idx}]")
        matched: set[str] = set()
        for group in forbidden:
            hits = {
                f"{s}: {o}"
                for s, o in phrases
                if claim_group_matches(o, group, forbidden=True)
            }
            if not hits:
                break
            matched.update(hits)
        else:
            return sorted(matched)
    return []


def _required_evidence_error(
    requirement: dict[str, Any], data: dict[str, Any]
) -> str | None:
    kind = requirement["kind"]
    if kind == "file_span":
        path, files = requirement["path"], project_files(data)
        if path not in files:
            return f"file_span path not found in project files: {path!r}"
        if missing := missing_anchors(files[path], requirement["all_of"]):
            return f"file_span anchors not found in {path!r}: {missing!r}"
        return None
    if kind == "sample_rows":
        table, match = requirement["table"], requirement["match"]
        if table not in data["sample_data"]:
            return f"sample_rows table not found in sample_data: {table!r}"
        rows = matching_sample_rows(data["sample_data"][table], match)
        if not rows:
            return f"sample_rows match selects 0 rows in {table!r}: {match!r}"
        min_rows = requirement.get("min_rows", 1)
        if len(rows) < min_rows:
            return (
                f"sample_rows match selects {len(rows)} row(s) in {table!r}, fewer than "
                f"min_rows={min_rows}"
            )
        if missing := missing_anchors(
            json.dumps(rows, sort_keys=True), requirement["all_of"]
        ):
            return f"sample_rows anchors not found in matched rows for {table!r}: {missing!r}"
        return None
    record_type = requirement["record_type"]
    model_names = {model["name"] for model in data["dag"]["models"]}
    if record_type == "model" and requirement.get("model") not in model_names:
        return (
            f"run_history model must reference dag.models: {requirement.get('model')!r}"
        )
    if record_type == "test" and not requirement.get("name", "").strip():
        return "run_history test evidence requires name"
    if (
        record_type in ("summary", "warning")
        and not requirement.get("contains", "").strip()
    ):
        return f"run_history {record_type} evidence requires contains"
    entries = run_history_entries(record_type, data["run_history"])
    if any(entry_matches(entry, requirement) for entry in entries):
        return None
    filters = {
        key: value
        for key, value in requirement.items()
        if key not in ("kind", "record_type") and str(value).strip()
    }
    return f"run_history {record_type} requirement is not satisfiable: {filters!r}"


def _validate_one(path: Path, data: dict[str, Any]) -> list[str]:
    """Return a list of error strings for a single scenario file."""
    errors = _schema_errors(data)
    if errors:
        return errors

    if data["scenario_id"] != path.stem:
        errors.append(
            f"scenario_id {data['scenario_id']!r} must match filename stem {path.stem!r}"
        )
    split_dir = path.parent.name
    declared_split = (data.get("metadata") or {}).get("corpus_split")
    if declared_split is None:
        if split_dir == "train":
            errors.append(
                f"metadata.corpus_split must be {split_dir!r} for a scenario shipped in "
                f"scenarios/{split_dir}/"
            )
    elif declared_split != split_dir:
        errors.append(
            f"metadata.corpus_split {declared_split!r} does not match the containing "
            f"scenarios/{split_dir}/ directory"
        )
    truth = data["ground_truth"]
    if data["has_bug"] is False:
        if "no_bug" not in data["failure_categories"]:
            errors.append(
                "has_bug false requires failure_categories to include 'no_bug'"
            )
        if not truth["root_cause"].startswith("No bug"):
            errors.append(
                "ground_truth.root_cause must start with 'No bug' when has_bug is false"
            )
        if truth["affected_models"]:
            errors.append(
                "ground_truth.affected_models should be empty when has_bug is false"
            )

    file_paths = set(project_files(data))
    # The tools store project-relative paths in this form, and every other spec path must
    # name one of these files, so a non-canonical entry makes its citations unmatchable.
    for path in sorted(file_paths):
        try:
            canonical = normalize_rel_path(path)
        except ValueError:
            canonical = ""
        if path != canonical and not canonical:
            errors.append(
                f"dbt_project.files path is not a project-relative path: {path!r}"
            )
        elif path != canonical:
            errors.append(
                f"dbt_project.files path must be normalized the way the tools store it "
                f"(expected {canonical!r}): {path!r}"
            )
    model_names = {model["name"] for model in data["dag"]["models"]}
    for model in data["dag"]["models"]:
        if model["path"] not in file_paths:
            errors.append(f"dag model path not in dbt_project.files: {model['path']!r}")
    for name in truth["affected_models"]:
        if name not in model_names:
            errors.append(
                f"ground_truth.affected_models references unknown model: {name!r}"
            )
    for immutable in data["artifact_manifest"]["immutable_paths"]:
        if immutable not in file_paths:
            errors.append(
                f"immutable_paths entry not found in dbt_project.files: {immutable!r}"
            )
    for table_key, table in data["sample_data"].items():
        columns = {column["name"] for column in table["columns"]}
        for i, row in enumerate(table["rows"]):
            for key in row:
                if key not in columns:
                    errors.append(
                        f"sample_data.{table_key}.rows[{i}] has unknown key {key!r} "
                        "(not in columns)"
                    )
    if "```" in json.dumps(data):
        errors.append(
            "scenario JSON must not contain triple-backtick fences inside strings"
        )

    # Rubric contract: accepted diagnoses name real models; accepted negations cannot
    # satisfy a forbidden claim; no-bug scenarios forbid something.
    hints = data["rubric_hints"]
    forbidden_claims = hints.get("forbidden_claims") or []
    for idx, variant in enumerate(hints["accepted_diagnoses"]):
        required, allowed = set(variant["required_models"]), allowed_models(variant)
        if unknown := sorted(required - model_names):
            errors.append(
                f"accepted_diagnoses[{idx}] required_models reference unknown models: "
                f"{unknown!r}"
            )
        if unknown := sorted(allowed - model_names):
            errors.append(
                f"accepted_diagnoses[{idx}] allowed_models reference unknown models: "
                f"{unknown!r}"
            )
        if not required <= allowed:
            errors.append(
                f"accepted_diagnoses[{idx}] required_models must be a subset of "
                "allowed_models"
            )
        for forbidden_idx, forbidden in enumerate(forbidden_claims):
            if overlap := _variant_overlaps_forbidden_claim(variant, forbidden):
                errors.append(
                    f"accepted_diagnoses[{idx}] overlaps forbidden_claims"
                    f"[{forbidden_idx}] via accepted negated phrases: {overlap!r}"
                )
    if data["has_bug"] is False and not forbidden_claims:
        errors.append("no_bug scenarios should declare rubric_hints.forbidden_claims")

    for idx, requirement in enumerate(hints["required_evidence"]):
        if (error := _required_evidence_error(requirement, data)) is not None:
            errors.append(f"required_evidence[{idx}] {error}")

    results = [
        variant_scores(
            variant, truth["affected_models"], truth["root_cause"], truth["fix"]
        )
        for variant in hints["accepted_diagnoses"]
    ]
    if not any(models for models, _, _ in results):
        errors.append(
            "ground_truth.affected_models do not satisfy any accepted_diagnoses "
            "model contract"
        )
    if not any(m and r == f == 1 for m, r, f in results):
        errors.append(
            "ground_truth root_cause/fix/affected_models do not satisfy any "
            "accepted_diagnoses variant"
        )
    return errors


def _validate_corpus(payloads: list[dict[str, Any]]) -> list[str]:
    errors: list[str] = []
    categories = [set(data["failure_categories"]) for data in payloads]
    if len(payloads) < MIN_TOTAL_SCENARIOS:
        errors.append(
            f"corpus: need at least {MIN_TOTAL_SCENARIOS} scenarios; found {len(payloads)}"
        )
    for category in REQUIRED_CATEGORIES:
        if not any(category in cats for cats in categories):
            errors.append(f"corpus: no scenario tagged with {category}")
    no_bug_count = sum(data["has_bug"] is False for data in payloads)
    if no_bug_count < MIN_NO_BUG_SCENARIOS:
        errors.append(
            f"corpus: need at least {MIN_NO_BUG_SCENARIOS} no_bug scenarios; "
            f"found {no_bug_count}"
        )
    for tier, target in TARGET_TIER_COUNTS.items():
        count = sum(data["difficulty_tier"] == tier for data in payloads)
        if count < target:
            errors.append(
                f"corpus: need at least {target} tier {tier} scenarios; found {count}"
            )
    for pure in ("logic", "config"):
        if {pure} not in categories:
            errors.append(f"corpus: need at least one pure {pure} scenario")
    return errors


def _validate_directory(directory: Path) -> tuple[list[str], list[dict[str, Any]]]:
    """Validate each scenario file in *directory*; return errors and the valid payloads."""
    errors: list[str] = []
    payloads: list[dict[str, Any]] = []
    json_files = sorted(directory.glob("*.json"))
    if not json_files:
        return [f"No JSON scenarios under {directory}"], payloads
    for path in json_files:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"{path.name}: invalid JSON ({exc})")
            continue
        if not isinstance(data, dict):
            errors.append(f"{path.name}: root must be an object")
            continue
        file_errors = _validate_one(path, data)
        errors.extend(f"{path.name}: {msg}" for msg in file_errors)
        if not file_errors:
            payloads.append(data)
    return errors, payloads


def main() -> int:
    """Validate gold (each file plus corpus balance) and train (each file only); the
    loader finds scenarios by id alone, so ids must not repeat across splits."""
    gold_errors, gold = _validate_directory(GOLD_DIR)
    train_errors, train = _validate_directory(TRAIN_DIR)
    all_errors = [*gold_errors, *_validate_corpus(gold), *train_errors]
    shared = {d["scenario_id"] for d in gold} & {d["scenario_id"] for d in train}
    all_errors.extend(
        f"scenario_id {sid!r} is in both gold and train" for sid in sorted(shared)
    )

    if all_errors:
        print("Validation failed:", file=sys.stderr)
        for line in all_errors:
            print(f"  - {line}", file=sys.stderr)
        return 1
    print(f"OK: {len(gold)} gold and {len(train)} train scenario(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
