import asyncio
from httpx import ASGITransport, AsyncClient
from main import app, pool


async def verify():
    pool.in_use = 0
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        burst = await asyncio.gather(
            *(
                client.post(
                    "/payments",
                    json={"order_id": str(i), "amount_paise": 49900},
                )
                for i in range(3)
            )
        )
        assert sorted(response.status_code for response in burst) == [200, 200, 500]
        assert pool.in_use == 0, "Connection leaked after pool exhaustion"

        for i in range(10):
            response = await client.post(
                "/payments",
                json={"order_id": f"recovery-{i}", "amount_paise": 49900},
            )

            assert response.status_code == 200
            assert pool.in_use == 0, "Connection leaked"

    print("Pool exhaustion reproduced; the pool recovered and 10 follow-up payments succeeded.")


if __name__ == "__main__":
    asyncio.run(verify())
