"""Fail-closed, integer nanodollar reservations for the two approved text models.

The live path and schema are the workspace's existing cross-worktree proxy ledger.
Simulation databases are separate and cannot be used by dispatch_live().
"""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
import json
from pathlib import Path
import re
import sqlite3
import uuid

USD = 10**9
CAP = 50 * USD
STUDY_CAP = 31 * USD
LIMITS = {"openai": 35 * USD, "anthropic": 10 * USD}
LIVE = Path.home() / ".local/share/lab/xmage-batches.sqlite3"
LUNA = "gpt-6-luna"
NANO = "gpt-5.4-nano-2026-03-17"
OUTPUT = 4096
PREFIX = "xse-20261229-"


@dataclass(frozen=True)
class Price:
    context: int
    prompt: int
    cached: int
    completion: int
    long_prompt: int
    long_completion: int
    max_input_rate: int


PRICES = {
    LUNA: Price(1_050_000, 100, 10, 500, 200, 750, 500),
    NANO: Price(400_000, 200, 20, 1250, 200, 1250, 200),
}


class CapReached(Exception):
    pass


def token(v, limit):
    if type(v) is not int or not 0 <= v <= limit:
        raise ValueError("Invalid or missing token count")
    return v


def ceiling(model, output=OUTPUT):
    # Deliberately ignore the byte filter for the financial guarantee. Even a
    # one-line prompt reserves the full published context at the highest rate,
    # PLUS the full output including reasoning, with a further 2x safety factor.
    price = PRICES[model]
    if not token(output, OUTPUT):
        raise ValueError("Empty generation allowance")
    return 2 * (price.context * price.max_input_rate + output * price.long_completion)


def prepare(body):
    allowed = {
        "model",
        "messages",
        "max_tokens",
        "max_completion_tokens",
        "reasoning_effort",
        "stream",
        "stream_options",
    }
    if (
        not isinstance(body, dict)
        or set(body) - allowed
        or body.get("stream") is not True
    ):
        raise ValueError("Only streaming, text-only XMage input is accepted")
    model = body.get("model")
    if model not in PRICES or body.get("reasoning_effort") != "none":
        raise ValueError("Model or sampling mismatch")
    if ("max_tokens" in body) == ("max_completion_tokens" in body):
        raise ValueError("Need exactly one completion cap")
    max_tokens = body.get("max_tokens", body.get("max_completion_tokens"))
    ceiling(model, max_tokens)
    msgs = body.get("messages")
    if (
        not isinstance(msgs, list)
        or not 2 <= len(msgs) <= 6
        or len(json.dumps(msgs).encode()) > 65536
    ):
        raise ValueError("Unexpected message count or size")
    for i, m in enumerate(msgs):
        role = "system" if i == 0 else "user" if i % 2 else "assistant"
        if (
            not isinstance(m, dict)
            or set(m) != {"role", "content"}
            or m["role"] != role
            or not isinstance(m["content"], str)
        ):
            raise ValueError("Only the expected text messages are supported")
    if (
        len(msgs) % 2
        or not msgs[0]["content"].startswith("You pilot one seat in a Magic:")
        or not msgs[1]["content"].startswith("Decision ")
    ):
        raise ValueError("Not an XMage prompt")
    # Rebuild instead of forwarding optional caller-supplied fields, URLs or tools.
    outgoing = dict(
        model=model,
        messages=msgs,
        max_completion_tokens=max_tokens,
        reasoning_effort="none",
        service_tier="default",
        stream=False,
        store=False,
        n=1,
    )
    if model == LUNA:
        outgoing["prompt_cache_options"] = {"mode": "explicit"}  # no breakpoints
    return outgoing


def charge(model, output, response):
    """Allow settlement only from a complete standard-tier text usage receipt."""
    p = PRICES[model]
    served = response["model"]
    if served != model and not (
        model == LUNA and re.fullmatch(r"gpt-6-luna-\d{4}-\d{2}-\d{2}", served)
    ):
        raise ValueError("Unexpected served model")
    if response.get("service_tier") != "default":
        raise ValueError("Unconfirmed service tier")
    u = response["usage"]
    inputs = token(u["prompt_tokens"], p.context)
    outputs = token(u["completion_tokens"], output)
    if not inputs or token(u["total_tokens"], p.context + output) != inputs + outputs:
        raise ValueError("Inconsistent totals")
    detail = u["prompt_tokens_details"]
    cached = token(detail["cached_tokens"], inputs)
    if model == LUNA and cached:
        raise ValueError("Unexpected cache hit with explicit mode")
    if any(
        token(detail.get(k, 0), inputs)
        for k in ("cache_write_tokens", "audio_tokens", "image_tokens")
    ):
        raise ValueError("Unexpected cache writes or non-text charges")
    out_detail = u.get("completion_tokens_details") or {}
    reasoning = token(out_detail.get("reasoning_tokens", 0), outputs)
    if token(out_detail.get("audio_tokens", 0), outputs):
        raise ValueError("Unexpected generated audio")
    long = model == LUNA and inputs > 272000
    cost = (
        (inputs - cached) * (p.long_prompt if long else p.prompt)
        + cached * p.cached
        + outputs * (p.long_completion if long else p.completion)
    )
    if cost > ceiling(model, output):
        raise ValueError("Charge exceeds bound")
    return cost, inputs, cached, outputs, reasoning


def connect(path):
    db = sqlite3.connect(path, timeout=30)
    db.execute("PRAGMA synchronous=FULL")
    return db


def initialize(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(connect(path)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS moves (
                id TEXT PRIMARY KEY, provider TEXT, model TEXT, cost INTEGER,
                settled INTEGER DEFAULT 0, created TEXT DEFAULT CURRENT_TIMESTAMP)""")
        db.execute("""CREATE TABLE IF NOT EXISTS xse_receipts (
                id TEXT PRIMARY KEY, phase TEXT NOT NULL, max_output INTEGER NOT NULL,
                reservation INTEGER NOT NULL, inputs INTEGER, cached INTEGER, outputs INTEGER,
                reasoning INTEGER, served TEXT, received TEXT)""")


def reserve(path, phase, model, output=OUTPUT, *, key=None):
    provider = "openai"  # sole permitted dispatch provider
    amount = ceiling(model, output)
    key = key or PREFIX + uuid.uuid4().hex
    with closing(connect(path)) as db, db:
        # A competing writer cannot read-check-write until this transaction ends.
        db.execute("BEGIN IMMEDIATE")
        total, provider_sum, study_sum, bad = db.execute(
            """SELECT COALESCE(SUM(cost),0),
           COALESCE(SUM(CASE WHEN provider=? THEN cost ELSE 0 END),0),
           COALESCE(SUM(CASE WHEN xse_receipts.id IS NOT NULL THEN cost ELSE 0 END),0),
           COUNT(*) FILTER (WHERE typeof(cost)!='integer' OR cost<0 OR settled IS NULL OR
                            settled NOT IN (0,1) OR provider IS NULL OR provider NOT IN ('openai','anthropic'))
           FROM moves LEFT JOIN xse_receipts USING(id)""",
            (provider,),
        ).fetchone()
        if (
            bad
            or total + amount > CAP
            or provider_sum + amount > LIMITS[provider]
            or study_sum + amount > STUDY_CAP
        ):
            raise CapReached("Cumulative guard refused reservation")
        db.execute(
            "INSERT INTO moves(id,provider,model,cost) VALUES (?,?,?,?)",
            (key, provider, model, amount),
        )
        db.execute(
            "INSERT INTO xse_receipts(id,phase,max_output,reservation) VALUES (?,?,?,?)",
            (key, phase, output, amount),
        )
    return key


def settle(path, key, response):
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            """SELECT model,max_output,reservation FROM moves JOIN xse_receipts USING(id)
                           WHERE id=? AND settled=0 AND cost=reservation""",
            (key,),
        ).fetchone()
        if row is None:
            raise ValueError("Missing or previously settled reservation")
        model, output, amount = row
        cost, inputs, cached, outputs, reasoning = charge(model, output, response)
        if cost > amount:
            raise ValueError("Over reservation")
        db.execute(
            "UPDATE moves SET cost=?,settled=1 WHERE id=? AND settled=0", (cost, key)
        )
        db.execute(
            """UPDATE xse_receipts SET inputs=?,cached=?,outputs=?,reasoning=?,served=?,
                    received=CURRENT_TIMESTAMP WHERE id=?""",
            (inputs, cached, outputs, reasoning, response["model"], key),
        )
    return cost


def status(path=LIVE):
    if not path.exists():
        return dict(
            reservations=0,
            settled=0,
            remaining=CAP,
            ledger_headroom=min(CAP, LIMITS["openai"], STUDY_CAP),
            rows=[],
        )
    with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        has_study = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='xse_receipts'"
        ).fetchone()
        grouped = (
            [
                dict(row)
                for row in db.execute("""SELECT phase,model,served,settled,COUNT(*) n,SUM(cost) cost,
               SUM(inputs) inputs,SUM(cached) cached,SUM(outputs) outputs,SUM(reasoning) reasoning,
               MAX(reservation) per_request_bound FROM moves JOIN xse_receipts USING(id)
               GROUP BY phase,model,served,settled ORDER BY phase,model,settled""")
            ]
            if has_study
            else []
        )
        all_cost, openai = db.execute(
            """SELECT COALESCE(SUM(cost),0),COALESCE(SUM(cost) FILTER(WHERE provider='openai'),0) FROM moves"""
        ).fetchone()
    money = [sum(r["cost"] for r in grouped if r["settled"] == i) for i in (0, 1)]
    return dict(
        reservations=money[0],
        settled=money[1],
        remaining=CAP - sum(money),
        ledger_headroom=min(
            CAP - all_cost, LIMITS["openai"] - openai, STUDY_CAP - sum(money)
        ),
        rows=grouped,
    )


if __name__ == "__main__":
    print(json.dumps(status(), indent=2))
