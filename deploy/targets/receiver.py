"""Network half of the disposable lab. One private stdio pipe, serialized actions."""
import hmac
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
import re
import sys
import select


class Receiver(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        if self.path != "/evaluate" or not hmac.compare_digest(
                self.headers.get("Authorization", ""), "Bearer " + os.environ["EG_TARGET_APPS"]):
            return self.send_error(403)
        key = self.headers.get("Idempotency-Key", "")
        size = int(self.headers.get("Content-Length", "0"))
        if not re.fullmatch("[a-f0-9-]{36}", key) or not 0 < size <= 4096:
            return self.send_error(400)
        if key in self.server.seen:
            return self.send_error(409)
        self.server.seen.add(key)
        request = json.loads(self.rfile.read(size))
        print(json.dumps(dict(receipt=key, traceId=self.headers["X-Trace-Id"],
                              attemptId=self.headers["X-Attempt-Id"], bytes=size,
                              deployment=request["deployment"], input=request["input"])), flush=True)
        reply = json.loads(sys.stdin.readline())
        if reply["receipt"] != key:
            return self.send_error(502)
        data = json.dumps(reply).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    with HTTPServer(("", 8000), Receiver) as server:
        server.seen = set()
        print("ready", flush=True)
        server.timeout = 0.5
        while not select.select([sys.stdin], [], [], 0)[0]:
            server.handle_request()
