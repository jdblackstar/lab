"""Guarded prime-rl collection. Default is an entirely local, scripted integration run."""

from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import os
import re
import secrets
import subprocess
import threading
import time
import uuid

from budget import (
    LIVE,
    LUNA,
    NANO,
    OUTPUT,
    CapReached,
    initialize,
    prepare,
    reserve,
    settle,
    status,
)

STUDY = Path(__file__).resolve().parent
ROOT = STUDY.parents[1]
RUNNER = "d61df5690af1ccc2019c844403f8d2f2c5ed3273"
# pilot, rival (None = scripted_v1), first seed, blocks, concurrency
PHASES = {
    "mock": (LUNA, NANO, 99021, 1, 2),
    "pilot-l": (LUNA, None, 5001, 1, 1),
    "pilot-n": (NANO, None, 5001, 1, 1),
    "cal-l": (LUNA, None, 5002, 47, 5),
    "cal-n": (NANO, None, 5002, 47, 5),
    "direct": (LUNA, NANO, 6001, 32, 5),
}


def mock_response(payload):
    # Purely local deterministic choices and artificial usage for integration tests.
    text = payload["messages"][1]["content"]
    actions = re.findall(r"^  (\d+): (\w+) \|", text, re.M)
    idx = next(
        (
            int(k)
            for name in (
                "no",
                "attack",
                "block",
                "land",
                "cast",
                "mana",
                "target",
                "pass",
            )
            for k, kind in actions
            if kind == name
        ),
        0,
    )
    return dict(
        id="sim-" + uuid.uuid4().hex,
        model=payload["model"],
        service_tier="default",
        created=int(time.time()),
        object="chat.completion",
        choices=[
            dict(
                index=0,
                finish_reason="stop",
                message=dict(
                    role="assistant", content=f'<answer>{{"action":{idx}}}</answer>'
                ),
            )
        ],
        usage=dict(
            prompt_tokens=1000,
            completion_tokens=20,
            total_tokens=1020,
            prompt_tokens_details=dict(cached_tokens=0),
            completion_tokens_details=dict(reasoning_tokens=4),
        ),
    )


def lookup_key():
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        key = next(
            line.split("=", 1)[1].strip().strip(chr(34) + chr(39))
            for line in (ROOT / ".env").read_text().splitlines()
            if line.startswith("OPENAI_API_KEY=")
        )
    if not key or any(c.isspace() for c in key):
        raise ValueError("Expected a configured project key")
    return key


def dispatch_live(payload, phase, client, secret):
    # No API SDK, redirects, retry loop, or batch. Every trip through here must
    # first acquire its own committed reservation at the fixed account path.
    key = reserve(LIVE, phase, payload["model"], payload["max_completion_tokens"])
    r = client.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": "Bearer " + secret},
        json=payload,
        follow_redirects=False,
    )
    if r.status_code != 200:
        err = r.json().get("error", {})
        # Never log provider messages, bodies, or secrets.
        print(
            "Unsettled upstream status",
            r.status_code,
            [
                v
                for k in ("type", "code", "param")
                if (v := err.get(k))
                and isinstance(v, str)
                and re.fullmatch(r"[a-zA-Z_]{1,45}", v)
            ],
            flush=True,
        )
        raise RuntimeError("Unsettled provider failure")
    response = r.json()
    try:
        settle(LIVE, key, response)
    except Exception:
        # Keep the full reservation for follow-up. Only print receipt schema.
        print(
            "Unrecognized receipt fields",
            sorted(response),
            sorted(response.get("usage") or {}),
            sorted((response.get("usage") or {}).get("prompt_tokens_details") or {}),
            flush=True,
        )
        raise
    return response


def handler(phase, auth, client, secret, db, halt):
    from verifiers.v1.dialects.chat import ChatDialect

    dialect = ChatDialect()
    live = phase != "mock"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b"{}")

        def do_POST(self):
            if self.path != "/v1/chat/completions" or not secrets.compare_digest(
                self.headers.get("Authorization", ""), "Bearer " + auth
            ):
                return self.send_error(403)
            if halt.is_set():
                return self.send_error(402)
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 1 <= size <= 100000:
                    raise ValueError("Size")
                data = json.loads(self.rfile.read(size))
                payload = prepare(data)
                if payload["model"] not in PHASES[phase][:2]:
                    raise ValueError("Unexpected model")
            except (ValueError, KeyError, TypeError) as e:
                print(
                    "Local request rejected", type(e).__name__, str(e)[:80], flush=True
                )
                halt.set()
                return self.send_error(400)
            try:
                if live:
                    response = dispatch_live(payload, phase, client, secret)
                else:
                    key = reserve(
                        db, phase, payload["model"], payload["max_completion_tokens"]
                    )
                    response = mock_response(payload)
                    settle(db, key, response)
                body = b"".join(dialect.stream_events(response))
            except Exception as e:
                # Fail closed on uncertainty. Even a caller retry must reserve anew.
                halt.set()
                print("Stopping dispatch", type(e).__name__, flush=True)
                return self.send_error(402 if isinstance(e, CapReached) else 424)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return Handler


def command(phase, run, base_url, *, dry=False):
    model, rival, seed, blocks, workers = PHASES[phase]
    args = [
        "bash",
        "scripts/prime_rl_eval.sh",
        "environments/xmage_poc",
        "xmage-poc",
        "-m",
        model,
        "-n",
        str(4 * blocks),
        "-r",
        "1",
        "-c",
        str(workers),
        "--client.base-url",
        base_url,
        "--client.api-key-var",
        "XSE_LOOPBACK_KEY",
        "--client.skip-model-check",
        "--sampling.max-tokens",
        str(OUTPUT),
        "--sampling.reasoning-effort",
        "none",
        "--env.taskset.num-games",
        str(4 * blocks),
        "--env.taskset.seed",
        str(seed),
        "--env.taskset.pilot-seat",
        "player_a",
        "--env.taskset.pilot-deck",
        "balanced",
        "--env.taskset.pilot-play-order",
        "balanced",
        "--env.opponent",
        "self_play" if rival else "scripted_v1",
        "--env.history-decisions",
        "1",
        "--env.auto-pass-priority",
        "true",
        "--env.auto-forced",
        "true",
        "--env.recording-mode",
        "benchmark",
        "--env.timeout.episode",
        "7200",
        "--env.output-dir",
        str(run / "games"),
        "--output-dir",
        str(run),
        "--run.name",
        "eval",
        "--no-dashboard",
    ]
    for role in ["pilot", "rival"] if rival else ["pilot"]:
        for k, v in [
            ("max-turns", "256"),
            ("max-input-tokens", "300000"),
            ("max-output-tokens", "80000"),
        ]:
            args.extend([f"--env.{role}.{k}", v])
    if rival:
        args.extend(["--env.rival.model", rival])
    return args + (["--dry-run"] if dry else [])


def run_phase(phase, run, *, dry=False):
    import httpx

    live = phase != "mock" and not dry
    if (
        live
        and phase == "direct"
        and not (STUDY / "results/llm_forecasts.json").exists()
    ):
        raise RuntimeError("Missing precommitted direct probability")
    run.mkdir(parents=True, exist_ok=False)
    db = LIVE if live else run / "simulation.sqlite3"
    initialize(db)
    secret = lookup_key() if live else None
    auth = secrets.token_hex(32)
    halt = threading.Event()
    if dry:
        halt.set()
    with httpx.Client(
        transport=httpx.HTTPTransport(retries=0, trust_env=False),
        timeout=120,
        follow_redirects=False,
        trust_env=False,
    ) as client:
        handler_class = handler(phase, auth, client, secret, db, halt)
        with ThreadingHTTPServer(("127.0.0.1", 0), handler_class) as server:
            server.daemon_threads = False
            server.block_on_close = True
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            args = command(
                phase, run, f"http://127.0.0.1:{server.server_port}/v1", dry=dry
            )
            env = {
                k: v
                for k, v in os.environ.items()
                if k
                not in {
                    "OPENAI_API_KEY",
                    "ANTHROPIC_API_KEY",
                    "PRIME_API_KEY",
                    "PYTHONPATH",
                }
            }
            env.update(PRIME_RL_REF=RUNNER, XSE_LOOPBACK_KEY=auth)
            try:
                subprocess.run(args, cwd=ROOT, env=env, check=True)
            finally:
                server.shutdown()
                thread.join()
    if dry:
        return
    print("Ledger in nanodollars", json.dumps(status(db)), flush=True)
    monitor = run / "eval/monitors/file"
    plan = json.loads((monitor / "plan.json").read_text())
    n = sum(sum(g.values()) for g in plan.values())
    idx = list(
        map(
            json.loads, (monitor / "traces/stream.index.jsonl").read_text().splitlines()
        )
    )
    errors = sum(not i["ok"] or bool(i["num_errors"]) for i in idx)
    print("planned, received, error", n, len(idx), errors, flush=True)
    if halt.is_set() or n != len(idx) or n != 4 * PHASES[phase][3] or errors:
        raise RuntimeError("Investigate episode or request failure before proceeding")
    if not live:
        prompts = sum(
            sum(1 for _ in p.open())
            for p in (run / "games").glob("*/model-prompts.jsonl")
        )
        ledger = status(db)
        assert {r["model"] for r in ledger["rows"]} == {LUNA, NANO}
        assert (
            ledger["reservations"] == 0
            and sum(r["n"] for r in ledger["rows"]) == prompts > 0
        )
        print("Mock prompt-to-receipt count matched", prompts)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=PHASES, nargs="?", default="mock")
    parser.add_argument(
        "--live",
        action="store_true",
        help="Use the paid provider, subject to the shared ledger.",
    )
    parser.add_argument(
        "--dry",
        action="store_true",
        help="Resolve the pinned runner config with outbound dispatch disabled.",
    )
    args = parser.parse_args()
    if args.live != (args.phase != "mock" and not args.dry):
        parser.error(
            "Only paid stages require --live. Never combine it with mock or --dry."
        )
    name = ("dry-" if args.dry else "") + args.phase
    run_phase(args.phase, STUDY / "private" / name, dry=args.dry)


if __name__ == "__main__":
    main()
