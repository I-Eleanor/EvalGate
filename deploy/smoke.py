"""Check the running session-01 services with the Python standard library."""

import json
import os
import time
from urllib.request import urlopen


def check(port, path, *, web=False):
    url = f"http://127.0.0.1:{port}{path}"
    deadline = time.monotonic() + 60
    while True:
        try:
            with urlopen(url, timeout=3) as response:
                body = response.read().decode("utf-8")
                if response.status != 200:
                    raise ValueError(f"unexpected status {response.status}")
                if web:
                    if "EvalGate" not in body or 'id="root"' not in body:
                        raise ValueError("missing web entry point")
                elif json.loads(body) != {"status": "UP"}:
                    raise ValueError("unexpected health response")
                print(f"OK {url}", flush=True)
                return
        except (OSError, ValueError) as exc:
            if time.monotonic() >= deadline:
                raise RuntimeError(f"{url} failed: {exc}") from exc
            time.sleep(1)


if __name__ == "__main__":
    check(os.getenv("JAVA_PORT", "8080"), "/actuator/health")
    check(os.getenv("ENGINE_PORT", "8000"), "/health")
    check(os.getenv("WEB_PORT", "5173"), "/", web=True)
