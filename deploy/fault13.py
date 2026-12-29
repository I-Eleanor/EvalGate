"""Run once in an empty observe.yaml lab. Intentionally leaves evidence for review."""
import sys
from pathlib import Path
import re
import subprocess
import time

from lab13 import STACK, audit, compose, elapsed, emit, guard, ledger, receipts, switch, wait
from observe import backlog, queues, snapshot, sql, trace
from queue_smoke import api
from verify_gate import catalog, case, submit
from verify_http import capture, checked, mysql


def late(attempt):
    # Use the exact quarantined result inside its owning worker. Never export its payload.
    return checked("exec", "-T", "worker", "/app/.venv/bin/python", "-c", """
import httpx, os, sqlite3, sys
db = sqlite3.connect('file:/journal/results.db?mode=ro', uri=True)
payload, trace = db.execute("SELECT payload,trace FROM pending WHERE state='REVIEW' AND attempt=?",
                            (sys.argv[1],)).fetchone()
r = httpx.put(os.environ['JAVA_URL']+'/internal/v1/attempts/'+sys.argv[1]+'/result',
              headers={'Authorization':'Bearer '+os.environ['WORKER_TOKEN'],'Content-Type':'application/json',
                       'X-Worker-Id':os.environ['WORKER_ID'],'X-Trace-Id':trace}, content=payload)
print(r.status_code, r.json()['code'])
""", attempt).decode().strip()


def duplicate(row):
    # Only this synthetic ledger supports a same-key replay. Not a platform retry.
    return checked("exec", "-T", "eg-primary", "python", "-c", """
import http.client, os, sys
c = http.client.HTTPConnection("127.0.0.1",8000,timeout=3)
c.request('POST','/evaluate',b'{"deployment":"lost","input":{"cm":100}}',
          {'Authorization':'Bearer '+os.environ['EG_TARGET_DEMO'], 'Idempotency-Key':sys.argv[1],
           'X-Attempt-Id':sys.argv[2], 'X-Trace-Id':sys.argv[3]})
print(c.getresponse().status)
""", row["isolationId"], row["attemptId"], row["traceId"]).decode().strip()


def crash(point, task):
    proc = subprocess.run(STACK+["run", "--rm", "-T", "--no-deps", "worker",
                          "/app/.venv/bin/python", "-", point],
                          input=Path(__file__).with_name("crash_worker.py").read_bytes(),
                          stdout=subprocess.PIPE, timeout=65)
    assert proc.returncode == 17
    prefix, actual, message = proc.stdout.decode().split()
    assert prefix == "interrupt" and actual == point
    item, = [r for r in trace(task) if r["messageId"] == message]
    assert item["attemptId"].isdigit()
    return item


def main():
    guard()
    project = catalog("http-v1", ["stable", "correct", "lost"])
    capture("start")
    records = []
    for point in ("broker", "after-write", "committed", "stale", "saved", "lost", "redis"):
        print(point, file=sys.stderr, flush=True)
        detail = {}
        if point == "broker":
            compose("stop", "rabbit")
        elif point == "redis":
            switch(["w1"])
            compose("pause", "redis")
        elif point != "lost":
            compose("stop", "worker")
            assert queues()["work"]["consumers"] == 0
        started = time.monotonic()
        try:
            task = submit(project, point, [case("length")], candidate="lost" if point == "lost" else "correct")
            if point == "broker":
                time.sleep(4)
                detail["backlog"] = backlog()
                assert sum(row["count"] for row in detail["backlog"] if row["state"] == "PENDING") == 2
                assert max(row["maxSend"] for row in detail["backlog"]) > 0
            elif point == "redis":
                t = wait(task, lambda t: t["running"] == 2)
                time.sleep(2)
                assert not any(r["traceId"] == t["traceId"] for r in receipts())
                detail["duringPause"] = snapshot(STACK, ["w1"])
            elif point != "lost":
                item = crash(point, task)
                detail["interrupted"] = item["attemptId"]
                detail["queueAtExit"] = queues()
                if point == "stale":
                    # Only this attempt's clock boundary is accelerated.
                    mysql("UPDATE attempt SET lease_until=UTC_TIMESTAMP(3) WHERE id="+item["attemptId"])
        finally:
            resume = time.monotonic()
            if point == "broker":
                compose("start", "rabbit")
            elif point == "redis":
                compose("unpause", "redis")
            elif point != "lost":
                compose("start", "worker")
            else:
                resume = started
        t = wait(task)
        recovery = elapsed(resume)
        rows = trace(task)
        assert len(rows) == t["total"] == 2
        assert all(r["outbox"] == "SENT" and r["generation"] == "1" for r in rows)
        if point in ("after-write", "stale"):
            assert t["missing"] == 1 and t["verdict"] == "REVIEW"
            assert next(r for r in rows if r["attemptId"] == detail["interrupted"])["attempt"] == "EXPIRED"
        elif point == "lost":
            assert t["verdict"] == "REVIEW"
            failed, = [r for r in rows if r["state"] == "EXECUTION_ERROR"]
            detail["sameKey"] = duplicate(failed)
            assert detail["sameKey"] == "409"
        else:
            assert t["passed"] == 2 and t["verdict"] == "PASS"
        if point == "stale":
            path = "/tasks/"+task+"/report"
            original = api(path)
            detail["late"] = late(item["attemptId"])
            assert detail["late"] == "409 STALE_ATTEMPT" and api(path) == original
        if point == "redis":
            log = compose("logs", "--no-log-prefix", "w1")
            detail["redisErrors"] = [int(n) for n in re.findall(r"quota .*?errors=(\d+)", log)]
            assert len(detail["redisErrors"]) == 2 and sum(detail["redisErrors"]) > 0
            audit(["w1"])
            switch(["worker"])
        records.append(dict(fault=point, taskId=task, verdict=t["verdict"], recoveryMs=recovery,
                            beforeResumeMs=round((resume-started)*1000), rows=rows, **detail))
        print(task, recovery, file=sys.stderr, flush=True)

    copies = capture("stop").decode().splitlines()
    effects = ledger()
    hits = receipts()
    log = checked("logs", "--no-log-prefix", "server").decode()
    worker = checked("logs", "--no-log-prefix", "worker").decode()
    final = snapshot()
    assert final["queues"]["work"] == dict(consumers=1, ready=0, unacked=0)
    assert final["queues"]["dead"] == dict(consumers=0, ready=1, unacked=0)
    assert not final["active"]
    assert sql("SELECT COUNT(*) FROM attempt_result") == ["12"]
    assert sql("SELECT COUNT(*) FROM execution WHERE final_attempt_id IS NOT NULL") == ["12"]
    for record in records:
        for row in record["rows"]:
            attempt = row["attemptId"]
            trace_id = row["traceId"]
            key = row["isolationId"]
            copies.remove(row["messageId"]+" "+trace_id)
            effects.remove([key, attempt, trace_id])
            row["received"] = [r for r in hits if r["receipt"] == key]
            assert all(r["attemptId"] == attempt and r["traceId"] == trace_id for r in row["received"])
            statuses = [r["write"] for r in row["received"]]
            assert statuses == ([201, 409] if row["state"] == "EXECUTION_ERROR" else [201])
            row["callbacks"] = re.findall(r"callback executionId="+row["executionId"]+" attemptId="+attempt+
                                          r" workerId="+row["workerId"]+r" status=(\d+)", log)
            interrupted = record.get("interrupted") == attempt
            if row["state"] == "MISSING":
                assert interrupted and not row["callbacks"] and row["finalAttemptId"] == "NULL"
            else:
                assert row["finalAttemptId"] == attempt
                assert row["callbacks"] == (["201","200"] if interrupted and record["fault"] == "committed"
                                             else ["201"])
            if interrupted and record["fault"] == "stale":
                assert final["journal"] == {"worker": [["REVIEW", attempt, trace_id]]}
            if interrupted and record["fault"] == "saved":
                assert "duplicate traceId="+trace_id in worker
    assert not copies and not effects and len(hits) == 15
    audit(["worker"])
    for record in records:
        emit(**record)
    emit(final=final, messages=14, writes=14, duplicateEffects=0, unexplained=0)


if __name__ == "__main__":
    main()
