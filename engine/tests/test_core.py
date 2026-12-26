import asyncio
import json
from dataclasses import asdict

import pytest

from evalgate.core import Adapter, Scenario, evaluate

CASE = Scenario("counter", "two", "v1", "empty", {"steps": [1, 2]}, {"count": 2})


def run(fn, **options):
    registry = {"counter": Adapter(("count",), {}, lambda case: case == CASE, fn)}
    return asyncio.run(evaluate("42", "isolated", CASE, registry, **options))


def test_third_adapter_without_application_fields():
    async def count(case, scope, obs):
        assert scope == "isolated"
        obs.check("count", case.expected["count"], len(case.inputs["steps"]))

    result = run(count)
    assert result.outcome == "PASS"
    assert result.executionId == "42" and result.usage is None
    assert result.durationMs >= 0
    assert run(count).evidence == result.evidence


def test_unknown_adapter():
    result = asyncio.run(evaluate("1", "a", CASE, {}))
    assert result.errorCode == "UNKNOWN_ADAPTER"


def test_no_vacuous_pass():
    async def empty(*args):
        pass

    assert run(empty).errorCode == "INSUFFICIENT_EVIDENCE"


def test_partial_observations_do_not_hide_error(caplog):
    async def broken(case, scope, obs):
        obs.check("count", 1, True)
        raise RuntimeError("sensitive-canary")

    result = run(broken)
    assert result.outcome == "EXECUTION_ERROR" and result.errorCode == "ADAPTER_ERROR"
    assert result.assertions[0]["passed"] is False
    assert "sensitive-canary" not in json.dumps(asdict(result)) + caplog.text


def test_deadline_and_external_cancellation():
    async def slow(*args):
        await asyncio.sleep(60)

    async def cancelled(*args):
        raise asyncio.CancelledError

    assert run(slow, timeout=0.001).errorCode == "TIMEOUT"
    with pytest.raises(asyncio.CancelledError):
        run(cancelled)
