"""Offline, loopback-only constrained Qwen inference for XMage via prime-rl."""

from __future__ import annotations

import argparse
from contextlib import ExitStack, contextmanager
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import threading
import time

from prime_config import runner_command

STUDY = Path(__file__).resolve().parent
ROOT = STUDY.parents[1]
PRIVATE = STUDY / "private"
BIN = PRIVATE / "runtime"
LLAMA = BIN / "llama-b13793"
CUDA = BIN / "cudart-llama-b13793-bin-ubuntu-cuda-12.8-x64"
Q4 = "Qwen3-4B-Instruct-2507-Q4_K_M"
TARGET = Q4 + "-index-targets"
Q1 = "Qwen3-1.7B-Q4_K_M"
KEEP = Q1 + "-keep"
PHI = "Phi-4-mini-instruct-Q4_K_M"
WEIGHTS = {
    Q4: "3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597",
    Q1: "b139949c5bd74937ad8ed8c8cf3d9ffb1e99c866c823204dc42c0d91fa181897",
    PHI: "88c00229914083cd112853aab84ed51b87bdf6b9ce42f532d8c85c7c63b1730a",
}
SECONDARY = ("direct4k", "direct4p", "directp1", "directpk", "directk1")
COVERAGE = STUDY / "data/direct_coverage.json"


def sample_size(elapsed, usable):
    """Choose from timing alone. See COVERAGE.md. Times are in seconds."""
    if elapsed <= 0:
        raise ValueError("Missing the first five timings")
    if 10 * usable >= 11 * elapsed:
        return 64
    return 48 if 20 * usable >= 11 * elapsed else 32


def locked_blocks():
    if not COVERAGE.is_file():
        return 64  # Original target. Only the first 32 can launch before the lock.
    spec = json.loads(COVERAGE.read_text())
    n = sample_size(spec["elapsed_seconds"], spec["usable_seconds"])
    if n != spec["blocks"]:
        raise ValueError("Inconsistent time decision")
    return n


SECONDARY_BLOCKS = locked_blocks()
PLANS = {
    "smoke4": (Q4, None, 99031, 1, 2),
    "smoke1": (Q1, None, 99031, 1, 2),
    "label4": (Q4, None, 99031, 1, 2),
    "label1": (Q1, None, 99031, 1, 2),
    "commit4": (Q4, None, 99031, 1, 2),
    "commit1": (Q1, None, 99031, 1, 2),
    "commitk": (KEEP, None, 99031, 1, 2),
    "commitp": (PHI, None, 99031, 1, 2),
    "target4": (TARGET, None, 99031, 1, 2),
    "cal4": (Q4, None, 5001, 64, 4),
    "cal1": (Q1, None, 5001, 64, 4),
    "calp": (PHI, None, 5001, 64, 4),
    "calk": (KEEP, None, 5001, 64, 4),
    "direct41": (Q4, Q1, 6001, 64, 4),
    "direct4k": (Q4, KEEP, 6001, SECONDARY_BLOCKS, 4),
    "direct4p": (Q4, PHI, 6001, SECONDARY_BLOCKS, 4),
    "directp1": (PHI, Q1, 6001, SECONDARY_BLOCKS, 4),
    "directpk": (PHI, KEEP, 6001, SECONDARY_BLOCKS, 4),
    "directk1": (KEEP, Q1, 6001, SECONDARY_BLOCKS, 4),
}
PIN = "d61df5690af1ccc2019c844403f8d2f2c5ed3273"
MARKER = "\nActions (choose index):\n"
ANSWER = re.compile(r'<answer>\{"action": (\d+)\}</answer>$')


def target_menu(kinds):
    return len(kinds) > 1 and kinds == ["target"] * (len(kinds) - 1) + ["cancel"]


def grammar(text, mode="index"):
    if MARKER not in text:
        raise ValueError("Missing action list")
    rows = text.rsplit(MARKER, 1)[1].splitlines()
    indices = [int(row.split(":", 1)[0].strip()) for row in rows]
    if sorted(indices) != list(range(len(rows))) or len(indices) < 2:
        raise ValueError("Ambiguous or automatic action list")
    if mode == "hybrid":
        kinds = [row.split(":", 1)[1].strip().split(" |", 1)[0] for row in rows]
        mode = "index" if target_menu(kinds) else "commit"
    if mode in ("label", "commit", "keep"):
        # The prefix comes entirely from the offered option, verb first.
        # The answer index disambiguates duplicates even after truncation.
        options = []
        for i, row in zip(indices, rows, strict=True):
            label = row.split(":", 1)[1].strip().split(" [", 1)[0][:52]
            if mode in ("commit", "keep") and label.startswith(
                ("remove_attacker |", "remove_blocker |")
            ):
                continue
            if (
                mode == "keep"
                and "\nQuery ASK: Mulligan " in text
                and label.startswith("yes |")
            ):
                continue
            option = (
                " " + label + ". <answer>" + json.dumps({"action": i}) + "</answer>"
            )
            options.append(json.dumps(option))
        if not options:
            raise ValueError("No remaining legal choice")
        return 'root ::= "I choose" (' + " | ".join(options) + ")", len(rows)
    if mode != "index":
        raise ValueError(mode)
    offered = " | ".join(json.dumps(str(i)) for i in indices)
    return "root ::= " + json.dumps(
        '<answer>{"action": '
    ) + f" ({offered}) " + json.dumps("}</answer>"), len(indices)


@contextmanager
def engine(name, tokenfile, folder, client):
    weights = {KEEP: Q1, TARGET: Q4}.get(name, name)
    model = BIN / (weights + ".gguf")
    with model.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != WEIGHTS[weights]:
            raise RuntimeError("Unexpected local weights")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    argv = [
        str(LLAMA / "llama-server"),
        "--offline",
        "--no-webui",
        "--no-agent",
        "--no-ui-mcp-proxy",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--api-key-file",
        str(tokenfile),
        "-m",
        str(model),
        "-a",
        name,
        "--parallel",
        "2",
        # One long allocation menu can exceed half the pool. Permit the full
        # context for either slot, without dropping any prompt tokens.
        "--kv-unified",
        "--kv-unified-per-slot",
        "16384",
        "--kv-unified-preempt",
        "--no-cache-idle-slots",
        "-c",
        "16384",
        "-ngl",
        "all",
        "--fit",
        "off",
        "-fa",
        "on",
        "-ctk",
        "q8_0",
        "-ctv",
        "q8_0",
        "--cache-ram",
        "0",
        "--no-context-shift",
        "-t",
        "2",
        "-tb",
        "2",
        "--jinja",
        "--reasoning",
        "off",
        "--chat-template-kwargs",
        '{"enable_thinking":false}',
        "--verbosity",
        "2",
    ]
    # Do not pass API keys or runtime-specific environment overrides to the binary.
    env = dict(
        PATH="/usr/bin:/bin", HOME=str(folder), LD_LIBRARY_PATH=f"{LLAMA}:{CUDA}"
    )
    with (folder / (name + ".log")).open("ab") as log:
        proc = subprocess.Popen(argv, env=env, cwd=folder, stdout=log, stderr=log)
        try:
            for _ in range(360):
                if proc.poll() is not None:
                    raise RuntimeError(f"llama-server stopped, see {name}.log")
                try:
                    if client.get(url + "/health", timeout=1).is_success:
                        break
                except Exception:
                    pass
                time.sleep(0.25)
            else:
                raise RuntimeError("Local model did not load")
            yield url + "/v1/chat/completions"
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


def adapter(token, client, local, trace, mode, limit):
    from verifiers.v1.dialects.chat import ChatDialect

    dialect = ChatDialect()
    lock = threading.Lock()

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
                self.headers.get("Authorization", ""), "Bearer " + token
            ):
                return self.send_error(403)
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 1 <= size <= 150000:
                    raise ValueError("Unexpected payload size")
                data = json.loads(self.rfile.read(size))
                messages = data["messages"]
                model = data["model"]
                if (
                    model not in local
                    or not data["stream"]
                    or data["max_tokens"] != limit
                ):
                    raise ValueError("Unexpected model, streaming or reply cap")
                gr, k = grammar(
                    messages[1]["content"],
                    {KEEP: "keep", TARGET: "hybrid"}.get(model, mode),
                )
                seed = secrets.randbelow(2**31)
                body = dict(
                    model=model,
                    messages=messages,
                    stream=False,
                    temperature=0.7,
                    top_p=0.8,
                    top_k=20,
                    min_p=0.0,
                    seed=seed,
                    max_tokens=limit,
                    grammar=gr,
                    chat_template_kwargs={"enable_thinking": False},
                )
                # Fixed mapping to the authenticated localhost servers only.
                reply = client.post(local[model], json=body)
                if not reply.is_success:
                    print("local inference error", reply.status_code, flush=True)
                    return self.send_error(424)
                result = reply.json()
                choice = result["choices"][0]
                answer = choice["message"]["content"]
                matched = ANSWER.search(answer or "")
                row = dict(
                    model=model,
                    seed=seed,
                    choices=k,
                    valid=bool(matched and int(matched[1]) < k),
                    index=int(matched[1]) if matched else None,
                    input=result["usage"]["prompt_tokens"],
                    output=result["usage"]["completion_tokens"],
                    finish=choice.get("finish_reason"),
                    prompt_sha=hashlib.sha256(
                        json.dumps(messages, sort_keys=True).encode()
                    ).hexdigest(),
                )
                with lock:
                    trace.write(json.dumps(row) + "\n")
                    trace.flush()
                packet = b"".join(dialect.stream_events(result))
            except Exception as e:
                print("Local adapter failure", type(e).__name__, flush=True)
                return self.send_error(424)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(packet)))
            self.end_headers()
            self.wfile.write(packet)

    return Handler


def previous_port(folder):
    """Keep native prime-rl resume checks, including the old adapter address."""
    saved = folder / "eval/monitors/file/eval.json"
    url = json.loads(saved.read_text())["client"]["base_url"]
    address = re.fullmatch(r"http://127\.0\.0\.1:([0-9]+)/v1", url)
    if not address or not 1024 <= int(address[1]) <= 65535:
        raise ValueError("Invalid saved loopback URL")
    if not (folder / "local-requests.jsonl").is_file():
        raise ValueError("Missing original request ledger")
    return int(address[1])


def segments(phase):
    plan = PLANS[phase]
    if phase not in SECONDARY:
        return [(phase, plan)]
    a, b, first, n, workers = plan
    pieces = [(phase, (a, b, first, 32, workers))]
    if COVERAGE.is_file() and n > 32:
        pieces.append((phase + "-extra", (a, b, first + 32, n - 32, workers)))
    return pieces


def run(phase, resume=False, extend=False):
    import httpx

    pieces = segments(phase)
    if extend and (len(pieces) != 2 or not (PRIVATE / phase).is_dir()):
        raise ValueError("An extension needs the initial batch and a locked increase")
    folder_name, plan = pieces[int(extend)]
    mode = (
        "index"
        if phase.startswith("smoke")
        else ("label" if phase.startswith("label") else "commit")
    )
    limit = 32 if mode == "index" else 96
    if plan[1] and not (STUDY / "results/local_forecasts.json").is_file():
        raise RuntimeError("Record model forecasts before direct play")
    folder = PRIVATE / folder_name
    if resume:
        port = previous_port(folder)
    else:
        folder.mkdir(mode=0o700, parents=True, exist_ok=False)
        port = 0
    token = secrets.token_hex(32)
    server_token = secrets.token_hex(32)
    tokenfile = folder / (".loopback-" + secrets.token_hex(8))
    with tokenfile.open("x") as key:
        tokenfile.chmod(0o600)
        key.write(server_token + "\n")
    with ExitStack() as stack:
        stack.callback(tokenfile.unlink, missing_ok=True)
        # Reserve the same authenticated loopback address before loading weights.
        server = stack.enter_context(
            ThreadingHTTPServer(("127.0.0.1", port), BaseHTTPRequestHandler)
        )
        client = stack.enter_context(
            httpx.Client(
                timeout=120,
                trust_env=False,
                follow_redirects=False,
                headers={"Authorization": "Bearer " + server_token},
            )
        )
        loc = {
            n: stack.enter_context(engine(n, tokenfile, folder, client))
            for n in plan[:2]
            if n
        }
        trace = stack.enter_context((folder / "local-requests.jsonl").open("a"))
        server.RequestHandlerClass = adapter(token, client, loc, trace, mode, limit)
        server.daemon_threads = False
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        stack.callback(thread.join)
        stack.callback(server.shutdown)
        argv = runner_command(
            plan, folder, f"http://127.0.0.1:{server.server_port}/v1", reply_limit=limit
        )
        argv.extend(["--sampling.temperature", "0.7", "--sampling.top-p", "0.8"])
        if resume:
            argv.append("--resume")
        env = {
            k: v
            for k, v in os.environ.items()
            if k
            not in {
                "PYTHONPATH",
                "ANTHROPIC_API_KEY",
                "PRIME_API_KEY",
                "OPENAI_API_KEY",
            }
        }
        env.update(
            XSE_LOOPBACK_KEY=token, PRIME_RL_REF=PIN, UV_OFFLINE="1", HF_HUB_OFFLINE="1"
        )
        t0 = time.monotonic()
        subprocess.run(argv, cwd=ROOT, env=env, check=True)
    monitor = folder / "eval/monitors/file"
    count = sum(
        sum(x.values())
        for x in json.loads((monitor / "plan.json").read_text()).values()
    )
    index = list(
        map(
            json.loads, (monitor / "traces/stream.index.jsonl").read_text().splitlines()
        )
    )
    calls = list(
        map(json.loads, (folder / "local-requests.jsonl").read_text().splitlines())
    )
    problems = sum(not x["ok"] or bool(x["num_errors"]) for x in index)
    print(
        "Planned, indexed, failed, calls, invalid, seconds",
        count,
        len(index),
        problems,
        len(calls),
        sum(not x["valid"] for x in calls),
        round(time.monotonic() - t0),
        flush=True,
    )
    if len(index) != count or count != 4 * plan[3] or problems:
        raise RuntimeError("Investigate incomplete local run")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=PLANS)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--extend", action="store_true")
    args = parser.parse_args()
    run(args.phase, args.resume, args.extend)
