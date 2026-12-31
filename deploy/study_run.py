"""Private single-use provider transport. No CLI that can infer consent or auto-resume."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import time

import httpx

from study import (ROOT, LIMITS, design, digest, execute, model_for, report, require,
                   verify_seal, worksheet)
from study_replay import export


def observe(data, ms, at):
    choice, = data["choices"]
    usage = data["usage"]
    x, y, hit, miss, total = (usage[k] for k in ("prompt_tokens", "completion_tokens",
                               "prompt_cache_hit_tokens", "prompt_cache_miss_tokens", "total_tokens"))
    require(all(type(n) is int and n >= 0 for n in (x,y,hit,miss,total))
            and x == hit+miss and total == x+y, "bad usage")
    require(re.fullmatch("[a-zA-Z0-9_-]{8,128}", data["id"]), "bad receipt")
    return dict(raw=choice["message"]["content"], responseModel=data["model"], id=data["id"],
                input=x, output=y, cacheHit=hit, finish=choice["finish_reason"], at=at, ms=ms)


def send(client, seal, slot, messages):
    plan = seal["plan"]
    side = slot[2]
    limit = LIMITS["judge" if side in ("ab","ba") else "model"][1]
    payload = dict(model=model_for(seal, side), messages=messages, max_tokens=limit, **plan["params"])
    start = time.monotonic()
    at = datetime.now(timezone.utc).isoformat()
    try:
        response = client.post(plan["endpoint"], json=payload)
        response.raise_for_status()
    except httpx.TimeoutException:
        raise TimeoutError() from None
    return observe(response.json(), round((time.monotonic()-start)*1000), at)


def start(cases, seal, approval, credential_file=None, *, api_key=None):
    """Operator supplies the exact externally authorized digest. No overrides after sealing."""
    plan = design(cases)
    verify_seal(plan, seal)
    require(approval == digest(seal), "approval mismatch")
    require((credential_file is None) != (api_key is None), "supply one credential source")
    if credential_file is not None:
        path = Path(credential_file).resolve()
        require(not path.is_relative_to(ROOT), "credential must be outside the repository")
        api_key, = re.findall(r"(?m)^DEEPSEEK_API_KEY=([a-zA-Z0-9_.-]{16,256})\s*$", path.read_text(encoding="utf-8-sig"))
    require(isinstance(api_key, str) and re.fullmatch("[a-zA-Z0-9_.-]{16,256}", api_key), "invalid credential")
    # One location per reviewed design, independent of output/credential paths.
    run = ROOT.parent / "eg20-local" / digest(plan)
    run.mkdir(parents=True, exist_ok=False)
    (run/"manifest.json").write_text(json.dumps(seal, ensure_ascii=False), encoding="utf8")
    (run/"cases.json").write_text(json.dumps(cases, ensure_ascii=False), encoding="utf8")
    with httpx.Client(headers={"Authorization": "Bearer "+api_key}, timeout=plan["timeoutSeconds"],
                      follow_redirects=False, trust_env=False) as client:
        listing = client.get("https://api.deepseek.com/models")
        listing.raise_for_status()
        require(set(seal["models"].values()) <= {m["id"] for m in listing.json()["data"]}, "model unavailable")
        execute(cases, plan, run/"journal.jsonl", lambda slot, req: send(client, seal, slot, req), seal)
    return summarize(run, approval)


def summarize(run, approval):
    """Offline only. Verify original manifest, ordered intentions and receipts before deriving files."""
    def read(name):
        return json.loads((run/name).read_text(encoding="utf8"))
    seal, cases = read("manifest.json"), read("cases.json")
    plan = design(cases)
    require(digest(seal) == approval, "wrong approval")
    verify_seal(plan, seal)
    events = [json.loads(s) for s in (run/"journal.jsonl").read_text(encoding="utf8").splitlines()]
    require(events[0] == dict(source="archive", design=digest(plan), seal=approval), "wrong journal")
    rows = []
    for i in range(1, len(events), 2):
        pending = events[i]["pending"]
        row = events[i+1]["receipt"] if i+1 < len(events) else pending | {"error":"EXECUTION_ERROR"}
        require(all(row[k] == v for k,v in pending.items()), "journal mismatch")
        rows.append(row)
    result = report(cases, plan, rows, seal)
    index = {tuple(row["slot"]): row for row in rows}
    if len(rows) == len(plan["order"]) and "error" not in rows[-1]:
        archive, dataset = export(cases, plan["order"], index)
        sheet = worksheet(cases, plan, index)
        for name, data in [("observations.json", archive), ("blind.json", sheet)]:
            (run/name).write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")
        (run/"import.jsonl").write_text("".join(json.dumps(x)+"\n" for x in dataset), encoding="utf8")
    return result
