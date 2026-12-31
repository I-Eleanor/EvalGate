"""Recompute released counts without private prompts, provider IDs, credentials or network."""
from collections import Counter
from datetime import datetime, timezone, timedelta
from hashlib import sha256
import json
import math
from pathlib import Path

from study import ROOT, bounds, digest, estimate, model_for, require, verify_provider, validate_receipt

EVIDENCE = ROOT / "docs/evidence/20"


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def recompute(sealed, receipts, ratings=None):
    seal = sealed["manifest"]
    require(digest(seal) == sealed["seal"], "wrong manifest")
    for filename, fingerprint in seal["plan"]["code"].items():
        require(Path(filename).name == filename and filename in {"study.py","study_replay.py","study_run.py"},
                "unexpected file")
        raw = Path(__file__).with_name(filename).read_text(encoding="utf8")
        require(sha256(raw.encode()).hexdigest() == fingerprint, "sealed implementation changed")
    slots = seal["plan"]["order"]
    require(len(slots) == len(receipts) == 314, "incomplete release")
    require(Counter(r["model"] for r in receipts) == seal["calls"], "provider count mismatch")
    seen = set()
    index, requests = {}, {}
    for row, slot in zip(receipts, slots, strict=True):
        require(slot == row["slot"] and row["source"] == "archive" and tuple(slot) not in index, "slot drift")
        require(row["model"] == model_for(seal, slot[2]), "model drift")
        if slot[2] in ("ab", "ba"):
            require(len(row["ratings"]) == 2 and all((type(v) is int and v in range(3)) or
                    v in ("A","invalid") for v in row["ratings"]), "bad rating")
        elif slot[2] in ("a", "b"):
            if (slot[0],slot[1]) in requests:
                require(requests[slot[0],slot[1]] == row["request"], "paired request mismatch")
            requests[slot[0],slot[1]] = row["request"]
        validate_receipt(dict(row, raw=row["responseHash"]), slot, seen)
        verify_provider(row, seal)
        if slot[2] in ("a", "b", "hint"):
            require(set(row["failed"]) <= {"tag","value","format"}, "unknown assertion")
        index[tuple(slot)] = row

    def pairs(keys, candidate="b"):
        counts = Counter(improved=0, regressed=0, unchanged=0, incomparable=0)
        for k,r in keys:
            a,b = [not index[k,r,side]["failed"] for side in ("a",candidate)]
            counts["unchanged" if a == b else "improved" if b else "regressed"] += 1
        return dict(counts, planned=len(keys),
                    baselinePass=sum(not index[k,r,"a"]["failed"] for k,r in keys),
                    candidatePass=sum(not index[k,r,candidate]["failed"] for k,r in keys))

    primary = [(k,r) for k,r,s in slots if s == "a" and r == 1]
    require(len(primary) == len(set(primary)) == 100, "sample drift")
    main = pairs(primary)
    main.update(ci95=bounds(main["improved"], main["regressed"], 100),
                delta=(main["improved"]-main["regressed"])/100)
    usage = {}
    for group in ("a","b","hint","judge"):
        data = [row for (_,_,s),row in index.items() if ("judge" if s in ("ab","ba") else s) == group]
        latency = sorted(row["ms"] for row in data)
        usage[group] = dict(calls=len(data), p95=latency[math.ceil(.95*len(data))-1],
                            input=sum(x["input"] for x in data), output=sum(x["output"] for x in data),
                            cacheHit=sum(x["cacheHit"] for x in data), actualCny=None,
                            peakMicroCny=sum(estimate(x) for x in data))
    require(sum(v["peakMicroCny"] for v in usage.values()) <= seal["ceiling"], "budget drift")
    repeats = seal["plan"]["repeats"]
    require(len(set(repeats)) == 20, "repeat drift")
    result = dict(primary=main, allPairs=pairs([(k,r) for k,r,s in slots if s=="a"]),
                  strata={g:pairs([(k,r) for k,r in primary if k.startswith(g)]) for g in "SRT"},
                  hint=pairs([(k,r) for k,r,s in slots if s=="hint"], "hint"),
                  statusChanges={s:sum(len({bool(index[k,r,s]["failed"]) for r in (1,2,3)}) > 1
                                       for k in repeats) for s in "ab"}, usage=usage)
    if ratings is not None:
        result["originalJudge"] = calibration(index, ratings)
    return result


def calibration(index, labels):
    rows = labels["detail"]
    require(len(rows) == len({(x["case"],x["answer"]) for x in rows}) == 24, "blind denominator")
    for row in rows:
        for field in ("human", "assistant"):
            v = row[field]
            require((field == "human" and v is None) or type(v) is int and v in range(3), "invalid label")
        require(row["answer"] in (0,1), "bad position")
    result = {}
    for group in ("samples","controls"):
        subset = [x for x in rows if x["case"].startswith("R") == (group=="samples")]
        require(len(subset)==(20 if group=="samples" else 4), "wrong population")
        counts = Counter(answers=len(subset), judgments=len(subset)*2, invalid=0, abstained=0,
                         comparable=0, changed=0, firstHigher=0, secondHigher=0, humanLabels=0,
                         missingHuman=0, unsupported=0, humanForward=0, humanReverse=0,
                         assistantForward=0, assistantReverse=0, humanValid=0, diagnosticChanges=0)
        for x in subset:
            k, i = x["case"], x["answer"]
            a, b = index[k,1,"ab"], index[k,1,"ba"]
            f, r = a["ratings"][i], b["ratings"][1-i]
            counts["invalid"] += (f,r).count("invalid")
            counts["abstained"] += (f,r).count("A")
            counts["unsupported"] += (f,r).count(0)
            counts["missingHuman" if x["human"] is None else "humanLabels"] += 1
            for field in ("human","assistant"):
                counts[field+"Forward"] += f == x[field]
                counts[field+"Reverse"] += r == x[field]
            if type(f) is int and type(r) is int:
                counts["comparable"] += 1
                counts["humanValid"] += x["human"] is not None
                counts["changed"] += f != r
                first, second = (r,f) if i else (f,r)
                counts["firstHigher"] += first > second
                counts["secondHigher"] += first < second
            raw = a["diagnostic"][i], b["diagnostic"][1-i]
            counts["diagnosticChanges"] += all(type(v) is int for v in raw) and raw[0]!=raw[1]
        result[group] = dict(counts)
    return result


def supplement(plan, original, receipts, labels):
    manifest = plan["manifest"]
    require(digest(manifest)==plan["seal"] and manifest["parent"]==original[0]["seal"], "wrong supplement")
    require(manifest["source"]==sha256(Path(__file__).with_name("study_judge.py").read_text(
        encoding="utf8").encode()).hexdigest(), "supplement implementation changed")
    require(manifest["worksheet"]==labels["worksheet"], "different worksheet")
    require(manifest["slots"]==[r["slot"] for r in original if len(r["slot"][2])==2], "panel changed")
    require(len(receipts)==24 and manifest["used"]==sum(estimate(r) for r in original), "incomplete receipts")
    seen = {r["id"] for r in original}
    for r,slot,req in zip(receipts,manifest["slots"],manifest["inputs"],strict=True):
        require(r["slot"]==slot and r["request"]==req and r["seal"]==plan["seal"], "wrong request")
        require(r["model"]==r["responseModel"]=="deepseek-flash" and r["source"]=="archive", "model drift")
        validate_receipt(dict(r,raw=r["responseHash"]), slot, seen)
    usage = dict(calls=len(receipts), p95=sorted(r["ms"] for r in receipts)[22],
                 peakMicroCny=sum(estimate(r) for r in receipts), actualCny=None)
    for field in ("input","output","cacheHit"):
        usage[field] = sum(r[field] for r in receipts)
    require(usage["peakMicroCny"]<=manifest["reserve"]<=150000 and
            manifest["used"]+usage["peakMicroCny"]<=2400000, "budget drift")
    return dict(usage=usage, **calibration({tuple(r["slot"]):r for r in receipts},labels))


def charges(rows):
    # Historical price window in Beijing, 2026-12-31. Integer hundredths of a micro-yuan.
    require(len(rows)==len({r["id"] for r in rows})==338, "repeated receipt")
    total = 0
    for row in rows:
        at = datetime.fromisoformat(row["at"]).astimezone(timezone(timedelta(hours=8)))
        require(at.date().isoformat()=="2026-12-31" and at.hour==22, "unpriced time")
        hit, miss, output = {"deepseek-flash":(2,100,400),"deepseek-v4-pro":(15,450,1350)}[row["model"]]
        require(0<=row["cacheHit"]<=row["input"], "bad cache count")
        total += row["cacheHit"]*hit + (row["input"]-row["cacheHit"])*miss + row["output"]*output
    return dict(requests=len(rows), input=sum(x["input"] for x in rows),output=sum(x["output"] for x in rows),
                hit=sum(x["cacheHit"] for x in rows), peakUncachedCny=sum(estimate(r) for r in rows)/1e6,
                offPeakCny=total/1e8, actualCny=None)


def reconcile(platform, receipts, result):
    require(platform["source"] == "archive" and platform["restartMatched"] is True and
            platform["orderedObservationsMatched"] is True and platform["verified"] == 280,
            "platform evidence incomplete")
    failures = {tuple(r["slot"]):set(r["failed"]) for r in receipts if r["slot"][2] in ("a","b")}
    regression = any(failures[k,r,"b"]-failures[k,r,"a"] for k,r,s in failures if s == "a")
    require(platform["verdict"] == ("BLOCK" if regression else "REVIEW"), "gate mismatch")
    for i,s in enumerate(("a","b")):
        usage = result["usage"][s]
        require(platform["totals"][i][1:] == ["存档","100","140","0",str(usage["p95"]),str(usage["input"]),
                str(usage["output"]),f'{usage["peakMicroCny"]/1e6:.6f}'], "platform usage mismatch")


if __name__ == "__main__":
    receipts = [json.loads(line) for line in (EVIDENCE/"receipts.jsonl").read_text(encoding="utf8").splitlines()]
    release = recompute(read(EVIDENCE/"manifest.json"), receipts, read(EVIDENCE/"ratings.json"))
    second = [json.loads(line) for line in (EVIDENCE/"second.jsonl").read_text(encoding="utf8").splitlines()]
    release["secondJudge"] = supplement(read(EVIDENCE/"judge-plan.json"), receipts, second, read(EVIDENCE/"ratings.json"))
    release["cost"] = charges(receipts + second)
    require(release == read(EVIDENCE/"summary.json"), "public summary mismatch")
    reconcile(read(EVIDENCE/"platform.json"), receipts, release)
    print(json.dumps(release))
