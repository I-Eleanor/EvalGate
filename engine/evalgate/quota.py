"""One Redis bucket per trusted target and quota reference. Never store a key or prompt."""
import asyncio
import logging
import os

from redis.asyncio import Redis
from redis.backoff import NoBackoff
from redis.asyncio.retry import Retry

from redis.exceptions import RedisError

# Redis TIME is shared by all instances. Integer credit is measured in token-microseconds.
TAKE = """
local t = redis.call('TIME')
local now = t[1]*1000000 + t[2]
local rate, cap = tonumber(ARGV[1]), tonumber(ARGV[2])*1000000
local state = redis.call('HMGET', KEYS[1], 'ts', 'credit')
local last = tonumber(state[1]) or now
local credit = tonumber(state[2]) or cap
now = math.max(last, now)
credit = math.min(cap, credit + (now-last)*rate)
local wait = 0
if credit >= 1000000 then
    credit = credit - 1000000
else
    wait = math.ceil((1000000-credit)/rate)
end
redis.call('HSET', KEYS[1], 'ts', now, 'credit', credit)
redis.call('PEXPIRE', KEYS[1], math.ceil(cap/1000/rate)+1000)
return {wait, now}
"""


async def acquire(redis, bucket: str, rate: int, burst: int, deadline: float) -> tuple[int, int]:
    """Return grant time and transient errors. Wait within the caller's monotonic budget."""
    if rate < 1 or burst < 1:
        raise ValueError("invalid quota")
    errors = 0
    async with asyncio.timeout_at(deadline):
        while asyncio.get_running_loop().time() < deadline:
            try:
                wait, granted = await redis.eval(TAKE, 1, "quota:" + bucket, rate, burst)
            except (RedisError, OSError):
                errors += 1
                await asyncio.sleep(.1)
                continue
            if not wait:
                return granted, errors
            await asyncio.sleep(wait / 1_000_000)
    raise TimeoutError


async def shared_limit(stack):
    """Optional deployment policy. Only the operator can enable the shared bucket."""
    if "EG_HTTP_RPS" not in os.environ:
        return None
    rate = int(os.environ["EG_HTTP_RPS"])
    if not 1 <= rate <= 10000:
        raise ValueError("invalid EG_HTTP_RPS")
    redis = await stack.enter_async_context(Redis(
        host="redis", socket_timeout=.25, socket_connect_timeout=.25, retry=Retry(NoBackoff(), 0)))

    async def limit(host, credential_ref, trace, attempt):
        clock = asyncio.get_running_loop().time
        start = clock()
        try:
            grant, errors = await acquire(redis, host+":"+credential_ref, rate, 2, start+20)
        except TimeoutError:
            logging.error("quota timeout traceId=%s attemptId=%s", trace, attempt)
            raise
        logging.info("quota traceId=%s attemptId=%s grantUs=%d errors=%d waitMs=%d",
                     trace, attempt, grant, errors, round((clock()-start)*1000))

    return limit
