"""Real http-v1 worker path. Run in a fresh, dedicated observe.yaml stack."""
import json
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from lab13 import STACK, WORKERS, audit, compose, elapsed, emit, guard, ledger, receipts, switch, wait
from observe import snapshot, sql
from queue_smoke import api
from verify_gate import catalog, case
from verify_http import capture, lab


def stats():
    output = map(json.loads, compose("stats", "--no-stream", "--format", "json").splitlines())
    return {row["Name"].split("-", 1)[1].rsplit("-", 1)[0]: [row["CPUPerc"], row["MemUsage"]] for row in output}


def main():
    if len(sys.argv) != 1:
        sys.exit("run without arguments in an empty lab")
    guard()
    info = subprocess.check_output(["docker", "info", "--format",
           "{{.ServerVersion}} cpu={{.NCPU}} ram={{.MemTotal}}"], text=True).strip()
    path, versions = catalog("http-v1", ["stable", "correct"])
    cases = [case(f"length{i}", 100*i, i) for i in range(1, 9)]
    suite = api(path+"/suites", dict(suiteKey="length", revision=1, rulesVersion="equals-v1", cases=cases))
    body = dict(baselineId=versions["stable"], candidateId=versions["correct"],
                suiteVersionId=suite["id"], repetitions=6)
    emit(host=info, delayMs=120, upstream=[30, 4], shared=[24, 2], workerCpu=1, workerMiB=256,
         cases=8, repetitions=6, suite=suite["id"])
    ids = set()
    # A separate full batch warms Java, DB and the HTTP service. Retain it outside comparisons.
    groups = [4, 1, 2, 4, 2, 4, 1, 4, 1, 2, 4]
    for index, n in enumerate(groups):
        limited = index <= 9
        workers = WORKERS[:n]
        switch(workers, limited)
        print("trial", index, n, limited, file=sys.stderr, flush=True)
        options = STACK[len(lab):]
        capture("start", "w1", options)
        start = time.monotonic()
        task = api(path+"/tasks", body)["taskId"]
        with ThreadPoolExecutor(1) as pool:
            sample = pool.submit(stats)
            state = wait(task)
            terminal = elapsed(start)
            usage = sample.result()
        assert state["total"] == state["completed"] == 96 and state["missing"] == 0
        trace = state["traceId"]
        copies = capture("stop", "w1", options).decode().splitlines()
        hits = {r["attemptId"]: r for r in receipts() if r["traceId"] == trace}
        logs = compose("logs", "--no-log-prefix", *workers)
        grants = {a: [int(g), int(w), int(e)] for a, g, e, w in re.findall(
            r"quota traceId="+trace+r" attemptId=(\d+) grantUs=(\d+) errors=(\d+) waitMs=(\d+)", logs)}
        java = compose("logs", "--no-log-prefix", "server")
        gate, = re.findall(r"finalized taskId="+task+r" durationMs=(\d+)", java)
        rows = []
        for line in sql(f"""SELECT e.id,a.id,o.id,a.worker_id,
            TIMESTAMPDIFF(MICROSECOND,t.created_at,a.started_at) DIV 1000,
            JSON_UNQUOTE(r.timings_json->'$.durationMs'),
            TIMESTAMPDIFF(MICROSECOND,t.created_at,a.finished_at) DIV 1000,
            e.state,e.isolation_id
            FROM execution e JOIN eval_task t ON t.id=e.task_id
            JOIN attempt a ON a.id=e.final_attempt_id AND a.status='REPORTED'
            JOIN attempt_result r ON r.attempt_id=a.id AND r.outcome=e.state
            JOIN outbox_event o ON o.execution_id=e.id AND o.status='SENT'
            WHERE t.id={int(task)} AND e.generation=1 ORDER BY e.id"""):
            eid, attempt, message, worker, queue, duration, end, outcome, key = line.split()
            hit = hits.pop(attempt)
            assert hit["receipt"] == key and worker in workers
            assert f"executionId={eid} attemptId={attempt} generation=1 messageId={message} workerId={worker} traceId={trace}" in logs
            assert f"callback executionId={eid} attemptId={attempt} workerId={worker} status=201" in java
            assert f"publish traceId={trace} taskId={task} executionId={eid} messageId={message} " in java
            copies.remove(message+" "+trace)
            if hit["write"] == 201:
                assert key not in ids
                ids.add(key)
            grant = grants.pop(attempt) if limited else [None, 0, 0]
            rows.append([eid, attempt, message, worker, int(queue), int(duration), int(end), outcome,
                         hit["receivedUs"], hit["write"], *grant])
        assert len(rows) == 96 and not grants and not hits and not copies
        assert set(workers) == {row[3] for row in rows} and set(workers) <= usage.keys()
        status = snapshot(STACK, workers)
        assert status["queues"]["dead"]["ready"] == 0 and status["active"] == []
        assert status["queues"]["work"] == dict(consumers=n, ready=0, unacked=0)
        assert all(not pending for pending in status["journal"].values())
        audit(workers)
        emit(trial=index, workers=n, limited=limited, taskId=task, traceId=trace,
             terminalMs=terminal, gateMs=int(gate), verdict=state["verdict"], stats=usage, rows=rows)
    writes = ledger()
    assert len(writes) == len(ids) and ids == {row[0] for row in writes}
    assert len(receipts()) == len(groups)*96
    emit(writes=len(writes), received=len(groups)*96, duplicateEffects=0, unexplained=0)


if __name__ == "__main__":
    main()
