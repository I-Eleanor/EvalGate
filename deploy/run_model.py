"""Single-use driver for the isolated apps.yaml receiver. No SDK retries."""
import argparse
import asyncio
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import time
import uuid

import httpx
from lab_pipe import pipe, read, send
from model_plan import (CASES, CONFIG, HERE, MANIFEST, MODELS, PARAMS, PLAN,
                        PROMPTS, RULES, SEAL, digest, report, reserve)
from queue_smoke import api
import verify_http as lab


def payload(side, case):
    return dict(model=MODELS[side], messages=[dict(role="system", content=PROMPTS[side]),
                dict(role="user", content=case["text"])], **PARAMS)


def observe(data):
    choice, = data["choices"]
    content = choice["message"]["content"]
    usage = {k: data["usage"][k] for k in ("prompt_tokens", "completion_tokens",
             "prompt_cache_hit_tokens", "prompt_cache_miss_tokens", "total_tokens")}
    assert all(type(v) is int and v >= 0 for v in usage.values())
    assert usage["prompt_tokens"] + usage["completion_tokens"] == usage["total_tokens"]
    assert usage["prompt_cache_hit_tokens"] + usage["prompt_cache_miss_tokens"] == usage["prompt_tokens"]
    assert data["model"] == "deepseek-flash" and choice["finish_reason"] in ("stop", "length")
    assert re.fullmatch("[a-zA-Z0-9-]{8,100}", data["id"])
    route = int(content.strip()) if re.fullmatch("[1-4]", content.strip()) else 0
    return dict(model=data["model"], callId=data["id"], usage=usage, route=route,
                finish=choice["finish_reason"], outputHash=digest(content))


async def predict(client, side, case):
    start = time.monotonic()
    result = dict(sent=True, at=datetime.now(timezone.utc).isoformat())
    try:
        async with asyncio.timeout(RULES["timeoutSeconds"]):
            response = await client.post(RULES["endpoint"], json=payload(side, case))
        result["http"] = response.status_code
        response.raise_for_status()
        result.update(observe(response.json()))
        if result["usage"]["prompt_tokens"] > RULES["inputReserve"] or result["usage"]["completion_tokens"] > 32:
            result["error"] = "EXECUTION_ERROR"
    except (TimeoutError, httpx.TimeoutException):
        result["error"] = "TIMEOUT"
    except (httpx.HTTPError, AssertionError, KeyError, TypeError, ValueError, AttributeError):
        result["error"] = "EXECUTION_ERROR"
    result["ms"] = round((time.monotonic()-start)*1000)
    return result


def register(source):
    targets = api("/projects/targets")
    project = "/projects/" + api("/projects", dict(code="m"+uuid.uuid4().hex,
                                  name="routing-"+source, adapterKey="http-v1"))["id"]
    ids = {}
    for side, m in MANIFEST.items():
        snapshot = dict(contract="http-v1", deployment=m["deployment"], timeoutMs=10000,
                        replay="NEVER", mappingHash=digest(list(m.values())))
        assert targets[side] == snapshot
        ids[side] = api(project+"/versions", dict(label=side, targetRef=side, configSnapshot=snapshot))["id"]
    return project, ids


def reconcile(task, rows):
    path = "/tasks/"+task
    for _ in range(100):
        summary = api(path)
        if summary["status"] == "FINISHED":
            break
        time.sleep(.2)
    assert summary["completed"] == summary["total"] == 2
    units = api(path+"/executions")["items"]
    assert len(units) == 2
    for row, unit in zip(rows, units, strict=True):
        execution = unit["executionId"]
        attempt, = api("/executions/"+execution+"/attempts")["items"]
        e = attempt["evidence"]
        assert e["isolationId"] == row["receipt"] and e["targetRef"] == row["side"]
        assert row["traceId"] == summary["traceId"] == e["traceId"]
        assert row["attemptId"] == unit["finalAttemptId"] == e["attemptId"]
        state = "TIMEOUT" if attempt["errorCode"] == "TIMEOUT" else attempt["outcome"]
        if row.get("error"):
            assert state == row["error"]
        else:
            rule, = attempt["assertions"]
            assert rule["actual"] == row["route"] and rule["expected"] == row["expected"]
            assert state == ("PASS" if row["route"] == row["expected"] else "BUSINESS_FAIL")
        lab.replay_result(attempt, execution)
        row.update(state=state, execution=execution, platformRole=unit["role"], fingerprint=e["fingerprint"],
                   platformMs=attempt["timings"]["durationMs"], assertions=attempt["assertions"], replay=200)


async def run(client, output):
    source = "live" if client else "control"
    project, ids = register(source)
    lab.lab[-1] = str(HERE / "apps.yaml")
    records = []
    seen = set()
    with output.open("x", encoding="utf8") as archive:
        async with pipe(*lab.lab, "exec", "-T", "eg-apps", "python", "-u", "/receiver.py") as proc:
            assert (await proc.stdout.readline()).strip() == b"ready"
            for offset in range(0, len(PLAN) if client else 4, 2):
                pair = PLAN[offset:offset+2]
                case_id, repeat, first = pair[0]
                case = next(c for c in CASES if c["id"] == case_id) if client else dict(id=0, route=1)
                inputs = dict(scenario=case["id"], iteration=repeat)
                name = f"case-{case['id']}-{repeat}"
                scenario = dict(caseKey=name, input=inputs, expected=dict(route=case["route"]),
                                fixtureRef="none", severity="CRITICAL", replayPolicy="NEVER")
                suite = api(project+"/suites", dict(suiteKey=name, revision=1,
                            rulesVersion="equals-v1", cases=[scenario]))["id"]
                task = api(project+"/tasks", dict(baselineId=ids[first], candidateId=ids[pair[1][2]],
                           suiteVersionId=suite, repetitions=1))["taskId"]
                trace = api("/tasks/"+task)["traceId"]
                rows = []
                stopped = False
                for _, _, side in pair:
                    req = await read(proc)
                    receipt = req["receipt"]
                    assert req["input"] == inputs and req["traceId"] == trace and receipt not in seen
                    assert req["deployment"] == MANIFEST[side]["deployment"]
                    seen.add(receipt)
                    row = dict(source=source, seal=SEAL, case=case["id"], repeat=repeat, side=side,
                               expected=case["route"], taskId=task, config=CONFIG[side], **req)
                    if stopped:
                        row.update(sent=False, error="EXECUTION_ERROR")
                    elif client:
                        row.update(await predict(client, side, case))
                    else:
                        row.update(sent=False, route=1 if side == "base" else 2)
                    stopped = "error" in row
                    reply = dict(errorCode=row["error"]) if stopped else dict(output=dict(route=row["route"]))
                    send(proc, dict(receipt=receipt, deployment=req["deployment"], **reply))
                    rows.append(row)
                    print(task, side, row.get("http"), row.get("error"), flush=True)
                    # Recover provider receipts even if the callback or local verification fails.
                    with output.with_suffix(".pending").open("a", encoding="utf8") as journal:
                        print(json.dumps(row), file=journal)
                reconcile(task, rows)
                for row in rows:
                    print(json.dumps(row), file=archive, flush=True)
                records.extend(rows)
                if client:
                    report(records, source)
                if stopped:
                    raise SystemExit("technical stop, no retries")
    if client:
        print(json.dumps(report(records, source)))


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--approved-seal")
    parser.add_argument("--credential-file", type=Path)
    args = parser.parse_args()
    assert os.environ["COMPOSE_PROJECT_NAME"].startswith("eg11")
    assert json.loads((HERE/"model-targets.json").read_text()) == MANIFEST
    assert not args.output.with_suffix(".pending").exists()
    if not args.approved_seal:
        return await run(None, args.output)
    if os.getenv("EG_SERIAL") != "1" or not args.credential_file:
        raise SystemExit("need isolated serial worker and approved credential")
    if args.approved_seal != SEAL or reserve() > RULES["maxCny"]*1_000_000 or len(PLAN) != 24:
        raise SystemExit("unapproved plan")
    key, = re.findall(r"(?m)^DEEPSEEK_API_KEY\s*=\s*([^\s#]+)", args.credential_file.read_text(encoding="utf8"))
    key = key.strip("'\"")
    if not re.fullmatch("[a-zA-Z0-9_.-]{16,256}", key):
        raise SystemExit("invalid credential format")
    async with httpx.AsyncClient(headers={"Authorization": "Bearer "+key}, trust_env=False,
                                 timeout=8, follow_redirects=False) as client:
        response = await client.get("https://api.deepseek.com/models")
        assert "deepseek-flash" in [m["id"] for m in response.json()["data"]]
        await run(client, args.output)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable assertions")
    asyncio.run(main())
