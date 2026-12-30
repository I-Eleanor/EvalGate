"""Single-scenario evaluation. Only trusted code registers adapters."""
import asyncio
import json
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from hashlib import sha256
from time import monotonic_ns
from typing import Literal

from pydantic import JsonValue


class InsufficientEvidence(Exception):
    """A required observation is unavailable or ambiguous."""


@dataclass(frozen=True)
class Scenario:
    adapter_key: str
    case_key: str
    version: str
    fixture_ref: str
    inputs: dict[str, JsonValue]
    expected: dict[str, JsonValue]
    rules_version: str = "r1"


@dataclass
class Observations:
    # Only adapter-approved facts belong here. Never attach a raw response.
    facts: dict[str, JsonValue] = field(default_factory=dict)
    assertions: list[dict[str, JsonValue]] = field(default_factory=list)

    def check(self, rule: str, expected: JsonValue, actual: JsonValue) -> None:
        passed = type(actual) is type(expected) and actual == expected
        self.assertions.append(dict(rule=rule, expected=expected, actual=actual, passed=passed))


@dataclass(frozen=True)
class Result:
    executionId: str
    outcome: Literal["PASS", "BUSINESS_FAIL", "EXECUTION_ERROR"]
    assertions: list[dict[str, JsonValue]]
    evidence: dict[str, JsonValue]
    durationMs: int
    errorCode: str | None = None
    usage: None = None


@dataclass(frozen=True)
class Adapter:
    capabilities: tuple[str, ...]
    fixture: dict[str, JsonValue]
    accepts: Callable[[Scenario], bool]
    run: Callable[[Scenario, str, Observations], Awaitable[None]]


def fingerprint(data: JsonValue, *, utf8=False) -> str:
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=not utf8)
    return sha256(encoded.encode()).hexdigest()


async def evaluate(execution_id: str, isolation_id: str, case: Scenario,
                   registry: Mapping[str, Adapter], *, timeout: float = 120) -> Result:
    start = monotonic_ns()
    observed = Observations()
    adapter = registry.get(case.adapter_key)
    error = None
    evidence: dict[str, JsonValue] = {}
    try:
        if adapter is None:
            error = "UNKNOWN_ADAPTER"
        elif not adapter.accepts(case):
            error = "UNSUPPORTED_SCENARIO"
        else:
            utf8 = case.rules_version in ("metrics-v2", "trajectory-v1", "rag-v1")
            evidence = dict(adapterKey=case.adapter_key, caseKey=case.case_key,
                            version=case.version, fixtureRef=case.fixture_ref,
                            rulesVersion=case.rules_version, inputHash=fingerprint(case.inputs, utf8=utf8),
                            expectedHash=fingerprint(case.expected, utf8=utf8),
                            fixtureHash=fingerprint(adapter.fixture), facts=observed.facts)
            async with asyncio.timeout(timeout):
                await adapter.run(case, isolation_id, observed)
            if not observed.assertions:
                raise InsufficientEvidence
    except TimeoutError:
        error = "TIMEOUT"
    except InsufficientEvidence:
        error = "INSUFFICIENT_EVIDENCE"
    except Exception:
        # Exception text can contain request URLs, credentials and user content.
        error = "ADAPTER_ERROR"

    outcome = "PASS"
    if error:
        outcome = "EXECUTION_ERROR"
    elif any(not a["passed"] for a in observed.assertions):
        outcome = "BUSINESS_FAIL"
    return Result(execution_id, outcome, observed.assertions, evidence,
                  (monotonic_ns() - start) // 1_000_000, error)
