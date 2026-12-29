"""Mutate only in-memory copies of the delivery evidence."""
import pytest

import check14


@pytest.mark.parametrize("file,check,field,value", [
    ("http", check14.check_runs, "traceId", "wrong"),
    ("apps", check14.check_runs, "cleaned", False),
    ("gate", check14.check_gate, "verdict", "PASS"),
    ("stacks", check14.check_delivery, "remaining", 1),
])
def test_inconsistent_delivery(monkeypatch, file, check, field, value):
    read = check14.lines

    def changed(name):
        rows = read(name)
        if name == "14/" + file + ".jsonl":
            target = rows[0]["task"] if file == "gate" else rows[0]
            assert target[field] != value
            target[field] = value
        return rows

    monkeypatch.setattr(check14, "lines", changed)
    with pytest.raises(AssertionError):
        check()
