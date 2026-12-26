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
            subprocess.run(COMPOSE + ["start", "rabbit"], check=True)
    for task, outcome, count in zip(tasks, ["BUSINESS_FAIL", "EXECUTION_ERROR"], [1, 2]):
        path = "/tasks/" + task
        for _ in range(100):
            summary = api(path)
            if summary["status"] == "FINISHED":
                break
            time.sleep(1)
        print(json.dumps(summary), flush=True)
        assert summary["status"] == "FINISHED" and summary["completed"] == summary["total"] == 2
        assert summary["passed"] == 1
        for unit in api(path+"/executions")["items"]:
            baseline = unit["role"] == "BASELINE"
            history = api("/executions/"+unit["executionId"]+"/attempts")["items"]
            assert len(history) == (1 if baseline else count)
            assert unit["state"] == ("PASS" if baseline else outcome)
            assert history[-1]["attemptId"] == unit["finalAttemptId"]
            if unit["state"] == "EXECUTION_ERROR":
                assert [a["errorCode"] for a in history] == ["TIMEOUT", "TIMEOUT"]
            print(unit["executionId"], unit["state"], [a["attemptId"] for a in history], flush=True)


if __name__ == "__main__":
    run()
