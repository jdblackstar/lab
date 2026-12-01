# /// script
# requires-python = ">=3.11"
# dependencies = ["anthropic>=1.14", "aiohttp>=3.9"]
# ///
"""Serve OpenAI chat completions from Anthropic's Message Batches API, at half price.

An eval sends each model call here as a normal ``/v1/chat/completions`` request (streamed
or not). The proxy converts it to an Anthropic Messages request, collects the requests
that arrive within ``--window`` seconds into one Message Batch, polls the batch, and
answers each caller when its result is in. Callers wait as long as the batch takes,
usually a few minutes and at most 24 hours, so give rollouts no short timeouts.

    uv run scripts/anthropic_batch_proxy.py --port 8787
    scripts/prime_rl_eval.sh environments/menu_taste menu-taste -m claude-haiku-5-5 \\
      -c 64 --client.base-url http://127.0.0.1:8787/v1 \\
      --client.api-key-var ANTHROPIC_API_KEY --client.skip-model-check \\
      --sampling.max-tokens 4096

Batching only pays off when many requests wait at once, so run many rollouts
concurrently (``-c``). Converted: system and developer messages, text and image
(data URL) content, tools, tool calls and results, ``tool_choice``, ``max_tokens``,
``temperature``, ``top_p``, and ``stop``. Thinking blocks are left out of replies.
``--extra-params`` adds fields to every request, such as
``'{"thinking": {"type": "disabled"}}'``; ``--drop-sampling`` removes temperature and
top_p for models that reject them.

Failed requests in a batch (server errors, expiry) go into the next batch, up to
``--retries`` times; invalid requests and refusals are answered at once. The proxy
keeps nothing on disk: if it stops, requests in flight fail and their batches still
bill. ``--log`` appends one JSON line per batch (id, counts, token usage) for cost
accounting.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import time
import uuid
from dataclasses import dataclass, field

import anthropic
from aiohttp import web

log = logging.getLogger("anthropic-batch-proxy")

FINISH_REASONS = {
    "end_turn": "stop",
    "stop_sequence": "stop",
    "pause_turn": "stop",
    "max_tokens": "length",
    "model_context_window_exceeded": "length",
    "tool_use": "tool_calls",
    "refusal": "content_filter",
}


class BadRequest(ValueError):
    pass


TRANSIENT_ERRORS = (
    anthropic.APIConnectionError,
    anthropic.RateLimitError,
    anthropic.InternalServerError,
)
"""Errors worth retrying; other API errors (4xx) fail the same way every time."""


# --- OpenAI chat completions -> Anthropic Messages ---------------------------------


def _text(content) -> str:
    if content is None or isinstance(content, str):
        return content or ""
    return "".join(p.get("text", "") for p in content if p.get("type") == "text")


def _blocks(content) -> list[dict]:
    if content is None:
        return []
    if isinstance(content, str):
        return [{"type": "text", "text": content}] if content else []
    blocks = []
    for part in content:
        kind = part.get("type")
        if kind == "text":
            if part["text"]:
                blocks.append({"type": "text", "text": part["text"]})
        elif kind == "image_url":
            url = part["image_url"]["url"]
            if url.startswith("data:"):
                media_type, _, data = url[5:].partition(";base64,")
                source = {"type": "base64", "media_type": media_type, "data": data}
            else:
                source = {"type": "url", "url": url}
            blocks.append({"type": "image", "source": source})
        else:
            raise BadRequest(f"unsupported content part type {kind!r}")
    return blocks


def to_anthropic(body: dict, default_max_tokens: int) -> dict:
    """An OpenAI chat-completions body as Anthropic Messages params."""
    system, messages = [], []

    def add(role: str, blocks: list[dict]) -> None:
        if not blocks:
            return
        if messages and messages[-1]["role"] == role:  # Anthropic alternates roles
            messages[-1]["content"].extend(blocks)
        else:
            messages.append({"role": role, "content": blocks})

    for m in body.get("messages") or []:
        role = m.get("role")
        if role in ("system", "developer"):
            system.append(_text(m.get("content")))
        elif role == "user":
            add("user", _blocks(m.get("content")))
        elif role == "assistant":
            blocks = _blocks(m.get("content"))
            for call in m.get("tool_calls") or []:
                fn = call["function"]
                blocks.append(
                    {
                        "type": "tool_use",
                        "id": call["id"],
                        "name": fn["name"],
                        "input": json.loads(fn.get("arguments") or "{}"),
                    }
                )
            add("assistant", blocks)
        elif role == "tool":
            add(
                "user",
                [
                    {
                        "type": "tool_result",
                        "tool_use_id": m["tool_call_id"],
                        "content": _text(m.get("content")),
                    }
                ],
            )
        else:
            raise BadRequest(f"unsupported message role {role!r}")
    if not messages:
        raise BadRequest("no user or assistant messages")

    params: dict = {
        "model": body["model"],
        "max_tokens": body.get("max_completion_tokens")
        or body.get("max_tokens")
        or default_max_tokens,
        "messages": messages,
    }
    if any(system):
        params["system"] = "\n\n".join(s for s in system if s)
    for key in ("temperature", "top_p"):
        if body.get(key) is not None:
            params[key] = body[key]
    stop = body.get("stop")
    if stop:
        params["stop_sequences"] = [stop] if isinstance(stop, str) else list(stop)
    tools = body.get("tools") or []
    if tools:
        params["tools"] = [
            {
                "name": t["function"]["name"],
                "description": t["function"].get("description", ""),
                "input_schema": t["function"].get("parameters")
                or {"type": "object", "properties": {}},
            }
            for t in tools
        ]
        choice = body.get("tool_choice")
        if isinstance(choice, dict):
            params["tool_choice"] = {
                "type": "tool",
                "name": choice["function"]["name"],
            }
        elif choice in ("auto", "none"):
            params["tool_choice"] = {"type": choice}
        elif choice == "required":
            params["tool_choice"] = {"type": "any"}
    return params


# --- Anthropic Message -> OpenAI chat completion -----------------------------------


def to_openai(message: dict, model: str) -> dict:
    text, calls = [], []
    for block in message.get("content") or []:
        if block["type"] == "text":
            text.append(block["text"])
        elif block["type"] == "tool_use":
            calls.append(
                {
                    "id": block["id"],
                    "type": "function",
                    "function": {
                        "name": block["name"],
                        "arguments": json.dumps(block["input"]),
                    },
                }
            )
    reply: dict = {"role": "assistant", "content": "".join(text) or None}
    if calls:
        reply["tool_calls"] = calls
    usage = message.get("usage") or {}
    prompt = (
        usage.get("input_tokens", 0)
        + (usage.get("cache_read_input_tokens") or 0)
        + (usage.get("cache_creation_input_tokens") or 0)
    )
    completion = usage.get("output_tokens", 0)
    return {
        "id": "chatcmpl-" + message.get("id", uuid.uuid4().hex),
        "object": "chat.completion",
        "created": int(time.time()),
        "model": message.get("model", model),
        "choices": [
            {
                "index": 0,
                "message": reply,
                "finish_reason": FINISH_REASONS.get(message.get("stop_reason"), "stop"),
            }
        ],
        "usage": {
            "prompt_tokens": prompt,
            "completion_tokens": completion,
            "total_tokens": prompt + completion,
        },
    }


def sse_events(completion: dict, include_usage: bool) -> list[bytes]:
    """The completion as chat.completion.chunk events: one delta with everything."""
    choice = completion["choices"][0]
    delta = dict(choice["message"])
    if "tool_calls" in delta:
        delta["tool_calls"] = [
            {"index": i, **call} for i, call in enumerate(delta["tool_calls"])
        ]
    base = {k: completion[k] for k in ("id", "created", "model")}
    base["object"] = "chat.completion.chunk"
    chunks = [
        {**base, "choices": [{"index": 0, "delta": delta, "finish_reason": None}]},
        {
            **base,
            "choices": [
                {"index": 0, "delta": {}, "finish_reason": choice["finish_reason"]}
            ],
        },
    ]
    if include_usage:
        chunks.append({**base, "choices": [], "usage": completion["usage"]})
    return [f"data: {json.dumps(c)}\n\n".encode() for c in chunks] + [
        b"data: [DONE]\n\n"
    ]


# --- Batching ----------------------------------------------------------------------


@dataclass
class Pending:
    params: dict
    future: asyncio.Future
    attempts: int = 0
    custom_id: str = field(default_factory=lambda: uuid.uuid4().hex)


class Batcher:
    def __init__(self, client, window, max_requests, poll, retries, extra, log_path):
        self.client = client
        self.window = window
        self.max_requests = max_requests
        self.poll = poll
        self.retries = retries
        self.extra = extra
        self.log_path = log_path
        self.queue: list[Pending] = []
        self.wake = asyncio.Event()
        self.tasks: set[asyncio.Task] = set()

    async def complete(self, params: dict) -> dict:
        """Queue one request; return its Message (as a dict) once its batch ends."""
        future = asyncio.get_running_loop().create_future()
        self.enqueue(Pending({**params, **self.extra}, future))
        return await future

    def enqueue(self, item: Pending) -> None:
        self.queue.append(item)
        self.wake.set()

    async def run(self) -> None:
        while True:
            await self.wake.wait()
            # Let more requests arrive, unless the batch is already full.
            deadline = time.monotonic() + self.window
            while len(self.queue) < self.max_requests and time.monotonic() < deadline:
                await asyncio.sleep(0.2)
            items = self.queue[: self.max_requests]
            del self.queue[: len(items)]
            if not self.queue:
                self.wake.clear()
            task = asyncio.create_task(self.submit(items))
            self.tasks.add(task)
            task.add_done_callback(self.tasks.discard)

    async def submit(self, items: list[Pending]) -> None:
        by_id = {p.custom_id: p for p in items}
        try:
            batch = await self._create(items)
        except Exception as e:  # noqa: BLE001 - answer every caller, keep serving
            log.exception("batch create failed")
            for p in items:
                self._retry_or_fail(p, f"batch create failed: {e}", 502)
            return
        log.info("batch %s: %d request(s)", batch.id, len(items))
        while batch.processing_status != "ended":
            await asyncio.sleep(self.poll)
            try:
                batch = await self.client.messages.batches.retrieve(batch.id)
            except TRANSIENT_ERRORS:
                log.warning("polling %s failed; trying again", batch.id)
            except anthropic.APIError as e:  # a 4xx (bad key, no such batch) won't heal
                log.error("polling %s failed for good: %s", batch.id, e)
                for p in items:
                    if not p.future.done():
                        p.future.set_exception(
                            UpstreamError(f"polling batch {batch.id} failed: {e}", 502)
                        )
                return
        usage = {"input_tokens": 0, "output_tokens": 0}
        # Results already read leave by_id, so a retried read settles only the rest.
        for delay in (5, 15, 45, None):
            try:
                await self._read_results(batch.id, by_id, usage)
                break
            except Exception as e:  # noqa: BLE001 - also mid-stream transport errors
                if delay is None:
                    # The batch already ran and billed; resubmitting would bill again.
                    for p in by_id.values():
                        if not p.future.done():
                            p.future.set_exception(
                                UpstreamError(f"reading batch results failed: {e}", 502)
                            )
                    by_id.clear()
                else:
                    log.warning("reading %s results failed; retrying", batch.id)
                    await asyncio.sleep(delay)
        for p in by_id.values():  # a result missing from the file
            self._retry_or_fail(p, "no result in batch", 502)
        counts = batch.request_counts.model_dump()
        log.info("batch %s ended: %s", batch.id, counts)
        if self.log_path:
            with open(self.log_path, "a") as f:
                f.write(
                    json.dumps(
                        {
                            "batch_id": batch.id,
                            "model": items[0].params["model"],
                            "created_at": batch.created_at.isoformat(),
                            "ended_at": batch.ended_at.isoformat()
                            if batch.ended_at
                            else None,
                            "request_counts": counts,
                            "usage": usage,
                        }
                    )
                    + "\n"
                )

    async def _read_results(
        self, batch_id: str, by_id: dict[str, Pending], usage: dict
    ) -> None:
        async for result in await self.client.messages.batches.results(batch_id):
            p = by_id.pop(result.custom_id, None)
            if p is None or p.future.done():
                continue
            outcome = result.result
            if outcome.type == "succeeded":
                message = outcome.message.model_dump(mode="json")
                for k in usage:
                    usage[k] += message["usage"].get(k) or 0
                p.future.set_result(message)
            elif outcome.type == "errored":
                error = outcome.error.error
                if error.type == "invalid_request_error":
                    p.future.set_exception(BadRequest(error.message))
                else:
                    self._retry_or_fail(p, f"{error.type}: {error.message}", 502)
            else:  # expired or canceled
                self._retry_or_fail(p, f"request {outcome.type}", 504)

    async def _create(self, items: list[Pending]):
        for p in items:
            p.attempts += 1
        requests = [{"custom_id": p.custom_id, "params": p.params} for p in items]
        for delay in (5, 15, 45, None):
            try:
                return await self.client.messages.batches.create(requests=requests)
            except (anthropic.RateLimitError, anthropic.InternalServerError):
                if delay is None:
                    raise
                log.warning("batch create throttled; retrying in %ss", delay)
                await asyncio.sleep(delay)

    def _retry_or_fail(self, p: Pending, reason: str, status: int) -> None:
        if p.future.done():
            return
        if p.attempts <= self.retries:
            log.warning("request %s: %s; resubmitting", p.custom_id, reason)
            self.enqueue(p)
        else:
            p.future.set_exception(UpstreamError(reason, status))


class UpstreamError(Exception):
    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.status = status


# --- HTTP --------------------------------------------------------------------------


def _error(status: int, message: str, kind: str) -> web.Response:
    return web.json_response(
        {"error": {"message": message, "type": kind, "code": status}}, status=status
    )


def make_app(batcher: Batcher, max_tokens: int, drop_sampling: bool) -> web.Application:
    async def chat(request: web.Request) -> web.StreamResponse:
        body = await request.json()
        try:
            params = to_anthropic(body, max_tokens)
        except (BadRequest, KeyError, json.JSONDecodeError) as e:
            return _error(400, f"cannot convert request: {e}", "invalid_request_error")
        if drop_sampling:
            params.pop("temperature", None)
            params.pop("top_p", None)
        if not body.get("stream"):
            try:
                message = await batcher.complete(params)
            except BadRequest as e:
                return _error(400, str(e), "invalid_request_error")
            except UpstreamError as e:
                return _error(e.status, str(e), "api_error")
            return web.json_response(to_openai(message, body["model"]))

        # Stream: send headers and SSE comments while the batch runs, so neither the
        # caller nor anything between gives up on a silent connection.
        response = web.StreamResponse(
            headers={"Content-Type": "text/event-stream", "Cache-Control": "no-cache"}
        )
        await response.prepare(request)
        task = asyncio.ensure_future(batcher.complete(params))
        while not task.done():
            await asyncio.wait({task}, timeout=15)
            if not task.done():
                await response.write(b": waiting for batch\n\n")
        try:
            completion = to_openai(task.result(), body["model"])
        except (BadRequest, UpstreamError) as e:
            error = {"error": {"message": str(e), "type": "api_error"}}
            await response.write(f"data: {json.dumps(error)}\n\n".encode())
            return response
        include_usage = (body.get("stream_options") or {}).get("include_usage", False)
        for event in sse_events(completion, include_usage):
            await response.write(event)
        await response.write_eof()
        return response

    async def start(app: web.Application) -> None:
        app["runner"] = asyncio.create_task(batcher.run())

    app = web.Application(client_max_size=256 * 1024**2)
    app.router.add_post("/v1/chat/completions", chat)
    app.router.add_post("/chat/completions", chat)
    app.on_startup.append(start)
    return app


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument(
        "--window",
        type=float,
        default=10.0,
        help="Seconds to collect requests before submitting a batch",
    )
    parser.add_argument("--max-requests", type=int, default=10_000)
    parser.add_argument(
        "--poll", type=float, default=20.0, help="Seconds between polls"
    )
    parser.add_argument("--retries", type=int, default=2)
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=4096,
        help="max_tokens for requests that set none (Anthropic requires one)",
    )
    parser.add_argument("--extra-params", type=json.loads, default={})
    parser.add_argument("--drop-sampling", action="store_true")
    parser.add_argument("--api-key-env", default="ANTHROPIC_API_KEY")
    parser.add_argument("--base-url", default=None, help="Anthropic API base URL")
    parser.add_argument("--log", default=None, help="Append per-batch JSON lines here")
    args = parser.parse_args(argv)
    if not 1 <= args.max_requests <= 100_000:
        parser.error("--max-requests must be 1 to 100000 (Anthropic's batch limit)")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

    client = anthropic.AsyncAnthropic(
        api_key=os.environ.get(args.api_key_env), base_url=args.base_url
    )
    batcher = Batcher(
        client,
        args.window,
        args.max_requests,
        args.poll,
        args.retries,
        args.extra_params,
        args.log,
    )
    web.run_app(
        make_app(batcher, args.max_tokens, args.drop_sampling),
        host=args.host,
        port=args.port,
    )


if __name__ == "__main__":
    main()
