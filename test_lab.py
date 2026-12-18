import asyncio
import json
import logging
import tempfile
import unittest
from pathlib import Path

from httpx import ASGITransport, AsyncClient

from database import engine
from logging_config import LOGGER, configure_logging, log_event
from main import app, pool


class LabTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        pool.in_use = 0
        self.client = AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        )

    async def asyncTearDown(self):
        await self.client.aclose()
        self.assertEqual(pool.in_use, 0, "Connection leaked after test")

    async def test_payment_failure_and_recovery(self):
        responses = await asyncio.gather(
            *(
                self.client.post(
                    "/payments",
                    json={"order_id": str(i), "amount_paise": 49900},
                )
                for i in range(3)
            )
        )

        self.assertEqual(
            sorted(response.status_code for response in responses),
            [200, 200, 500],
        )
        failure = next(response for response in responses if response.status_code == 500)
        self.assertEqual(
            failure.json()["detail"]["message"],
            "Payment processing failed",
        )
        self.assertEqual(pool.in_use, 0, "Connection leaked after pool exhaustion")

        recovery = await self.client.post(
            "/payments",
            json={"order_id": "recovery", "amount_paise": 49900},
        )
        self.assertEqual(recovery.status_code, 200)
        self.assertEqual(pool.in_use, 0)

    async def test_health(self):
        response = await self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"process": "running"})

    async def test_database_endpoint_explains_missing_local_configuration(self):
        if engine is not None:
            self.skipTest("PostgreSQL credentials are configured")

        response = await self.client.get("/database/health")

        self.assertEqual(response.status_code, 503)
        self.assertIn(".env.example", response.json()["detail"])


class LoggingMiddlewareTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        pool.in_use = 0
        self.log_directory = tempfile.TemporaryDirectory()
        configure_logging(
            log_dir=self.log_directory.name,
            log_level="DEBUG",
            max_bytes=1024 * 1024,
            backup_count=2,
        )
        self.client = AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        )

    async def asyncTearDown(self):
        await self.client.aclose()
        for handler in LOGGER.handlers:
            handler.flush()
        configure_logging()
        self.log_directory.cleanup()

    async def test_request_ids_json_logs_and_sensitive_data_masking(self):
        response = await self.client.post(
            "/payments",
            headers={
                "X-Request-ID": "req-day2-001",
                "X-Correlation-ID": "trace-day2-001",
            },
            json={
                "order_id": "order-001",
                "amount_paise": 49900,
                "card_number": "4111111111111111",
                "access_token": "request-token-secret",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["X-Request-ID"], "req-day2-001")
        self.assertEqual(response.headers["X-Correlation-ID"], "trace-day2-001")
        self.assertEqual(response.json()["request_id"], "req-day2-001")
        self.assertEqual(response.json()["correlation_id"], "trace-day2-001")

        log_event(
            "masking_probe",
            card_number="4111111111111111",
            access_token="logger-token-secret",
            email="customer@example.com",
        )
        for handler in LOGGER.handlers:
            handler.flush()

        log_path = Path(self.log_directory.name) / "incidentiq.log"
        raw_logs = log_path.read_text(encoding="utf-8")
        records = [json.loads(line) for line in raw_logs.splitlines()]
        request_started = next(record for record in records if record.get("event") == "request_started")
        request_completed = next(record for record in records if record.get("event") == "request_completed")
        masking_record = next(record for record in records if record.get("event") == "masking_probe")

        self.assertEqual(request_started["request_id"], "req-day2-001")
        self.assertEqual(request_started["correlation_id"], "trace-day2-001")
        self.assertEqual(request_completed["status_code"], 200)
        self.assertEqual(masking_record["card_number"], "[REDACTED]")
        self.assertEqual(masking_record["access_token"], "[REDACTED]")
        self.assertEqual(masking_record["email"], "[REDACTED]")
        self.assertNotIn("4111111111111111", raw_logs)
        self.assertNotIn("request-token-secret", raw_logs)
        self.assertNotIn("logger-token-secret", raw_logs)
        self.assertNotIn("customer@example.com", raw_logs)

    async def test_missing_ids_are_generated(self):
        response = await self.client.get("/health")

        request_id = response.headers["X-Request-ID"]
        correlation_id = response.headers["X-Correlation-ID"]
        self.assertRegex(request_id, r"^[0-9a-f]{32}$")
        self.assertEqual(correlation_id, request_id)


class LoggingRotationTests(unittest.TestCase):
    def _read_records(self, directory):
        records = []
        for path in Path(directory).glob("incidentiq.log*"):
            records.extend(
                json.loads(line)
                for line in path.read_text(encoding="utf-8").splitlines()
            )
        return records

    def test_json_rotation_and_log_level_filtering(self):
        with tempfile.TemporaryDirectory() as directory:
            try:
                configure_logging(
                    log_dir=directory,
                    log_level="DEBUG",
                    max_bytes=700,
                    backup_count=2,
                )
                log_event("debug_probe", level=logging.DEBUG, detail="x" * 900)
                log_event(
                    "rotation_probe",
                    level=logging.INFO,
                    token="secret-token",
                    detail="x" * 900,
                )
                log_event("error_probe", level=logging.ERROR, detail="x" * 900)
                for handler in LOGGER.handlers:
                    handler.flush()

                self.assertTrue(Path(directory, "incidentiq.log.1").exists())
                records = self._read_records(directory)
                self.assertTrue(any(record.get("event") == "debug_probe" for record in records))
                masked_record = next(
                    record for record in records if record.get("event") == "rotation_probe"
                )
                self.assertEqual(masked_record["token"], "[REDACTED]")
                self.assertTrue(any(record.get("level") == "ERROR" for record in records))

                configure_logging(
                    log_dir=directory,
                    log_level="WARNING",
                    max_bytes=700,
                    backup_count=2,
                )
                log_event("filtered_info", level=logging.INFO)
                log_event("visible_warning", level=logging.WARNING)
                for handler in LOGGER.handlers:
                    handler.flush()

                all_records = self._read_records(directory)
                self.assertFalse(
                    any(record.get("event") == "filtered_info" for record in all_records)
                )
                self.assertTrue(
                    any(record.get("event") == "visible_warning" for record in all_records)
                )
            finally:
                configure_logging()
