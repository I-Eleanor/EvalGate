"""Run only in a new, dedicated apps.yaml stack. stdout is JSONL."""
import asyncio
from contextlib import AsyncExitStack, asynccontextmanager
import json
import os
from pathlib import Path
import sys

import verify_http as lab
from queue_smoke import api
sys.path.insert(0, str(Path(__file__).parent / "targets"))
from online import GROUPS, tickets, trip
from run import target, REPOS

HERE = Path(__file__).resolve().parent
MANIFEST = json.loads((HERE / "apps.json").read_text())
lab.lab[-1] = str(HERE / "apps.yaml")
lab.marker = os.environ["EG_TARGET_APPS"].encode()


@asynccontextmanager
async def pipe(*cmd):
    process = await asyncio.create_subprocess_exec(*cmd, stdin=asyncio.subprocess.PIPE,
                                                   stdout=asyncio.subprocess.PIPE)
    try:
        yield process
    finally:
        process.stdin.close()
        try:
            await asyncio.wait_for(process.wait(), 25)
        except TimeoutError:
            process.kill()
            await process.wait()
    assert process.returncode == 0, (cmd[0], process.returncode)


def send(proc, data):
    proc.stdin.write((data if isinstance(data, str) else json.dumps(data)).encode() + b"\n")


async def read(proc):
    line = await asyncio.wait_for(proc.stdout.readline(), 90)
    if not line:
        raise RuntimeError("lab pipe closed")
    return json.loads(line)


async def pair(root, receiver, chrome, name, base, candidate, inputs):
    app = "tourism" if base == "trip" else "zhisaotong"
    pending, records = {}, {}
    async with AsyncExitStack() as stack:
        for ref in (base, candidate):
            version = "baseline" if ref == base else ref
            call, db = await stack.enter_async_context(target(root, app, version))
            assert await call("ready")
            pending[MANIFEST[ref]["deployment"]] = (ref, call, db)
        send(chrome, candidate)
        while pending:
            request = await read(receiver)
            key, deployment = request["receipt"], request["deployment"]
            assert request["input"] == inputs and key not in records
            ref, call, db = pending.pop(deployment)
            if app == "tourism":
                audit, result = await trip(call, ref, inputs)
            else:
                audit, result = await tickets(call, db, ref, key, inputs)
            send(receiver, dict(receipt=key, deployment=deployment, **result))
            records[key] = (db.parent, dict(group=name, ref=ref, commit=REPOS[app][1],
                                           received=request, audit=audit, reply=result))
        report = await read(chrome)
        assert report["ref"] == candidate
    for folder, record in records.values():
        assert not folder.exists()
        record["cleaned"] = True
    return report, records


def probe(key):
    statuses = lab.checked("exec", "-T", "eg-apps", "python", "-c", """
import http.client, os, sys
for valid in (False, True):
    conn = http.client.HTTPConnection("127.0.0.1", 8000, timeout=5)
    token = os.environ["EG_TARGET_APPS"] if valid else "invalid"
    conn.request("POST", "/evaluate", b"{}", {"Idempotency-Key": sys.argv[1], "Authorization": "Bearer "+token})
    print(conn.getresponse().status)
    conn.close()
""", key).split()
    assert statuses == [b"403", b"409"]
    return [int(status) for status in statuses]


def reconcile(report, records, messages):
    task = report["taskId"]
    rows = lab.mysql("""SELECT e.id,a.id,o.id FROM execution e
        JOIN attempt a ON a.execution_id=e.id JOIN attempt_result r ON r.attempt_id=a.id
        JOIN outbox_event o ON o.execution_id=e.id WHERE e.final_attempt_id=a.id
        AND r.outcome=e.state AND o.status='SENT' AND e.generation=1 AND e.task_id=""" + str(int(task)))
    outbox = {(e, a): m for e, a, m in (line.split() for line in rows.decode().splitlines())}
    assert len(outbox) == 2
    counts = [0]*4
    results = []
    for unit in api("/tasks/"+task+"/executions")["items"]:
        execution = unit["executionId"]
        attempt, = api("/executions/"+execution+"/attempts")["items"]
        e = attempt["evidence"]
        _, record = records.pop(e["isolationId"])
        r = record["received"]
        assert r["traceId"] == report["traceId"] == e["traceId"]
        assert r["attemptId"] == unit["finalAttemptId"] == e["attemptId"]
        assert record["ref"] == e["targetRef"]
        message = outbox[execution, e["attemptId"]]
        messages.remove((message, e["traceId"]))
        side = report["sides"][int(unit["role"] == "BASELINE")]
        assert side["receipt"] == r["receipt"]
        rules = attempt["assertions"]
        assert side["rows"] == [[a["rule"], json.dumps(a["expected"]), json.dumps(a["actual"]),
                                 "通过" if a["passed"] else "失败"] for a in rules]
        error = attempt["errorCode"]
        assert error == record["reply"].get("errorCode")
        if error:
            assert error in side["warning"][0] and not rules
        else:
            assert {a["rule"]: a["actual"] for a in rules} == record["reply"]["output"]
        counts[["PASS", "BUSINESS_FAIL", "EXECUTION_ERROR"].index(attempt["outcome"])] += 1
        lab.replay_result(attempt, execution)
        record["badAuthAndDuplicate"] = probe(r["receipt"])
        results.append(dict(taskId=task, execution=execution, role=unit["role"], message=message,
                            fingerprint=e["fingerprint"], outcome=attempt["outcome"], error=error,
                            assertions=rules, pageCounts=report["counts"], replay=200, **record))
    assert list(map(str, counts)) == report["counts"] and not records
    return results


async def main(root):
    async with pipe(*lab.lab, "exec", "-T", "eg-apps", "python", "-u", "/receiver.py") as receiver:
        assert (await receiver.stdout.readline()).strip() == b"ready"
        for name, base, cases, inputs, expected in GROUPS:
            print("Chrome", name, file=sys.stderr)
            batch = []
            lab.capture("start")
            async with pipe("node", "web/apps-demo.mjs") as chrome:
                send(chrome, dict(name=name, base=base, cases=cases, input=inputs, expected=expected))
                for ref in cases:
                    async with asyncio.timeout(150):
                        batch.append(await pair(root, receiver, chrome, name, base, ref, inputs))
                    print(name, ref, batch[-1][0]["counts"], file=sys.stderr)
            messages = [tuple(line.split()) for line in lab.capture("stop").decode().splitlines()]
            for report, records in batch:
                for item in reconcile(report, records, messages):
                    print(json.dumps(item, separators=(",", ":")), flush=True)
            assert not messages
        lab.checked("logs")
        lab.checked("exec", "-T", "worker", "cat", "/journal/results.db")
        lab.checked("exec", "-T", "mysql", "sh", "-c",
                    'MYSQL_PWD="$MYSQL_PASSWORD" mysqldump --no-tablespaces -uevalgate evalgate')


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable assertions")
    asyncio.run(main(Path(sys.argv[1]).resolve()))
