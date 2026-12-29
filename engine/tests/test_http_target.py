import asyncio
from dataclasses import asdict, replace
import json
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

from evalgate.adapters import http_target as http
from evalgate.core import InsufficientEvidence, Scenario, evaluate, fingerprint
from evalgate.samples import REGISTRY, CASES

ROOT = Path(__file__).resolve().parents[2]
TARGET = http.Target.model_validate(json.loads((ROOT / "deploy/http-targets.json").read_bytes())["stable"])
CASE = Scenario("http-v1", "any-case", "display", "none", {"n": 1}, {"ok": True, "value": 1}, "equals-v1")
CLAIM = dict(configSnapshot=TARGET.snapshot(), replayPolicy="NEVER", traceId="trace", attemptId="7")
MARKER = "test-only-private-marker-0000"


@pytest.mark.parametrize("key,value", [("host", "127.0.0.1"), ("host", "eg-service/path"),
                                       ("host", "eg-a.invalid"), ("host", "eg-a@other"),
                                       ("credentialRef", "WORKER_TOKEN"), ("url", "external"),
                                       ("timeoutMs", 10001), ("timeoutMs", 0)])
def test_admin_limits(key, value):
    with pytest.raises(ValidationError):
        http.Target.model_validate(TARGET.model_dump() | {key: value})


def test_size_and_ambiguous_json():
    with pytest.raises(InsufficientEvidence):
        asyncio.run(http.post(TARGET, bytes(4097), {}))
    with pytest.raises(InsufficientEvidence):
        http.unique([("ok", 1), ("ok", 2)])


def test_refuse_before_send(monkeypatch):
    send = AsyncMock()
    monkeypatch.setattr(http, "post", send)
    monkeypatch.setenv(TARGET.credentialRef, MARKER)
    for case, claim in [
        (CASE, CLAIM | {"replayPolicy": "SAFE"}),
        (CASE, CLAIM | {"configSnapshot": TARGET.snapshot() | {"mappingHash": "old"}}),
        (replace(CASE, inputs={"script": "run"}), CLAIM),
        (replace(CASE, inputs={"url": 1}), CLAIM),
        (replace(CASE, expected={}), CLAIM),
        (replace(CASE, inputs={f"k{i}": i for i in range(33)}), CLAIM),
    ]:
        result = asyncio.run(evaluate("5", "scope", case, {"http-v1": http.adapter(TARGET, claim)}))
        assert result.errorCode == "UNSUPPORTED_SCENARIO"
    monkeypatch.delenv(TARGET.credentialRef)
    result = asyncio.run(evaluate("5", "scope", CASE, {"http-v1": http.adapter(TARGET, CLAIM)}))
    assert result.outcome == "EXECUTION_ERROR"
    send.assert_not_called()


@pytest.mark.parametrize("changes,outcome", [
    ({}, "PASS"), ({"deployment": "old"}, "EXECUTION_ERROR"), ({"receipt": "other"}, "EXECUTION_ERROR"),
    ({"output": {"value": 1}}, "EXECUTION_ERROR"), ({"output": {"value": MARKER, "ok": True}}, "EXECUTION_ERROR"),
    ({"output": {"value": True, "ok": True}}, "BUSINESS_FAIL")])
def test_contract(monkeypatch, changes, outcome):
    send = AsyncMock(return_value=dict(receipt="scope", deployment="stable",
                     output=dict(ok=True, value=1, debug=MARKER)) | changes)
    monkeypatch.setattr(http, "post", send)
    monkeypatch.setenv(TARGET.credentialRef, MARKER)
    for label in ("display", "renamed"):
        result = asyncio.run(evaluate("5", "scope", replace(CASE, version=label),
                                     {"http-v1": http.adapter(TARGET, CLAIM)}))
        assert result.outcome == outcome
        assert MARKER not in json.dumps(asdict(result))
    assert send.await_count == 2
    assert send.await_args_list[0] == send.await_args_list[1]
    assert json.loads(send.await_args.args[1]) == dict(deployment="stable", input={"n": 1})


def test_fixture_manifest_matches_offline_adapters():
    fixtures = json.loads((ROOT / "server/src/main/resources/fixtures.json").read_bytes())
    assert fixtures.keys() == REGISTRY.keys()
    for case in CASES:
        fixture = fixtures[case.adapter_key]
        assert fixture["hash"] == fingerprint(REGISTRY[case.adapter_key].fixture)
        assert case.version in fixture["versions"]
        sample = fixture["cases"][case.case_key]
        assert case.inputs == sample["input"] and case.expected == sample["expected"]
        result = asyncio.run(evaluate("5", "scope", case, REGISTRY))
        if result.outcome != "EXECUTION_ERROR":
            assert {a["rule"]: a["expected"] for a in result.assertions} == sample["rules"]
            assert set(result.evidence["facts"]) == set(sample["facts"])


@pytest.mark.parametrize("changes,code", [
    ({}, "TIMEOUT"), ({"receipt": "wrong"}, "INSUFFICIENT_EVIDENCE"),
    ({"output": {"ok": True, "value": 1}}, "INSUFFICIENT_EVIDENCE"),
    ({"errorCode": "unknown"}, "INSUFFICIENT_EVIDENCE")])
def test_reported_timeout_never_grants_success(monkeypatch, changes, code):
    reply = dict(receipt="scope", deployment="stable", errorCode="TIMEOUT") | changes
    send = AsyncMock(return_value=reply)
    monkeypatch.setattr(http, "post", send)
    monkeypatch.setenv(TARGET.credentialRef, MARKER)
    result = asyncio.run(evaluate("5", "scope", CASE, {"http-v1": http.adapter(TARGET, CLAIM)}))
    assert result.outcome == "EXECUTION_ERROR" and result.errorCode == code
    send.assert_awaited_once()


def test_no_http_if_quota_times_out(monkeypatch):
    send = AsyncMock()
    limit = AsyncMock(side_effect=TimeoutError)
    monkeypatch.setattr(http, "post", send)
    monkeypatch.setenv(TARGET.credentialRef, MARKER)
    result = asyncio.run(evaluate("5", "scope", CASE, {"http-v1": http.adapter(TARGET, CLAIM, limit)}))
    assert result.errorCode == "TIMEOUT"
    limit.assert_awaited_once_with(TARGET.host, TARGET.credentialRef, "trace", "7")
    send.assert_not_called()
