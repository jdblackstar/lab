"""Deterministic scoring of a submitted diagnosis against the scenario's ``rubric_hints``.

Claim matching, evidence resolution, and rubric evaluation live here so the tool server,
scoring, and the offline validator (``validation/validate_scenarios.py``) cannot drift.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

# -- claim text matching ------------------------------------------------------------

STOPWORDS = frozenset(
    "the a an and or to of in on for with is are was were be as at by from that this "
    "it if then than into over via".split()
)
NEGATION_TOKENS = frozenset(
    "no not never without neither nor nothing none nobody nowhere cannot".split()
)
_NEGATION_FILLER_TOKENS = frozenset(
    "a an the any all and at be been being am is are was were do does did to of in on "
    "with for that this it or really very".split()
)
_NEGATION_CANCEL_TOKENS = frozenset({"just", "only"})
STAKEHOLDER_HEDGE_TOKENS = frozenset(
    """stakeholder analyst analytics requester requestor user team operations ops
    finance growth west-coast west_coast sheet slack channel feared fear fears asked
    asks ask wonder wonders wondered suspect suspects suspected whether question
    questions check checks verify concern concerned claim claims claimed thought believe
    believes believed guess hypothesis theory echo quote said say says mention mentions
    mentioned reported reports report""".split()
)
_SUFFIXES = "ively ingly edly ation ments ment ings ing ied ies ed ly s".split()
_TOKEN = re.compile(r"[a-z0-9_]+")
_CLAUSE_BOUNDARY = re.compile(r"[.;:!?]")


def normalize_text(value: str) -> str:
    """Lowercase, strip accents lightly, and collapse whitespace."""
    decomposed = unicodedata.normalize("NFKD", value)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", stripped.lower()).strip()


def _stem_variants(token: str) -> set[str]:
    """Yield the token plus its inflected bases: plural/past/*-ing* forms strip their
    suffix, doubled consonants collapse (``dropped`` -> ``drop``), and an e-final base
    also matches its consonant-final form. A floor keeps short stems from equating
    unrelated words."""
    stems = {token}
    for suffix in _SUFFIXES:
        if not token.endswith(suffix) or len(token) <= len(suffix):
            continue
        base = token[: -len(suffix)]
        cand = base + ("y" if suffix in ("ies", "ied") else "")
        if len(cand) >= 3:
            stems.add(cand)
            if cand[-1] == cand[-2] and cand[-1] not in "aeiouy":
                stems.add(cand[:-1])
    if token.endswith("ed") and token[-3] in "aeiou" and len(token) > 3:
        stems.add(token[:-1])
    out = set(stems)
    for stem in stems:
        if stem.endswith("e") and len(stem) > 4:
            out.add(stem[:-1])
    return out


def _is_phrase(normalized_option: str) -> bool:
    return any(ch in normalized_option for ch in " _/.-+")


def _option_spans(normalized_text: str, option: str) -> list[tuple[int, int]]:
    """Spans where *option* matches: as a substring if it is a phrase, else by stem."""
    opt = normalize_text(option)
    if not opt:
        return []
    if _is_phrase(opt):
        pattern = f"(?={re.escape(opt)})"
        return [
            (m.start(), m.start() + len(opt))
            for m in re.finditer(pattern, normalized_text)
        ]
    stems = _stem_variants(opt)
    return [
        m.span()
        for m in _TOKEN.finditer(normalized_text)
        if len(m[0]) > 2 and m[0] not in STOPWORDS and stems & _stem_variants(m[0])
    ]


def text_contains_option(text: str, option: str) -> bool:
    return bool(_option_spans(normalize_text(text), option))


def claim_group_matches(text: str, group: list[str]) -> bool:
    return any(text_contains_option(text, option) for option in group)


def option_is_negated_phrase(option: str) -> bool:
    """Return whether *option* is a multi-word accepted phrase with explicit negation."""
    opt = normalize_text(option)
    return _is_phrase(opt) and bool(set(_TOKEN.findall(opt)) & NEGATION_TOKENS)


def _coverage(text: str, pattern: list[list[str]]) -> float:
    return sum(claim_group_matches(text, group) for group in pattern) / len(pattern)


def allowed_models(variant: dict[str, Any]) -> set[str]:
    """``allowed_models`` of an ``accepted_diagnoses`` entry; defaults to ``required_models``."""
    return set(variant.get("allowed_models", variant["required_models"]))


def variant_scores(
    variant: dict[str, Any], buggy_models: list[str], root_cause: str, fix: str
) -> tuple[bool, float, float]:
    """``(models_ok, root_coverage, fix_coverage)`` of a submission against one
    ``accepted_diagnoses`` entry; a coverage of 1 means that part matches."""
    models = (
        set(variant["required_models"]) <= set(buggy_models) <= allowed_models(variant)
    )
    root = _coverage(root_cause, variant["root_cause_all_of"])
    return models, root, max(_coverage(fix, p) for p in variant["fix_variants"])


# -- evidence -----------------------------------------------------------------------
#
# An evidence ref is what the ``add_*_evidence`` tools store; ``required_evidence``
# entries name the facts a diagnosis must cite in the same vocabulary.

RECORD_NAME_KEY = {"model": "model", "test": "name"}
"""Field that names a ``model``/``test`` record, in refs, requirements, and records."""


def project_files(spec: dict[str, Any]) -> dict[str, str]:
    return {entry["path"]: entry["content"] for entry in spec["dbt_project"]["files"]}


def matching_sample_rows(
    table: dict[str, Any], match: dict[str, Any]
) -> list[dict[str, Any]]:
    return [
        row
        for row in table["rows"]
        if isinstance(row, dict) and all(row.get(k) == v for k, v in match.items())
    ]


def parse_match_json(match_json: str) -> dict[str, Any]:
    """Parse a sample-row match into a non-empty object of scalar values."""
    if not match_json.strip():
        raise ValueError("sample_rows evidence requires non-empty match_json")
    try:
        raw = json.loads(match_json)
    except json.JSONDecodeError as exc:
        raise ValueError(f"match_json must be valid JSON: {exc}") from exc
    if not isinstance(raw, dict) or not raw:
        raise ValueError("match_json must decode to a non-empty object")
    out: dict[str, Any] = {}
    for key, value in raw.items():
        if not key.strip():
            raise ValueError("match_json keys must be non-empty strings")
        if not (value is None or isinstance(value, (str, int, float, bool))):
            raise ValueError("match_json values must be JSON scalar values")
        out[key.strip()] = value
    return out


def missing_anchors(text: str, anchors: list[str]) -> list[str]:
    return [anchor for anchor in anchors if not text_contains_option(text, anchor)]


def run_history_entries(record_type: str, run_history: dict[str, Any]) -> list[Any]:
    """The summary string, the warning strings, or the ``model``/``test`` records."""
    if record_type == "summary":
        return [run_history["summary"]]
    if record_type == "warning":
        return run_history.get("warnings", [])
    return run_history[{"model": "model_results", "test": "tests"}[record_type]]


def entry_matches(entry: Any, filters: dict[str, Any]) -> bool:
    """Whether a run-history entry passes the name, status, and ``contains`` filters of
    an evidence ref or requirement; blank filters match everything."""
    record_type = filters["record_type"]
    contains = str(filters.get("contains", "")).strip()
    if record_type in ("summary", "warning"):
        return not contains or text_contains_option(entry, contains)
    name_key = RECORD_NAME_KEY[record_type]
    name = str(filters.get(name_key, "")).strip()
    status = str(filters.get("status", "")).strip().lower()
    if name and str(entry.get(name_key, "")).strip() != name:
        return False
    if status and str(entry.get("status", "")).strip().lower() != status:
        return False
    return not contains or text_contains_option(
        json.dumps(entry, sort_keys=True), contains
    )


def evidence_matches(
    ref: dict[str, Any], requirement: dict[str, Any], spec: dict[str, Any]
) -> bool:
    """Whether stored *ref* cites the artifact *requirement* names, still selects its
    records, and covers its ``all_of`` anchors."""
    kind = requirement["kind"]
    if ref.get("kind") != kind:
        return False
    if kind == "file_span":
        if ref.get("path") != requirement["path"]:
            return False
        content = project_files(spec).get(ref.get("path"))
        start, end = int(ref.get("start_line", 0)), int(ref.get("end_line", 0))
        if content is None or start < 1 or end < start:
            return False
        segment = "\n".join(content.splitlines()[start - 1 : end])
        return not missing_anchors(segment, requirement["all_of"])
    if kind == "sample_rows":
        table = requirement["table"]
        if ref.get("table") != table or table not in spec["sample_data"]:
            return False
        try:
            match = parse_match_json(str(ref.get("match_json", "")))
        except ValueError:
            return False
        if any(match.get(key) != value for key, value in requirement["match"].items()):
            return False
        rows = matching_sample_rows(spec["sample_data"][table], match)
        if len(rows) < requirement.get("min_rows", 1):
            return False
        return not missing_anchors(
            json.dumps(rows, sort_keys=True), requirement["all_of"]
        )
    if ref.get("record_type") != requirement["record_type"]:
        return False
    return any(
        entry_matches(entry, ref) and entry_matches(entry, requirement)
        for entry in run_history_entries(
            requirement["record_type"], spec["run_history"]
        )
    )


# -- audit --------------------------------------------------------------------------


@dataclass
class Audit:
    """Deterministic audit of one submission. ``strict_pass`` is the reward; the rest
    are diagnostic metrics. The defaults describe a rollout with no submission."""

    has_submission: bool = False
    strict_pass: float = 0.0
    has_bug_match: bool = False
    buggy_models_match: bool = False
    root_cause_ok: bool = False
    fix_ok: bool = False
    required_evidence_ok: bool = False
    required_evidence_coverage: float = 0.0
    forbidden_ok: bool = True
    diagnosis_variant_ok: bool = False
    root_cause_coverage: float = 0.0
    fix_coverage: float = 0.0
    no_bug_semantic_partial: float = 0.0
    expected_models: list[str] = field(default_factory=list)


def score_diagnosis(submission: dict[str, Any] | None, spec: dict[str, Any]) -> Audit:
    """Audit a stored ``submit_diagnosis`` payload against the scenario's rubric.

    A strict pass needs the right ``has_bug`` label, one accepted diagnosis variant fully
    satisfied (models, root cause, fix), every required evidence entry cited, and no
    forbidden claim stated. The coverage fields grade partial understanding.
    """
    audit = Audit(
        has_submission=submission is not None,
        expected_models=list(spec["ground_truth"]["affected_models"]),
    )
    if submission is None:
        return audit
    hints = spec["rubric_hints"]
    root_cause = str(submission.get("root_cause", ""))
    fix = str(submission.get("fix", ""))
    buggy_models = list(submission.get("buggy_models") or [])

    audit.has_bug_match = bool(submission.get("has_bug")) == bool(spec["has_bug"])
    results = [
        variant_scores(variant, buggy_models, root_cause, fix)
        for variant in hints["accepted_diagnoses"]
    ]
    audit.buggy_models_match = any(models for models, _, _ in results)
    audit.root_cause_ok = any(root == 1 for _, root, _ in results)
    audit.fix_ok = any(fix == 1 for _, _, fix in results)
    audit.diagnosis_variant_ok = any(m and r == f == 1 for m, r, f in results)
    audit.root_cause_coverage = max(root for _, root, _ in results)
    audit.fix_coverage = max(fix for _, _, fix in results)

    evidence = submission.get("evidence") or []
    requirements = hints["required_evidence"]
    hits = sum(
        any(evidence_matches(ref, requirement, spec) for ref in evidence)
        for requirement in requirements
    )
    audit.required_evidence_coverage = hits / len(requirements)
    audit.required_evidence_ok = hits == len(requirements)

    diagnosis_text = " ".join([root_cause, fix, json.dumps(buggy_models)])
    audit.forbidden_ok = not states_forbidden_claim(diagnosis_text, hints)

    strict = (
        audit.has_bug_match
        and audit.diagnosis_variant_ok
        and audit.required_evidence_ok
        and audit.forbidden_ok
    )
    audit.strict_pass = 1.0 if strict else 0.0
    if not spec["has_bug"] and audit.has_bug_match and audit.forbidden_ok:
        audit.no_bug_semantic_partial = (
            audit.root_cause_coverage
            + audit.fix_coverage
            + audit.required_evidence_coverage
        ) / 3.0
    return audit


# -- forbidden claims ---------------------------------------------------------------
#
# A forbidden claim pattern matches like an accepted one, except that an option found in
# text that explicitly negates it does not count: "the mart is not broken" must not trip
# a forbidden "broken" claim. Two negations are recognised. A negation token in the same
# clause with at most one content word before the option ("is not really broken"), and
# an accepted negated phrase from the rubric itself ("no dbt bug") covering the span.


def accepted_options(variant: dict[str, Any]) -> list[str]:
    patterns = [variant["root_cause_all_of"], *variant["fix_variants"]]
    return [option for pattern in patterns for group in pattern for option in group]


def _locally_negated(
    text: str, span: tuple[int, int], tokens: list[re.Match[str]]
) -> bool:
    """Whether a negation token precedes *span* in its clause, with at most one content
    word between (and no ``just``/``only`` that cancels it)."""
    start, end = span
    first = next(
        (i for i, t in enumerate(tokens) if t.start() < end and start < t.end()), None
    )
    if first is None:
        return False
    content_tokens, interstitial = 0, set()
    for idx in range(first - 1, -1, -1):
        token = tokens[idx][0]
        if _CLAUSE_BOUNDARY.search(text[tokens[idx].end() : tokens[idx + 1].start()]):
            return False
        if token in NEGATION_TOKENS:
            return not (interstitial & _NEGATION_CANCEL_TOKENS)
        interstitial.add(token)
        if token not in _NEGATION_FILLER_TOKENS:
            content_tokens += 1
            if content_tokens > 1:
                return False
    return False


def _echoes_stakeholder(text: str, span_start: int, tokens: list[re.Match[str]]) -> bool:
    """Whether an attribution hedge (``the stakeholder feared ...``) precedes *span* in
    its clause, so a diagnosis that quotes the stakeholder's concern is reporting it,
    not asserting it."""
    hedged = False
    prev_end = 0
    for token in tokens:
        if token.start() >= span_start:
            break
        if _CLAUSE_BOUNDARY.search(text[prev_end : token.start()]):
            hedged = False
        if token[0] in STAKEHOLDER_HEDGE_TOKENS:
            hedged = True
        prev_end = token.end()
    return hedged


def states_forbidden_claim(text: str, hints: dict[str, Any]) -> bool:
    """Whether *text* states any ``forbidden_claims`` pattern outside negation."""
    normalized = normalize_text(text)
    tokens = list(_TOKEN.finditer(normalized))
    protected = {
        span
        for variant in hints["accepted_diagnoses"]
        for option in accepted_options(variant)
        if option_is_negated_phrase(option)
        for span in _option_spans(normalized, option)
    }

    def group_matches(group: list[str]) -> bool:
        return any(
            not any(p_start <= start and end <= p_end for p_start, p_end in protected)
            and not _locally_negated(normalized, (start, end), tokens)
            and not _echoes_stakeholder(normalized, start, tokens)
            for option in group
            for start, end in _option_spans(normalized, option)
        )

    return any(
        all(group_matches(group) for group in pattern)
        for pattern in hints.get("forbidden_claims") or []
    )
