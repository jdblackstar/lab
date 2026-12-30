# /// script
# requires-python = ">=3.11"
# dependencies = ["openai>=2.54,<3", "aiohttp>=3.9", "anthropic>=1.14"]
# ///
"""Serve XMage moves through OpenAI and Anthropic batches with shared spending guards."""

import asyncio
import json
import logging
import os
import secrets
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path

from aiohttp import web
from anthropic import AsyncAnthropic
from anthropic_batch_proxy import sse_events, to_anthropic, to_openai
from openai import AsyncOpenAI

ENDPOINT = "/v1/chat/completions"
USD = 1_000_000_000
LIMITS = {"openai": 35 * USD, "anthropic": 10 * USD}
# Nanodollars per token. Charge all OpenAI input at the 30-minute cache
# write rate, even for hits, so the guard never relies on a cache discount.
RATES = {
    "gpt-6.1-terra": ("openai", 625, 2500),
    "gpt-6.2-sol": ("openai", 1250, 5000),
    "gpt-6.3-astra": ("openai", 5000, 20000),
    "claude-haiku-5-5": ("anthropic", 50, 250),
    "claude-sonnet-5-5": ("anthropic", 1000, 5000),
}


class Ledger:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute("""CREATE TABLE IF NOT EXISTS moves (
            id TEXT PRIMARY KEY, provider TEXT, model TEXT, cost INTEGER,
            settled INTEGER DEFAULT 0, created TEXT DEFAULT CURRENT_TIMESTAMP)""")

    def reserve(self, key, model, tokens):
        provider, price_in, price_out = RATES[model]
        # Only small text prompts are admitted. Leave ample room for message
        # framing and tokenization, up to Haiku's short-context threshold.
        cost = 100_000 * price_in + tokens * price_out
        with self.db:
            # One write statement serializes the check across proxy processes.
            inserted = self.db.execute(
                """INSERT INTO moves (id, provider, model, cost)
                   SELECT ?, ?, ?, ? WHERE
                   (SELECT COALESCE(SUM(cost), 0) FROM moves WHERE provider=?) + ? <= ?""",
                (key, provider, model, cost, provider, cost, LIMITS[provider]),
            )
            if not inserted.rowcount:
                raise web.HTTPPaymentRequired(text=f"{provider} batch budget exhausted")

    @contextmanager
    def preparing(self, rows):
        # Only preparation is known to be unbilled. Once creation starts, even
        # a lost response can mean the provider accepted the whole batch.
        try:
            yield
        except (Exception, asyncio.CancelledError):
            with self.db:
                self.db.executemany(
                    "DELETE FROM moves WHERE id=? AND settled=0",
                    ((row["custom_id"],) for row in rows),
                )
            raise

    def settle(self, key, model, usage):
        _, price_in, price_out = RATES[model]
        inputs, outputs = usage["prompt_tokens"], usage["completion_tokens"]
        if any(type(n) is not int or n < 0 for n in (inputs, outputs)):
            raise ValueError("Invalid usage; retaining reservation")
        if model == "claude-haiku-5-5" and inputs > 100_000:
            price_in *= 5
            price_out *= 5
        cost = inputs * price_in + outputs * price_out
        with self.db:
            self.db.execute(
                "UPDATE moves SET cost=?, settled=1 WHERE id=? AND settled=0",
                (cost, key),
            )


async def openai_results(client, rows, poll, ledger):
    with ledger.preparing(rows):
        data = "".join(json.dumps(row) + "\n" for row in rows).encode()
        upload = await client.files.create(file=("moves.jsonl", data), purpose="batch")
        if not upload.id:
            raise RuntimeError("OpenAI upload returned no file ID")
    # Do not automatically repeat a potentially billable POST after a lost response.
    batch = await client.with_options(max_retries=0).batches.create(
        input_file_id=upload.id, endpoint=ENDPOINT, completion_window="24h"
    )
    logging.info("%s: %s, %d moves", batch.id, rows[0]["body"]["model"], len(rows))
    while batch.status not in {"completed", "failed", "cancelled", "expired"}:
        await asyncio.sleep(poll)
        batch = await client.batches.retrieve(batch.id)

    # Even an expired batch can have paid results. File order is arbitrary.
    for file_id in (batch.output_file_id, batch.error_file_id):
        if not file_id:
            continue
        result = await client.files.content(file_id)
        for line in result.text.splitlines():
            row = json.loads(line)
            response = row.get("response") or {}
            if response.get("status_code") == 200:
                yield row["custom_id"], response["body"]
            else:
                logging.error("%s: failed move %s", batch.id, row["custom_id"])
    if batch.status != "completed":
        logging.error("%s: %s, %s", batch.id, batch.status, batch.errors)


async def anthropic_results(client, rows, poll, ledger):
    with ledger.preparing(rows):
        requests = [
            {"custom_id": row["custom_id"], "params": to_anthropic(row["body"], 4096)}
            for row in rows
        ]
    batch = await client.with_options(max_retries=0).messages.batches.create(
        requests=requests
    )
    model = rows[0]["body"]["model"]
    logging.info("%s: %s, %d moves", batch.id, model, len(rows))
    while batch.processing_status != "ended":
        await asyncio.sleep(poll)
        batch = await client.messages.batches.retrieve(batch.id)
    async for row in await client.messages.batches.results(batch.id):
        if row.result.type == "succeeded":
            message = row.result.message.model_dump(mode="json")
            # The chat adapter defaults absent usage to zero. Never do that for billing.
            if (
                not {"input_tokens", "output_tokens"}
                <= (message.get("usage") or {}).keys()
            ):
                continue
            yield row.custom_id, to_openai(message, model)
        else:
            logging.error("%s: %s move %s", batch.id, row.result.type, row.custom_id)


def make_app(openai, anthropic, token, ledger, window=5, poll=20):
    queues = {}
    tasks = set()

    async def flush(model):
        await asyncio.sleep(window)
        # OpenAI allows only one model per input file. New moves need not wait
        # for the previous batch to finish before starting another one.
        rows, pending = queues.pop(model)
        try:
            results = (
                openai_results(openai, rows, poll, ledger)
                if RATES[model][0] == "openai"
                else anthropic_results(anthropic, rows, poll, ledger)
            )
            async for key, completion in results:
                if key not in pending:
                    continue
                # Settle even if the caller disconnected while the batch ran.
                ledger.settle(key, model, completion["usage"])
                future = pending.pop(key)
                if not future.done():
                    future.set_result(completion)
            if pending:
                raise RuntimeError(f"{model}: missing or failed batch results")
        except Exception as exc:
            logging.exception("Batch failed for %s", model)
            for future in pending.values():
                if not future.done():
                    future.set_exception(RuntimeError(str(exc)))

    async def chat(request):
        if not secrets.compare_digest(
            request.headers.get("Authorization", ""), f"Bearer {token}"
        ):
            raise web.HTTPUnauthorized()
        body = await request.json()
        model = body.get("model")
        if model not in RATES or not body.pop("stream", False):
            raise web.HTTPBadRequest(text="Expected a streaming XMage request")
        options = body.pop("stream_options", None) or {}
        if "max_tokens" in body:
            body["max_completion_tokens"] = body.pop("max_tokens")
        tokens = body.get("max_completion_tokens")
        messages = body.get("messages")
        if (
            set(body) != {"model", "messages", "max_completion_tokens"}
            or type(tokens) is not int
            or not 1 <= tokens <= 4096
            or not isinstance(messages, list)
            or not 1 <= len(messages) <= 16
            or any(
                not isinstance(m, dict)
                or set(m) != {"role", "content"}
                or not isinstance(m["content"], str)
                for m in messages
            )
            or len(json.dumps(messages).encode()) > 65_536
        ):
            raise web.HTTPBadRequest(text="Expected bounded text-only XMage messages")
        key = uuid.uuid4().hex
        ledger.reserve(key, model, tokens)
        if model not in queues:
            queues[model] = ([], {})
            task = asyncio.create_task(flush(model))
            tasks.add(task)
            task.add_done_callback(tasks.discard)
        rows, pending = queues[model]
        future = pending[key] = asyncio.get_running_loop().create_future()
        rows.append({"custom_id": key, "method": "POST", "url": ENDPOINT, "body": body})

        # The local client has no read timeout. Wait before sending HTTP 200:
        # Verifiers can score an in-stream error as an empty model reply.
        try:
            completion = await future
        except RuntimeError as exc:
            # A 5xx can trigger automatic retries of a billable request.
            raise web.HTTPFailedDependency(
                text="Batch failed; check proxy logs"
            ) from exc
        return web.Response(
            body=b"".join(sse_events(completion, options.get("include_usage", False))),
            content_type="text/event-stream",
        )

    app = web.Application()
    app.router.add_post(ENDPOINT, chat)
    return app


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    token = os.environ.get("LAB_BATCH_TOKEN")
    if not token:
        raise SystemExit("Set LAB_BATCH_TOKEN in both the proxy and the eval shell")
    path = Path.home() / ".local/share/lab/xmage-batches.sqlite3"
    path.parent.mkdir(parents=True, exist_ok=True)
    app = make_app(
        AsyncOpenAI(base_url="https://api.openai.com/v1"),
        AsyncAnthropic(
            api_key=os.environ["ANTHROPIC_API_KEY"],
            base_url="https://api.anthropic.com",
        ),
        token,
        Ledger(path),
    )
    web.run_app(app, host="127.0.0.1", port=8788)
