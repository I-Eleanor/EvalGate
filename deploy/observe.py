"""Read-only triage for a local Compose stack. Never print bodies or credentials."""
import json
import re
import subprocess
import sys

from queue_smoke import COMPOSE


def queues():
    out = subprocess.check_output(COMPOSE + ["exec", "-T", "rabbit", "rabbitmqctl", "-q",
        "list_queues", "name", "consumers", "messages_ready", "messages_unacknowledged"], timeout=25)
    stats = {}
    for line in out.decode().splitlines():
        parts = line.split()
        if parts and parts[0] in ("evalgate.execution.v1", "evalgate.execution.dlq.v1"):
            stats["dead" if ".dlq." in parts[0] else "work"] = dict(
                zip(("consumers", "ready", "unacked"), map(int, parts[1:]), strict=True))
    return stats


def sql(statement):
    return subprocess.check_output(COMPOSE + ["exec", "-T", "mysql", "sh", "-c",
        'MYSQL_PWD="$MYSQL_PASSWORD" mysql -N -uevalgate evalgate -e "$1"', "mysql", statement],
        timeout=20).decode().splitlines()


def backlog():
    # Age includes dispatch and broker waiting. Never estimate broker residence from available_at.
    rows = sql("""SELECT e.state, o.status, COUNT(*),
        MAX(TIMESTAMPDIFF(MICROSECOND,t.created_at,UTC_TIMESTAMP(3)) DIV 1000), MAX(o.send_count)
        FROM eval_task t JOIN execution e ON t.id=e.task_id JOIN outbox_event o
        ON o.execution_id=e.id AND o.generation=e.generation
        WHERE t.status IN ('QUEUED','RUNNING') GROUP BY e.state,o.status""")
    return [dict(state=s, outbox=status, count=int(n), oldestTaskMs=int(ms), maxSend=int(send))
            for s, status, n, ms, send in (row.split() for row in rows)]


def journals(stack, workers):
    return {w: json.loads(subprocess.check_output(stack + [
        "exec", "-T", w, "/app/.venv/bin/python", "-c", """
import json, sqlite3
db = sqlite3.connect("file:/journal/results.db?mode=ro", uri=True)
print(json.dumps(db.execute("SELECT state,attempt,trace FROM pending ORDER BY attempt").fetchall()))
"""], timeout=15)) for w in workers}


def snapshot(stack=COMPOSE, workers=("worker",)):
    result = {}
    for field, read in (("queues", queues), ("active", backlog),
                        ("journal", lambda: journals(stack, workers))):
        try:
            result[field] = read()
        except (subprocess.SubprocessError, OSError, ValueError):
            result[field] = None
    return result


def trace(task):
    if not re.fullmatch("[1-9][0-9]{0,18}", task):
        raise ValueError("expected decimal taskId")
    rows = sql(f"""SELECT t.trace_id,t.id,t.status,e.id,e.state,e.isolation_id,o.id,o.generation,
        o.status,o.send_count,a.id,a.worker_id,a.status,a.error_code,a.started_at,a.finished_at,
        e.final_attempt_id FROM eval_task t JOIN execution e ON e.task_id=t.id
        JOIN outbox_event o ON o.execution_id=e.id
        LEFT JOIN attempt a ON a.execution_id=e.id AND a.attempt_no=o.generation
        WHERE t.id={task} ORDER BY e.id,o.generation""")
    keys = ("traceId taskId status executionId state isolationId messageId generation outbox sends "
            "attemptId workerId attempt errorCode startedAt finishedAt finalAttemptId").split()
    return [dict(zip(keys, row.split("\t"), strict=True)) for row in rows]


if __name__ == "__main__":
    print(json.dumps(snapshot()))
    if len(sys.argv) == 2:
        for item in trace(sys.argv[1]):
            print(json.dumps(item))
