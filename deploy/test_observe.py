"""Offline mutation checks for the two archived runs."""
import pytest

from check13 import BASE, bucket, faults, perf, read
from observe import snapshot, trace
import observe


def test_unavailable_is_unknown(monkeypatch):
    def down():
        raise OSError

    monkeypatch.setattr(observe, "queues", down)
    monkeypatch.setattr(observe, "backlog", lambda: [])
    assert snapshot(workers=()) == {"active": [], "journal": {}, "queues": None}
    with pytest.raises(ValueError):
        trace("0 or 1")


@pytest.mark.parametrize("mutation", ["repeat_write", "lost_callback", "wrong_trace", "stale_applied"])
def test_reject_inconsistent_audit(mutation):
    records = read(BASE/"13-fault.jsonl")
    if mutation == "repeat_write":
        records[5]["rows"][1]["received"][-1]["write"] = 201
    if mutation == "lost_callback":
        records[2]["rows"][0]["callbacks"] = []
    if mutation == "wrong_trace":
        records[0]["rows"][0]["received"][0]["traceId"] = "0"*32
    if mutation == "stale_applied":
        records[3]["rows"][0]["finalAttemptId"] = "7"
    with pytest.raises(AssertionError):
        faults(records)


def test_burst_and_refill():
    bucket([10, 10, 500010], 2, 2)
    with pytest.raises(AssertionError):
        bucket([10, 10, 500009], 2, 2)


@pytest.mark.parametrize("mutation", ["missing", "wrong_worker", "wrong_status"])
def test_reject_unmatched_samples(mutation):
    records = read(BASE/"13-perf.jsonl")
    rows = records[2]["rows"]
    if mutation == "missing":
        rows.pop()
    if mutation == "wrong_worker":
        rows[0][3] = "unregistered"
    if mutation == "wrong_status":
        rows[0][9] = 409
    with pytest.raises(AssertionError):
        perf(records)
