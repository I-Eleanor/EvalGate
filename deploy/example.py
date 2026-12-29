"""Stand-alone conversion service. Uses only the Python standard library."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import json
import os
import time
from threading import Lock


receipt_lock = Lock()


class Conversion(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def receive(self, record):
        # print writes the line terminator separately. Keep each concurrent receipt intact.
        with receipt_lock:
            print(json.dumps(record), flush=True)
        return True

    def do_POST(self):
        if self.path != "/evaluate" or not hmac.compare_digest(
                self.headers.get("Authorization", ""), "Bearer " + os.environ["EG_TARGET_DEMO"]):
            return self.send_error(403)
        size = int(self.headers["Content-Length"])
        if not 0 < size <= 4096:
            return self.send_error(413)
        data = json.loads(self.rfile.read(size))
        version = data["deployment"]
        scope = self.headers["Idempotency-Key"]
        record = dict(traceId=self.headers["X-Trace-Id"], attemptId=self.headers["X-Attempt-Id"],
                      receipt=scope, deployment=version, bytes=size)
        if not self.receive(record) or version == "lost":
            return
        # Exercise a timeout alongside a comparable regression in the same batch.
        if version == "slow" or (version == "wrong" and data["input"].get("delay") is True):
            time.sleep(2)
        if version == "redirect":
            self.send_response(307)
            self.send_header("Location", "http://eg-secondary:8000/evaluate")
            return self.end_headers()
        cm = data["input"].get("cm")
        if type(cm) is not int:
            return self.send_error(400)
        out = dict(m=cm // (10 if version == "wrong" else 100), exact=cm % 100 == 0)
        # Deliberate canary: response text must never reach evidence or callback storage.
        body = json.dumps(dict(receipt=scope, deployment="unexpected" if version == "drift" else version,
                               output=out, debug="x"*17000 if version == "large" else "response-private-marker")).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except OSError:
            pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8000), Conversion).serve_forever()
