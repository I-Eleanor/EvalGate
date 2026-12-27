import asyncio

import pytest

from evalgate.adapters.trip_fixture import sample
from evalgate.core import evaluate
from evalgate.samples import REGISTRY


def execute(version):
    return asyncio.run(evaluate("1", "a", sample(version), REGISTRY))


def test_same_name_different_ids():
    result = execute("baseline")
    assert result.outcome == "PASS"
    assert result.evidence["facts"]["visits"] == {"poi-1": [1], "poi-2": [1], "poi-3": [2]}


@pytest.mark.parametrize("version", ["alias", "unique-alias"])
def test_alias_conflict(version):
    result = execute(version)
    assert result.outcome == "BUSINESS_FAIL"
    failures = [a for a in result.assertions if not a["passed"]]
    assert failures == [dict(rule="cross_day_duplicates", expected=[],
                             actual=[{"id": "poi-1", "days": [1, 2]}], passed=False)]
    assert result.evidence["fixtureHash"] == execute("baseline").evidence["fixtureHash"]


@pytest.mark.parametrize("version", ["ambiguous", "unknown", "inconsistent"])
def test_uncertain_identity(version):
    result = execute(version)
    assert result.outcome == "EXECUTION_ERROR"
    assert result.errorCode == "INSUFFICIENT_EVIDENCE"
    assert result.evidence["facts"]["unresolvedDay"] == 2


@pytest.mark.parametrize("version", ["short", "empty-day"])
def test_bad_shape(version):
    assert execute(version).outcome == "BUSINESS_FAIL"


def test_timeout():
    result = execute("timeout")
    assert result.outcome == "EXECUTION_ERROR" and result.errorCode == "TIMEOUT"
    assert result.evidence["facts"] == {"stage": "plan"}


def test_reordered_candidate_has_distinct_plan_without_duplicates():
    result = execute("reordered")
    assert result.outcome == "PASS"
    assert result.evidence["facts"]["visits"] == {"poi-1": [2], "poi-2": [2], "poi-3": [1]}
    assert result.evidence["fixtureHash"] == execute("baseline").evidence["fixtureHash"]
