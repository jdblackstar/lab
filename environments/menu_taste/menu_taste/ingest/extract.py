"""Structure a source document into canonical menus with Claude.

One request per document: the model sees every part (PDF pages, photos, text) and
returns zero or more menus validated against ``schema.MenuBody``.
"""

from __future__ import annotations

import base64
import json
import time

from pydantic import BaseModel, Field

from ..schema import MenuBody
from .sources import Part, SourceDoc

DEFAULT_MODEL = "claude-opus-5-5"
DEFAULT_EFFORT = "medium"

# Server-side refusal fallbacks, requested through this beta header. Endpoints that
# reject unknown betas fail every document unless fallbacks are turned off.
SERVER_SIDE_FALLBACK_BETA = "server-side-fallback-2026-07-01"

SYSTEM_PROMPT = """You convert catering menus into structured records for a research dataset \
about menu composition. Documents may be designed PDFs, phone photos of printed menus, \
spreadsheets, proposals, emails, or banquet event orders.

Rules:
- Copy dish names and descriptions verbatim (fix only obvious OCR errors). Never invent, \
merge, or embellish dishes.
- Leave out prices, per-person costs, minimums, fees, taxes, gratuity, and any client, \
host, honoree, venue, or company names, contact details, and exact dates. Keep the month \
or season if stated or clearly implied; keep the event type ("wedding", "corporate lunch").
- One record per distinct menu. A document can hold several menus (e.g. a proposal with \
three dinner options, or a cocktail hour followed by a plated dinner for the same event; \
the latter is ONE menu with sections in service order).
- kind: "event" if it is what was (or will be) served at a specific event; "sample" if it \
is a complete, composed showcase menu; "package" for tiered/priced bundles; "catalog" for \
lists of options the client chooses from ("select three", "choice of"). When unsure \
between event and sample, use sample.
- Sections follow the order of service. Use the course that matches the section's role \
(passed and displayed bites are hors_doeuvres or display; a raw bar is raw_bar). Set \
section.service when it differs from or refines the menu's overall service (passed \
hors d'oeuvres at a plated dinner, a family-style main at a seated dinner, a carving station).
- selection: "guest_choice" when each guest chooses (e.g. "choice of entrée"); \
"host_choice" when the client selects some items when booking (set select_count).
- Mark dietary tags only when the menu states them (V, VG, GF, DF, etc.). Use role \
"dietary_alternate" for items offered only to guests with restrictions, "kids" for a \
children's meal (even if boxed), "boxed_lunch" for other boxed lunches, and "upgrade" \
for optional add-ons. Treat meal labels as headings; list only named foods as items.
- Drinks: signature cocktails, wine pairings, beer, non-alcoholic drinks, coffee service \
and bar packages are their own sections. A wine paired with a course goes in that item's \
pairing field instead.
- If the document contains no menu, return an empty list and say why in document_notes. \
Use document_notes for anything illegible or ambiguous."""


class ExtractionResult(BaseModel):
    menus: list[MenuBody]
    document_notes: list[str] = Field(default_factory=list)


class ExtractionError(Exception):
    pass


def _block(part: Part) -> dict:
    if part.kind == "text":
        return {
            "type": "text",
            "text": f"<file name={part.label!r}>\n{part.data}\n</file>",
        }
    data = base64.standard_b64encode(part.data).decode("ascii")
    if part.kind == "pdf":
        return {
            "type": "document",
            "title": part.label,
            "source": {"type": "base64", "media_type": "application/pdf", "data": data},
        }
    return {
        "type": "image",
        "source": {"type": "base64", "media_type": part.media_type, "data": data},
    }


def _messages(doc: SourceDoc) -> list[dict]:
    content = [_block(p) for p in doc.parts]
    content.append(
        {
            "type": "text",
            "text": "Extract every menu from the file(s) above. Notes from loading: "
            + ("; ".join(doc.notes) or "none"),
        }
    )
    return [{"role": "user", "content": content}]


def _check_stop(message) -> None:
    if message.stop_reason == "refusal":
        raise ExtractionError(f"model declined: {message.stop_details}")
    if message.stop_reason == "max_tokens":
        raise ExtractionError("output hit max_tokens; split the document and retry")


def _result(message) -> ExtractionResult:
    _check_stop(message)
    text = "".join(b.text for b in message.content if b.type == "text")
    try:
        return ExtractionResult.model_validate_json(text)
    except ValueError as e:
        raise ExtractionError(
            f"no structured output (stop_reason={message.stop_reason}): {e}"
        ) from e


def _retrying(call, delays=(10, 30, 90, 270)):
    """``call()``, retried on errors that outlast the SDK's own retries (network
    failures, rate limits, 5xx); a batch that already ran must not be dropped
    over a blip."""
    import anthropic

    for delay in delays:
        try:
            return call()
        except (
            anthropic.APIConnectionError,
            anthropic.RateLimitError,
            anthropic.InternalServerError,
        ):
            time.sleep(delay)
    return call()


BATCH_BYTES = 200 * 1024**2
"""Request JSON per Message Batch; Anthropic's limit is 256 MB."""


def extract_menus_batch(
    docs: list[SourceDoc],
    *,
    client,
    model: str = DEFAULT_MODEL,
    effort: str = DEFAULT_EFFORT,
    poll: float = 60.0,
    on_submit=None,
    on_results=None,
) -> dict[str, ExtractionResult | Exception]:
    """Extract every document through Anthropic's Message Batches API, at half price.

    Same request as ``extract_menus`` minus server-side fallbacks, which batches don't
    support: a refused document comes back as an ``ExtractionError``. Blocks until
    every batch ends (usually under an hour, at most 24). Returns results by document
    sha256; ``on_results`` also gets each batch's results as soon as it ends.
    """
    from anthropic import transform_schema

    params = {
        "model": model,
        "max_tokens": 64000,
        "system": SYSTEM_PROMPT,
        "output_config": {
            "effort": effort,
            "format": {
                "type": "json_schema",
                "schema": transform_schema(ExtractionResult),
            },
        },
    }
    chunks: list[list[dict]] = [[]]
    size = 0
    for doc in docs:
        request = {
            "custom_id": doc.sha256,  # 64 hex characters, the most a custom_id allows
            "params": {**params, "messages": _messages(doc)},
        }
        n = len(json.dumps(request))
        if chunks[-1] and (size + n > BATCH_BYTES or len(chunks[-1]) >= 100_000):
            chunks.append([])
            size = 0
        chunks[-1].append(request)
        size += n
    chunks = [c for c in chunks if c]
    batches = []
    out: dict[str, ExtractionResult | Exception] = {}
    for i, requests in enumerate(chunks):
        try:
            batch = client.messages.batches.create(requests=requests)
        except Exception as e:  # noqa: BLE001 - still collect the batches already running
            # Fail this chunk and the rest; the batches created so far still bill,
            # so their results are read and checkpointed below.
            for rest in chunks[i:]:
                for r in rest:
                    out[r["custom_id"]] = ExtractionError(f"batch create failed: {e}")
            break
        if on_submit:
            on_submit(batch.id, len(requests))
        batches.append(batch.id)
    for batch_id in batches:
        while (
            _retrying(
                lambda: client.messages.batches.retrieve(batch_id)
            ).processing_status
            != "ended"
        ):
            time.sleep(poll)
        results: dict[str, ExtractionResult | Exception] = {}
        for item in _retrying(lambda: list(client.messages.batches.results(batch_id))):
            outcome = item.result
            if outcome.type == "succeeded":
                try:
                    results[item.custom_id] = _result(outcome.message)
                except ExtractionError as e:
                    results[item.custom_id] = e
            elif outcome.type == "errored":
                error = outcome.error.error
                results[item.custom_id] = ExtractionError(
                    f"{error.type}: {error.message}"
                )
            else:
                results[item.custom_id] = ExtractionError(
                    f"batch request {outcome.type}"
                )
        # Checkpoint now, so a later failure can't make a rerun pay again.
        if on_results:
            on_results(results)
        out.update(results)
    return out


def extract_menus(
    doc: SourceDoc,
    *,
    client=None,
    model: str = DEFAULT_MODEL,
    effort: str = DEFAULT_EFFORT,
    use_fallbacks: bool = True,
) -> ExtractionResult:
    import anthropic

    client = client or anthropic.Anthropic()
    extra = {}
    if use_fallbacks:
        # Re-run a safety-declined request on Anthropic's recommended fallback model
        # inside the same call, instead of failing the document.
        extra = {"betas": [SERVER_SIDE_FALLBACK_BETA], "fallbacks": "default"}
    with client.beta.messages.stream(
        model=model,
        max_tokens=64000,
        system=SYSTEM_PROMPT,
        messages=_messages(doc),
        output_config={"effort": effort},
        output_format=ExtractionResult,
        **extra,
    ) as stream:
        message = stream.get_final_message()
    _check_stop(message)
    if message.parsed_output is None:
        raise ExtractionError(
            f"no structured output (stop_reason={message.stop_reason})"
        )
    return message.parsed_output
