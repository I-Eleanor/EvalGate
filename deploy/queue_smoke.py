"""Run against an isolated Compose project only. No external application calls."""
import json
import os
import subprocess
import sys
import time
import urllib.request
import uuid
from pathlib import Path

BASE = "http://127.0.0.1:" + os.getenv("JAVA_PORT", "8080") + "/api/v1"
COMPOSE = ["docker", "compose", "-f", str(Path(__file__).with_name("compose.yaml"))]


def api(path, body=None):
    request = urllib.request.Request(BASE + path, json.dumps(body).encode() if body else None,
                                     {"Content-Type": "application/json", "Idempotency-Key": uuid.uuid4().hex})
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response)


def run():
    project = "/projects/" + api("/projects", dict(code="q"+uuid.uuid4().hex, name="Queue",
                                                  adapterKey="tourism"))["id"]
    versions = [api(project+"/versions", dict(label=name, targetRef="fixture",
                                            configSnapshot={"commit": "fixture-v1"}))["id"]
                for name in ("baseline", "alias", "timeout")]
    case = dict(caseKey="two-days", severity="CRITICAL", fixtureRef="map-v1", replayPolicy="SAFE",
                input={"days": 2, "candidates": ["poi-1", "poi-2", "poi-3"]},
                expected={"days": 2, "duplicates": []})
    suite = api(project+"/suites", dict(suiteKey="queue", revision=1, rulesVersion="r1", cases=[case]))["id"]
    interrupt = "--interrupt-broker" in sys.argv
    if interrupt:
        subprocess.run(COMPOSE + ["stop", "rabbit"], check=True)
    try:
        tasks = [api(project+"/tasks", dict(baselineId=versions[0], candidateId=candidate,
                                           suiteVersionId=suite, repetitions=1))["taskId"]
                 for candidate in versions[1:]]
        if interrupt:
            time.sleep(4)
            assert all(api("/tasks/"+task)["pending"] == 2 for task in tasks)
    finally:
        if interrupt:
            recovery_start = time.monotonic()
            subprocess.run(COMPOSE + ["start", "rabbit"], check=True)
    for task, outcome, count in zip(tasks, ["BUSINESS_FAIL", "EXECUTION_ERROR"], [1, 2]):
        path = "/tasks/" + task
        for _ in range(100):
            summary = api(path)
            if summary["status"] == "FINISHED":
                break
            time.sleep(1)
        if interrupt:
            print("broker resume to observed terminal ms", task, round((time.monotonic()-recovery_start)*1000))
        print(json.dumps(summary), flush=True)
        assert summary["status"] == "FINISHED" and summary["completed"] == summary["total"] == 2
        assert summary["passed"] == 1
        assert summary["verdict"] == ("BLOCK" if outcome == "BUSINESS_FAIL" else "REVIEW")
        for unit in api(path+"/executions")["items"]:
            baseline = unit["role"] == "BASELINE"
            history = api("/executions/"+unit["executionId"]+"/attempts")["items"]
            assert len(history) == (1 if baseline else count)
            assert unit["state"] == ("PASS" if baseline else outcome)
            assert history[-1]["attemptId"] == unit["finalAttemptId"]
            if unit["state"] == "EXECUTION_ERROR":
                assert [a["errorCode"] for a in history] == ["TIMEOUT", "TIMEOUT"]
            print(unit["executionId"], unit["state"], [a["attemptId"] for a in history], flush=True)


    if "--crash" in sys.argv:
        for point in ("saved", "committed", "executing"):
            subprocess.run(COMPOSE + ["stop", "worker"], check=True)
            try:
                task = api(project+"/tasks", dict(baselineId=versions[0], candidateId=versions[1],
                                                  suiteVersionId=suite, repetitions=1))["taskId"]
                fault = Path(__file__).with_name("crash_worker.py").read_bytes()
                process = subprocess.run(COMPOSE + ["run", "--rm", "-T", "--no-deps", "worker",
                                                      "/app/.venv/bin/python", "-", point], input=fault)
                assert process.returncode == 17, process.returncode
            finally:
                recovery_start = time.monotonic()
                subprocess.run(COMPOSE + ["start", "worker"], check=True)
            for _ in range(100):
                summary = api("/tasks/"+task)
                if summary["status"] == "FINISHED":
                    break
                time.sleep(1)
            assert summary["status"] == "FINISHED" and summary["passed"] == summary["businessFailed"] == 1, summary
            assert summary["verdict"] == "BLOCK"
            print("worker resume to observed terminal ms", task, round((time.monotonic()-recovery_start)*1000))
            attempts = [a["status"] for e in api("/tasks/"+task+"/executions")["items"]
                        for a in api("/executions/"+e["executionId"]+"/attempts")["items"]]
            subprocess.run(COMPOSE + ["exec", "-T", "worker", "/app/.venv/bin/python", "-c",
                           "import sqlite3; db=sqlite3.connect('/journal/results.db'); "
                           "assert db.execute('SELECT count(*) FROM pending').fetchone()[0] == 0"], check=True)
            if point == "saved":
                queues = subprocess.check_output(COMPOSE + ["exec", "-T", "rabbit", "rabbitmqctl",
                                                  "list_queues", "name", "messages_ready"], text=True)
                assert any(row.split() == ["evalgate.execution.dlq.v1", "1"] for row in queues.splitlines()), queues
            print(point, task, attempts, flush=True)
            assert sorted(attempts) == (["EXPIRED"] if point == "executing" else []) + ["REPORTED"] * 2


if __name__ == "__main__":
    run()
