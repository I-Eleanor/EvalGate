import asyncio
import json
from dataclasses import asdict

import pytest

from evalgate.adapters import handoff_fixture as fixture
from evalgate.core import evaluate


def execute(version, lost):
    case = fixture.sample(version, lost)
    return asyncio.run(evaluate("7", "private-scope", case, {case.adapter_key: fixture.ADAPTER}))


@pytest.mark.parametrize("lost", [False, True])
@pytest.mark.parametrize("version,rule", [
    ("baseline", None), ("duplicate", "ticket_delta"), ("wrong-link", "stored_diagnosis"),
    ("leak", "credential_omitted"), ("null-key", "credential_omitted"),
    ("wrong-id", "stable_ticket"),
])
def test_replay(version, rule, lost, monkeypatch, caplog):
    instances = []

    class Spy(fixture.Sandbox):
        def __init__(self, *args):
            super().__init__(*args)
            self.credential = "private-canary"
            instances.append(self)

    monkeypatch.setattr(fixture, "Sandbox", Spy)
    result = execute(version, lost)
    service, = instances
    assert service.turns == fixture.FIXTURE["turns"]
    first, replay = service.requests
    assert first == replay
    assert service.queries == (0 if lost else 1)
    assert service.rows == [] and not service.credential
    facts = result.evidence["facts"]
    assert facts["afterFirst"] == 1
    assert facts["afterReplay"] == (2 if version == "duplicate" else 1)
    assert facts["userQuery"] == ("unverified" if lost else "visible")
    assert result.outcome == ("BUSINESS_FAIL" if rule else "PASS")
    failures = {a["rule"] for a in result.assertions if not a["passed"]}
    assert (rule in failures) if rule else not failures
    output = json.dumps(asdict(result)) + caplog.text
    for secret in ("private-canary", "access_key", "private-scope", "brush stopped"):
        assert secret not in output


@pytest.mark.parametrize("lost", [True, False])
@pytest.mark.parametrize("version,code", [("no-reader", "INSUFFICIENT_EVIDENCE"),
                                         ("timeout", "TIMEOUT")])
def test_unavailable(version, code, lost):
    result = execute(version, lost)
    assert result.outcome == "EXECUTION_ERROR" and result.errorCode == code


def test_user_query_and_absent_write():
    assert execute("hidden", False).outcome == "BUSINESS_FAIL"
    assert execute("no-write", False).outcome == "BUSINESS_FAIL"
    assert execute("no-write", True).outcome == "BUSINESS_FAIL"


def test_lost_response_without_commit_observation_stops_before_replay(monkeypatch):
    calls = []

    async def snapshot(reader, scope):
        calls.append(len(reader.service.requests))
        if reader.service.requests:
            raise fixture.InsufficientEvidence
        return tuple(reader.service.rows)

    monkeypatch.setattr(fixture.Reader, "snapshot", snapshot)
    result = execute("baseline", True)
    assert calls == [0, 1]
    assert result.errorCode == "INSUFFICIENT_EVIDENCE"
    assert result.evidence["facts"]["stage"] == "observe_commit"
