"""Reconcile every rendered check with the persisted final attempts and external receipts."""
import json
from pathlib import Path
import subprocess

from verify_http import checked, mysql


def verify():
    script = Path(__file__).resolve().parents[1] / "web" / "metrics-demo.mjs"
    event = json.loads(subprocess.check_output(["node", str(script)]))
    task = int(event["taskId"])
    attempts = {a["attemptId"]: a for a in event["attempts"]}
    assert len(attempts) == 4
    receipts = {}
    for line in checked("logs", "--no-log-prefix", "eg-primary").splitlines():
        record = json.loads(line)
        if record["attemptId"] in attempts:
            assert record["attemptId"] not in receipts
            receipts[record["attemptId"]] = record
    rows = mysql(f"""
        SET NAMES utf8mb4;
        SELECT a.id,e.role,e.isolation_id,c.case_key,c.expected_json,r.assertions_json,r.evidence_json,
               r.verified_rules,r.outcome,t.verdict,s.rules_version,s.dataset_hash
        FROM eval_task t JOIN suite_version s ON s.id=t.suite_version_id
        JOIN execution e ON e.task_id=t.id JOIN case_item c ON c.id=e.case_item_id
        JOIN attempt a ON a.id=e.final_attempt_id AND a.execution_id=e.id
        JOIN attempt_result r ON r.attempt_id=a.id AND r.outcome=e.state
        WHERE t.id={task} ORDER BY e.id
    """).decode().splitlines()
    assert len(rows) == 4
    for line in rows:
        aid, role, scope, case, expected, assertions, evidence, rules, outcome, verdict, version, digest = line.split("\t")
        a = attempts.pop(aid)
        assert digest == event["suite"]["datasetHash"] and version == "metrics-v2" and verdict == "BLOCK"
        assert json.loads(expected) == a["expected"] and json.loads(assertions) == a["assertions"]
        assert json.loads(evidence) == a["evidence"]
        facts = a["evidence"]["facts"]
        record = receipts.pop(aid)
        assert facts["receipt"] == record["receipt"] == scope and facts["deployment"] == record["deployment"]
        base = role == "BASELINE"
        wanted = dict(distance=base, labelCheck=base, formatCheck=True) if case == "conversion" else dict(formatCheck=False)
        assert json.loads(rules) == wanted == {r["rule"]: r["passed"] for r in a["assertions"]}
        assert a["outcome"] == outcome == ("PASS" if all(wanted.values()) else "BUSINESS_FAIL")
        for r in a["assertions"]:
            field = r["expected"]["field"]
            assert r["evidenceRef"] == scope + "#/output/" + field and r["actual"] == facts["output"][field]
        print(json.dumps(dict(task=task, attempt=aid, case=case, role=role, outcome=outcome,
                              verdict=verdict, verified=wanted, matchedReceipt=True, datasetHash=digest)))
    assert not attempts and not receipts
    missing = int(event["missing"])
    rejected = mysql(f"""
        SELECT COUNT(*) FROM execution e JOIN attempt_result r ON r.attempt_id=e.final_attempt_id
        JOIN attempt a ON a.id=e.final_attempt_id
        WHERE e.task_id={missing} AND e.state='EXECUTION_ERROR' AND a.error_code='INSUFFICIENT_EVIDENCE'
        AND r.verified_rules IS NULL AND JSON_LENGTH(r.assertions_json)=0 AND JSON_LENGTH(r.evidence_json)=0
    """)
    assert int(rejected) == 4
    print(json.dumps(dict(task=missing, unsignedRejected=4, verdict="REVIEW")))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable assertions")
    verify()
