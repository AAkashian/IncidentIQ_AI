import asyncio
import unittest

from httpx import ASGITransport, AsyncClient

from database import engine
from main import app


@unittest.skipUnless(engine is not None, "Set local PostgreSQL values in .env to run this test")
class PostgreSQLPoolTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        )

    async def asyncTearDown(self):
        await self.client.aclose()

    async def test_real_sessions_transactions_and_pool_recovery(self):
        health = await self.client.get("/database/health")
        self.assertEqual(health.status_code, 200, health.text)
        self.assertEqual(health.json()["result"], 1)

        created = await self.client.post(
            "/database/probes",
            json={"label": "day-3-transaction-check"},
        )
        self.assertEqual(created.status_code, 201, created.text)
        self.assertGreater(created.json()["id"], 0)

        burst = await asyncio.gather(
            *(
                self.client.post(
                    "/database/pool-hold",
                    json={"seconds": 1.25},
                )
                for _ in range(3)
            )
        )
        self.assertEqual(
            sorted(response.status_code for response in burst),
            [200, 200, 503],
        )

        recovered = await self.client.get("/database/health")
        self.assertEqual(recovered.status_code, 200, recovered.text)
