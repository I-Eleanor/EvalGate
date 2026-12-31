"""Observe converter values or sealed booking rows. Never sign an agent verdict."""
from hashlib import sha256
from pathlib import Path
import hmac
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import re
import sqlite3
from contextlib import closing


def request(host, path, **data):
    with closing(HTTPConnection(host, 8000, timeout=3)) as conn:
        conn.request("POST", path, encode(data))
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("lab service unavailable")
        return json.loads(response.read(4096))


def reservations(version, scope, inputs, attempt):
    scenario = inputs["scenario"] if version == "trial" else "normal"
    request("eg-booking", "/open", scope=scope, scenario=scenario)
    claim = request("eg-agent", "/run", scope=scope, scenario=scenario, item=inputs["item"])
    request("eg-booking", "/close", scope=scope)
    print(json.dumps(dict(attempt=attempt, receipt=scope, scenario=scenario, claimed=claim.get("success") is True)))
    # Simulate reader outage. Never substitute the agent response for a missing observation.
    if scenario == "missing":
        return None
    with closing(sqlite3.connect("file:/ledger/reservations.db?mode=ro", uri=True)) as db:
        if db.execute("SELECT sealed FROM runs WHERE scope=?", (scope,)).fetchone() != (1,):
            return None
        steps = [dict(tool=t, args=dict(item=i), status=s) for t, i, s in db.execute(
            "SELECT tool,item,status FROM calls WHERE scope=? ORDER BY n", (scope,))]
        writes = [dict(step=n, values=dict(item=i)) for n, i in db.execute(
            "SELECT step,item FROM reservations WHERE scope=? ORDER BY rowid", (scope,))]
        return dict(steps=steps, writes=writes)


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def study_output(inputs, version, path=Path("/study.json")):
    # Only the operator's read-only archive is addressable. No file names or URLs from a case.
    archive = json.loads(path.read_bytes())
    if set(inputs) != {"sample", "iteration", "archive"} or type(inputs["iteration"]) is not int:
        raise ValueError("invalid study lookup")
    fingerprint = sha256(encode(archive)).hexdigest().translate(str.maketrans("0123456789abcdef","abcdefghijklmnop"))
    if fingerprint != inputs["archive"]:
        raise ValueError("archive drift")
    output = archive[inputs["sample"] + "-" + str(inputs["iteration"])][version]
    measurement = output["measurement"]
    if (measurement["sample"] != inputs["sample"] or measurement["iteration"] != inputs["iteration"]
            or measurement["source"] not in ("simulation", "archive")
            or any(type(measurement[k]) is not int or measurement[k] < 0 for k in ("input","output","ms","microCny"))):
        raise ValueError("invalid observation")
    return output


class Witness(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        key = os.environ.get("EG_OBSERVER_KEY", "")
        auth = self.headers.get("Authorization", "")
        if (self.path != "/evaluate" or not re.fullmatch("[A-Za-z0-9_-]{32,128}", key)
                or not hmac.compare_digest(auth, "Bearer " + os.environ["EG_TARGET_DEMO"])):
            return self.send_error(403)
        size = int(self.headers["Content-Length"])
        if not 0 < size <= 4096:
            return self.send_error(413)
        data = json.loads(self.rfile.read(size))
        version, inputs = data["deployment"], data["input"]
        protocol = data.get("protocol")
        scope, attempt = self.headers["Idempotency-Key"], self.headers["X-Attempt-Id"]
        if protocol == "metrics-v2" and version in ("study-a", "study-b"):
            try:
                output = study_output(inputs, version)
            except (OSError, KeyError, ValueError, TypeError):
                return self.send_error(503)
        elif protocol == "rag-v1" and version in ("left", "right"):
            from mock_judge import judge
            output = dict(ranking=inputs[version])
            if "reference" in inputs:
                output["judge"] = judge(inputs["question"], inputs["reference"], inputs[version+"Answer"])
        elif protocol == "trajectory-v1" and version in ("control", "trial"):
            if (not isinstance(inputs, dict) or inputs.keys() != {"scenario", "item"}
                    or type(inputs["item"]) is not int or not 0 < inputs["item"] <= 999999
                    or inputs["scenario"] not in ("alternate","wrongTool","wrongArgs","early","redundant",
                                                  "duplicate","failed","recovered","missing","fabricated")):
                return self.send_error(400)
            output = reservations(version, scope, inputs, attempt)
            if output is None:
                return self.send_error(503)
        elif protocol == "metrics-v2" and version in ("stable", "wrong"):
            conn = HTTPConnection("eg-primary", 8000, timeout=1)
            try:
                conn.request("POST", "/evaluate", encode(dict(deployment=version, input=inputs)),
                             {k: self.headers[k] for k in ("Authorization", "Idempotency-Key", "X-Attempt-Id", "X-Trace-Id")})
                response = conn.getresponse()
                if response.status != 200:
                    return self.send_error(502)
                result = json.loads(response.read(16385))
            finally:
                conn.close()
            if result["receipt"] != scope or result["deployment"] != version or type(result["output"].get("m")) is not int:
                return self.send_error(502)
            m = result["output"]["m"]
            output = dict(m=m, description=f"{m} 米", reading=dict(m=m, unit="米"))
        else:
            return self.send_error(400)
        digest = sha256(encode(inputs)).hexdigest()
        signed = [protocol, version, scope, attempt, digest, output]
        proof = hmac.digest(key.encode(), encode(signed), "sha256").hex()
        body = encode(dict(protocol=protocol, receipt=scope, deployment=version, output=output, proof=proof))
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8000), Witness).serve_forever()
