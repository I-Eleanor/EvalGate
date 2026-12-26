import httpx
import asyncio

from evalgate.api import app


def test_health_contract():
    async def check():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/health")
            assert response.status_code == 200
            assert response.json() == {"status": "UP"}

    asyncio.run(check())
