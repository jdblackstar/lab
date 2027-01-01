"""Exercise attribution and prefix checks with two scripts and mock token counts."""

import argparse
import os
import sys
import threading
import secrets
import subprocess
from types import SimpleNamespace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_models import ThreadingHTTPServer, adapter, PRIVATE, ROOT, PIN
from prime_config import runner_command
from collect import mock_response

A, B = "artificial_check_A", "artificial_check_B"


class Script:
    def post(self, where, json):
        assert where == "local-stub" and json["model"] in (A, B)
        reply = mock_response(json)
        msg = reply["choices"][0]["message"]
        msg["content"] = msg["content"].replace('"action":', '"action": ')
        return SimpleNamespace(is_success=True, json=lambda: reply)


def launch(role):
    top = PRIVATE / f"trial_stop_{role}"
    top.mkdir(mode=0o700, exist_ok=False)
    token = secrets.token_hex(32)
    with (top / "local-requests.jsonl").open("x") as f:
        handler = adapter(
            token, Script(), {A: "local-stub", B: "local-stub"}, f, "commit", 96
        )
        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            env = dict(
                os.environ,
                XSE_LOOPBACK_KEY=token,
                PRIME_RL_REF=PIN,
                UV_OFFLINE="1",
                HF_HUB_OFFLINE="1",
            )
            for k in [
                "OPENAI_API_KEY",
                "ANTHROPIC_API_KEY",
                "PRIME_API_KEY",
                "PYTHONPATH",
            ]:
                env.pop(k, None)
            opts = runner_command(
                (A, B, 99041 if role == "pilot" else 99042, 1, 1),
                top,
                f"http://127.0.0.1:{server.server_port}/v1",
                reply_limit=96,
            )
            opts[opts.index(f"--env.{role}.max-input-tokens") + 1] = "8000"
            try:
                subprocess.run(opts, env=env, cwd=ROOT, check=True)
            finally:
                server.shutdown()
                t.join()
    print("Two synthetic agents", role, flush=True)


def verify_stops(role):
    from trace_data import batch, SHORT
    from integrity import model_game
    from prefix_audit import check

    tag = f"trial_stop_{role}"
    SHORT[A] = A
    SHORT[B] = B
    rows, extra = batch(tag, (A, B, 99041 if role == "pilot" else 99042, 1, 1))
    assert not extra and len(rows) == 4
    for r in rows:
        assert r["forfeit"] == 1
        assert model_game(r) == (["a"] if role == "pilot" else ["b"])
        assert r["a_unsent"] + r["b_unsent"] == 1
    checks = [check(p) for p in (PRIVATE / tag / "games").iterdir()]
    assert len(checks) == 4
    assert sum(x["prompts"] for x in checks) == 4 + sum(
        x["a_attempts"] + x["b_attempts"] for x in rows
    )
    print(
        role,
        "all four scored, both seats checked",
        sum(x["prompts"] for x in checks),
        "logged prompts",
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=["run", "check"])
    action = launch if cli.parse_args().mode == "run" else verify_stops
    for role in ("pilot", "rival"):
        action(role)
