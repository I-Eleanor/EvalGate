"""Shared checks for the disposable HTTP experiments. All paths are local."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from observe import queues, sql
from queue_smoke import api
from verify_http import checked, lab

STACK = lab + ["-f", str(Path(__file__).with_name("observe.yaml")), "--profile", "trial"]
WORKERS = ["w1", "w2", "w3", "w4"]


def compose(*args):
    return subprocess.check_output(STACK + list(args), text=True, timeout=90).strip()


def emit(**record):
    print(json.dumps(record, separators=(",", ":")), flush=True)


def guard():
    if not __debug__ or not re.fullmatch(r"eg13[a-f0-9]{32}", os.environ.get("COMPOSE_PROJECT_NAME", "")):
        sys.exit("Use a new eg13 + 32 hex project with assertions enabled")
    assert compose("port", "server", "8080") == "127.0.0.1:" + os.environ["JAVA_PORT"]
    assert set(compose("ps", "--services", "--status", "running").split()) == {
        "worker", "mysql", "server", "engine", "web", "eg-primary", "eg-secondary", "redis", "rabbit"}
    assert sql("SELECT COUNT(*) FROM eval_task") == ["0"]
    assert compose("exec", "-T", "eg-primary", "test", "-f", "/tmp/ledger.db") == ""
    assert queues() == {k: dict(consumers=n, ready=0, unacked=0) for k, n in [("work", 1), ("dead", 0)]}


def elapsed(start):
    return round((time.monotonic()-start)*1000)


def wait(task, test=lambda t: t["status"] in ("TIMED_OUT", "FINISHED")):
    until = time.monotonic()+110
    while time.monotonic() < until:
        state = api("/tasks/"+task)
        if test(state):
            return state
        time.sleep(.25)
    raise TimeoutError(task)


def switch(workers, limited=True):
    if limited:
        os.environ["EG_HTTP_RPS"] = "24"
    else:
        os.environ.pop("EG_HTTP_RPS", None)
    active = set(compose("ps", "--services", "--status", "running").split()) & set(["worker", *WORKERS])
    extra = active - set(workers)
    if extra:
        compose("stop", *sorted(extra))
    compose("up", "-d", "--no-deps", *workers)
    for _ in range(10):
        if queues()["work"] == dict(consumers=len(workers), ready=0, unacked=0):
            return
        time.sleep(.5)
    raise AssertionError("consumer count")


def receipts():
    return [json.loads(line) for line in checked("logs", "--no-log-prefix", "eg-primary").splitlines()]


def ledger():
    return [line.split() for line in checked("exec", "-T", "eg-primary", "python", "-c", """
import sqlite3
db = sqlite3.connect('file:/tmp/ledger.db?mode=ro', uri=True)
for row in db.execute('SELECT receipt,attempt,trace FROM effects'):
    print(*row)
""").decode().splitlines()]


def audit(workers):
    checked(*STACK[len(lab):], "logs")
    checked("exec", "-T", "mysql", "sh", "-c",
            'MYSQL_PWD="$MYSQL_PASSWORD" mysqldump --no-tablespaces -uevalgate evalgate')
    checked("exec", "-T", "eg-primary", "cat", "/tmp/ledger.db")
    for w in workers:
        # Run the credential check on the whole journal including free pages.
        checked("-f", str(Path(__file__).with_name("observe.yaml")), "--profile", "trial",
                "exec", "-T", w, "cat", "/journal/results.db")
