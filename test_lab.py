import unittest
from fastapi.testclient import TestClient
from main import app, pool


class LabTests(unittest.TestCase):

    def setUp(self):
        pool.in_use = 0
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_payment_failure(self):

        responses = []

        for i in range(3):

            response = self.client.post(
                "/payments",
                json={
                    "order_id": str(i),
                    "amount_paise": 49900
                }
            )

            responses.append(response.status_code)

        self.assertEqual(responses, [200, 200, 500])

    def test_health(self):

        response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)