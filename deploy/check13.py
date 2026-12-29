"""Offline audit. No credentials, Docker, models or network access."""
from collections import Counter
import json
import math
from pathlib import Path
from statistics import median
import sys

BASE = Path(__file__).resolve().parents[1] / "docs/evidence"


def read(name):
    return [json.loads(line) for line in Path(name).read_text(encoding="utf-8").splitlines()]


def faults(records):
    *cases, summary = records
    assert [case["fault"] for case in cases] == [
        "broker", "after-write", "committed", "stale", "saved", "lost", "redis"]
    ids = set()
    rows = []
    pending = []
    for case in cases:
        point = case["fault"]
        assert case["recoveryMs"] > 0 and len(case["rows"]) == 2
        assert case["verdict"] == ("REVIEW" if point in ("after-write", "stale", "lost") else "PASS")
        if point == "redis":
            assert min(case["redisErrors"]) > 0 and case["duringPause"]["queues"]["work"]["unacked"] == 2
        if point == "broker":
            assert sum(g["count"] for g in case["backlog"] if g["state"] == "PENDING") == 2
        if point == "stale":
            assert case["late"] == "409 STALE_ATTEMPT"
        if point == "lost":
            assert case["sameKey"] == "409"
        if point in ("after-write", "committed", "saved", "stale"):
            assert case["interrupted"] in {r["attemptId"] for r in case["rows"]}
            assert case["queueAtExit"]["work"]["consumers"] == 0
        assert len({r["traceId"] for r in case["rows"]}) == 1
        for r in case["rows"]:
            assert r["taskId"] == case["taskId"] and r["outbox"] == "SENT" and r["generation"] == "1"
            assert r["isolationId"] not in ids
            ids.add(r["isolationId"])
            for hit in r["received"]:
                assert (hit["receipt"], hit["traceId"], hit["attemptId"]) == (
                    r["isolationId"], r["traceId"], r["attemptId"])
            lost = point == "lost" and r["received"][0]["deployment"] == "lost"
            assert [h["write"] for h in r["received"]] == ([201, 409] if lost else [201])
            stopped = case.get("interrupted") == r["attemptId"]
            if stopped and point in ("after-write", "stale"):
                assert r["state"] == "MISSING" and r["attempt"] == "EXPIRED"
                assert r["finalAttemptId"] == "NULL" and not r["callbacks"]
                if point == "stale":
                    pending.append(["REVIEW", r["attemptId"], r["traceId"]])
            else:
                assert r["attempt"] == "REPORTED" and r["finalAttemptId"] == r["attemptId"]
                assert r["state"] == ("EXECUTION_ERROR" if lost else "PASS")
                assert r["callbacks"] == (["201", "200"] if stopped and point == "committed" else ["201"])
            rows.append(r)
        print(point, case["verdict"], case["recoveryMs"])
    assert Counter(r["state"] for r in rows) == {"MISSING": 2, "EXECUTION_ERROR": 1, "PASS": 11}
    for key, n in (("attemptId", 14), ("executionId", 14), ("messageId", 14), ("traceId", 7), ("taskId", 7)):
        assert len({r[key] for r in rows}) == n
    assert len(ids) == summary["messages"] == summary["writes"] == 14
    assert summary["duplicateEffects"] == summary["unexplained"] == 0
    assert summary["final"] == dict(active=[], journal={"worker": pending}, queues=dict(
        work=dict(consumers=1, ready=0, unacked=0), dead=dict(consumers=0, ready=1, unacked=0)))


def bucket(times, rate, burst):
    credit = burst*1_000_000
    previous = 0
    for now in sorted(times):
        credit = min(burst*1_000_000, credit+(now-previous)*rate) - 1_000_000
        assert credit >= 0
        previous = now


def percentiles(rows, column):
    values = sorted(row[column] for row in rows)
    return [values[math.ceil(len(values)*p)-1] for p in (.5, .95)]


def rate(rows):
    return 1000*len(rows)/max(r[6] for r in rows)


def perf(records):
    config, *trials, summary = records
    assert config["delayMs"] == 120 and config["shared"] == [24, 2] and config["upstream"] == [30, 4]
    assert config["workerCpu"] == 1 and config["workerMiB"] == 256
    assert [t["workers"] for t in trials] == [4, 1, 2, 4, 2, 4, 1, 4, 1, 2, 4]
    assert len({t["traceId"] for t in trials}) == len({t["taskId"] for t in trials}) == 11
    combined = []
    for i, t in enumerate(trials):
        rows = t["rows"]
        combined.extend(rows)
        assert t["trial"] == i and t["limited"] == (i < 10)
        assert len(rows) == config["cases"]*config["repetitions"]*2 == 96
        workers = {"w"+str(w+1) for w in range(t["workers"])}
        assert {r[3] for r in rows} == workers and workers <= t["stats"].keys()
        assert all(t["stats"][w][1].endswith("/ 256MiB") for w in workers)
        for row in rows:
            eid, aid, mid, w, queue, run, end, state, received, write, grant, wait, errors = row
            assert queue >= 0 and run >= 0 and end >= queue and wait >= 0 and errors >= 0
            assert (state, write) in (("PASS", 201), ("EXECUTION_ERROR", 429))
            assert (grant is not None) == t["limited"]
        if t["limited"]:
            bucket([r[10] for r in rows], *config["shared"])
        accepted = [r for r in rows if r[9] == 201]
        bucket([r[8] for r in accepted], *config["upstream"])
        assert t["verdict"] == ("PASS" if len(accepted) == len(rows) else "REVIEW")
        print(i, t["workers"], round(rate(rows), 2), "429", 96-len(accepted),
              "good/s", round(rate(rows)*len(accepted)/96, 2),
              "p95", [percentiles(rows, c)[1] for c in (4, 5, 6, 11)], "terminal", t["terminalMs"],
              "gate", t["gateMs"], "last", max(r[6] for r in rows))
    for c in range(3):
        assert len({r[c] for r in combined}) == len(combined)
    assert summary["received"] == len(combined)
    assert summary["writes"] == sum(r[9] == 201 for r in combined)
    assert summary["duplicateEffects"] == summary["unexplained"] == 0
    for n in (1, 2, 4):
        group = [t for t in trials[1:-1] if t["workers"] == n]
        rows = [r for t in group for r in t["rows"]]
        print("group", n, "median/s", round(median(rate(t["rows"]) for t in group), 2),
              "queue/run/end/quota", [percentiles(rows, c) for c in (4, 5, 6, 11)],
              "errors", sum(r[7] != "PASS" for r in rows), "/", len(rows))


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) not in (1, 3):
        sys.exit("enable assertions and pass either no arguments or fault and performance files")
    paths = sys.argv[1:] or [BASE/"13-fault.jsonl", BASE/"13-perf.jsonl"]
    faults(read(paths[0]))
    perf(read(paths[1]))
