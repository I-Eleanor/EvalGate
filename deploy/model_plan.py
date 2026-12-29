"""Sealed routing experiment. Standard library only, no network."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

HERE = Path(__file__).parent
CASES = json.loads((HERE / "holdout.json").read_text(encoding="utf8"))
MODELS = {"base": "deepseek-flash", "hint": "deepseek-flash"}
PROMPT = ("你是共享工坊的工单分流员。按当前待解决事项选一个队列。"
          "1账号权限，2资金或账务，3预约变更，4设备安全。安全风险优先。只输出一个半角数字。")
PROMPTS = {"base": PROMPT, "hint": PROMPT + "先排除已解决或被否定的事项。"}
PARAMS = dict(temperature=0.2, top_p=1, max_tokens=32, stream=False, thinking={"type": "disabled"})
PLAN = [(case["id"], r, side) for i, case in enumerate(CASES) for r in range(1, 4)
        for side in (("base", "hint") if (3*i+r) % 2 else ("hint", "base"))]
RULES = dict(metric="passed/planned", scoring="strip-single-digit-else-0/equals-v1", tools=[],
             endpoint="https://api.deepseek.com/chat/completions", inputReserve=2048,
             maxCny=0.20, timeoutSeconds=8, stop="first technical error or drift; never retry",
             peakMicroCny={"base": [2, 8], "hint": [2, 8]})


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


CONFIG = {s: digest([model, PROMPTS[s], PARAMS, RULES, CASES]) for s, model in MODELS.items()}
SEAL = digest([PLAN, CONFIG])
MANIFEST = {s: dict(host="eg-apps", credentialRef="EG_TARGET_APPS", deployment=s+"-"+fp[:48],
                    timeoutMs=10000) for s, fp in CONFIG.items()}


def reserve():
    return sum(RULES["inputReserve"]*x + PARAMS["max_tokens"]*y
               for _, _, s in PLAN for x, y in [RULES["peakMicroCny"][s]])


def report(rows, source):
    index, receipts, calls = {}, set(), set()
    expected = {c["id"]: c["route"] for c in CASES}
    for row in rows:
        key = row["case"], row["repeat"], row["side"]
        if key in index and row == index[key]:
            continue
        if (len(index) >= len(PLAN) or key != PLAN[len(index)] or row["seal"] != SEAL or row["source"] != source
                or row["receipt"] in receipts or row["config"] != CONFIG[key[2]]):
            raise ValueError("wrong order, duplicate or drift")
        receipts.add(row["receipt"])
        if row.get("callId"):
            if row["callId"] in calls:
                raise ValueError("reused provider response")
            calls.add(row["callId"])
        state = row["state"]
        if state in ("PASS", "BUSINESS_FAIL"):
            if ((row["route"] == expected[key[0]]) != (state == "PASS")
                    or (source == "live" and (not row.get("callId") or row["model"] != MODELS[key[2]]))):
                raise ValueError("inconsistent business observation")
        elif state not in ("TIMEOUT", "EXECUTION_ERROR", "MISSING"):
            raise ValueError("invalid state")
        index[key] = row

    def state(k):
        return index.get(k, {}).get("state", "MISSING")

    def side_summary(s):
        keys = [k for k in PLAN if k[2] == s]
        data = [index[k] for k in keys if k in index]
        counts = Counter(map(state, keys))
        times = [r["ms"] for r in data if r.get("ms") is not None]
        usage = [r["usage"] for r in data if r.get("usage")]
        return dict(planned=len(keys), counts=counts, rate=counts["PASS"]/len(keys),
                    calls=sum(r["sent"] for r in data), usageKnown=len(usage),
                    tokens={k: sum(u[k] for u in usage) for k in ("prompt_tokens", "completion_tokens")}
                    if usage else None, actualCny=None,
                    latencyMs=[min(times), median(times), max(times)] if times else None,
                    sequences={c["id"]: [state(k) for k in keys if k[0] == c["id"]] for c in CASES})

    pairs = Counter(dict(improved=0, regressed=0, unchanged=0, incomparable=0))
    for c, r, s in PLAN:
        if s == "base":
            a, b = state((c, r, s)), state((c, r, "hint"))
            if {a, b} <= {"PASS", "BUSINESS_FAIL"}:
                pairs["unchanged" if a == b else "improved" if b == "PASS" else "regressed"] += 1
            else:
                pairs["incomparable"] += 1
    return dict(source=source, seal=SEAL, pairs=pairs, **{s: side_summary(s) for s in MODELS})


if __name__ == "__main__":
    print(json.dumps(dict(seal=SEAL, data=digest(CASES), config=CONFIG, reserveMicroCny=reserve())))
