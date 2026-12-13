from fastapi.testclient import TestClient
from main import app, pool


with TestClient(app) as client:

    for i in range(10):

        response = client.post(
            "/payments",
            json={
                "order_id": str(i),
                "amount_paise": 49900
            }
        )

        assert response.status_code == 200

        assert pool.in_use == 0, "Connection leaked"

print("All payments successful. No connection leak.")