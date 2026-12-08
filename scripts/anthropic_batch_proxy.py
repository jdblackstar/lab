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
``temperature``, ``top_p``, ``stop``, and ``reasoning_effort`` (as
``output_config.effort``, so ``--sampling.reasoning-effort`` sets and records a run's
effort). Thinking blocks are left out of replies.
``--extra-params`` adds fields to every request, such as
``'{"thinking": {"type": "disabled"}}'``; ``--drop-sampling`` removes temperature and
top_p for models that reject them.

Failed requests in a batch (server errors, expiry) go into the next batch, up to
``--retries`` times; invalid requests and refusals are answered at once. The proxy
keeps nothing on disk: if it stops, requests in flight fail and their batches still
bill. ``--log`` appends one JSON line per batch (id, counts, token usage) for cost
accounting.

``--cache FILE`` makes runs resumable without paying twice: every result is appended to
FILE, and a request identical to one already paid for (same model, messages, and
settings) is answered from it, once per stored result, so three identical rollouts use
three stored answers. Submitted batch IDs go to ``FILE.batches``; at start the proxy
collects the results of any batch an earlier proxy submitted but never read, such as one
stopped mid-batch, and waits for any of them still processing before it serves.
"""

import argparse
import asyncio
import hashlib
import json
import logging
import os
import time
import uuid
from dataclasses import dataclass, field

import anthropic
from aiohttp import web

log = logging.getLogger("anthropic-batch-proxy")
# Stop reasons not listed here map to "stop".
FINISH_REASONS = {
    "max_tokens": "length",
    "model_context_window_exceeded": "length",
    "tool_use": "tool_calls",
    "refusal": "content_filter",
}
THROTTLED = (anthropic.RateLimitError, anthropic.InternalServerError)


class BadRequest(ValueError):
    pass


class UpstreamError(Exception):
    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.status = status


def _text(content) -> str:
    if content is None or isinstance(content, str):
        return content or ""
    return "".join(p.get("text", "") for p in content if p.get("type") == "text")


def _blocks(content) -> list[dict]:
    if content is None or isinstance(content, str):
        content = [{"type": "text", "text": content}] if content else []
    blocks = []
    for part in content:
        kind = part.get("type")
        if kind == "text" and part["text"]:
            blocks.append({"type": "text", "text": part["text"]})
        elif kind == "image_url":
            url = part["image_url"]["url"]
            source = {"type": "url", "url": url}
            if url.startswith("data:"):
                media_type, _, data = url[5:].partition(";base64,")
                source = {"type": "base64", "media_type": media_type, "data": data}
            blocks.append({"type": "image", "source": source})
        elif kind != "text":
            raise BadRequest(f"unsupported content part type {kind!r}")
    return blocks


def to_anthropic(body: dict, default_max_tokens: int) -> dict:
    """An OpenAI chat-completions body as Anthropic Messages params."""
    system, messages = [], []
    for m in body.get("messages") or []:
        role = m.get("role")
        if role in ("system", "developer"):
            system.append(_text(m.get("content")))
            continue
        if role == "user":
            blocks = _blocks(m.get("content"))
        elif role == "assistant":
            blocks = _blocks(m.get("content"))
            for call in m.get("tool_calls") or []:
                fn = call["function"]
                use = {"type": "tool_use", "id": call["id"], "name": fn["name"]}
                blocks.append({**use, "input": json.loads(fn.get("arguments") or "{}")})
        elif role == "tool":
            result = {"type": "tool_result", "tool_use_id": m["tool_call_id"]}
            role, blocks = "user", [{**result, "content": _text(m.get("content"))}]
        else:
            raise BadRequest(f"unsupported message role {role!r}")
        if messages and messages[-1]["role"] == role:  # Anthropic alternates roles
            messages[-1]["content"].extend(blocks)
        elif blocks:
            messages.append({"role": role, "content": blocks})
    if not messages:
        raise BadRequest("no user or assistant messages")

    max_tokens = body.get("max_completion_tokens") or body.get("max_tokens")
    params: dict = {
        "model": body["model"],
        "max_tokens": max_tokens or default_max_tokens,
        "messages": messages,
    }
    if any(system):
        params["system"] = "\n\n".join(s for s in system if s)
    for key in ("temperature", "top_p"):
        if body.get(key) is not None:
            params[key] = body[key]
    if body.get("reasoning_effort") is not None:
        params["output_config"] = {"effort": body["reasoning_effort"]}
    if stop := body.get("stop"):
        params["stop_sequences"] = [stop] if isinstance(stop, str) else list(stop)
    tools = body.get("tools") or []
    for t in tools:
        fn = t["function"]
        tool = {"name": fn["name"], "description": fn.get("description", "")}
        schema = fn.get("parameters") or {"type": "object", "properties": {}}
        params.setdefault("tools", []).append({**tool, "input_schema": schema})
    choice = body.get("tool_choice") if tools else None
    if isinstance(choice, dict):
        params["tool_choice"] = {"type": "tool", "name": choice["function"]["name"]}
    elif choice in ("auto", "none", "required"):
        params["tool_choice"] = {"type": "any" if choice == "required" else choice}
    return params


def to_openai(message: dict, model: str) -> dict:
    text, calls = [], []
    for block in message.get("content") or []:
        if block["type"] == "text":
            text.append(block["text"])
        elif block["type"] == "tool_use":
            call = {"id": block["id"], "type": "function", "function": {}}
            call["function"]["name"] = block["name"]
            call["function"]["arguments"] = json.dumps(block["input"])
            calls.append(call)
    # null content only beside tool calls: a text-less reply, such as a refusal, is "".
    reply: dict = {
        "role": "assistant",
        "content": "".join(text) or (None if calls else ""),
    }
    if calls:
        reply["tool_calls"] = calls
    usage = message.get("usage") or {}
    prompt = usage.get("input_tokens", 0)
    for key in ("cache_read_input_tokens", "cache_creation_input_tokens"):
        prompt += usage.get(key) or 0
    tokens = {
        "prompt_tokens": prompt,
        "completion_tokens": usage.get("output_tokens", 0),
    }
    finish = FINISH_REASONS.get(message.get("stop_reason"), "stop")
    return {
        "id": "chatcmpl-" + message.get("id", uuid.uuid4().hex),
        "object": "chat.completion",
        "created": int(time.time()),
        "model": message.get("model", model),
        "choices": [{"index": 0, "message": reply, "finish_reason": finish}],
        "usage": {**tokens, "total_tokens": prompt + tokens["completion_tokens"]},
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
    finish = choice["finish_reason"]
    chunks = [
        {**base, "choices": [{"index": 0, "delta": delta, "finish_reason": None}]},
        {**base, "choices": [{"index": 0, "delta": {}, "finish_reason": finish}]},
    ]
    if include_usage:
        chunks.append({**base, "choices": [], "usage": completion["usage"]})
    events = [json.dumps(c) for c in chunks] + ["[DONE]"]
    return [f"data: {e}\n\n".encode() for e in events]


def request_key(params: dict) -> str:
    """Identical requests (e.g. the same question asked again) share this key."""
    blob = json.dumps(params, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()[:40]


@dataclass
class Pending:
    params: dict
    future: asyncio.Future
    attempts: int = 0
    # "<request key>_<nonce>": the key lets a later proxy file the result.
    custom_id: str = field(default_factory=lambda: uuid.uuid4().hex)


class Batcher:
    def __init__(
        self, client, window, max_requests, poll, retries, extra, log_path, cache=None
    ):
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
        # --cache: paid results this process hasn't handed out yet, by request key;
        # each is given out once, so N identical requests get N different answers.
        self.cache_path = cache
        self.cache: dict[str, list[dict]] = {}
        self.harvested: set[str] = set()
        self.stored: set[str] = set()  # custom_ids already in the cache
        if cache and os.path.exists(cache):
            with open(cache) as f:
                for line in f:
                    r = json.loads(line)
                    if "batch_id" in r:
                        self.harvested.add(r["batch_id"])
                    else:
                        self.cache.setdefault(r["key"], []).append(r["message"])
                        self.stored.add(r.get("id"))

    def _remember(self, record: dict) -> None:
        with open(self.cache_path, "a") as f:
            f.write(json.dumps(record) + "\n")

    def _store(self, custom_id: str, message: dict, consumed: bool) -> bool:
        """Cache one result; False if it was already cached."""
        if not self.cache_path:  # without --cache, answer nothing from memory
            return True
        if custom_id in self.stored:  # a batch whose read failed partway, read again
            return False
        key = custom_id.split("_")[0]
        if not consumed:  # one its caller got isn't available again in this process
            self.cache.setdefault(key, []).append(message)
        self.stored.add(custom_id)
        self._remember({"key": key, "id": custom_id, "message": message})
        return True

    async def harvest(self) -> None:
        """File the results of batches an earlier proxy submitted but never read (it
        was stopped mid-batch), so their answers aren't paid for again. Waits for any
        such batch still processing, since a request sent meanwhile would bill twice."""
        if not self.cache_path:
            return
        pending = set()
        log_file = self.cache_path + ".batches"
        if os.path.exists(log_file):
            with open(log_file) as f:
                pending = {json.loads(line)["batch_id"] for line in f}
        for batch_id in sorted(pending - self.harvested):
            while True:
                try:
                    batch = await self.client.messages.batches.retrieve(batch_id)
                except (anthropic.APIConnectionError, *THROTTLED):
                    log.warning("checking earlier batch %s failed; retrying", batch_id)
                else:
                    if batch.processing_status == "ended":
                        break
                    log.info("waiting for batch %s from an earlier run", batch_id)
                await asyncio.sleep(self.poll)
            usage = {"input_tokens": 0, "output_tokens": 0}
            n, model = 0, None
            for delay in (5, 15, 45, None):  # a re-read skips results already cached
                try:
                    batches = self.client.messages.batches
                    async for result in await batches.results(batch_id):
                        if result.result.type != "succeeded":
                            continue
                        message = result.result.message.model_dump(mode="json")
                        if self._store(result.custom_id, message, False):
                            for k in usage:
                                usage[k] += message["usage"].get(k) or 0
                            n, model = n + 1, message.get("model")
                    break
                except Exception:  # noqa: BLE001 - also mid-stream transport errors
                    if delay is None:
                        raise
                    log.warning("reading earlier batch %s failed; retrying", batch_id)
                    await asyncio.sleep(delay)
            self._log_batch(batch, model, usage)
            self._remember({"batch_id": batch_id})
            self.harvested.add(batch_id)
            log.info("harvested %d result(s) from earlier batch %s", n, batch_id)

    async def complete(self, params: dict) -> dict:
        """Queue one request; return its Message (as a dict) once its batch ends."""
        params = {**params, **self.extra}
        key = request_key(params)
        if self.cache.get(key):
            return self.cache[key].pop(0)
        future = asyncio.get_running_loop().create_future()
        self.enqueue(
            Pending(params, future, custom_id=f"{key}_{uuid.uuid4().hex[:16]}")
        )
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
        try:
            batch = await self._create(items)
        except Exception as e:  # noqa: BLE001 - answer every caller, keep serving
            log.exception("batch create failed")
            for p in items:
                self._retry_or_fail(p, f"batch create failed: {e}", 502)
            return
        log.info("batch %s: %d request(s)", batch.id, len(items))
        if self.cache_path:
            with open(self.cache_path + ".batches", "a") as f:
                f.write(json.dumps({"batch_id": batch.id}) + "\n")
        while batch.processing_status != "ended":
            await asyncio.sleep(self.poll)
            try:
                batch = await self.client.messages.batches.retrieve(batch.id)
            except (anthropic.APIConnectionError, *THROTTLED):
                log.warning("polling %s failed; trying again", batch.id)
            except anthropic.APIError as e:  # a 4xx (bad key, no such batch) won't heal
                log.error("polling %s failed for good: %s", batch.id, e)
                reason = f"polling batch {batch.id} failed: {e}"
                for p in items:
                    self._retry_or_fail(p, reason, 502, retry=False)
                return
        usage = {"input_tokens": 0, "output_tokens": 0}
        # Results already read leave by_id, so a retried read settles only the rest.
        by_id = {p.custom_id: p for p in items}
        reason, retry = "no result in batch", True
        for delay in (5, 15, 45, None):
            try:
                await self._read_results(batch.id, by_id, usage)
                break
            except Exception as e:  # noqa: BLE001 - also mid-stream transport errors
                if delay is None:  # It ran and billed; resubmitting would bill again.
                    reason, retry = f"reading batch results failed: {e}", False
                else:
                    log.warning("reading %s results failed; retrying", batch.id)
                    await asyncio.sleep(delay)
        for p in by_id.values():  # unread, or missing from the results
            self._retry_or_fail(p, reason, 502, retry)
        log.info("batch %s ended: %s", batch.id, batch.request_counts.model_dump())
        self._log_batch(batch, items[0].params["model"], usage)
        if self.cache_path and retry:  # read in full; else the next start reads it
            self._remember({"batch_id": batch.id})
            self.harvested.add(batch.id)

    def _log_batch(self, batch, model, usage: dict) -> None:
        if not self.log_path:
            return
        entry = {
            "batch_id": batch.id,
            "model": model,
            "created_at": batch.created_at.isoformat(),
            "ended_at": batch.ended_at and batch.ended_at.isoformat(),
            "request_counts": batch.request_counts.model_dump(),
            "usage": usage,
        }
        with open(self.log_path, "a") as f:
            f.write(json.dumps(entry) + "\n")

    async def _read_results(self, batch_id, by_id, usage) -> None:
        async for result in await self.client.messages.batches.results(batch_id):
            p = by_id.pop(result.custom_id, None)
            if p is None:
                continue
            outcome = result.result
            if outcome.type == "succeeded":  # paid: cache it even if the caller left
                message = outcome.message.model_dump(mode="json")
                for k in usage:
                    usage[k] += message["usage"].get(k) or 0
                # Answer the caller first, so a failed cache write can't hang it.
                waiting = not p.future.done()
                if waiting:
                    p.future.set_result(message)
                try:
                    self._store(result.custom_id, message, waiting)
                except OSError:
                    log.exception("caching result %s failed", result.custom_id)
            elif p.future.done():
                continue
            elif outcome.type != "errored":  # expired or canceled
                self._retry_or_fail(p, f"request {outcome.type}", 504)
            elif (error := outcome.error.error).type == "invalid_request_error":
                p.future.set_exception(BadRequest(error.message))
            else:
                self._retry_or_fail(p, f"{error.type}: {error.message}", 502)

    async def _create(self, items: list[Pending]):
        for p in items:
            p.attempts += 1
        requests = [{"custom_id": p.custom_id, "params": p.params} for p in items]
        for delay in (5, 15, 45, None):
            try:
                return await self.client.messages.batches.create(requests=requests)
            except THROTTLED:
                if delay is None:
                    raise
                log.warning("batch create throttled; retrying in %ss", delay)
                await asyncio.sleep(delay)

    def _retry_or_fail(self, p: Pending, reason, status, retry=True) -> None:
        if p.future.done():
            return
        if retry and p.attempts <= self.retries:
            log.warning("request %s: %s; resubmitting", p.custom_id, reason)
            self.enqueue(p)
        else:
            p.future.set_exception(UpstreamError(reason, status))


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
        headers = {"Content-Type": "text/event-stream", "Cache-Control": "no-cache"}
        response = web.StreamResponse(headers=headers)
        await response.prepare(request)
        task = asyncio.ensure_future(batcher.complete(params))
        while not (await asyncio.wait({task}, timeout=15))[0]:
            await response.write(b": waiting for batch\n\n")
        try:
            completion = to_openai(task.result(), body["model"])
        except (BadRequest, UpstreamError) as e:
            error = {"error": {"message": str(e), "type": "api_error"}}
            await response.write(f"data: {json.dumps(error)}\n\n".encode())
            return response
        options = body.get("stream_options") or {}
        for event in sse_events(completion, options.get("include_usage", False)):
            await response.write(event)
        await response.write_eof()
        return response

    async def start(app: web.Application) -> None:
        # Serving before earlier batches are cached could bill their requests again,
        # so a harvest that fails for good stops the proxy; the next start retries.
        await batcher.harvest()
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
    arg = parser.add_argument
    arg("--host", default="127.0.0.1")
    arg("--port", type=int, default=8787)
    window_help = "Seconds to collect requests before submitting a batch"
    arg("--window", type=float, default=10.0, help=window_help)
    arg("--max-requests", type=int, default=10_000)
    arg("--poll", type=float, default=20.0, help="Seconds between polls")
    arg("--retries", type=int, default=2)
    max_tokens_help = "max_tokens for requests that set none (Anthropic requires one)"
    arg("--max-tokens", type=int, default=4096, help=max_tokens_help)
    arg("--extra-params", type=json.loads, default={})
    arg("--drop-sampling", action="store_true")
    arg("--api-key-env", default="ANTHROPIC_API_KEY")
    arg("--base-url", help="Anthropic API base URL")
    arg("--log", help="Append per-batch JSON lines here")
    cache_help = (
        "JSONL of every paid result; identical requests are answered from it, "
        "and batches an earlier proxy left unread are collected into it at start"
    )
    arg("--cache", help=cache_help)
    args = parser.parse_args(argv)
    if not 1 <= args.max_requests <= 100_000:
        parser.error("--max-requests must be 1 to 100000 (Anthropic's batch limit)")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

    key = os.environ.get(args.api_key_env)
    client = anthropic.AsyncAnthropic(api_key=key, base_url=args.base_url)
    batcher = Batcher(
        client,
        args.window,
        args.max_requests,
        args.poll,
        args.retries,
        args.extra_params,
        args.log,
        args.cache,
    )
    app = make_app(batcher, args.max_tokens, args.drop_sampling)
    web.run_app(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
