"""Session 16. Run only on an isolated http.yaml stack, with Chrome available."""
from collections import Counter
import json
from pathlib import Path
import subprocess

from verify_http import checked, mysql


def reconcile(events):
    runs = [e for e in events if "task" in e]
    assert len(runs) == 4 and runs[0] == runs[-1]
    assert [r["suite"]["revision"] for r in runs] == [1, 2, 1, 1]
    project = int(events[-1]["project"])
    wanted = {r["task"]["taskId"]: r for r in runs}
    assert len(wanted) == 3
    rows = mysql(f"""
        SELECT t.id,t.trace_id,t.total,t.verdict,s.id,s.dataset_hash,s.revision,
               e.role,e.isolation_id,a.id,r.outcome,c.case_key,c.severity,c.expected_json
        FROM eval_task t JOIN suite_version s ON s.id=t.suite_version_id AND s.project_id=t.project_id
        JOIN execution e ON e.task_id=t.id
        JOIN case_item c ON c.id=e.case_item_id AND c.suite_version_id=s.id
        JOIN attempt a ON a.id=e.final_attempt_id AND a.execution_id=e.id
        JOIN attempt_result r ON r.attempt_id=a.id AND r.outcome=e.state
        WHERE t.project_id={project} AND c.replay_policy='NEVER' ORDER BY e.id
    """).decode().splitlines()
    traces = {r["task"]["traceId"] for r in runs}
    receipts = {}
    for line in checked("logs", "--no-log-prefix", "eg-primary").splitlines():
        item = json.loads(line)
        if item["traceId"] in traces:
            assert item["receipt"] not in receipts
            receipts[item["receipt"]] = item
    assert len(receipts) == len(rows) == 602
    groups = Counter()
    units = set()
    for row in rows:
        task, trace, total, verdict, suite, digest, rev, role, receipt, attempt, outcome, key, level, expected = row.split("\t")
        summary, version = wanted[task]["task"], wanted[task]["suite"]
        assert (trace, int(total), verdict) == (summary["traceId"], summary["total"], summary["verdict"])
        assert (suite, digest, int(rev)) == (version["id"], version["datasetHash"], version["revision"])
        received = receipts.pop(receipt)
        assert (received["traceId"], received["attemptId"]) == (trace, attempt)
        assert received["deployment"] == {"BASELINE": "stable", "CANDIDATE": "correct"}[role]
        n = int(key.split("-")[1])
        changed = rev == "2" and n == 1
        assert json.loads(expected) == {"exact": True, "m": 99 if changed else n}
        assert level == ("CRITICAL" if (n <= 99 and (n-1) % 5 == 0) or (rev == "2" and n == 2) else "NORMAL")
        assert outcome == ("BUSINESS_FAIL" if changed else "PASS")
        groups[task, role] += 1
        units.add((task, role, key))
    assert not receipts and len(units) == 602
    for task, run in wanted.items():
        for role in ["BASELINE", "CANDIDATE"]:
            assert groups[task, role] == run["pairCount"]
    assert b"private-marker" not in checked("logs", "--no-log-prefix", "server", "web")
    return dict(project=project, mysqlFinalResults=len(rows), matchedReceipts=len(units),
                counts=[dict(task=task, role=role, count=count) for (task, role), count in groups.items()])


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable assertions")
    script = Path(__file__).resolve().parents[1] / "web" / "dataset-demo.mjs"
    output = subprocess.check_output(["node", str(script)]).decode("utf8")
    events = [json.loads(line) for line in output.splitlines()]
    for event in [*events, reconcile(events)]:
        print(json.dumps(event, ensure_ascii=False))
