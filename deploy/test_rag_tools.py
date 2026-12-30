import json

import pytest

from calibrate import audit
from import_rankings import convert


def test_fail_closed_and_keep_denominator():
    panel = dict(question="q", reference="f", labels=[dict(human=2,answer="f"),dict(human=0,answer="x")])
    bad = audit(panel, lambda *_: [{"score": 2}, {}])
    assert bad["invalid"] == 4 and bad["exact"] == 0 and bad["n"] == 2
    panel["labels"][0]["answer"] = "无法判断"
    assert audit(panel)["abstentions"] == 2


def test_convert():
    row = dict(question="redacted", id="q", expected_sources=["doc"], retrieved_sources=["a","a","doc"])
    run = dict(details=[row], top_k=3, num_queries=1)
    raw = json.dumps([run,run]).encode()
    case, = convert(raw,2)
    assert case["input"]["left"] == ["d2","d2","d1"] and case["expected"] == dict(k=2,relevant=["d1"])
    assert "redacted" not in str(case)
    with pytest.raises(ValueError):
        convert(raw,4)
    for changed in [dict(id="b"),dict(expected_sources=[]),dict(question="other")]:
        with pytest.raises(ValueError):
            convert(json.dumps([run, dict(run,details=[row | changed])]).encode())
