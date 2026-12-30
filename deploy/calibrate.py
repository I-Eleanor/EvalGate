"""Offline paired audit. Only the double receives answers, never the human labels."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from evalgate.rag import valid_judge
from mock_judge import judge


def mock_pair(question, reference, answers):
    return [judge(question, reference, a) for a in answers]


def audit(panel, compare=mock_pair):
    q, ref = panel["question"], panel["reference"]
    labels = panel["labels"]
    if len(labels) < 2 or len(labels) % 2 or any(type(r["human"]) is not int or
                                                r["human"] not in range(3) for r in labels):
        raise ValueError("expected pairs of human ratings")
    cases = []
    for i in range(0, len(labels), 2):
        pair = labels[i:i+2]
        answers = [r["answer"] for r in pair]
        def run(order):
            response = compare(q, ref, order)
            if not isinstance(response, list) or len(response) != 2:
                return ["invalid"] * 2
            return [r["score"] if valid_judge(r, ref) else "invalid" for r in response]
        forward = run(answers.copy())
        reverse = run(answers[::-1])[::-1]
        for row, a, b in zip(pair, forward, reverse):
            cases.append(dict(human=row["human"], forward=a, reversed=b))
    return dict(n=len(cases), exact=sum(r["forward"] == r["human"] for r in cases),
                changes=sum(r["forward"] != r["reversed"] for r in cases),
                abstentions=sum(r[k] == "A" for r in cases for k in ("forward", "reversed")),
                invalid=sum(r[k] == "invalid" for r in cases for k in ("forward", "reversed")), cases=cases)


if __name__ == "__main__":
    panel = json.loads(Path(__file__).with_name("human.json").read_text(encoding="utf8"))
    result = audit(panel)
    def first_only(q, ref, answers):
        return mock_pair(q, ref, [ref, "无支持"])
    biased = audit(panel, first_only)
    print(json.dumps(dict(mock=result, positionControl=biased)))
    if (result["exact"] != 4 or result["changes"] or biased["changes"] != 4
            or not valid_judge(judge("问题", "依据", "无法判断"), "依据")):
        raise SystemExit("offline contract regression")
