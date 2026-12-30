"""Consume only locator messages. Fetch immutable scenarios from Java."""
import asyncio
import json
import logging
import os
from contextlib import AsyncExitStack
from dataclasses import asdict
from datetime import datetime
from typing import Annotated, Literal
from uuid import uuid4

import aio_pika
import aiosqlite
import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .adapters.http_target import adapter, load_targets
from .core import Scenario, evaluate, fingerprint
from .delivery import Journal, Rejected, Unauthorized, Unavailable, request
from .samples import REGISTRY
from .quota import shared_limit

Id = Annotated[str, Field(pattern=r"^[1-9][0-9]{0,18}$")]


class Event(BaseModel):
    model_config = ConfigDict(strict=True, extra="ignore")
    schemaVersion: int = Field(ge=1, le=1)
    messageId: Id
    taskId: Id
    executionId: Id
    generation: int = Field(gt=0)
    role: Literal["BASELINE", "CANDIDATE"]
    caseKey: str = Field(min_length=1, max_length=64)
    repeatNo: int = Field(gt=0)
    appVersionId: Id
    suiteVersionId: Id
    traceId: str = Field(pattern=r"^[0-9a-f]{32}$")


class Worker:
    def __init__(self, client, journal, name, concurrency=2, limit=None):
        self.limit = limit
        self.targets = load_targets()
        self.client = client
        self.journal = journal
        self.name = name
        self.slots = asyncio.Semaphore(concurrency)

    async def handle(self, message):
        async with self.slots:
            event = None
            try:
                event = Event.model_validate_json(message.body)
                if event.messageId != message.message_id:
                    raise Rejected
                claim = dict(messageId=event.messageId, generation=event.generation,
                             workerId=self.name, claimId=str(uuid4()))
                start = asyncio.get_running_loop().time()
                data = await request(self.client, "POST", f"/executions/{event.executionId}/claims",
                                     event.traceId, json=claim)
                if data["status"] in ("SKIP", "BUSY"):
                    logging.info("duplicate traceId=%s executionId=%s messageId=%s status=%s",
                                 event.traceId, event.executionId, event.messageId, data["status"])
                    await message.ack()
                    return
                if data["status"] != "CLAIMED":
                    raise Rejected
                await self.run(event, data, message, start)
            except (ValidationError, Rejected, Unavailable, TimeoutError):
                logging.error("delivery rejected messageId=%s traceId=%s",
                              event.messageId if event else "-", event.traceId if event else "-")
                await message.reject(requeue=False)

    async def run(self, event, data, message, start):
        attempt = data["attemptId"]
        trace = data["traceId"]
        now = datetime.fromisoformat(data["serverTime"])
        hard = start + (datetime.fromisoformat(data["deadlineAt"]) - now).total_seconds()
        lease = start + (datetime.fromisoformat(data["leaseUntil"]) - now).total_seconds()
        clock = asyncio.get_running_loop().time
        logging.info("taskId=%s executionId=%s attemptId=%s generation=%s messageId=%s workerId=%s traceId=%s",
                     event.taskId, event.executionId, attempt, event.generation, event.messageId, self.name, trace)

        async def work():
            case = Scenario(data["adapterKey"], data["caseKey"], data["version"], data["fixtureRef"],
                            data["inputs"], data["expected"], data["rulesVersion"])
            ref, config = data["targetRef"], data["configSnapshot"]
            registry = {}
            if fingerprint([case.adapter_key, ref, config]) == data["fingerprint"]:
                if ref == "fixture":
                    sample = REGISTRY.get(case.adapter_key)
                    if (sample and config.get("label") == case.version
                            and config.get("fixtureHash") == fingerprint(sample.fixture)):
                        registry = REGISTRY
                elif case.adapter_key == "http-v1" and ref in self.targets and event.generation == 1:
                    registry = {"http-v1": adapter(self.targets[ref], data, self.limit)}
            result = await evaluate(event.executionId, data["isolationId"], case, registry,
                                    timeout=min(120, max(0, hard - clock() - 1)))
            result.evidence.update(source="FIXTURE" if ref == "fixture" else "HTTP",
                                   targetRef=ref, fingerprint=data["fingerprint"], traceId=trace,
                                   taskId=data["taskId"], isolationId=data["isolationId"], attemptId=attempt)
            # Failed signed observations are unverified. Keep the error code, never persist partial facts.
            if case.rules_version in ("metrics-v2", "trajectory-v1", "rag-v1") and result.errorCode:
                result.evidence.clear()
                result.assertions.clear()
            payload = json.dumps(asdict(result), separators=(",", ":"), allow_nan=False).encode()
            await self.journal.save(attempt, trace, payload)
            logging.info("saved traceId=%s attemptId=%s durationMs=%d outcome=%s",
                         trace, attempt, result.durationMs, result.outcome)
            await self.journal.deliver(self.client, attempt, message)

        if clock() >= min(lease, hard):
            raise Rejected
        async with asyncio.timeout_at(hard):
            job = asyncio.create_task(work())
            try:
                while not job.done():
                    done, _ = await asyncio.wait({job}, timeout=min(15, max(0, lease-clock()-6)))
                    if done:
                        break
                    sent = clock()
                    if sent >= lease:
                        raise Rejected
                    try:
                        async with asyncio.timeout_at(lease):
                            await request(self.client, "POST", f"/attempts/{attempt}/heartbeat",
                                          trace, attempts=1)
                    except Rejected:
                        # A concurrent PUT can have committed before its response reaches us.
                        if job.done():
                            break
                        status = await request(self.client, "GET", f"/attempts/{attempt}", trace, attempts=1)
                        if status["status"] != "REPORTED":
                            raise
                        break
                    lease = min(hard, sent + 45)
                await job
            finally:
                job.cancel()
                await asyncio.gather(job, return_exceptions=True)


async def main():
    name = os.environ["WORKER_ID"]
    headers = {"X-Worker-Id": name, "Authorization": "Bearer " + os.environ["WORKER_TOKEN"],
               "Content-Type": "application/json"}
    async with AsyncExitStack() as stack, aiosqlite.connect(os.environ["JOURNAL"]) as db, httpx.AsyncClient(
            base_url=os.environ["JAVA_URL"] + "/internal/v1", headers=headers, trust_env=False) as client:
        journal = Journal(db)
        await journal.initialize()
        worker = Worker(client, journal, name, limit=await shared_limit(stack))
        await journal.recover(client)
        async with await aio_pika.connect(host=os.environ["MQ_HOST"], login="evalgate",
                                          password=os.environ["MQ_PASSWORD"]) as connection:
            channel = await connection.channel()
            await channel.set_qos(prefetch_count=1 if os.getenv("EG_SERIAL") == "1" else 2)
            await channel.declare_queue("evalgate.execution.dlq.v1", durable=True)
            queue = await channel.declare_queue("evalgate.execution.v1", durable=True, arguments={
                "x-dead-letter-exchange": "", "x-dead-letter-routing-key": "evalgate.execution.dlq.v1"})
            logging.info("consumer starting workerId=%s", name)
            async with queue.iterator() as messages, asyncio.TaskGroup() as tasks:
                async for message in messages:
                    tasks.create_task(worker.handle(message))
            raise Unavailable("Consumer stopped")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        asyncio.run(main())
    except* Unauthorized:
        logging.critical("Worker authorization failed. Check credentials before restarting.")
        # Leave unacked deliveries and the journal intact. Avoid a hot restart loop.
        import time
        time.sleep(30)
        raise SystemExit(1)
