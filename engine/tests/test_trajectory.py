import json
from pathlib import Path

import pytest

from evalgate import trajectory as t

PLAN = json.loads((Path(__file__).resolve().parents[2] / "web/public/trajectory.jsonl").read_text().splitlines()[0])["expected"]


def step(name, item=42, status="OK"):
    return dict(tool=name, args=dict(item=item), status=status)


def score(steps, **kw):
    output = dict(steps=steps, writes=[dict(step=len(steps), values=dict(item=42))]) | kw
    assert t.valid_trace(output)
    return {r["rule"]: r["actual"] for r in t.score(PLAN, output, "scope") if not r["passed"]}


def test_dag():
    assert t.valid_plan(PLAN)
    assert not score([step("lookup"), step("approve"), step("book")])
    assert not score([step("approve"), step("cache"), step("book")])
    assert not score([step("lookup", status="ERROR"), step("approve"), step("cache"), step("book")])
    assert score([step("lookup", True), step("approve"), step("book")]) == {
        "arguments": {"steps": [1]}, "dependencies": {"steps": [3]}}
    assert score([step("lookup"), step("approve"), step("book", status="ERROR")]) == {
        "recovery": {"steps": [3]}}
    assert score([step("lookup"), step("approve"), step("book")], writes=[]) == {
        "effects": {"count": 0, "steps": [3]}}
    assert score([], writes=[]) == {"selection": {"missing": ["authorize","reserve","stock"], "steps": []},
                                    "effects": {"count": 0, "steps": []}}


@pytest.mark.parametrize("patch", [
    dict(after=["reserve"]), dict(after=["unknown"]), dict(after=["stock"]), dict(tools=["book"]),
    dict(tools=["eval"]), dict(tools=[]), dict(args={"item": "1234567"}), dict(args={"script": True}),
    dict(tools=["a"]*5), dict(command="run"),
])
def test_invalid_plan(patch):
    goals = PLAN["goals"]
    assert not t.valid_plan(PLAN | {"goals": goals | {"stock": goals["stock"] | patch}})


@pytest.mark.parametrize("patch", [
    dict(writes=None), dict(success=True), dict(steps=[step("lookup")]*33),
    dict(steps=[step("lookup", status="UNKNOWN")]), dict(steps=[step("password")]),
    dict(writes=[dict(step=True, values={"item": 1})]), dict(writes=[dict(step=2, values={"item": 1})]),
])
def test_invalid_trace(patch):
    assert not t.valid_trace(dict(steps=[step("lookup")], writes=[]) | patch)
