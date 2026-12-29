"""Durable callbacks. The local journal never grants execution rights."""
import asyncio
import hashlib
import logging
import random

import aiosqlite
import httpx


class Unavailable(Exception):
    pass


class Unauthorized(Exception):
    pass


class Rejected(Exception):
    pass


async def request(client, method, path, trace, *, attempts=5, **kwargs):
    for index in range(attempts):
        delay = 2**index + random.random() / 4
        try:
            async with asyncio.timeout(5):
                response = await client.request(method, path, headers={"X-Trace-Id": trace}, **kwargs)
            if response.status_code in (200, 201):
                return response.json()
            if response.status_code in (401, 403):
                raise Unauthorized
            if response.status_code not in (408, 429, 500, 502, 503, 504):
                raise Rejected
            retry = response.headers.get("retry-after", "")
            if retry.isdecimal():
                delay = max(delay, int(retry))
        except (httpx.TransportError, TimeoutError):
            pass
        if index + 1 < attempts and delay <= 15:
            logging.warning("retry traceId=%s method=%s path=%s next=%d", trace, method, path, index+2)
            await asyncio.sleep(delay)
        else:
            raise Unavailable


class Journal:
    def __init__(self, db: aiosqlite.Connection):
        self.db = db

    async def initialize(self):
        await self.db.execute("""CREATE TABLE IF NOT EXISTS pending(
            attempt TEXT PRIMARY KEY, trace TEXT NOT NULL, payload BLOB NOT NULL,
            digest TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'PENDING')""")
        await self.db.commit()

    async def save(self, attempt, trace, payload):
        await self.db.execute("INSERT INTO pending(attempt,trace,payload,digest) VALUES(?,?,?,?)",
                              (attempt, trace, payload, hashlib.sha256(payload).hexdigest()))
        await self.db.commit()

    async def deliver(self, client, attempt, message=None):
        async with self.db.execute("SELECT trace,payload,digest FROM pending WHERE attempt=?",
                                   (attempt,)) as rows:
            trace, payload, digest = await rows.fetchone()
        path = f"/attempts/{attempt}"
        try:
            if hashlib.sha256(payload).hexdigest() != digest:
                raise Rejected
            if message is None:
                status = await request(client, "GET", path, trace)
                if status["status"] not in ("RUNNING", "REPORTED"):
                    raise Rejected
            # Even after REPORTED let Java compare the normalized payload in its own transaction.
            receipt = await request(client, "PUT", path + "/result", trace, content=payload)
            if receipt.get("attemptId") != attempt:
                raise Rejected
        except (Rejected, Unavailable):
            logging.error("callback quarantined attemptId=%s traceId=%s", attempt, trace)
            await self.db.execute("UPDATE pending SET state='REVIEW' WHERE attempt=?", (attempt,))
            await self.db.commit()
            if message is not None:
                await message.reject(requeue=False)
            return
        logging.info("delivered traceId=%s attemptId=%s recovery=%s", trace, attempt, message is None)
        if message is not None:
            await message.ack()
        await self.db.execute("DELETE FROM pending WHERE attempt=?", (attempt,))
        await self.db.commit()

    async def recover(self, client):
        async with self.db.execute("SELECT attempt FROM pending WHERE state='PENDING'") as rows:
            for (attempt,) in await rows.fetchall():
                await self.deliver(client, attempt)
