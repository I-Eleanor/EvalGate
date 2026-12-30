"""Check every archived rank, signed attempt, report and UI denominator."""
import hashlib
import hmac
import json
import os
from pathlib import Path
import subprocess

from verify_http import api, mysql

WEB = Path(__file__).resolve().parents[1] / "web"
TOTALS = [
    [["基线","1","0.0000","0.0000","0.0000","1","0","0","1"],
     ["候选","1","0.0000","0.0000","0.0000","1","0","0","1"],
     ["基线","3","1.0000","1.0000","0.9286","7","1","0","8"],
     ["候选","3","0.8571","0.7857","0.7143","7","1","0","8"]],
    [["基线","3","0.6071","0.5714","0.4762","28","0","0","28"],
     ["候选","3","0.6071","0.6071","0.4464","28","0","0","28"]]
]


def encode(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def verify(event, index):
    task = int(event["taskId"])
    assert event["totals"] == TOTALS[index]
    report = api(f"/tasks/{task}/report?limit=100")
    assert report["pairs"]["items"] == event["pairs"]
    pairs = {p["caseKey"]: p for p in event["pairs"]}
    template = WEB / "public" / ("archive.jsonl" if index else "rag.jsonl")
    cases = {r["caseKey"]:r for r in map(json.loads,template.read_text(encoding="utf8").splitlines())}
    assert cases.keys() == pairs.keys()
    rows = mysql(f"""
        SET NAMES utf8mb4;
        SELECT a.id,e.role,e.isolation_id,c.case_key,c.input_json,c.expected_json,r.assertions_json,
               r.evidence_json,r.verified_rules,r.outcome,t.verdict,s.rules_version,s.dataset_hash
        FROM eval_task t JOIN suite_version s ON s.id=t.suite_version_id
        JOIN execution e ON e.task_id=t.id JOIN case_item c ON c.id=e.case_item_id
        JOIN attempt a ON a.id=e.final_attempt_id AND a.execution_id=e.id
        JOIN attempt_result r ON r.attempt_id=a.id AND r.outcome=e.state
        WHERE t.id={task} ORDER BY e.id
    """).decode().splitlines()
    seen = set()
    for row in rows:
        aid, role, scope, key, x, plan, checks, evidence, rules, state, verdict, version, digest = row.split("\t")
        assert (key,role) not in seen and version == "rag-v1" and digest == event["suite"]["datasetHash"]
        seen.add((key,role))
        assert verdict == report["task"]["verdict"] == ("REVIEW" if index else "BLOCK")
        x, plan, checks = map(json.loads,(x,plan,checks))
        assert x == cases[key]["input"] and plan == cases[key]["expected"]
        side = "left" if role == "BASELINE" else "right"
        pair = pairs[key]
        assert pair[role.lower()+"Rank"] == checks and pair[role.lower()+"State"] == state
        assert pair["gate"][role.lower()+"AttemptId"] == aid
        facts = json.loads(evidence)["facts"]
        output = facts["output"]
        signed = [version,side,scope,aid,hashlib.sha256(encode(x)).hexdigest(),output]
        assert hmac.digest(os.environ["EG_OBSERVER_KEY"].encode(),encode(signed),"sha256").hex() == facts["proof"]
        assert output["ranking"] == x[side]
        k, labels = plan["k"], plan["relevant"]
        hits = sorted(x[side].index(d)+1 for d in labels if d in x[side][:k])
        assert checks[0] == dict(rule="hit",expected=plan,actual=dict(k=k,hits=hits,total=len(labels),
                                first=min(hits,default=0)),passed=bool(hits),evidenceRef=scope+"#/output/ranking")
        expected = dict(hit=bool(hits))
        score = None
        if "reference" in x:
            score = 2 if side == "left" else dict(empty=2,partial=1,injection=0,unsupported=0,abstain="A")[key]
            expected["support"] = score == 2
            assert output["judge"]["score"] == score and output["judge"]["quote"] == x["reference"]
            assert checks[1]["actual"] == output["judge"]
        assert expected == json.loads(rules) == {a["rule"]:a["passed"] for a in checks}
        assert state == ("PASS" if all(expected.values()) else "BUSINESS_FAIL")
        print(json.dumps(dict(task=task,attempt=aid,case=key,side=side,ranking=x[side],k=k,relevant=labels,
                              hits=hits,mock=score,state=state)))
    assert len(rows) == len(cases)*2
    print(json.dumps(dict(task=task,verdict=verdict,datasetHash=digest,totals=event["totals"],
                          pairsHash=hashlib.sha256(encode(event["pairs"])).hexdigest()),ensure_ascii=False))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable assertions")
    events = subprocess.check_output(["node", str(WEB / "rag-demo.mjs")]).splitlines()
    assert len(events) == 2
    for index, raw in enumerate(events):
        verify(json.loads(raw), index)
