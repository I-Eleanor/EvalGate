"""Isolated lab witness. Observe the unchanged converter, never forward its debug data or a verdict."""
from hashlib import sha256
import hmac
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import re


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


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
        if data.get("protocol") != "metrics-v2" or version not in ("stable", "wrong"):
            return self.send_error(400)
        scope, attempt = self.headers["Idempotency-Key"], self.headers["X-Attempt-Id"]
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
        digest = sha256(encode(inputs)).hexdigest()
        signed = ["metrics-v2", version, scope, attempt, digest, output]
        proof = hmac.digest(key.encode(), encode(signed), "sha256").hex()
        body = encode(dict(protocol="metrics-v2", receipt=scope, deployment=version, output=output, proof=proof))
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8000), Witness).serve_forever()
