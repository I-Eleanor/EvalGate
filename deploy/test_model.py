import asyncio
import httpx
import pytest

from model_plan import CASES, CONFIG, MODELS, PLAN, PROMPTS, SEAL, report, reserve
from run_model import observe, payload, predict


def sample(i, state):
    case, repeat, side = PLAN[i]
    expected = next(c["route"] for c in CASES if c["id"] == case)
    return dict(case=case, repeat=repeat, side=side, config=CONFIG[side], source="test", seal=SEAL,
                receipt=str(i), sent=False, route=expected if state == "PASS" else 0, state=state)


def test_plan():
    assert reserve() == 104448
    assert len(PLAN) == len(set(PLAN)) == 24
    assert [s for _, _, s in PLAN[::2]] == ["base", "hint"]*6
    assert set(MODELS.values()) == {"deepseek-flash"}
    assert PROMPTS["hint"] == PROMPTS["base"]+"先排除已解决或被否定的事项。"
    for c in CASES:
        a, b = [payload(s, c) for s in MODELS]
        a["messages"][0] = b["messages"][0]
        assert a == b and a["messages"][1]["content"] == c["text"]


def test_reversed_platform_roles_do_not_reverse_effect():
    rows = [sample(i, state) for i, state in enumerate(
        ["PASS", "PASS", "BUSINESS_FAIL", "PASS"])]
    # Second pair submitted hint first. Only the candidate configuration failed.
    result = report(rows, "test")
    assert result["pairs"] == dict(improved=0, regressed=1, unchanged=1, incomparable=10)


def test_denominators_replay_and_partial_pairs():
    rows = [sample(i, state) for i, state in enumerate(
        ["BUSINESS_FAIL", "PASS", "BUSINESS_FAIL", "PASS", "PASS", "PASS", "TIMEOUT", "EXECUTION_ERROR"])]
    summary = report(rows + rows, "test")
    assert summary["pairs"] == dict(improved=1, regressed=1, unchanged=1, incomparable=9)
    assert summary["base"]["rate"] == 2/12
    assert summary["hint"]["counts"]["TIMEOUT"] == 1
    assert summary["base"]["counts"]["MISSING"] == 8
    assert summary["hint"]["actualCny"] is None


@pytest.mark.parametrize("change", [dict(source="live"), dict(repeat=3), dict(config="drift"),
                                    dict(state="PASS"), dict(receipt="0")])
def test_reject_mixed_or_conflicting_evidence(change):
    with pytest.raises(ValueError):
        report([sample(0, "PASS"), sample(1, "BUSINESS_FAIL") | change], "test")


def test_output_whitelist():
    data = dict(id="test-receipt", model="deepseek-flash", usage=dict(prompt_tokens=8, total_tokens=9,
                completion_tokens=1, prompt_cache_hit_tokens=0, prompt_cache_miss_tokens=8),
                choices=[dict(message=dict(content="private-marker"), finish_reason="stop")])
    observation = observe(data)
    assert "private-marker" not in str(observation) and observation["route"] == 0


@pytest.mark.parametrize("status", [302, 401, 429, 500, None])
def test_no_retries_or_redirects(status):
    calls = []

    def fail(request):
        calls.append(request)
        if status is None:
            raise httpx.ReadTimeout("timeout")
        return httpx.Response(status, headers={"Location": "https://example.invalid/"})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(fail)) as client:
            return await predict(client, "base", dict(text="test"))

    assert asyncio.run(run())["error"] == ("TIMEOUT" if status is None else "EXECUTION_ERROR")
    assert len(calls) == 1
