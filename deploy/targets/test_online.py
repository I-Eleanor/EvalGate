"""Test boundary cases without either upstream checkout or a network."""
import asyncio
from unittest.mock import AsyncMock

import pytest

from online import trip, tickets
from run import TRIP, Observer


@pytest.mark.parametrize("final,timeout,expected", [
    (None, False, {"errorCode": "INSUFFICIENT_EVIDENCE"}),
    (TRIP["plans"]["ambiguous"], False, {"errorCode": "INSUFFICIENT_EVIDENCE"}),
    (TRIP["plans"]["baseline"], True, {"errorCode": "TIMEOUT"}),
    (TRIP["plans"]["baseline"], False, {"duplicateCount": 0, "poi1_days1_2": False}),
    (TRIP["plans"]["alias"], False, {"duplicateCount": 1, "poi1_days1_2": True}),
])
def test_only_delivered_plan_counts(final, timeout, expected):
    call = AsyncMock(return_value=dict(final=final, timeout=timeout, fallback="amap_candidates"))
    audit, result = asyncio.run(trip(call, "timeout" if timeout else "same-id", {"wireIds": True}))
    if "errorCode" in expected:
        assert result == expected
    else:
        assert {key: result["output"][key] for key in expected} == expected
    assert audit["final"] == final


def test_no_read_after_commit_means_no_second_write(monkeypatch):
    async def first(self, scope):
        return ()

    monkeypatch.setattr(Observer, "snapshot", first)
    call = AsyncMock(side_effect=["diag", {"lost": True}])
    facts, result = asyncio.run(tickets(call, None, "no-reader", "scope", {"dropFirst": True}))
    assert result == {"errorCode": "INSUFFICIENT_EVIDENCE"}
    assert facts["userQuery"] == "unverified" and facts["originalVisibleTest"] is None
    assert [c.args[0] for c in call.await_args_list] == ["diagnose", "submit"]
