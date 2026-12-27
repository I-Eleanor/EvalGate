"""Isolated Compose run. Emits machine-readable samples to stdout, diagnostics to stderr."""
import json
import math
import os
import re
import subprocess
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from queue_smoke import api, COMPOSE

STACK = COMPOSE + ["-f", str(Path(__file__).with_name("bench.yaml"))]
NAMES = ["bench1", "bench2", "bench3", "bench4"]


def compose(*args):
    return subprocess.check_output([*STACK, *args], text=True, timeout=100).strip()


def emit(**fields):
    print(json.dumps(fields, separators=(",", ":")), flush=True)


def percentiles(numbers):
    values = sorted(numbers)
    return [values[math.ceil(len(values)*q)-1] for q in (.5, .95)]


def summarize(rows):
    return dict(rate=round(1000*len(rows)/max(r[3] for r in rows), 2),
                queueMs=percentiles(r[2] for r in rows), endMs=percentiles(r[3] for r in rows),
                runMs=percentiles(r[4] for r in rows), failed=sum(r[5] != "PASS" for r in rows))


def resources(ids):
    output = subprocess.check_output(["docker", "stats", "--no-stream", "--format",
                                      "{{.ID}} {{.CPUPerc}} {{.MemUsage}}", *ids], text=True, timeout=30)
    return {ids[line.split()[0]]: line.split()[1:3] for line in output.splitlines()}


def observe(summary):
    created = datetime.fromisoformat(summary["createdAt"])
    def ms(value):
        return round((datetime.fromisoformat(value)-created).total_seconds()*1000)
    rows = []
    for unit in api("/tasks/"+summary["taskId"]+"/executions?limit=100")["items"]:
        attempt, = api("/executions/"+unit["executionId"]+"/attempts")["items"]
        assert attempt["attemptId"] == unit["finalAttemptId"] and attempt["status"] == "REPORTED"
        rows.append([unit["executionId"], attempt["workerId"], ms(attempt["startedAt"]),
                     ms(attempt["finishedAt"]), attempt["timings"]["durationMs"], unit["state"],
                     attempt["evidence"]["facts"]])
    assert len(rows) == summary["total"] == len({r[0] for r in rows})
    return rows


def verify_quota(rows, group):
    facts = [r[6] for r in rows]
    rejected = sum(f["status"] == 429 for f in facts)
    assert rejected == sum(r[5] != "PASS" for r in rows)
    if group == "off":
        assert rejected > 0
    else:
        assert rejected == 0
        grants = sorted(f["grantUs"] for f in facts)
        # Check every sliding interval, including the initial burst.
        for i, start in enumerate(grants):
            for j in range(i, len(grants)):
                assert (j-i+1)*1_000_000 <= 2_000_000 + 4*(grants[j]-start)
        if group == "outage":
            assert any(f["errors"] > 0 for f in facts)
    return dict(rejected=rejected, waitMs=percentiles(f["waitMs"] for f in facts))


def main():
    if not __debug__ or not re.fullmatch("eg06[a-z0-9]+", os.environ.get("COMPOSE_PROJECT_NAME", "")):
        sys.exit("Use a fresh dedicated eg06 project, with assertions enabled")
    if set(compose("ps", "--services", "--status", "running").split()) != {
            "server", "mysql", "worker", "rabbit", "engine", "web"}:
        sys.exit("Expected exactly the six healthy starter services")
    if not compose("port", "server", "8080") == "127.0.0.1:" + os.getenv("JAVA_PORT", "8080"):
        sys.exit("Incorrect project port")
    emit(host=subprocess.check_output(["docker", "info", "--format",
         "{{.ServerVersion}} cpu={{.NCPU}} ram={{.MemTotal}}"], text=True).strip())
    project = "/projects/" + api("/projects", dict(code="b"+uuid.uuid4().hex, name="Probe",
                                                   adapterKey="probe"))["id"]
    versions = [api(project+"/versions", dict(label=role, targetRef="fixture",
                    configSnapshot={"commit":"probe-v1"}))["id"] for role in ["a", "b"]]
    suites = {}
    for group in ["delay", "off", "on", "outage"]:
        case = dict(caseKey=group, severity="CRITICAL", fixtureRef="probe-v1", replayPolicy="NEVER",
                    input={"delayMs":200}, expected={"completed":True})
        suites[group] = api(project+"/suites", dict(suiteKey=group, revision=1, rulesVersion="r1",
                                                   cases=[case]))["id"]

    def trial(group, index, count, size):
        outage = group == "outage"
        extra = {}
        if outage:
            compose("pause", "redis")
        try:
            task = api(project+"/tasks", dict(baselineId=versions[0], candidateId=versions[1],
                       suiteVersionId=suites[group], repetitions=size//2))
            path = "/tasks/"+task["taskId"]
            if outage:
                for _ in range(50):
                    if api(path)["running"] >= 4:
                        break
                    time.sleep(.1)
                time.sleep(2)
                assert api(path)["completed"] == 0
        finally:
            if outage:
                resume = time.monotonic()
                compose("unpause", "redis")
        with ThreadPoolExecutor(1) as pool:
            sample = pool.submit(resources, ids) if group == "delay" and index else None
            for _ in range(600):
                state = api(path)
                if outage and state["completed"] and not extra:
                    extra["firstObservedAfterResumeMs"] = round((time.monotonic()-resume)*1000)
                if state["completed"] == size:
                    break
                time.sleep(.15)
            assert state["completed"] == size and not state["missing"], state
            rows = observe(state)
            if sample:
                extra["stats"] = sample.result()
                assert set(extra["stats"]) == set(NAMES[:count])
        assert {r[1] for r in rows} == set(NAMES[:count])
        if group == "delay":
            assert state["passed"] == size
        else:
            extra.update(verify_quota(rows, group))
        emit(task=task["taskId"], group=group, workers=count, trial=index, rows=rows,
             **summarize(rows), **extra)

    compose("stop", "worker")
    try:
        compose("up", "-d", "redis", "upstream")
        for count in (1, 2, 4):
            compose("up", "-d", *NAMES[:count])
            ids = {compose("ps", "-q", name)[:12]:name for name in NAMES[:count]}
            for _ in range(30):
                output = compose("exec", "-T", "rabbit", "rabbitmqctl", "list_queues", "name", "consumers")
                if any(line.split() == ["evalgate.execution.v1", str(count)] for line in output.splitlines()):
                    break
                time.sleep(1)
            else:
                raise RuntimeError("missing consumers")
            trial("delay", 0, count, 16)
            for index in range(1, 4):
                trial("delay", index, count, 64)
        for group in ("off", "on", "outage"):
            trial(group, 1, 4, 32)
    finally:
        compose("stop", *NAMES, "upstream", "redis")
        compose("start", "worker")


if __name__ == "__main__":
    main()
