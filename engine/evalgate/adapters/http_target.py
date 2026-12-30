"""http-v1: one isolated POST, strict scalar equality, no ambient credentials."""
import asyncio
import json
import os
import re
from pathlib import Path

import httpx
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from .. import metrics, rag, trajectory
from ..core import Adapter, InsufficientEvidence, fingerprint


class Target(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    host: str = Field(pattern=r"^eg-[a-z0-9-]{1,48}$")
    credentialRef: str = Field(pattern=r"^EG_TARGET_[A-Z0-9_]{1,40}$")
    deployment: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
    timeoutMs: int = Field(ge=100, le=10000)

    def snapshot(self):
        return dict(contract="http-v1", deployment=self.deployment, timeoutMs=self.timeoutMs,
                    replay="NEVER", mappingHash=fingerprint(
                        [self.host, self.credentialRef, self.deployment, self.timeoutMs]))


def load_targets():
    path = os.getenv("EVALGATE_TARGETS")
    if not path:
        return {}
    try:
        return TypeAdapter(dict[str, Target]).validate_json(Path(path).read_bytes())
    except (OSError, ValueError):
        raise RuntimeError("Invalid target manifest") from None


def scalar(value):
    return type(value) is bool or type(value) is int and -(2**31) <= value < 2**31


def fields(values):
    return 0 < len(values) <= 32 and all(
        re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,31}", key) and scalar(value)
        and key.lower() not in {"script", "url", "headers", "method", "path", "eval", "command", "credential", "code"}
        for key, value in values.items())


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise InsufficientEvidence
    return result


async def post(target, body, headers):
    if len(body) > 4096:
        raise InsufficientEvidence
    seconds = target.timeoutMs / 1000
    async with asyncio.timeout(seconds), httpx.AsyncClient(
            trust_env=False, follow_redirects=False, timeout=seconds) as client:
        async with client.stream("POST", f"http://{target.host}:8000/evaluate",
                                 content=body, headers=headers) as response:
            if (response.status_code != 200 or response.headers.get("content-encoding", "identity") != "identity"
                    or response.headers.get("content-type", "").split(";")[0] != "application/json"):
                raise InsufficientEvidence
            raw = bytearray()
            async for chunk in response.aiter_raw():
                if len(raw) + len(chunk) > 16384:
                    raise InsufficientEvidence
                raw.extend(chunk)
            return json.loads(raw.decode(), object_pairs_hook=unique)


def adapter(target, claim, limit=None):
    config = target.snapshot()

    def accepts(case):
        return (claim["configSnapshot"] == config and claim["replayPolicy"] == "NEVER"
                and case.fixture_ref == "none"
                and (rag.accepts(case.inputs, case.expected) if case.rules_version == rag.VERSION else
                     metrics.flat(case.inputs) and trajectory.valid_plan(case.expected)
                     if case.rules_version == trajectory.VERSION else
                     metrics.accepts(case) if case.rules_version == metrics.VERSION else
                     case.rules_version == "equals-v1" and fields(case.inputs) and fields(case.expected)))

    async def run(case, scope, obs):
        credential = os.environ.get(target.credentialRef, "")
        if not re.fullmatch(r"[A-Za-z0-9._~-]{24,256}", credential):
            raise InsufficientEvidence
        headers = {"Authorization": "Bearer " + credential, "Content-Type": "application/json",
                   "Accept-Encoding": "identity", "Idempotency-Key": scope,
                   "X-Trace-Id": claim["traceId"], "X-Attempt-Id": claim["attemptId"]}
        request = dict(deployment=target.deployment, input=case.inputs)
        if case.rules_version in (metrics.VERSION, trajectory.VERSION, rag.VERSION):
            request["protocol"] = case.rules_version
        body = json.dumps(request, ensure_ascii=False).encode()
        if limit is not None:
            await limit(target.host, target.credentialRef, claim["traceId"], claim["attemptId"])
        try:
            reply = await post(target, body, headers)
        except httpx.TimeoutException:
            raise TimeoutError from None
        if (not isinstance(reply, dict) or reply.get("deployment") != target.deployment
                or reply.get("receipt") != scope):
            raise InsufficientEvidence
        if "errorCode" in reply:
            if reply["errorCode"] == "TIMEOUT" and "output" not in reply:
                raise TimeoutError
            raise InsufficientEvidence
        if case.rules_version == rag.VERSION:
            return rag.observe(reply, case, scope, obs)
        if case.rules_version == metrics.VERSION:
            return metrics.observe(reply, case, scope, obs)
        if case.rules_version == trajectory.VERSION:
            return trajectory.observe(reply, case, scope, obs)
        if not isinstance(reply.get("output"), dict):
            raise InsufficientEvidence
        values = reply["output"]
        if not all(scalar(values.get(key)) for key in case.expected):
            raise InsufficientEvidence
        obs.facts.update(status=200, deployment=target.deployment, receipt=scope)
        for key, expected in sorted(case.expected.items()):
            obs.check(key, expected, values[key])

    return Adapter(("http-v1",), config, accepts, run)
