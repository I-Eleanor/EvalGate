import json
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace

import pytest
from evalgate import rag
from evalgate.core import InsufficientEvidence

ROOT = Path(__file__).resolve().parents[2]
x = dict(left=["A", "A", "B"], right=[], source="lab", depth=3)
plan = dict(k=3, relevant=["A", "B"])


@pytest.mark.parametrize("k,hits", [(1,[1]), (2,[1]), (3,[1,3])])
def test_cutoff(k, hits):
    assert rag.rank(dict(plan, k=k), x["left"]) == dict(k=k, total=2, hits=hits, first=1)
    assert rag.rank(dict(plan, k=k), [])["first"] == 0
    assert rag.rank(dict(plan, relevant=[]), x["left"])["total"] == 0


@pytest.mark.parametrize("change", [dict(k=True), dict(k=4), dict(k=0), dict(relevant=["A","A"]),
                                    dict(relevant=["sk-key"]), dict(script="x")])
def test_invalid(change):
    assert not rag.accepts(x, plan | change)


@pytest.mark.parametrize("change", [dict(score=True), dict(score=2.0), dict(score=-1), dict(score=3),
                                    dict(reason="partial"), dict(quote="other"), dict(rubric="unknown"),
                                    dict(extra=1), dict(score=None)])
def test_judge(change):
    data = dict(x, question="why", reference="fact", leftAnswer="fact", rightAnswer="fact")
    j = dict(rubric="support-v1", quote="fact", reason="complete", score=2)
    out = dict(ranking=[], judge=j)
    checks = list(rag.score(data, plan, "right", out, "ref"))
    assert [a["passed"] for a in checks] == [False, True]
    for invalid in [dict(out, judge=j | change), dict(ranking=[]), dict(out, ranking=["A"])]:
        with pytest.raises(InsufficientEvidence):
            list(rag.score(data, plan, "right", invalid, "ref"))


def test_missing_proof():
    with pytest.raises(InsufficientEvidence):
        rag.observe(dict(protocol="rag-v1", deployment="left", receipt="ref", output={}),
                    SimpleNamespace(inputs=x, expected=plan), "ref", None)


def test_archived_macro():
    rows = [json.loads(l) for l in (ROOT/"web/public/archive.jsonl").read_text().splitlines()]
    assert len(rows) == 28
    for side, recall, rr in [("left", 16, Fraction(40,3)), ("right", 17, Fraction(25,2))]:
        assert all(rag.accepts(r["input"],r["expected"]) for r in rows)
        scores = [rag.rank(r["expected"], r["input"][side]) for r in rows]
        assert sum(bool(r["hits"]) for r in scores) == 17
        assert sum(Fraction(len(r["hits"]), r["total"]) for r in scores) == recall
        assert sum(Fraction(1, r["first"]) for r in scores if r["first"]) == rr
