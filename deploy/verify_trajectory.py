"""Compare all 120 planned decisions with independent expectations, SQL, Chrome and final reports."""
from hashlib import sha256
import hmac
import json
import os
from pathlib import Path
import subprocess

from verify_http import checked, mysql


RULES = ("selection", "arguments", "dependencies", "redundancy", "recovery", "effects")
FAULTS = {
    "normal": {}, "alternate": {}, "recovered": {},
    "wrongTool": {"selection": [1], "dependencies": [3]},
    "wrongArgs": {"arguments": [3], "effects": [3]},
    "early": {"dependencies": [2]},
    "redundant": {"redundancy": [2]},
    "duplicate": {"redundancy": [4], "effects": [3, 4]},
    "failed": {"recovery": [3], "effects": [3]},
    "fabricated": {"effects": [3]},
}


def encode(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def verify(event):
    task = int(event["taskId"])
    attempts = {a["attemptId"]: a for a in event["attempts"]}
    assert len(attempts) == 20
    receipts = {}
    for line in checked("logs", "--no-log-prefix", "eg-observer").splitlines():
        record = json.loads(line)
        if record["attempt"] in attempts:
            assert record["attempt"] not in receipts
            receipts[record["attempt"]] = record
    ledger = json.loads(checked("exec", "-T", "eg-observer", "python", "-c", """
import sqlite3, json
db = sqlite3.connect("file:/ledger/reservations.db?mode=ro", uri=True)
print(json.dumps({s: [db.execute("SELECT tool,item,status FROM calls WHERE scope=? ORDER BY n",(s,)).fetchall(),
                      db.execute("SELECT step,item FROM reservations WHERE scope=? ORDER BY rowid",(s,)).fetchall()]
                  for s, in db.execute("SELECT scope FROM runs WHERE sealed=1")}))
"""))
    rows = mysql(f"""
        SET NAMES utf8mb4;
        SELECT a.id,e.role,e.isolation_id,c.case_key,c.input_json,c.expected_json,r.assertions_json,r.evidence_json,
               r.verified_rules,r.outcome,t.verdict,s.rules_version,s.dataset_hash
        FROM eval_task t JOIN suite_version s ON s.id=t.suite_version_id
        JOIN execution e ON e.task_id=t.id JOIN case_item c ON c.id=e.case_item_id
        JOIN attempt a ON a.id=e.final_attempt_id AND a.execution_id=e.id
        JOIN attempt_result r ON r.attempt_id=a.id AND r.outcome=e.state
        WHERE t.id={task} ORDER BY e.id
    """).decode().splitlines()
    assert len(rows) == 20
    seen = set()
    for line in rows:
        aid, role, scope, case, inputs, expected, assertions, evidence, rules, outcome, verdict, version, digest = line.split("\t")
        a = attempts.pop(aid)
        scenario = case if role == "CANDIDATE" else "normal"
        assert receipts.pop(aid) == dict(receipt=scope, attempt=aid, scenario=scenario, claimed=True)
        calls, writes = ledger.pop(scope)
        assert (case, role) not in seen
        seen.add((case, role))
        assert digest == event["suite"]["datasetHash"] and version == "trajectory-v1" and verdict == "BLOCK"
        assert json.loads(expected) == a["expected"] and json.loads(assertions) == a["assertions"]
        assert json.loads(evidence) == a["evidence"] and a["outcome"] == outcome
        if scenario == "missing":
            assert rules == "NULL" and outcome == "EXECUTION_ERROR" and not a["assertions"] and not a["evidence"]
            assert writes == [[3,42]] and a["errorCode"] == "INSUFFICIENT_EVIDENCE"
        else:
            faults = FAULTS[scenario]
            assert outcome == ("BUSINESS_FAIL" if faults else "PASS")
            assert json.loads(rules) == {k: k not in faults for k in RULES}
            facts = a["evidence"]["facts"]
            output = facts["output"]
            assert facts["receipt"] == scope
            assert output["steps"] == [dict(tool=t, args=dict(item=i), status=s) for t,i,s in calls]
            assert output["writes"] == [dict(step=n, values=dict(item=i)) for n,i in writes]
            tools = [c[0] for c in calls]
            if scenario == "normal":
                assert tools == ["lookup","approve","book"]
            if scenario == "alternate":
                assert tools == ["approve","cache","book"]
            if scenario == "recovered":
                assert calls[2:] == [["book",42,"ERROR"],["book",42,"OK"]] and writes == [[4,42]]
            if scenario == "fabricated":
                assert calls[-1] == ["book",42,"OK"] and not writes
            if scenario == "failed":
                assert calls[-1][2] == "ERROR" and not writes
            if scenario == "duplicate":
                assert writes == [[3,42],[4,42]]
            if scenario == "wrongArgs":
                assert writes == [[3,43]]
            signed = [version, facts["deployment"], scope, aid, sha256(encode(json.loads(inputs))).hexdigest(), output]
            assert facts["proof"] == hmac.digest(os.environ["EG_OBSERVER_KEY"].encode(), encode(signed), "sha256").hex()
            for check in a["assertions"]:
                rule = check["rule"]
                steps = faults.get(rule, [])
                assert check["actual"]["steps"] == steps and check["passed"] == (rule not in faults)
                if rule == "selection":
                    assert check["actual"]["missing"] == (["stock"] if scenario == "wrongTool" else [])
                if rule == "effects":
                    assert check["actual"]["count"] == len(writes)
                ref = "writes" if rule == "effects" else "steps" + ("/"+str(steps[0]-1) if steps else "")
                assert check["evidenceRef"] == scope + "#/output/" + ref
        print(json.dumps(dict(task=task, attempt=aid, case=case, role=role, outcome=outcome, claimed=True,
                              calls=calls, ledger=writes, verified=None if rules=="NULL" else json.loads(rules),
                              issues=None if scenario=="missing" else FAULTS[scenario], datasetHash=digest)))
    assert not attempts and not receipts
    assert seen == {(case, role) for case in (set(FAULTS)-{"normal"}) | {"missing"}
                    for role in ("BASELINE","CANDIDATE")}
    assert event["totals"] == {k:["通过 10 / 已核验 10 / 计划 10 · 缺证 0",
                                  f"通过 {n} / 已核验 9 / 计划 10 · 缺证 1"]
                               for k,n in zip(RULES,[8,8,7,7,8,5])}
    print(json.dumps(dict(task=task, verdict="BLOCK", planned=120, verified=114, missing=6,
                          totals=event["totals"]), ensure_ascii=False))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable assertions")
    script = Path(__file__).resolve().parents[1] / "web" / "trajectory-demo.mjs"
    verify(json.loads(subprocess.check_output(["node", str(script)])))
