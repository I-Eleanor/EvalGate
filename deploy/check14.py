"""Offline checks for the session 14 exports. No Docker or network access."""
from collections import Counter
import json
from pathlib import Path

from check_apps import verify as verify_apps

BASE = Path(__file__).resolve().parents[1] / "docs/evidence"


def lines(name):
    return [json.loads(line) for line in (BASE / name).read_bytes().splitlines()]


def check_runs():
    reports = {}
    for r in lines("14/reports.jsonl"):
        t = r["task"]
        key = r["stack"], t["taskId"]
        assert key not in reports and t["total"] == t["completed"] == 2
        pair, = r["pairs"]["items"]
        assert t["gatePolicy"] == "gate-v2" and t["missing"] == 0
        states = Counter([pair["baselineState"], pair["candidateState"]])
        assert (states["PASS"], states["BUSINESS_FAIL"], states["EXECUTION_ERROR"]) == (
            t["passed"], t["businessFailed"], t["executionErrors"])
        reports[key] = t, pair
    for name, expected in {
        "default": "PASS BLOCK REVIEW BLOCK REVIEW BLOCK BLOCK BLOCK",
        "http": "PASS BLOCK REVIEW REVIEW REVIEW REVIEW REVIEW REVIEW",
        "apps": "BLOCK BLOCK REVIEW REVIEW REVIEW REVIEW REVIEW REVIEW BLOCK PASS PASS REVIEW REVIEW",
    }.items():
        assert sum(k[0] == name for k in reports) == len(expected.split())
        for i, verdict in enumerate(expected.split(), 1):
            assert reports[name, str(i)][0]["verdict"] == verdict
    assert len(reports) == 29
    apps = lines("14/apps.jsonl")
    verify_apps(apps)
    http = lines("14/http.jsonl")
    assert len(http) == 24
    assert [row["taskId"] for row in http[:8]] == list(map(str, range(1, 9)))
    for row in http[:8]:
        assert row["traceId"] == reports["http", row["taskId"]][0]["traceId"]
    for old, now in zip(lines("09-http.jsonl"), http[8:], strict=True):
        for field in ("role", "fingerprint", "outcome", "error", "assertions", "replay"):
            assert old[field] == now[field]
        for field in ("service", "deployment"):
            assert old["received"][field] == now["received"][field]
    for name, records in [("http", http[8:]), ("apps", apps)]:
        for field in ("receipt", "attemptId"):
            assert len({r["received"][field] for r in records}) == len(records)
        for field in ("message", "execution"):
            assert len({r[field] for r in records}) == len(records)
        for r in records:
            t, pair = reports[name, r["task" if name == "http" else "taskId"]]
            role = r["role"].lower()
            assert r["replay"] == 200 and t["traceId"] == r["received"]["traceId"]
            assert pair[role+"ExecutionId"] == r["execution"] and pair[role+"State"] == r["outcome"]
            assert pair["gate"][role+"AttemptId"] == r["received"]["attemptId"]
    print("29 reports, 16 HTTP and 26 app receipts matched")


def check_gate():
    # Task and attempt numbers belong to individual databases.
    matrix = lines("14/gate.jsonl")
    assert len(matrix) == 10
    for old, now in zip(lines("12-gate.jsonl"), matrix, strict=True):
        for k in ("status", "gatePolicy", "gateScope", "verdict", "reasons", "total", "completed",
                  "passed", "businessFailed", "executionErrors", "missing"):
            assert old["task"][k] == now["task"][k]
        for a, b in zip(old["pairs"]["items"], now["pairs"]["items"], strict=True):
            for k in ("caseKey", "repeatNo", "severity", "baselineState", "candidateState"):
                assert a[k] == b[k]
            for k in ("change", "regressed", "recovered", "persistent", "reasons",
                      "baselineError", "candidateError"):
                assert a["gate"][k] == b["gate"][k]
    assert sum(r["task"]["total"] for r in matrix) == 30
    print("10 gate reports match the session 12 matrix")


def check_delivery():
    upgrade = json.loads((BASE/"14/upgrade.json").read_bytes())
    assert len(upgrade["paths"]) == 13
    assert [s["flyway"][-1] for s in upgrade["checks"]] == [[v, "1"] for v in "2332"]
    assert len({s["normalizedSha256"] for s in upgrade["checks"]}) == 1
    assert len(upgrade["legacy"]) == 2
    assert all(r["task"]["verdict"] is None and r["task"]["gatePolicy"] == "v1"
               for r in upgrade["legacy"])
    assert [t["verdict"] for t in upgrade["new"]] == ["BLOCK", "REVIEW"]
    pages = json.loads((BASE/"14/pages.json").read_bytes())
    assert pages["pageSizes"] == [100, 20] and pages["passed"] == 240
    stacks = lines("14/stacks.jsonl")
    assert len(stacks) == 6
    expected = {"default": (8, 16, 0), "http": (9, 256, 0), "apps": (13, 26, 0),
                "gate": (10, 30, 2), "upgrade": (4, 8, 0), "restore": (2, 4, 0)}
    assert {s["stack"] for s in stacks} == expected.keys()
    for s in stacks:
        c = s["counts"]
        assert (c["tasks"], c["executions"], c["missing"]) == expected[s["stack"]]
        assert c["distinctFinal"] + c["missing"] == c["executions"]
        assert s["remaining"] == s["hits"] == 0
        if s["stack"] != "restore":
            state = s["beforeDown"]
            assert state["active"] == state["journal"]["worker"] == []
            assert state["queues"]["work"] == dict(consumers=1, ready=0, unacked=0)
            assert state["queues"]["dead"]["ready"] == int(s["stack"] == "default")
    print("upgrade, pagination and six cleanup summaries checked")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable assertions")
    check_runs()
    check_gate()
    check_delivery()
