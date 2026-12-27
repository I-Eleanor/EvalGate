"""Compose-only probe. No user-supplied addresses, rates, delays or scripts."""
import asyncio
import time

import httpx
from redis.asyncio import Redis
from redis.backoff import NoBackoff
from redis.asyncio.retry import Retry

from evalgate import worker
from evalgate.core import Adapter
from evalgate.quota import acquire


async def main():
    async with Redis(host="redis", socket_timeout=.25, socket_connect_timeout=.25,
                     retry=Retry(NoBackoff(), 0)) as redis, httpx.AsyncClient(
                         base_url="http://upstream:8000", trust_env=False) as client:
        async def probe(case, scope, obs):
            await asyncio.sleep(.2)
            group = case.case_key
            status = 200
            if group != "delay":
                start = time.monotonic()
                if group != "off":
                    grant, errors = await acquire(redis, "upstream:shared", 4, 2, start + 40)
                    obs.facts.update(grantUs=grant, errors=errors)
                obs.facts.update(waitMs=round((time.monotonic()-start)*1000))
                response = await client.get("/" + group)
                status = response.status_code
                obs.facts.update(receivedUs=response.json()["receivedUs"], status=status)
                if status == 429:
                    # The probe measures transport rejection, never business correctness.
                    raise RuntimeError("upstream rejected")
            obs.check("completed", True, status == 200)

        worker.REGISTRY = {"probe": Adapter(("delay",), {"delayMs": 200, "rate": 4, "burst": 2},
                           lambda c: c.case_key in {"delay", "off", "on", "outage"}, probe)}
        await worker.main()


asyncio.run(main())
