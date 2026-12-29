"""Run via stdin inside an isolated, one-shot Worker container. No production hooks."""
import asyncio
import os
import sys

import aio_pika
import aiosqlite
import httpx

from evalgate import worker
from evalgate.delivery import Journal


async def crash(point):
    name = os.environ["WORKER_ID"]
    headers = {"X-Worker-Id": name, "Authorization": "Bearer " + os.environ["WORKER_TOKEN"],
               "Content-Type": "application/json"}
    async with aiosqlite.connect(os.environ["JOURNAL"]) as db, httpx.AsyncClient(
            base_url=os.environ["JAVA_URL"] + "/internal/v1", headers=headers) as client:
        journal = Journal(db)
        await journal.initialize()
        consumer = worker.Worker(client, journal, name)
        async with await aio_pika.connect(host="rabbit", login="evalgate",
                                          password=os.environ["MQ_PASSWORD"]) as connection:
            channel = await connection.channel()
            queue = await channel.get_queue("evalgate.execution.v1")
            async with asyncio.timeout(20):
                while (item := await queue.get(fail=False)) is None:
                    await asyncio.sleep(.2)

            async def interrupt(*args, **kwargs):
                print("interrupt", point, item.message_id, flush=True)
                os._exit(17)

            if point == "saved":
                # One exact duplicate and one invalid major version, both via the real queue.
                await channel.default_exchange.publish(
                    aio_pika.Message(item.body, message_id=item.message_id), routing_key=queue.name)
                await channel.default_exchange.publish(
                    aio_pika.Message(b'{"schemaVersion":2}', message_id="invalid"), routing_key=queue.name)
            if point == "after-write":
                # Real target has committed. Exit before evaluate returns or SQLite saves.
                from evalgate.adapters import http_target
                post = http_target.post

                async def drop(*args):
                    await post(*args)
                    await interrupt()

                http_target.post = drop
            elif point == "executing":
                worker.evaluate = interrupt
            elif point in ("saved", "stale"):
                journal.deliver = interrupt
            elif point == "committed":
                # Drop the first successful HTTP response before Journal can ACK or delete.
                send = client.request

                async def lose(method, *args, **kwargs):
                    response = await send(method, *args, **kwargs)
                    if method == "PUT" and response.status_code == 201:
                        await interrupt()
                    return response

                client.request = lose
            await consumer.handle(item)
            raise AssertionError("fault injection was not reached")


asyncio.run(crash(sys.argv[1]))
