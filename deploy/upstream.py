"""Isolated HTTP target. One independent 5/s, burst 3 bucket per experiment."""
import time

from fastapi import FastAPI, Response
import uvicorn

app = FastAPI()
buckets = {}


@app.get("/{group}")
async def call(group: str, response: Response):
    now = time.monotonic()
    last, tokens = buckets.get(group, (now, 3))
    tokens = min(3, tokens + 5 * (now - last))
    if tokens >= 1:
        tokens -= 1
    else:
        response.status_code = 429
    buckets[group] = now, tokens
    return {"receivedUs": time.time_ns() // 1000}


uvicorn.run(app, host="0.0.0.0", port=8000, access_log=False)
