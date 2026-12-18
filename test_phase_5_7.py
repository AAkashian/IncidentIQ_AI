"""Fast local regression checks for Days 21–30 API and safety primitives."""

import os
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4
from unittest.mock import AsyncMock, patch

from httpx import ASGITransport, AsyncClient

from main import app
from knowledge_base import _redact, _split_text


class ProductionLayerApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.state = tempfile.TemporaryDirectory()
        self.environment = patch.dict(os.environ, {
            "INCIDENTIQ_STATE_DIR": self.state.name,
            "INCIDENTIQ_INCIDENT_DB": str(Path(self.state.name) / "incidents.sqlite3"),
            "INCIDENTIQ_AUTH_ENABLED": "0",
        })
        self.environment.start()
        self.client = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")

    async def asyncTearDown(self):
        await self.client.aclose()
        self.environment.stop()
        self.state.cleanup()

    async def test_incident_create_list_and_audit(self):
        incident_id = f"API-{uuid4().hex[:10]}"
        created = await self.client.post("/incidents", json={
            "incident_id": incident_id,
            "service": "payments",
            "description": "Payment latency is elevated after a release.",
            "priority": "HIGH",
        })
        self.assertEqual(created.status_code, 201, created.text)
        self.assertEqual(created.json()["status"], "created")

        detail = await self.client.get(f"/incidents/{incident_id}")
        self.assertEqual(detail.status_code, 200, detail.text)
        self.assertEqual(detail.json()["audit"][0]["event"], "created")

        listing = await self.client.get("/incidents")
        self.assertIn(incident_id, {item["incident_id"] for item in listing.json()["incidents"]})

    async def test_incident_validation_rejects_unregistered_service(self):
        response = await self.client.post("/incidents", json={
            "service": "unregistered",
            "description": "Payment failures are rising.",
        })
        self.assertEqual(response.status_code, 422)

    async def test_evaluation_dataset_and_score_api(self):
        dataset = await self.client.get("/evaluation/dataset")
        self.assertEqual(dataset.status_code, 200, dataset.text)
        self.assertGreaterEqual(len(dataset.json()["cases"]), 4)

        scored = await self.client.post("/evaluation/score", json={"predictions": []})
        self.assertEqual(scored.status_code, 200, scored.text)
        self.assertEqual(scored.json()["metrics"]["unauthorized_actions"], 0)
        self.assertEqual(scored.json()["metrics"]["target_status"]["root_cause_accuracy"], False)


class KnowledgeSafetyTests(unittest.TestCase):
    def test_redacts_secret_email_and_card_like_values(self):
        clean = _redact("password=topsecret email=analyst@example.com card=4111111111111111")
        self.assertNotIn("topsecret", clean)
        self.assertNotIn("analyst@example.com", clean)
        self.assertNotIn("4111111111111111", clean)

    def test_chunking_respects_configured_bound(self):
        text = "Paragraph about database pools.\n" * 200
        chunks = _split_text(text, chunk_size=180, overlap=20)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk) <= 180 for chunk in chunks))


class AdkDispatchTests(unittest.IsolatedAsyncioTestCase):
    async def test_dispatch_adk_returns_structured_finding_without_event_payloads(self):
        from workflow import _dispatch_adk

        with patch("adk_agents.run_specialist", new_callable=AsyncMock) as run_specialist:
            run_specialist.return_value = {
                "session_id": "incident-INC-21-logs",
                "final": '{"specialist":"logs","summary":"Repeated payment timeouts"}',
                "events": [{"content": "sensitive raw tool payload"}],
            }
            result = await _dispatch_adk(
                "logs",
                {
                    "incident_id": "INC-21",
                    "service": "payments",
                    "description": "timeouts after release",
                    "priority": "HIGH",
                },
            )

        self.assertEqual(result["findings"][0]["summary"], "Repeated payment timeouts")
        self.assertEqual(result["findings"][0]["adk_event_count"], 1)
        self.assertNotIn("sensitive raw tool payload", str(result))
        self.assertEqual(run_specialist.await_args.kwargs["session_id"], "incident-INC-21-logs")


if __name__ == "__main__":
    unittest.main()
