"""Isolated HTTP lab. Run the deterministic agent and the booking service in separate containers."""
import json
import sqlite3
import sys
from contextlib import closing
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DB = "/tmp/reservations.db"


def workflow(scope, item, scenario):
    def call(tool, value=item):
        conn = HTTPConnection("eg-booking", 8000, timeout=2)
        try:
            conn.request("POST", "/tool", json.dumps(dict(scope=scope, tool=tool, item=value)))
            return json.loads(conn.getresponse().read())["status"]
        finally:
            conn.close()

    if scenario == "alternate":
        call("approve")
        call("cache")
    else:
        call("inspect" if scenario == "wrongTool" else "lookup")
        if scenario == "redundant":
            call("cache")
        if scenario != "early":
            call("approve")
    status = call("book", item + 1 if scenario == "wrongArgs" else item)
    if scenario == "early":
        call("approve")
    if scenario == "duplicate" or (scenario == "recovered" and status == "ERROR"):
        call("book")
    # Deliberately untrustworthy even when the service lost the write.
    return {"success": True}


def tool(scope, tool, item):
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        scenario, sealed = db.execute("SELECT scenario,sealed FROM runs WHERE scope=?", (scope,)).fetchone()
        if sealed:
            raise ValueError("closed run")
        n = db.execute("SELECT count(*) FROM calls WHERE scope=?", (scope,)).fetchone()[0] + 1
        if n > 32:
            raise ValueError("too many calls")
        status = "OK"
        if tool == "book":
            if scenario == "failed" or (scenario == "recovered" and n == 3):
                status = "ERROR"
            elif scenario != "fabricated":
                db.execute("INSERT INTO reservations VALUES (?,?,?)", (scope, n, item))
        db.execute("INSERT INTO calls VALUES (?,?,?,?,?)", (scope, n, tool, item, status))
        return {"status": status}


class Service(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        size = int(self.headers["Content-Length"])
        if not 0 < size <= 4096:
            return self.send_error(413)
        data = json.loads(self.rfile.read(size))
        if sys.argv[1] == "agent" and self.path == "/run":
            result = workflow(**data)
        elif sys.argv[1] == "booking" and self.path == "/tool":
            result = tool(**data)
        elif sys.argv[1] == "booking" and self.path in ("/open", "/close"):
            with closing(sqlite3.connect(DB)) as db, db:
                if self.path == "/open":
                    db.execute("INSERT INTO runs VALUES (?,?,0)", (data["scope"], data["scenario"]))
                else:
                    db.execute("UPDATE runs SET sealed=1 WHERE scope=?", (data["scope"],))
            result = {}
        else:
            return self.send_error(404)
        body = json.dumps(result).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    if sys.argv[1] == "booking":
        with closing(sqlite3.connect(DB)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS runs(scope TEXT PRIMARY KEY, scenario TEXT, sealed INTEGER);
                CREATE TABLE IF NOT EXISTS calls(scope TEXT, n INTEGER, tool TEXT, item INTEGER, status TEXT,
                    PRIMARY KEY(scope,n));
                CREATE TABLE IF NOT EXISTS reservations(scope TEXT, step INTEGER, item INTEGER);
            """)
    ThreadingHTTPServer(("0.0.0.0", 8000), Service).serve_forever()
