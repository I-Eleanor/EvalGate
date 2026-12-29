"""Synthetic local writes only. The ledger is discarded with this lab."""
import json
import sqlite3
import time
from example import Conversion, ThreadingHTTPServer, receipt_lock

db = sqlite3.connect("/tmp/ledger.db", check_same_thread=False)
db.execute("CREATE TABLE effects(receipt TEXT PRIMARY KEY, attempt TEXT, trace TEXT)")
credit, last = 4_000_000, 0


class Metered(Conversion):
    def receive(self, record):
        global credit, last
        with receipt_lock:
            now = time.monotonic_ns() // 1000
            credit = min(4_000_000, credit + (now-last)*30)
            last = now
            status = 429
            if credit >= 1_000_000:
                credit -= 1_000_000
                with db:
                    changed = db.execute("INSERT OR IGNORE INTO effects VALUES(?,?,?)",
                                         (record["receipt"], record["attemptId"], record["traceId"])).rowcount
                status = 201 if changed else 409
            print(json.dumps(dict(record, receivedUs=now, write=status)), flush=True)
        if status != 201:
            self.send_error(status)
            return False
        time.sleep(.12)
        return True


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8000), Metered).serve_forever()
