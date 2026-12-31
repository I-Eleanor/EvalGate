"""Produce the metrics-v2 import and the separate read-only simulation archive."""
import json
from pathlib import Path
import sys

from study import ROOT, decode, digest, estimate, require


def export(cases, slots, responses):
    archive, dataset = {}, []
    for k, r, s in slots:
        if s != "a":
            continue
        key = f"{k}-{r}"
        require(key not in archive, "duplicate pair")
        sides = archive[key] = {}
        for side in "ab":
            row = responses.get((k, r, side))
            if not row or "error" in row:
                continue  # a missing observation is never filled with a synthetic answer
            require(row["source"] in ("simulation", "archive"), "unknown evidence source")
            measurement = dict(sample=k, iteration=r, source=row["source"], ms=row["ms"],
                               input=row["input"], output=row["output"],
                               microCny=estimate(row))
            sides["study-"+side] = dict(**decode(k, row["raw"]), measurement=measurement)
        expected = {field: dict(op="exact-v1", field=field, value=value)
                    for field, value in [("tag", cases[k]["tag"]), ("value", cases[k]["value"]), ("format", "typed")]}
        dataset.append(dict(caseKey=key, severity="CRITICAL", input=dict(sample=k, iteration=r), expected=expected))
    fingerprint = digest(archive).translate(str.maketrans("0123456789abcdef","abcdefghijklmnop"))
    for row in dataset:
        row["input"]["archive"] = fingerprint
    return archive, dataset


def demo():
    # Three public software fixtures. Neither input nor answer is taken from the private holdout.
    cases = {"Sdemo": dict(tag="blue", value=3), "Rdemo": dict(tag="A", value=8), "Tdemo": dict(tag="list", value=11)}
    slots = [(k, r, side) for k in cases for r in range(1, 4 if k == "Tdemo" else 2) for side in "ab"]
    responses = {}
    for i, slot in enumerate(slots):
        k, _, side = slot
        obj = cases[k].copy()
        if k == "Rdemo":
            obj["answer"] = "八"
            if side == "b":
                obj["tag"] = "B"  # a plausible answer cannot override a wrong citation
        if k == "Sdemo" and side == "a":
            obj["value"] = 4
        responses[slot] = dict(source="simulation", raw=json.dumps(obj), ms=50+i, input=20+i, output=10)
    return export(cases, slots, responses)


def scale(folder):
    """100 public development keys, intentionally unrelated to the private problem set."""
    folder.mkdir(exist_ok=False)
    cases = {f"D{i:03}":dict(tag="demo", value=i) for i in range(100)}
    slots = [(k, r, s) for i,k in enumerate(cases) for r in range(1,4 if i < 20 else 2) for s in "ab"]
    responses = {slot:dict(raw=json.dumps(cases[slot[0]]), ms=100+i//2, input=20, output=10,
                           source="simulation") for i,slot in enumerate(slots)}
    archive, dataset = export(cases, slots, responses)
    (folder/"scale.json").write_text(json.dumps(archive), encoding="utf8")
    (folder/"scale.jsonl").write_text("".join(json.dumps(row)+"\n" for row in dataset), encoding="utf8")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--scale":
        scale(Path(sys.argv[2]))
        raise SystemExit()
    archive, dataset = demo()
    Path(__file__).with_name("study-demo.json").write_text(json.dumps(archive, indent=2)+"\n", encoding="utf8")
    (ROOT / "web/public/study.jsonl").write_text("".join(json.dumps(x)+"\n" for x in dataset), encoding="utf8")
