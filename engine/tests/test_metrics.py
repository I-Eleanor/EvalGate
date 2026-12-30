import asyncio
from dataclasses import replace
from unittest.mock import AsyncMock

import pytest

from evalgate import metrics
from evalgate.adapters import http_target as http
from evalgate.core import Scenario, evaluate

TARGET = http.Target(host="eg-test", credentialRef="EG_TARGET_TEST", deployment="demo", timeoutMs=800)
RULE = dict(op="near-v1", field="m", value=1, tolerance=1)
CASE = Scenario("http-v1", "demo", "one", "none", {"text": "样本"}, {"distance": RULE}, metrics.VERSION)
CLAIM = dict(configSnapshot=TARGET.snapshot(), replayPolicy="NEVER", traceId="trace", attemptId="1")
REPLY = dict(protocol=metrics.VERSION, deployment="demo", receipt="scope", output={"m": 2}, proof="a"*64)


def run(monkeypatch, case=CASE, reply=REPLY):
    send = AsyncMock(return_value=reply)
    monkeypatch.setattr(http, "post", send)
    monkeypatch.setenv(TARGET.credentialRef, "x"*32)
    result = asyncio.run(evaluate("1", "scope", case, {"http-v1": http.adapter(TARGET, CLAIM)}))
    assert send.await_count == int(result.errorCode != "UNSUPPORTED_SCENARIO")
    return result


@pytest.mark.parametrize("op,value,actual,passed", [
    ("near-v1", 1, 0, True), ("near-v1", 1, 2, True), ("near-v1", 1, 3, False),
    ("near-v1", -2147483648, 2147483647, False), ("near-v1", 1, True, False),
    ("exact-v1", 1, True, False), ("exact-v1", "样本", "样本", True), ("exact-v1", "A", "a", False),
    ("shape-v1", {"n": "integer"}, {"n": 2}, True), ("shape-v1", {"n": "integer"}, {"n": True}, False),
    ("shape-v1", {"n": "integer"}, {"n": 2, "x": 1}, False),
    ("shape-v1", {"n": "integer"}, {"x": 2}, False),
])
def test_metric(monkeypatch, op, value, actual, passed):
    rule = dict(op=op, field="m", value=value)
    if op == "near-v1":
        rule["tolerance"] = 1
    result = run(monkeypatch, replace(CASE, expected={"test": rule}), REPLY | {"output": {"m": actual}})
    assert result.outcome == ("PASS" if passed else "BUSINESS_FAIL")
    assert result.assertions[0]["passed"] is passed
    assert result.assertions[0]["evidenceRef"] == "scope#/output/m"


@pytest.mark.parametrize("change", [
    {"op": "run"}, {"op": "near-v2"}, {"tolerance": True}, {"tolerance": -1}, {"tolerance": 2**31},
    {"value": 1.1}, {"value": -2147483649}, {"script": "x"}, {"field": "passed"},
])
def test_invalid(monkeypatch, change):
    assert run(monkeypatch, replace(CASE, expected={"m": RULE | change})).errorCode == "UNSUPPORTED_SCENARIO"


@pytest.mark.parametrize("change", [
    {"protocol": "metrics-v3"}, {"receipt": "wrong"}, {"proof": None}, {"passed": True},
    {"output": {"passed": True}}, {"output": {"other": 1}}, {"output": {"m": 2**31}},
    {"output": {"m": "x"*129}}, {"output": {"m": "Bearer hidden"}}, {"output": {"m": [1]}},
])
def test_no_evidence(monkeypatch, change):
    result = run(monkeypatch, reply=REPLY | change)
    assert result.errorCode == "INSUFFICIENT_EVIDENCE"
    assert not result.assertions and not result.evidence["facts"]


def test_version_and_limits(monkeypatch):
    assert run(monkeypatch, replace(CASE, rules_version="metrics-v3")).errorCode == "UNSUPPORTED_SCENARIO"
    assert run(monkeypatch, replace(CASE, inputs={"label": "文"*128})).outcome == "PASS"
    for v in ("文"*129, "api_key", "1234567", "a@b", {}, None):
        assert run(monkeypatch, replace(CASE, inputs={"label": v})).errorCode == "UNSUPPORTED_SCENARIO"
