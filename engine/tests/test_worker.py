import asyncio
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import AsyncMock

import aiosqlite
import httpx
import pytest

from evalgate.delivery import Journal, Unauthorized
from evalgate.worker import Worker, REGISTRY, fingerprint

ROOT = Path(__file__).resolve().parents[2]
EVENT = json.loads((ROOT / "contracts/execution.v1.json").read_bytes())
TRACE = EVENT["traceId"]


def message(**changes):
    return AsyncMock(body=json.dumps(EVENT | changes).encode(), message_id="801")


def snapshot():
    config = dict(label="alias", commit="fixture-v1", fixtureHash=fingerprint(REGISTRY["tourism"].fixture))
    return dict(configSnapshot=config, fingerprint=fingerprint(["tourism","fixture",config]),
                taskId="1", status="CLAIMED", attemptId="9", traceId=TRACE, isolationId="isolated",
                serverTime="2026-01-01T00:00:00Z", leaseUntil="2026-01-01T00:00:45Z",
                deadlineAt="2026-01-01T00:03:00Z", adapterKey="tourism", caseKey="two-days",
                version="alias", targetRef="fixture", fixtureRef="map-v1", rulesVersion="r1",
                inputs={"days": 2, "candidates": ["poi-1", "poi-2", "poi-3"]},
                expected={"days": 2, "duplicates": []})


def test_malformed_dead_letter_and_forward_compatible_skip():
    async def check():
        client = AsyncMock()
        client.request.return_value = httpx.Response(200, json={"status": "SKIP"})
        worker = Worker(client, None, "worker")
        bad = message()
        bad.body = (ROOT / "contracts/invalid.v1.json").read_bytes()
        for item in (bad, message(executionId=1), message(generation=True), message(messageId="802")):
            await worker.handle(item)
            item.reject.assert_awaited_once_with(requeue=False)
        client.request.assert_not_called()
        good = message()
        await worker.handle(good)
        good.ack.assert_awaited_once()
    asyncio.run(check())


def test_claim_and_callback_response_loss(monkeypatch):
    monkeypatch.setattr(asyncio, "sleep", AsyncMock())
    calls = []
    msg = message()

    async def handler(request):
        calls.append(request)
        assert request.headers["X-Trace-Id"] == TRACE
        msg.ack.assert_not_called()
        if len(calls) in (1, 3):
            raise httpx.ReadTimeout("lost")
        if request.method == "POST":
            return httpx.Response(200, json=snapshot())
        return httpx.Response(200, json={"attemptId": "9"})

    async def check():
        async with aiosqlite.connect(":memory:") as db, httpx.AsyncClient(
                transport=httpx.MockTransport(handler), base_url="http://java/internal/v1") as client:
            journal = Journal(db)
            await journal.initialize()
            await Worker(client, journal, "worker").handle(msg)
            msg.ack.assert_awaited_once()
            assert not await db.execute_fetchall("SELECT * FROM pending")
    asyncio.run(check())
    assert len(calls) == 4
    assert calls[0].content == calls[1].content
    assert calls[2].content == calls[3].content
    assert json.loads(calls[2].content)["outcome"] == "BUSINESS_FAIL"


@pytest.mark.parametrize("status", ["RUNNING", "REPORTED", "STALE"])
def test_process_exit_after_sqlite_commit(tmp_path, status):
    path = str(tmp_path / "journal.db")
    child = """
import asyncio, os, sys, aiosqlite
from evalgate.delivery import Journal
async def crash():
    async with aiosqlite.connect(sys.argv[1]) as db:
        journal = Journal(db)
        await journal.initialize()
        await journal.save("9", sys.argv[2], b'{"executionId":"901"}')
        os._exit(17)
asyncio.run(crash())
"""
    assert subprocess.run([sys.executable, "-c", child, path, TRACE], cwd=ROOT / "engine").returncode == 17

    async def check():
        client = AsyncMock()
        client.request.side_effect = [httpx.Response(200, json={"status": status}),
                                      httpx.Response(200, json={"attemptId": "9"})]
        async with aiosqlite.connect(path) as db:
            await Journal(db).recover(client)
            rows = await db.execute_fetchall("SELECT state FROM pending")
            if status == "STALE":
                assert rows == [("REVIEW",)] and client.request.await_count == 1
            else:
                assert not rows and client.request.await_count == 2
                assert client.request.call_args.kwargs["content"] == b'{"executionId":"901"}'
    asyncio.run(check())


@pytest.mark.parametrize("code,count", [(409, 1), (503, 5), (401, 1)])
def test_quarantine_or_stop(code, count, monkeypatch):
    monkeypatch.setattr(asyncio, "sleep", AsyncMock())

    async def check():
        client = AsyncMock()
        client.request.return_value = httpx.Response(code)
        msg = message()
        async with aiosqlite.connect(":memory:") as db:
            journal = Journal(db)
            await journal.initialize()
            await journal.save("9", TRACE, b"{}")
            if code == 401:
                with pytest.raises(Unauthorized):
                    await journal.deliver(client, "9", msg)
                msg.reject.assert_not_called()
            else:
                await journal.deliver(client, "9", msg)
                msg.reject.assert_awaited_once_with(requeue=False)
                assert await db.execute_fetchall("SELECT state FROM pending") == [("REVIEW",)]
            msg.ack.assert_not_called()
            assert client.request.await_count == count
    asyncio.run(check())


def test_concurrency_bound():
    active = peak = 0

    async def busy(*args, **kwargs):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0.01)
        active -= 1
        return httpx.Response(200, json={"status": "BUSY"})

    async def check():
        client = AsyncMock()
        client.request.side_effect = busy
        worker = Worker(client, None, "worker")
        await asyncio.gather(*(worker.handle(message()) for _ in range(8)))
        assert peak == 2
    asyncio.run(check())


def test_reject_does_not_log_untrusted_properties(caplog):
    item = AsyncMock(message_id="synthetic-private-marker", body=b"{}")
    asyncio.run(Worker(None, None, "worker").handle(item))
    assert "delivery rejected" in caplog.text and "synthetic-private-marker" not in caplog.text


def test_auth_failure_does_not_exit_as_success():
    # Run the real command entry point without opening an AMQP connection.
    code = """
import os, runpy, time
from unittest.mock import AsyncMock, Mock
from evalgate.delivery import Journal, Unauthorized
os.environ.update(WORKER_ID='worker', WORKER_TOKEN='test', JOURNAL=':memory:', JAVA_URL='http://java')
Journal.recover = AsyncMock(side_effect=Unauthorized)
time.sleep = Mock()
try:
    runpy.run_module('evalgate.worker', run_name='__main__')
except SystemExit as e:
    assert e.code == 1
    time.sleep.assert_called_once_with(30)
else:
    raise AssertionError('expected failure')
"""
    subprocess.run([sys.executable, "-c", code], cwd=ROOT / "engine", check=True)
