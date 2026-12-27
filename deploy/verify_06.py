"""Recompute the archived experiment summaries without Docker or either upstream."""
import json
from pathlib import Path
from statistics import median

from benchmark import percentiles, summarize, verify_quota

EVIDENCE = Path(__file__).resolve().parents[1] / "docs" / "evidence"


def read(name):
    return [json.loads(line) for line in (EVIDENCE/name).read_text(encoding="utf-8").splitlines()]


def check_perf():
    host, *trials = read("06-bench.jsonl")
    print(host)
    assert len(trials) == 15
    for count in (1, 2, 4):
        group = [t for t in trials if t["group"] == "delay" and t["workers"] == count]
        assert [t["trial"] for t in group] == [0, 1, 2, 3]
        assert [len(t["rows"]) for t in group] == [16, 64, 64, 64]
        measured = group[1:]
        rows = [r for t in measured for r in t["rows"]]
        assert all(t["failed"] == 0 and len(t["stats"]) == count for t in measured)
        print("workers", count, "median/s", median(t["rate"] for t in measured),
              "queue", percentiles(r[2] for r in rows), "end", percentiles(r[3] for r in rows),
              "overhead", percentiles(r[3]-r[2]-r[4] for r in rows))
    assert [t["group"] for t in trials[-3:]] == ["off", "on", "outage"]
    for trial in trials:
        rows = trial["rows"]
        assert len(rows) == len({r[0] for r in rows})
        assert len({r[1] for r in rows}) == trial["workers"]
        metrics = summarize(rows)
        if trial["group"] != "delay":
            assert len(rows) == 32
            metrics.update(verify_quota(rows, trial["group"]))
            print(trial["group"], metrics["rejected"], metrics["waitMs"])
        assert all(trial[key] == value for key, value in metrics.items())


def check_apps():
    results = read("06-apps.jsonl")
    assert [row["executionId"] for row in results] == [str(n) for n in range(1, 11)]
    assert [r["outcome"] for r in results] == [
        "PASS", "PASS", "BUSINESS_FAIL", "BUSINESS_FAIL", "PASS", "BUSINESS_FAIL",
        "PASS", "BUSINESS_FAIL", "EXECUTION_ERROR", "EXECUTION_ERROR"]
    for index, row in enumerate(results):
        data = row["evidence"]
        facts = data["facts"]
        baseline = results[index % 2 if index < 4 else 4]
        for field in ("caseKey", "adapterKey", "inputHash", "expectedHash", "fixtureHash", "rulesVersion"):
            assert data[field] == baseline["evidence"][field]
        assert baseline["commit"] == row["commit"] and row["usage"] is None
        if index < 4:
            assert facts["afterFirst"] == facts["afterReplay"] == 1
            assert facts["userQuery"] == ("unverified" if index % 2 else "visible")
            assert facts["originalVisibleTest"] == "PASS"
            assert [a["rule"] for a in row["assertions"] if not a["passed"]] == (
                ["stored_diagnosis"] if index >= 2 else [])
        if index == 5:
            assert facts["blocking"] == 0 and facts["source"] == "accepted"
            assert row["assertions"][-1]["actual"] == [{"id": "poi-1", "days": [1, 2]}]
        if index in (6, 7):
            assert facts["graphCounts"] == [2, 1] and facts["fallback"] and facts["countError"]
            assert facts["originalDuplicate"] and facts["source"] == "draft"
    assert [r["errorCode"] for r in results[-2:]] == ["INSUFFICIENT_EVIDENCE", "TIMEOUT"]
    print("10 target runs, 4 PASS / 4 BUSINESS_FAIL / 2 EXECUTION_ERROR")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    check_perf()
    check_apps()
