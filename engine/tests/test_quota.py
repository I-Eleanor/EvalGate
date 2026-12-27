import asyncio
from unittest.mock import AsyncMock

import pytest
from redis.exceptions import ConnectionError

from evalgate.quota import acquire


def test_retry_takes_a_fresh_token_and_outage_never_grants():
    async def run():
        redis = AsyncMock()
        redis.eval.side_effect = [ConnectionError(), (1000, 10), (0, 20), (0, 30)]
        deadline = asyncio.get_running_loop().time() + 2
        for pair in [(20, 1), (30, 0)]:
            assert await acquire(redis, "fixture:shared", 4, 2, deadline) == pair
        assert redis.eval.await_count == 4
        redis.eval.side_effect = ConnectionError()
        with pytest.raises(TimeoutError):
            await acquire(redis, "fixture:shared", 4, 2, asyncio.get_running_loop().time() + .03)
        with pytest.raises(TimeoutError):
            await acquire(redis, "fixture:shared", 4, 2, 0)
        assert redis.eval.await_count == 5

    asyncio.run(run())
