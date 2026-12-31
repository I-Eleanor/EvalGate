"""Local-only verification and controlled projection of a complete study. Never calls a model."""
import argparse
import json
from pathlib import Path

from check_study import EVIDENCE, read, recompute, supplement, reconcile, charges
from study import ROOT, blind, decode, digest, panel_item, require, worksheet
from study_judge import audit_fields, prepare
from study_run import summarize


def project(cases, index, followup=None):
    result = []
    for (k, repeat, side), row in (followup or index).items():
        item = {name:row[name] for name in ("source","slot","seal","model","responseModel","request",
                                            "input","output","cacheHit","finish","ms","at")}
        item.update(id=digest(row["id"]), responseHash=digest(row["raw"]))
        if side in ("ab","ba"):
            _, ref, _ = panel_item(cases, index, k)
            item.update(audit_fields(row["raw"],ref,followup is not None))
        else:
            obs = decode(k, row["raw"])
            expected = dict(tag=cases[k]["tag"], value=cases[k]["value"], format="typed")
            item["failed"] = [f for f in expected if expected[f] != obs[f]]
        result.append(item)
    return result


def release(run, labels):
    require(not run.resolve().is_relative_to(ROOT), "private workspace required")
    seal = read(EVIDENCE/"manifest.json")
    full = summarize(run, seal["seal"])
    require(all(x["planned"] == x["known"] for x in full["usage"].values()), "incomplete study")
    plan, cases = seal["manifest"]["plan"], read(run/"cases.json")
    events = (run/"journal.jsonl").read_text(encoding="utf8").splitlines()
    rows = [json.loads(s)["receipt"] for s in events[2::2]]
    index = {tuple(r["slot"]):r for r in rows}
    public = project(cases, index)
    sheet = worksheet(cases, plan, index)
    require(sheet == read(run/"blind.json"), "worksheet changed")
    ai = read(run/"assistant-only.json")
    require(labels["source"] in ("partial-human-blind","human-blind") and ai["source"]=="assistant-only",
            "keep human and AI assessments separate")
    require(labels["worksheet"] == ai["worksheet"] == digest(sheet), "different review forms")
    audit = dict(worksheet=digest(sheet), detail=[
        dict(case=k, answer=i, human=h, assistant=a)
        for (k,i,_), h,a in zip(blind(cases,plan,index), labels["scores"], ai["scores"], strict=True)])
    result = recompute(seal, public, audit)
    revised = read(EVIDENCE/"judge-plan.json")
    follow, _ = prepare(run,seal["seal"])
    require(digest(follow)==revised["seal"], "changed follow-up")
    events = [json.loads(line) for line in (run/"judge-followup.jsonl").read_text(encoding="utf8").splitlines()]
    require(len(events)==49 and events[0]==dict(seal=revised["seal"],manifest=revised["manifest"]), "wrong journal")
    panel = {}
    for pending, receipt in zip(events[1::2],events[2::2],strict=True):
        item = receipt["receipt"]
        require(all(item[k]==v for k,v in pending["pending"].items()), "pending mismatch")
        panel[tuple(item["slot"])] = item
    second = project(cases,index,panel)
    result["secondJudge"] = supplement(revised, public, second, audit)
    result["cost"] = charges(public + second)
    reconcile(read(EVIDENCE/"platform.json"), public, result)
    for key in ("primary","allPairs","hint"):
        require(all(result[key][k]==v for k,v in full[key].items()), "pair mismatch")
    for side, data in full["usage"].items():
        other = result["usage"][side]
        require(all(data[k]==other[k] for k in ("p95","input","output")), "usage mismatch")
        require(data["estimateMicroCny"]==other["peakMicroCny"], "cost mismatch")
    (run/"report.json").write_text(json.dumps(full,indent=2),encoding="utf8")
    (EVIDENCE/"receipts.jsonl").write_text("".join(json.dumps(item,separators=(",",":"))+"\n"
                                                  for item in public),encoding="utf8")
    (EVIDENCE/"second.jsonl").write_text("".join(json.dumps(item,separators=(",",":"))+"\n"
                                                 for item in second),encoding="utf8")
    for name, obj in (("ratings",audit),("summary",result)):
        (EVIDENCE/f"{name}.json").write_text(json.dumps(obj,indent=2)+"\n",encoding="utf8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(release(args.directory, read(args.directory/"human.json"))))
