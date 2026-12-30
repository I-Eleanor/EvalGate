"""Replay archived rankings. Do not compact raw ranks or count duplicate hits."""
import re

from .core import InsufficientEvidence
from .metrics import scalar

VERSION = "rag-v1"
SIDES = ("left", "right")


def text(value):
    return isinstance(value, str) and scalar(value)


def docs(values, limit):
    return isinstance(values, list) and len(values) <= limit and all(
        text(v) and re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,23}", v) for v in values)


def accepts(x, plan):
    if not isinstance(x, dict) or not isinstance(plan, dict) or plan.keys() != {"k", "relevant"}:
        return False
    fields = {"source", "depth", *SIDES}
    if x.keys() != fields and (x.keys() != fields | {"question", "reference", "leftAnswer", "rightAnswer"}
            or not all(text(x[key]) for key in x.keys() - fields)):
        return False
    gold = plan["relevant"]
    return (text(x["source"]) and type(plan["k"]) is type(x["depth"]) is int
            and 1 <= plan["k"] <= x["depth"] <= 32
            and all(docs(x[s], x["depth"]) for s in SIDES)
            and docs(gold, 32) and len(set(gold)) == len(gold))


def rank(plan, ranking):
    k, gold = plan["k"], plan["relevant"]
    hits = {}
    for index, doc in enumerate(ranking[:k], 1):
        if doc in gold:
            hits.setdefault(doc, index)
    return dict(k=k, total=len(gold), hits=list(hits.values()), first=next(iter(hits.values()), 0))


def valid_judge(j, reference):
    if (not isinstance(j, dict) or j.keys() != {"rubric", "score", "reason", "quote"}
            or j["rubric"] != "support-v1" or j["quote"] != reference):
        return False
    score = j["score"]
    if score == "A":
        return j["reason"] == "insufficient"
    return type(score) is int and 0 <= score <= 2 and j["reason"] == ("unsupported", "partial", "complete")[score]


def score(x, plan, side, output, scope):
    semantic = "reference" in x
    if (side not in SIDES or not isinstance(output, dict)
            or output.keys() != ({"ranking", "judge"} if semantic else {"ranking"})
            or output["ranking"] != x[side]
            or semantic and not valid_judge(output["judge"], x["reference"])):
        raise InsufficientEvidence
    result = rank(plan, x[side])
    yield dict(rule="hit", expected=plan, actual=result, passed=bool(result["hits"]),
               evidenceRef=scope + "#/output/ranking")
    if semantic:
        judge = output["judge"]
        yield dict(rule="support", expected={"rubric": "support-v1", "score": 2},
                   actual=judge, passed=judge["score"] == 2, evidenceRef=scope + "#/output/judge")


def observe(reply, case, scope, obs):
    if (reply.keys() != {"protocol", "deployment", "receipt", "proof", "output"}
            or reply["protocol"] != VERSION or not isinstance(reply["proof"], str)
            or not re.fullmatch("[0-9a-f]{64}", reply["proof"])):
        raise InsufficientEvidence
    side, output = reply["deployment"], reply["output"]
    obs.assertions.extend(score(case.inputs, case.expected, side, output, scope))
    obs.facts.update(status=200, deployment=side, receipt=scope, proof=reply["proof"], output=output)
