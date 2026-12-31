"""Read-only study archive through Chrome, signed Worker results and gate-v2."""
import hashlib
import hmac
import json
import os
from pathlib import Path
import subprocess

from observer import encode, study_output
from verify_http import api, mysql

ROOT = Path(__file__).resolve().parents[1]


def verify():
    event = json.loads(subprocess.check_output(["node", str(ROOT / "web/study-demo.mjs")]))
    task = int(event["taskId"])
    live = os.getenv("EG_STUDY_IMPORT")
    scale = live or os.getenv("EG_STUDY_SCALE")
    path = Path(scale).with_suffix(".json") if scale else ROOT/"deploy/study-demo.json"
    decision = "REVIEW" if scale else "BLOCK"
    source = "simulation"
    if live:
        path = Path(os.environ["EG_STUDY_FILE"])
        source = "archive"
        archive = json.loads(path.read_bytes())
        dataset = {row["caseKey"]:row for row in map(json.loads, Path(live).read_text(encoding="utf8").splitlines())}
        assert len(dataset) == 140 and dataset.keys() == archive.keys()
        for index, side in enumerate(("study-a","study-b")):
            measures = [pair[side]["measurement"] for pair in archive.values()]
            assert all(x["source"] == source for x in measures)
            assert event["totals"][index][5:] == [
                str(sorted(x["ms"] for x in measures)[132]), str(sum(x["input"] for x in measures)),
                str(sum(x["output"] for x in measures)), f'{sum(x["microCny"] for x in measures)/1e6:.6f}']
        changes = {}
        for k, row in dataset.items():
            failures = [{f for f, rule in row["expected"].items() if archive[k][s][f] != rule["value"]}
                        for s in ("study-a", "study-b")]
            base, candidate = failures
            changes[k] = "REGRESSED" if candidate-base else "IMPROVED" if base-candidate else "UNCHANGED"
        decision = "BLOCK" if "REGRESSED" in changes.values() else "REVIEW"
    report = api(f"/tasks/{task}/report?limit=50")
    page = report["pairs"]
    while page["nextCursor"]:
        page = api(f"/tasks/{task}/report?limit=50&cursor=" + page["nextCursor"])["pairs"]
        report["pairs"]["items"].extend(page["items"])
    assert report["pairs"]["items"] == event["pairs"] and report["task"]["verdict"] == decision
    pairs = {p["caseKey"]: p for p in event["pairs"]}
    assert len(pairs) == (140 if scale else 5)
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
    for line in rows:
        aid, role, scope, k, raw, expected, checks, evidence, rules, state, verdict, protocol, digest = line.split("\t")
        assert (k, role) not in seen and verdict == decision and protocol == "metrics-v2"
        seen.add((k, role))
        assert digest == event["suite"]["datasetHash"]
        deployment = "study-a" if role == "BASELINE" else "study-b"
        x, plan, facts = json.loads(raw), json.loads(expected), json.loads(evidence)["facts"]
        output = study_output(x, deployment, path)
        assert output == facts["output"] and pairs[k][role.lower()+"Study"] == output["measurement"]
        body = [protocol, deployment, scope, aid, hashlib.sha256(encode(x)).hexdigest(), output]
        assert facts["proof"] == hmac.digest(os.environ["EG_OBSERVER_KEY"].encode(), encode(body), "sha256").hex()
        wanted = {f: output[f] == rule["value"] for f,rule in plan.items()}
        assert json.loads(rules) == wanted == {c["rule"]: c["passed"] for c in json.loads(checks)}
        assert state == pairs[k][role.lower()+"State"] == ("PASS" if all(wanted.values()) else "BUSINESS_FAIL")
        assert pairs[k]["gate"][role.lower()+"AttemptId"] == aid
        if live:
            assert x == dataset[k]["input"] and plan == dataset[k]["expected"]
            assert pairs[k]["gate"]["change"] == changes[k]
        else:
            assert pairs[k]["gate"]["change"] == {"S":"IMPROVED","R":"REGRESSED","T":"UNCHANGED","D":"UNCHANGED"}[k[0]]
    assert len(seen) == len(pairs)*2
    print(json.dumps(dict(task=task, source=source, totals=event["totals"], verified=len(seen),
                          verdict=decision, datasetHash=event["suite"]["datasetHash"],
                          pairsHash=hashlib.sha256(encode(event["pairs"])).hexdigest()), ensure_ascii=False))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable assertions")
    verify()
