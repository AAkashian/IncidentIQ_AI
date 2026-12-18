import asyncio

from httpx import ASGITransport, AsyncClient

from database import engine
from main import app


async def verify_database_pool():
    if engine is None:
        raise SystemExit(
            "PostgreSQL is not configured. Copy .env.example to .env and set the local database values."
        )

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        health = await client.get("/database/health")
        if health.status_code != 200:
            raise SystemExit(f"PostgreSQL health check failed: {health.status_code} {health.text}")

        created = await client.post(
            "/database/probes",
            json={"label": "day-3-transaction-check"},
        )
        if created.status_code != 201:
            raise SystemExit(f"Database transaction failed: {created.status_code} {created.text}")
        probes = await client.get("/database/probes")
        if probes.status_code != 200 or not any(
            probe["id"] == created.json()["id"] for probe in probes.json()
        ):
            raise SystemExit("The committed probe was not visible in the follow-up query.")

        burst = await asyncio.gather(
            *(
                client.post(
                    "/database/pool-hold",
                    json={"seconds": 1.25},
                )
                for _ in range(3)
            )
        )
        statuses = sorted(response.status_code for response in burst)
        if statuses != [200, 200, 503]:
            raise SystemExit(f"Unexpected pool-burst statuses: {statuses}")

        recovery = await client.get("/database/health")
        if recovery.status_code != 200:
            raise SystemExit(f"Pool did not recover: {recovery.status_code} {recovery.text}")

    print(
        "Database transaction committed; PostgreSQL pool exhaustion reproduced "
        "(2 x 200, 1 x 503); pool recovered afterward."
    )


if __name__ == "__main__":
    asyncio.run(verify_database_pool())
