import asyncio
import json
from collections import Counter
from dataclasses import asdict, replace

import pytest

from evalgate.core import evaluate
from evalgate.samples import CASES, REGISTRY, main


@pytest.mark.parametrize("field", ["case_key", "version", "fixture_ref", "rules_version"])
def test_unsupported_metadata_is_not_echoed(field):
    case = replace(CASES[0], **{field: "private-canary"})
    result = asyncio.run(evaluate("1", "test", case, REGISTRY))
    assert result.errorCode == "UNSUPPORTED_SCENARIO"
    assert "private-canary" not in json.dumps(asdict(result))


def test_report_is_reproducible_and_redacted(capsys):
    def report():
        asyncio.run(main())
        content = capsys.readouterr().out
        for excluded in ("access_key", "brush stopped", "Harbour", "client_message_id"):
            assert excluded not in content
        rows = [json.loads(line) for line in content.splitlines()]
        for row in rows:
            assert row.pop("durationMs") >= 0
            assert row["usage"] is None
            assert len(row["evidence"]["fixtureHash"]) == 64
        return rows

    rows = report()
    assert rows == report()
    assert Counter(row["outcome"] for row in rows) == {
        "PASS": 3, "BUSINESS_FAIL": 7, "EXECUTION_ERROR": 6,
    }
    assert len({row["executionId"] for row in rows}) == len(CASES)


def test_isolated_concurrent_runs():
    async def batch():
        return await asyncio.gather(*(evaluate(str(i), f"session-{i}", case, REGISTRY)
                                      for i, case in enumerate(CASES)))

    results = asyncio.run(batch())
    assert [r.outcome for r in results].count("PASS") == 3
    assert all("session-" not in json.dumps(asdict(r)) for r in results)
