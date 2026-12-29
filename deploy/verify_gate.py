"""Run ONLY in an isolated compose.yaml + http.yaml lab. Stops worker and restarts Java."""
from contextlib import redirect_stdout
import json
import sys
import os
import subprocess
import time
import uuid
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from queue_smoke import BASE, api
from smoke import check
from verify_http import lab, mysql, replay_result


def catalog(adapter, refs):
    path = "/projects/" + api("/projects", dict(code="gate-" + uuid.uuid4().hex,
                                               name="Gate", adapterKey=adapter))["id"]
    options = api("/projects/targets")
    versions = {}
    for ref in refs:
        target = ref if adapter == "http-v1" else "fixture"
        config = options[ref] if target == ref else {"commit": "fixture-v1"}
        versions[ref] = api(path + "/versions", dict(label=ref, targetRef=target, configSnapshot=config))["id"]
    return path, versions


def case(key, cm=100, expected=1, severity="CRITICAL", **extra):
    return dict(caseKey=key, input=dict(cm=cm, **extra), expected=dict(m=expected),
                fixtureRef="none", severity=severity, replayPolicy="NEVER")


def submit(project, name, cases, base="stable", candidate="wrong", repeats=1):
    path, versions = project
    rules = "r1" if cases[0]["fixtureRef"] == "map-v1" else "equals-v1"
    suite = api(path+"/suites", dict(suiteKey=name, revision=1, rulesVersion=rules, cases=cases))
    task = api(path+"/tasks", dict(baselineId=versions[base], candidateId=versions[candidate],
                                  suiteVersionId=suite["id"], repetitions=repeats))
    assert task["verdict"] is task["reasons"] is None
    return task["taskId"]


def wait_report(task):
    path = "/tasks/" + task
    for _ in range(90):
        state = api(path)
        if state["status"] in ("FINISHED", "TIMED_OUT"):
            report = api(path+"/report")
            assert state == report["task"]
            return report
        assert state["verdict"] is state["reasons"] is None
        time.sleep(1)
    raise AssertionError(task)


def internal(path, body, method="POST"):
    req = Request(BASE.replace("/api/v1", "/internal/v1") + path, json.dumps(body).encode(),
                  {"Content-Type": "application/json", "X-Worker-Id": "gate-test",
                   "Authorization": "Bearer " + os.environ["WORKER_TOKEN"]}, method=method)
    with urlopen(req, timeout=10) as response:
        return json.load(response)


def missing(project):
    subprocess.run(lab + ["stop", "worker"], check=True)
    try:
        task = submit(project, "missing", [case("pending")])
        path = "/tasks/"+task
        unit = api(path+"/executions")["items"][0]["executionId"]
        message = mysql(f"SELECT id FROM outbox_event WHERE execution_id={int(unit)}").decode().strip()
        claim = internal("/executions/"+unit+"/claims", dict(messageId=message, generation=1,
                         claimId=str(uuid.uuid4()), workerId="gate-test"))
        assert claim["status"] == "CLAIMED" and api(path)["status"] == "RUNNING"
        try:
            api(path+"/report")
            raise AssertionError("premature report")
        except HTTPError as err:
            assert err.code == 409
        subprocess.run(["node", "web/gate-demo.mjs", "running", task], check=True)
        # Advance only this test task's deadline, no result or verdict writes.
        mysql(f"UPDATE eval_task SET deadline_at=UTC_TIMESTAMP(3) WHERE id={int(task)}")
        saved = wait_report(task)
        assert saved["task"]["missing"] == 2 and saved["task"]["status"] == "TIMED_OUT"
        try:
            internal("/attempts/"+claim["attemptId"]+"/result", dict(executionId=unit, outcome="EXECUTION_ERROR",
                     errorCode="TIMEOUT", assertions=[], evidence={}, durationMs=1, usage=None), "PUT")
            raise AssertionError("accepted late result")
        except HTTPError as err:
            assert err.code == 409 and json.load(err)["code"] == "STALE_ATTEMPT"
        assert api(path+"/report") == saved
        return task
    finally:
        subprocess.run(lab + ["start", "worker"], check=True)


def verify():
    http = catalog("http-v1", ["stable", "correct", "wrong", "other", "drift", "lost"])
    trip = catalog("tourism", ["short", "alias"])
    matrix = {}

    def expect(task, verdict, reasons, *changes):
        matrix[task] = verdict, reasons.split(), list(changes)

    reg = case("length")
    normal = case("extra", severity="NORMAL")
    expect(submit(http, "mixed", [reg, case("delayed", delay=True)]),
           "BLOCK", "NEW_CRITICAL_FAILURE TIMEOUT", "REGRESSED", "INCOMPARABLE")
    expect(submit(http, "retained", [case("still", expected=42)]),
           "REVIEW", "PERSISTING_CRITICAL_FAILURE", "UNCHANGED")
    expect(submit(http, "normal", [case("zero", 1, 0), normal], repeats=2),
           "PASS", "CRITICAL_PASSED", "UNCHANGED", "UNCHANGED", "REGRESSED", "REGRESSED")
    expect(submit(http, "uncovered", [normal], repeats=2),
           "REVIEW", "NO_CRITICAL_COVERAGE", "REGRESSED", "REGRESSED")
    expect(submit(http, "fixed", [reg], "wrong", "stable"), "PASS", "CRITICAL_PASSED", "IMPROVED")
    expect(submit(http, "environment", [reg], "wrong", "other"),
           "REVIEW", "ENVIRONMENT_MISMATCH", "INCOMPARABLE")
    expect(submit(http, "evidence", [reg], candidate="drift"),
           "REVIEW", "INSUFFICIENT_EVIDENCE", "INCOMPARABLE")
    expect(submit(http, "transport", [reg], candidate="lost"),
           "REVIEW", "EXECUTION_ERROR", "INCOMPARABLE")
    scenario = dict(caseKey="two-days", severity="CRITICAL", fixtureRef="map-v1", replayPolicy="SAFE",
                    input={"days": 2, "candidates": ["poi-1", "poi-2", "poi-3"]},
                    expected={"days": 2, "duplicates": []})
    swapped = submit(trip, "changed", [scenario], "short", "alias")
    expect(swapped, "BLOCK", "NEW_CRITICAL_FAILURE", "REGRESSED")
    saved = {task: wait_report(task) for task in matrix}
    rule = saved[swapped]["pairs"]["items"][0]["gate"]
    assert rule["regressed"] == ["cross_day_duplicates"] and rule["recovered"] == ["day_count"]
    task = missing(http)
    expect(task, "REVIEW", "MISSING", "INCOMPARABLE")
    saved[task] = wait_report(task)
    for task, (verdict, reasons, changes) in matrix.items():
        report = saved[task]
        summary, pairs = report["task"], report["pairs"]["items"]
        assert (summary["verdict"], summary["reasons"]) == (verdict, reasons), summary
        assert [p["gate"]["change"] for p in pairs] == changes
        assert len({(p["caseKey"], p["repeatNo"]) for p in pairs}) == len(pairs) == summary["total"]//2
        for pair in pairs:
            for side in ("baseline", "candidate"):
                execution = pair[side+"ExecutionId"]
                attempt = pair["gate"][side+"AttemptId"]
                if attempt:
                    final = next(a for a in api("/executions/"+execution+"/attempts")["items"]
                                 if a["attemptId"] == attempt)
                    assert final["outcome"] == pair[side+"State"]
                    replay_result(final, execution)
    subprocess.run(lab + ["restart", "server"], check=True)
    with redirect_stdout(sys.stderr):
        check(os.getenv("JAVA_PORT", "8080"), "/actuator/health")
    ids = ",".join(str(int(t)) for t in saved)
    rows = mysql(f"""SELECT t.id,t.gate_policy,t.gate_scope,t.verdict,t.reasons,b.id,d.id,
        b.final_attempt_id,d.final_attempt_id,b.gate_detail
        FROM eval_task t JOIN execution b ON b.task_id=t.id AND b.role='BASELINE'
        JOIN execution d ON d.task_id=t.id AND d.role='CANDIDATE' AND d.case_item_id=b.case_item_id
          AND d.repeat_no=b.repeat_no WHERE t.id IN ({ids})""")
    db = {row[5]: row for row in (line.split("\t") for line in rows.decode().splitlines())}
    for task, report in saved.items():
        assert api("/tasks/"+task+"/report") == report
        t = report["task"]
        for p in report["pairs"]["items"]:
            row = db.pop(p["baselineExecutionId"])
            assert row[:4] == [task, "gate-v2", t["gateScope"], t["verdict"]]
            assert t["gatePolicy"] == row[1] and json.loads(row[4]) == t["reasons"]
            assert row[6:9] == [p["candidateExecutionId"], p["gate"]["baselineAttemptId"] or "NULL",
                                p["gate"]["candidateAttemptId"] or "NULL"]
            assert json.loads(row[9]) == p["gate"]
    assert not db
    subprocess.run(["node", "web/gate-demo.mjs", "saved", *saved], check=True)
    for report in saved.values():
        print(json.dumps(report, separators=(",", ":")))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable assertions")
    verify()
