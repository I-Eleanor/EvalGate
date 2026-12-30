"""Cross-check live Chrome runs against the two independent receivers and MySQL."""
import json
import os
from pathlib import Path
import subprocess
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from queue_smoke import api, BASE, COMPOSE

lab = COMPOSE + ["-f", str(Path(__file__).with_name("http.yaml"))]
marker = os.environ.get("EG_TARGET_DEMO", os.getenv("EG_TARGET_APPS", "")).encode()


def checked(*args):
    data = subprocess.check_output(lab + list(args))
    markers = [marker, b"response-private-marker"] + [
        os.environ[k].encode() for k in ("EG_OBSERVER_KEY", "WORKER_TOKEN", "DB_PASSWORD", "DB_ROOT_PASSWORD", "MQ_PASSWORD")
        if os.getenv(k)]
    assert all(value and value not in data for value in markers), "credential canary exposed"
    return data


def mysql(sql):
    return checked("exec", "-T", "mysql", "sh", "-c",
                   'MYSQL_PWD="$MYSQL_PASSWORD" mysql -N -uevalgate evalgate -e "$1"', "mysql", sql)


def capture(mode, worker="worker", options=()):
    # A separate short-lived binding observes copies without touching the work queue.
    data = checked(*options, "exec", "-T", worker, "/app/.venv/bin/python", "-c", """
import asyncio, json, os, sys, aio_pika
async def check():
    async with await aio_pika.connect(host="rabbit", login="evalgate", password=os.environ["MQ_PASSWORD"]) as conn:
        channel = await conn.channel()
        queue = await channel.declare_queue("eg09.audit", durable=True, arguments={"x-expires": 300000})
        if sys.argv[1] == "start":
            # Spring declares its exchange lazily on the first published execution.
            await channel.declare_exchange("evalgate.v1", aio_pika.ExchangeType.DIRECT, durable=True)
            await queue.purge()
            await queue.bind("evalgate.v1", routing_key="execution.run")
        else:
            while (msg := await queue.get(fail=False)) is not None:
                assert all(v.encode() not in msg.body for k,v in os.environ.items() if k.startswith("EG_TARGET_"))
                item = json.loads(msg.body)
                print(item["messageId"], item["traceId"], msg.body.hex())
                await msg.ack()
            await queue.delete()
asyncio.run(check())
""", mode)
    output = []
    for line in data.splitlines():
        message, trace, encoded = line.split()
        body = bytes.fromhex(encoded.decode())
        assert all(os.environ[k].encode() not in body for k in
                   ("EG_OBSERVER_KEY", "WORKER_TOKEN", "DB_PASSWORD", "DB_ROOT_PASSWORD", "MQ_PASSWORD") if os.getenv(k))
        assert marker not in body and b"response-private-marker" not in body
        output.append(message+b" "+trace)
    return b"\n".join(output)


def replay_result(attempt, execution):
    e = attempt['evidence']
    payload = {k: attempt[k] for k in ("outcome", "assertions", "evidence", "errorCode")}
    payload.update(executionId=execution, durationMs=attempt["timings"]["durationMs"], usage=None)
    req = Request(BASE.replace("/api/v1", "/internal/v1/attempts/") + e["attemptId"] + "/result",
                  json.dumps(payload).encode(), {"Content-Type": "application/json",
                  "Authorization": "Bearer " + os.environ["WORKER_TOKEN"], "X-Worker-Id": attempt["workerId"]},
                  method="PUT")
    with urlopen(req, timeout=5) as response:
        assert response.status == 200


def verify():
    capture("start")
    subprocess.run(["node", "web/http-demo.mjs"], check=True)
    copies = capture("stop").decode().splitlines()
    observed = {tuple(line.split()) for line in copies}
    project = next(p for p in reversed(api("/projects?limit=100")["items"]) if p["code"].startswith("unit-"))
    path = "/projects/" + project["id"]
    tasks = api(path + "/tasks")["items"]
    assert len(tasks) == 8
    versions = {v["id"]: v for v in api(path + "/versions")["items"]}
    assert len({v["fingerprint"] for v in versions.values()}) == 9
    traces = {t["traceId"] for t in tasks}
    assert len(traces) == 8
    assert len(copies) == len(observed) == 16
    for ref in ("unregistered", "http://eg-primary:8000/evaluate", "fixture"):
        try:
            api(path + "/versions", dict(label="denied", targetRef=ref,
                                        configSnapshot=next(iter(versions.values()))["configSnapshot"]))
        except HTTPError as error:
            assert error.code == 400
        else:
            raise AssertionError("unauthorized version")

    receipts = {}
    for service in ("eg-primary", "eg-secondary"):
        for line in checked("logs", "--no-log-prefix", service).splitlines():
            item = json.loads(line)
            if item["traceId"] in traces:
                key = item["receipt"]
                assert key not in receipts
                receipts[key] = dict(service=service, **item)
    assert len(receipts) == 16
    rows = mysql("""SELECT t.id,e.id,a.id,o.id FROM eval_task t
        JOIN execution e ON t.id=e.task_id JOIN attempt a ON a.execution_id=e.id
        JOIN attempt_result r ON r.attempt_id=a.id JOIN outbox_event o ON o.execution_id=e.id
        WHERE e.final_attempt_id=a.id AND r.outcome=e.state AND o.status='SENT'
        AND e.generation=1 AND t.project_id=""" + str(int(project["id"])))
    messages = {tuple(row[:3]): row[3] for row in (line.split() for line in rows.decode().splitlines())}
    assert len(messages) == 16
    for task in tasks:
        for unit in api("/tasks/"+task["taskId"]+"/executions")["items"]:
            execution = unit["executionId"]
            attempt, = api("/executions/"+execution+"/attempts")["items"]
            e = attempt["evidence"]
            version = versions[unit["appVersionId"]]
            receipt = receipts.pop(e["isolationId"])
            assert receipt["service"] == ("eg-secondary" if version["targetRef"] == "other" else "eg-primary")
            assert receipt["deployment"] == version["configSnapshot"]["deployment"]
            assert receipt["traceId"] == task["traceId"] == e["traceId"]
            assert receipt["attemptId"] == unit["finalAttemptId"] == e["attemptId"]
            assert e["fingerprint"] == version["fingerprint"]
            assert (messages[task["taskId"], execution, e["attemptId"]], e["traceId"]) in observed
            # Replay exactly the normalized result, never the external operation.
            replay_result(attempt, execution)
            print(json.dumps(dict(task=task["taskId"], execution=execution, role=unit["role"],
                                  message=messages[task["taskId"], execution, e["attemptId"]],
                                  fingerprint=e["fingerprint"], received=receipt, outcome=attempt["outcome"],
                                  error=attempt["errorCode"], assertions=attempt["assertions"], replay=200)))
    assert not receipts
    assert sum(json.loads(line)["traceId"] in traces for name in ("eg-primary", "eg-secondary")
               for line in checked("logs", "--no-log-prefix", name).splitlines()) == 16
    checked("logs")
    checked("exec", "-T", "mysql", "sh", "-c",
            'MYSQL_PWD="$MYSQL_PASSWORD" mysqldump --no-tablespaces -uevalgate evalgate')
    checked("exec", "-T", "worker", "cat", "/journal/results.db")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable assertions")
    verify()
