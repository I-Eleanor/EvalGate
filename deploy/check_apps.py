"""Check a redacted lab export, without running either application."""
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "targets"))
from online import GROUPS, MAP
from run import REPOS


def check(item):
    audit, ref, group = item["audit"], item["ref"], item["group"]
    assert item["cleaned"] and item["replay"] == 200 and item["badAuthAndDuplicate"] == [403, 409]
    assert item["received"]["deployment"] == item["commit"][:7] + "-" + ref
    failed = {a["rule"] for a in item["assertions"] if not a["passed"]}
    error = item["error"]
    assert item["outcome"] == ("EXECUTION_ERROR" if error else "BUSINESS_FAIL" if failed else "PASS")
    if group in ("lost", "visible"):
        assert item["commit"] == REPOS["zhisaotong"][1]
        assert audit["firstResponse"] == group
        assert audit["originalVisibleTest"] == ("PASS" if group == "visible" else None)
        assert audit["userQuery"] == ("visible" if group == "visible" else "unverified")
        if ref == "no-reader":
            assert error == "INSUFFICIENT_EVIDENCE" and audit["snapshots"] == [[]]
            return
        before, first, last = audit["snapshots"]
        assert not before and len(first) == len(last) == 1
        assert first[0]["ticket_id"] == last[0]["ticket_id"]
        assert first[0]["diagnosis"] == audit["diagnosis"]
        assert (last[0]["diagnosis"] != audit["diagnosis"]) == (ref == "wrong-link")
        assert item["reply"]["output"]["credential_omitted"] is True
        assert not error and failed == ({"stored_diagnosis"} if ref == "wrong-link" else set())
        return
    assert item["commit"] == REPOS["tourism"][1]
    blocked = ref in ("same-name", "same-id")
    assert audit["originalDuplicate"] == (None if ref == "timeout" else blocked)
    assert audit["controlFallback"] == bool(audit["fallback"]) == (blocked or ref == "timeout")
    assert audit["graphCounts"] == audit["liveCounts"]
    assert len(audit["final"]) == 2 and all(audit["final"])
    if blocked:
        assert audit["liveCounts"] == [2, 1] and audit["draft"] != audit["final"]
    days = []
    for day in audit["final"]:
        entities = set()
        for stop in day:
            matches = [key for key, names in MAP.items() if stop["name"] in names
                       and stop.get("id", key) == key]
            if len(matches) != 1:
                assert error == "INSUFFICIENT_EVIDENCE"
                assert ref == "ambiguous" or group == "original" and ref in ("trip", "alias")
                return
            entities.add(matches[0])
        days.append(entities)
    duplicates = days[0] & days[1]
    assert audit["timeout"] == (ref == "timeout")
    if ref == "timeout":
        assert error == "TIMEOUT" and audit["draft"] is None
        return
    assert not error and duplicates == ({"poi-1"} if ref == "alias" else set())
    assert failed == ({"poi1_days1_2", "duplicateCount"} if duplicates else set())


def verify(items):
    expected = Counter()
    for name, base, cases, inputs, rules in GROUPS:
        for candidate in cases:
            expected[name, base] += 1
            expected[name, candidate] += 1
        for item in (i for i in items if i["group"] == name):
            check(item)
            assert item["received"]["input"] == inputs
            assertions = item["assertions"]
            assert {a["rule"]: a["expected"] for a in assertions} == ({} if item["error"] else rules)
            for a in assertions:
                assert a["passed"] == (json.dumps(a["actual"]) == json.dumps(a["expected"]))
    assert Counter((i["group"], i["ref"]) for i in items) == expected
    for key in ("execution", "message"):
        assert len({i[key] for i in items}) == len(items)
    for key in ("receipt", "attemptId"):
        assert len({i["received"][key] for i in items}) == len(items)
    tasks = {i["taskId"] for i in items}
    assert len(tasks) == len({i["received"]["traceId"] for i in items}) == len(items)//2
    for task in tasks:
        pair = [i for i in items if i["taskId"] == task]
        assert len(pair) == 2 and {i["role"] for i in pair} == {"BASELINE", "CANDIDATE"}
        assert pair[0]["received"]["traceId"] == pair[1]["received"]["traceId"]
        counts = Counter(i["outcome"] for i in pair)
        assert all(i["pageCounts"] == [str(counts[k]) for k in ("PASS", "BUSINESS_FAIL",
                                                                 "EXECUTION_ERROR", "MISSING")] for i in pair)
    print(len(tasks), Counter(i["outcome"] for i in items))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable assertions")
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]/"docs/evidence/10-apps.jsonl"
    verify([json.loads(line) for line in path.read_bytes().splitlines()])
