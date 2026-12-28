# /// script
# requires-python = ">=3.11"
# dependencies = ["openai>=2.54,<3", "aiohttp>=3.9", "anthropic>=1.14"]
# ///
"""Run with uv run scripts/test_xmage_batch_proxy.py. No provider calls."""

import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from openai import AsyncOpenAI
from xmage_batch_proxy import ENDPOINT, LIMITS, Ledger, make_app


class BudgetTests(unittest.IsolatedAsyncioTestCase):
    def test_pending_and_settled_charges_survive_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "moves.db"
            first = Ledger(path)
            first.reserve("a", "claude-sonnet-5-5", 4096)
            first.reserve("b", "claude-haiku-5-5", 4096)
            first.settle(
                "b",
                "claude-haiku-5-5",
                {"prompt_tokens": 2000, "completion_tokens": 400},
            )
            first.db.close()
            restarted = Ledger(path)
            self.addCleanup(restarted.db.close)
            # $0.12048 outstanding + $0.0002 settled + $0.006024 for the next move.
            with patch.dict(LIMITS, anthropic=126_703_999):
                with self.assertRaises(web.HTTPPaymentRequired):
                    restarted.reserve("c", "claude-haiku-5-5", 4096)
                restarted.reserve("d", "gpt-6.3-astra", 4096)
                LIMITS["anthropic"] += 1
                restarted.reserve("e", "claude-haiku-5-5", 4096)

    async def test_failed_upload_releases_budget_but_missing_results_do_not(self):
        ledger = Ledger(":memory:")
        self.addCleanup(ledger.db.close)
        reject_upload = True

        async def upload(request):
            await request.read()
            if reject_upload:
                raise web.HTTPBadRequest()
            return web.json_response({"id": "file-1"})

        async def expired(request):
            return web.json_response({"id": "batch-1", "status": "expired"})

        provider = web.Application()
        provider.router.add_post("/v1/files", upload)
        provider.router.add_post("/v1/batches", expired)
        server = await self.enterAsyncContext(TestServer(provider))
        openai = await self.enterAsyncContext(
            AsyncOpenAI(api_key="fake", base_url=str(server.make_url("/v1")))
        )
        app = make_app(openai, None, "local", ledger, window=0.01)
        body = dict(
            model="gpt-6.1-terra",
            messages=[{"role": "user", "content": "move"}],
            stream=True,
            max_tokens=4096,
        )
        async with TestClient(
            TestServer(app), headers={"Authorization": "Bearer local"}
        ) as client:
            # Only one Terra reservation fits. A lost result must not allow a retry.
            with patch.dict(LIMITS, openai=72_740_000), self.assertLogs(level="ERROR"):
                self.assertEqual((await client.post(ENDPOINT, json=body)).status, 424)
                reject_upload = False
                replies = await asyncio.gather(
                    *(client.post(ENDPOINT, json=body) for _ in range(2))
                )
                self.assertEqual(sorted(r.status for r in replies), [402, 424])
                self.assertEqual((await client.post(ENDPOINT, json=body)).status, 402)


if __name__ == "__main__":
    unittest.main()
