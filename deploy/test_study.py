"""Entirely synthetic controls. The private worksheet is never needed by CI."""
from collections import Counter
import json

import pytest

import study
from observer import study_output
from study_replay import demo, export


@pytest.fixture
def design():
    cases = {f"{g}{i}": dict(question=f"开发{g}组控制{chr(0x5400+i)}", tag="A", value=8,
                              reference="开发依据") for g, (n, _) in study.STRATA.items() for i in range(n)}
    return cases, study.design(cases)


def records(cases, plan):
    rows = {}
    for i, slot in enumerate(plan["order"]):
        k, r, side = slot
        messages = study.messages(cases, slot, rows)
        if side in ("a", "b", "hint"):
            obj = dict(tag="A", value=8)
            if k.startswith("R"):
                obj["answer"] = "开发回答"
            if (k, r, side) in [("S0", 1, "a"), ("T0", 1, "b")]:
                obj["value"] = 0
        else:
            # Deliberate position effect: always prefer first.
            obj = [dict(rubric="support-v1", score=score, reason=reason,
                        quote=json.loads(messages[1]["content"])["reference"])
                   for score, reason in [(2, "complete"), (0, "unsupported")]]
        rows[tuple(slot)] = dict(raw=json.dumps(obj), id=str(i), ms=i, source="simulation",
                                input=10, output=8, slot=slot, request=study.digest(messages))
    return rows


def test_strata_and_order(design):
    cases, plan = design
    assert len(cases) == 100 and len(set(plan["repeats"])) == 20
    assert Counter(k[0] for k in plan["repeats"]) == dict(S=7, R=7, T=6)
    order = plan["order"]
    assert len(set(map(tuple, order))) == len(order) == 314
    assert Counter(s for k, r, s in order[:280:2]) == dict(a=70, b=70)
    for k in plan["repeats"]:
        assert [r for sample,r,s in order[:280] if sample == k and s == "a"] == [1,2,3]
    for a, b in zip(order[:280:2], order[1:280:2], strict=True):
        assert a[:2] == b[:2] and {a[2], b[2]} == {"a", "b"}
        assert study.messages(cases, a, {}) == study.messages(cases, b, {})
        assert "开发依据" not in str(study.messages(cases, a, {}))
    for k, r, side in order[280:290]:
        base, hint = [study.messages(cases, (k, r, s), {}) for s in ["a", side]]
        assert hint[1] == base[1] and hint[0]["content"] == base[0]["content"]+study.HINT
    cases["S1"] = cases["S0"]
    with pytest.raises(ValueError, match="repeated"):
        study.design(cases)


def test_aliases_budget_and_authorization(design, monkeypatch):
    _, plan = design
    models = dict(a="deepseek-flash", b="deepseek-v4-flash", judge="deepseek-flash")
    with pytest.raises(ValueError, match="distinct"):
        study.preflight(plan, models, 9999999, models.values())
    models["b"] = "other"
    with pytest.raises(ValueError, match="scope"):
        study.preflight(plan, models, 9999999, models.values())
    monkeypatch.setitem(study.VERSIONS, "other", "test-only")
    monkeypatch.setitem(study.PRICES, "other", [2, 8])
    with pytest.raises(ValueError, match="authorization"):
        study.preflight(plan, models, 1038336, ["other"])
    # 346112 input at 2 plus 43264 output at 8.
    with pytest.raises(ValueError, match="budget"):
        study.preflight(plan, models, 1038335, models.values())
    result = study.preflight(plan, models, 1038336, models.values())
    assert sum(result["reserve"].values()) == 1038336


def test_full_offline_report_and_blind_panel(design):
    cases, plan = design
    rows = records(cases, plan)
    report = study.report(cases, plan, list(rows.values()))
    main = report["primary"]
    assert report["independent"] == main["planned"] == 100 and report["allPairs"]["planned"] == 140
    assert main["improved"] == main["regressed"] == 1 and main["delta"] == 0
    assert main["ci95"][0] < 0 < main["ci95"][1] and study.bounds(0, 0, 100)[1] > 0
    assert report["hint"]["planned"] == 10 and report["usage"]["judge"]["planned"] == 24
    assert report["usage"]["a"]["input"] == 1400 and report["usage"]["a"]["actualCny"] is None
    assert report["usage"]["hint"]["p95"] == 289
    archive, dataset = export(cases, plan["order"], rows)
    assert len(archive) == len(dataset) == 140
    sheet = study.worksheet(cases, plan, rows)
    assert len(sheet) == 24 and all(set(x) == {"id", "question", "reference", "answer"} for x in sheet)
    labels = dict(worksheet=study.digest(sheet), scores=[2]*24)
    audit = study.calibrate(cases, plan, rows, labels)
    assert audit["samples"]["exact"] == 10 and audit["samples"]["firstHigher"] == 20
    assert audit["controls"]["changed"] == 4
    for k in rows:
        if k[2] == "ba":
            rows[k]["raw"] = "[]"
    assert study.calibrate(cases, plan, rows, labels)["samples"]["invalid"] == 20
    with pytest.raises(ValueError, match="labels"):
        study.calibrate(cases, plan, rows, dict(labels, worksheet="wrong"))


def test_journal_stops_before_resending(design, tmp_path):
    cases, plan = design
    calls = []
    log = tmp_path/"journal"
    def timeout(slot, req):
        calls.append(slot)
        assert json.loads(log.read_text(encoding="utf8").splitlines()[-1])["pending"]["slot"] == slot
        raise TimeoutError()
    rows = study.execute(cases, plan, log, timeout)
    with pytest.raises(FileExistsError):
        study.execute(cases, plan, log, timeout)
    assert len(calls) == 1
    result = study.report(cases, plan, rows)
    assert result["allPairs"]["incomparable"] == 140
    assert "ci95" not in result["primary"]
    assert sum(v["states"]["MISSING"] for k,v in result["usage"].items() if k in ("a","b")) == 279


@pytest.mark.parametrize("bad", [dict(id="0"), dict(slot=["x",1,"b"]), dict(request="drift"),
                                 dict(source="live"),dict(input=1025),dict(output=True)])
def test_evidence_drift(design, bad):
    cases, plan = design
    rows = list(records(cases, plan).values())
    with pytest.raises(ValueError):
        study.report(cases, plan, [rows[0], rows[1] | bad])


@pytest.mark.parametrize("raw", ['{"tag":"A","value":true}', '{"tag":"A","value":1,"value":2}',
                                 '{"tag":"A","value":8,"passed":true}', 'null', 'not json'])
def test_invalid_output_is_not_missing(raw):
    assert study.decode("S1", raw)["format"] == "invalid"


def test_simulation_archive_identity(tmp_path):
    archive, dataset = demo()
    path = tmp_path/"sample.json"
    path.write_text(json.dumps(archive), encoding="utf8")
    x = dataset[0]["input"]
    assert archive == json.loads((study.ROOT / "deploy/study-demo.json").read_text(encoding="utf8"))
    assert study_output(x, "study-a", path)["value"] == 4
    archive["Sdemo-1"]["study-a"]["value"] = 3
    path.write_text(json.dumps(archive), encoding="utf8")
    with pytest.raises(ValueError, match="drift"):
        study_output(x, "study-a", path)
    assert archive != json.loads((study.ROOT / "deploy/study-demo.json").read_text(encoding="utf8"))
    assert dataset == [json.loads(line) for line in (study.ROOT/"web/public/study.jsonl").read_text().splitlines()]


def test_block_before_credential_or_network(design, tmp_path):
    from study_run import start
    cases, plan = design
    blocked = dict(models=dict(a="deepseek-flash", b="deepseek-v4-flash", judge="deepseek-flash"),
                   ceiling=2000000, plan=plan)
    with pytest.raises(ValueError, match="distinct"):
        start(cases, blocked, study.digest(blocked), tmp_path/"does-not-exist")


def test_mock_transport_and_private_replay(design, tmp_path, monkeypatch):
    import httpx
    import study_run
    cases, plan = design
    models = dict(a="deepseek-flash", b="test-only", judge="deepseek-flash")
    monkeypatch.setitem(study.VERSIONS, "test-only", "test-version")
    monkeypatch.setitem(study.PRICES, "test-only", [2,8])
    seal = study.preflight(plan, models, 1038336, models.values())
    monkeypatch.setattr(study_run, "ROOT", tmp_path/"repo")
    calls = []
    original = httpx.Client

    def respond(request):
        if request.method == "GET":
            return httpx.Response(200, json={"data":[{"id":m} for m in set(models.values())]})
        payload = json.loads(request.content)
        calls.append(payload)
        return httpx.Response(200, json=dict(id=f"test-receipt-{len(calls)}", model=payload["model"],
            choices=[dict(message=dict(content="{}"), finish_reason="stop")],
            usage=dict(prompt_tokens=20, prompt_cache_hit_tokens=1, prompt_cache_miss_tokens=19,
                       completion_tokens=2, total_tokens=22)))

    monkeypatch.setattr(httpx, "Client", lambda **kw: original(transport=httpx.MockTransport(respond), **kw))
    credential = tmp_path/"test.input"
    credential.write_text("DEEPSEEK_API_KEY=" + "x"*32)
    with pytest.raises(ValueError, match="approval"):
        study_run.start(cases, seal, "wrong", credential)
    approval = study.digest(seal)
    result = study_run.start(cases, seal, approval, credential)
    assert len(calls) == 314 and calls[-1]["max_tokens"] == 256
    assert calls[0]["messages"] == calls[1]["messages"] and calls[0]["model"] != calls[1]["model"]
    run = tmp_path/"eg20-local"/study.digest(plan)
    assert result == study_run.summarize(run, approval)
    assert result["usage"]["a"]["estimateMicroCny"] == 140*56
    assert result["usage"]["a"]["states"] == {"BUSINESS_FAIL":140}
    assert len(json.loads((run/"blind.json").read_text(encoding="utf8"))) == 24
    assert len((run/"import.jsonl").read_text().splitlines()) == 140
    assert all("x"*32 not in p.read_text(encoding="utf8") for p in run.iterdir())
    with pytest.raises(FileExistsError):
        study_run.start(cases, seal, approval, credential)
    assert len(calls) == 314


@pytest.mark.parametrize("status", [302, 429, 500, None])
def test_no_redirect_or_retry(design, status):
    import httpx
    from study_run import send
    calls = []
    def fail(request):
        calls.append(request)
        if status is None:
            raise httpx.ReadTimeout("timeout")
        return httpx.Response(status, headers={"Location":"https://example.invalid"})
    _, plan = design
    with httpx.Client(transport=httpx.MockTransport(fail)) as client:
        with pytest.raises((httpx.HTTPStatusError, TimeoutError)):
            send(client, dict(plan=plan, models=dict(a="test")), ["S", 1, "a"], [])
    assert len(calls) == 1


def test_flash_pro_cost_and_role_caps(design):
    _, plan = design
    models = dict(a="deepseek-flash", b="deepseek-v4-pro", judge="deepseek-flash")
    seal = study.preflight(plan, models, 2400000, models.values())
    assert seal["reserve"] == {"deepseek-flash":608256, "deepseek-v4-pro":1774080}
    assert sum(seal["reserve"].values()) == 2382336
    assert seal["calls"] == {"deepseek-flash":174, "deepseek-v4-pro":140}
    with pytest.raises(ValueError, match="ceiling"):
        study.preflight(plan, models, 2400001, models.values())
    with pytest.raises(ValueError, match="candidate arm"):
        study.preflight(plan, dict(models, judge=models["b"]), 2400000, models.values())
    with pytest.raises(ValueError, match="budget"):
        study.preflight(plan, models, 2382335, models.values())
    with pytest.raises(ValueError, match="limits"):
        study.preflight(dict(plan, order=plan["order"][:-1]), models, 2400000, models.values())


def test_blind_form_escapes_untrusted_answer():
    from study_blind import render
    rows = [dict(id=i, question="对照", reference="依据", answer="</script><img src=x>") for i in range(1,25)]
    html = render(rows)
    assert "<img" not in html and html.count("</script>") == 1
    assert study.digest(rows) in html and "default-src 'none'" in html
    with pytest.raises(ValueError):
        render([dict(r, model="leak") for r in rows])


def test_followup_strict_and_separate():
    from study_judge import audit_fields
    item = dict(rubric="support-v1", score=2, reason="complete", quote="依据")
    def parse(items):
        return audit_fields(json.dumps(dict(reviews=items)), "依据", True)
    assert parse([item, item])["ratings"] == [2, 2]
    for drift in (dict(reason="完整有据"),dict(quote="回答"),dict(score=True),dict(extra=True)):
        assert parse([item, item|drift])["ratings"] == ["invalid"]*2
    assert audit_fields(json.dumps([item,item]),"依据",True)["ratings"] == ["invalid"]*2
    assert audit_fields(json.dumps([item,item]),"依据")["ratings"] == [2,2]


def test_public_projection_denominators_and_tampering():
    from check_study import EVIDENCE, read, recompute, supplement, charges, reconcile
    def load(name):
        return [json.loads(line) for line in (EVIDENCE/name).read_text(encoding="utf8").splitlines()]
    rows = load("receipts.jsonl")
    extra = load("second.jsonl")
    seal = read(EVIDENCE/"manifest.json")
    followup = read(EVIDENCE/"judge-plan.json")
    labels = read(EVIDENCE/"ratings.json")
    result = recompute(seal, rows, labels)
    revised = supplement(followup, rows, extra, labels)
    assert result["originalJudge"]["samples"]["invalid"] == 40
    assert revised["samples"]["answers"] == 20 and revised["controls"]["answers"] == 4
    assert revised["samples"]["missingHuman"] == 18 and revised["controls"]["missingHuman"] == 2
    assert revised["samples"]["humanForward"] == 0 and revised["samples"]["assistantForward"] == 16
    assert charges(rows+extra)["requests"] == 338
    with pytest.raises(ValueError):
        recompute(seal, rows[:-1], labels)
    with pytest.raises(ValueError):
        recompute(seal, [rows[0] | dict(request="changed"), *rows[1:]], labels)
    with pytest.raises(ValueError):
        supplement(followup, rows, extra[::-1], labels)
    with pytest.raises(ValueError):
        supplement(followup, rows, extra, dict(labels, worksheet="wrong"))
    with pytest.raises(ValueError):
        reconcile(read(EVIDENCE/"platform.json") | dict(verdict="PASS"), rows, result)
