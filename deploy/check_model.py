"""Reconcile the archived live run offline. Costs are list-price estimates."""
from datetime import datetime
from decimal import Decimal
import json
from model_plan import CASES, HERE, MANIFEST, PLAN, digest, report, reserve


def verify(rows):
    assert len(rows) == len(PLAN) == 24
    summary = report(rows, "live")
    assert json.loads((HERE/"model-targets.json").read_text()) == MANIFEST
    labels = {c["id"]: c["route"] for c in CASES}
    for field in ("taskId", "traceId"):
        assert len({r[field] for r in rows}) == 12
        assert all(a[field] == b[field] for a, b in zip(rows[::2], rows[1::2]))
    for field in ("attemptId", "receipt", "execution", "callId"):
        assert len({r[field] for r in rows}) == 24
    previous = None
    for i, r in enumerate(rows):
        case, repeat, side = PLAN[i]
        assert (r["case"], r["repeat"], r["side"]) == PLAN[i]
        assert r["platformRole"] == ("BASELINE" if i % 2 == 0 else "CANDIDATE")
        assert r["input"] == dict(scenario=case, iteration=repeat)
        m = MANIFEST[side]
        assert r["deployment"] == m["deployment"]
        snapshot = dict(contract="http-v1", deployment=m["deployment"], timeoutMs=m["timeoutMs"],
                        replay="NEVER", mappingHash=digest(list(m.values())))
        assert r["fingerprint"] == digest(["http-v1", side, snapshot])
        assert r["http"] == r["replay"] == 200 and r["sent"] is True
        assert r["ms"] >= 0 and r["platformMs"] >= 0
        at = datetime.fromisoformat(r["at"])
        assert previous is None or previous < at
        previous = at
        assert r["expected"] == labels[case] and r["state"] in ("PASS", "BUSINESS_FAIL")
        assert r["assertions"] == [dict(rule="route", expected=labels[case], actual=r["route"],
                                         passed=r["route"] == labels[case])]
        assert r["finish"] == "stop" and r["outputHash"] == digest(str(r["route"]))
        usage = r["usage"]
        assert all(type(n) is int and n >= 0 for n in usage.values())
        assert usage["total_tokens"] == usage["prompt_tokens"] + usage["completion_tokens"]
        assert usage["prompt_tokens"] == usage["prompt_cache_hit_tokens"] + usage["prompt_cache_miss_tokens"]
        assert usage["prompt_tokens"] <= 2048 and usage["completion_tokens"] <= 32
    for side in MANIFEST:
        us = [r["usage"] for r in rows if r["side"] == side]
        hit = sum(u["prompt_cache_hit_tokens"] for u in us)
        miss = sum(u["prompt_cache_miss_tokens"] for u in us)
        generated = sum(u["completion_tokens"] for u in us)
        price = (hit*Decimal("0.04") + miss*2 + generated*8)
        assert price <= reserve()/2
        summary[side].update(cacheHits=hit, peakEstimateCny=str(price/1_000_000))
    return summary


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable assertions")
    path = HERE.parent/"docs/evidence/11-model.jsonl"
    print(json.dumps(verify([json.loads(line) for line in path.read_bytes().splitlines()]), indent=2))
