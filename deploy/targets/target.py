"""Test-side driver. Runs only in a disposable checkout, with the target's own Python."""
import json
import logging
import os
import runpy
import sqlite3
import sys
from contextlib import closing
from datetime import date
from pathlib import Path

# Only the private pipe carries responses. Disable access logs before importing the ASGI app.
pipe, sys.stdout = sys.stdout, sys.stderr
logging.disable(logging.CRITICAL)
sys.path.insert(0, os.getcwd())


def offline(event, args):
    # On Windows asyncio makes its wake-up socket pair over loopback.
    if event == "socket.connect" and args[1][0] in ("127.0.0.1", "::1"):
        return
    if event in ("socket.connect", "socket.getaddrinfo"):
        raise RuntimeError("network disabled")


sys.addaudithook(offline)


def handoff(version):
    from fastapi.testclient import TestClient
    from api.container import AppContainer
    from api.main import app
    from api.handoff_store import HandoffStore
    from agent.diagnostic.state_store import STATUS_WAITING_USER

    HandoffStore()
    app.state.container = AppContainer()
    store = app.state.container.diagnosis_store
    client = TestClient(app)
    db = Path(os.environ["HANDOFF_DB_PATH"])
    original = client.post

    def post(*args, **kwargs):
        result = original(*args, **kwargs)
        if version == "wrong-link" and result.status_code == 200 and result.json().get("idempotent_replay"):
            # Mutate only after the replay response has been constructed, in this temporary DB.
            with closing(sqlite3.connect(db)) as conn, conn:
                changed = conn.execute("UPDATE handoff_tickets SET diagnosis_id=? WHERE ticket_id=?",
                                       ("detached", result.json()["ticket_id"]))
                assert changed.rowcount == 1
        return result

    client.post = post
    record = None
    first_key = None
    responses = []

    def handle(op, data):
        nonlocal record, first_key
        if op == "ready":
            return True
        if op == "compare":
            # Run the upstream assertions against these exact two live responses and DB.
            from unittest.mock import Mock
            tests = runpy.run_path("tests/test_handoff_diagnosis_link.py")
            check = tests["test_idempotent_retry_does_not_duplicate_or_leak_key"]
            check.__globals__.update(_make_diagnosis=lambda _: record, _handoff_body=lambda _: {})
            try:
                check(Mock(post=Mock(side_effect=responses)), db)
            except AssertionError:
                return "FAIL"
            return "PASS"
        if op == "original":
            tests = runpy.run_path("tests/test_handoff_diagnosis_link.py")
            tests["test_idempotent_retry_does_not_duplicate_or_leak_key"](client, db)
            return "PASS"
        if op == "diagnose":
            turns = data["turns"]
            record, _ = store.create("user-"+data["scope"], data["scope"], turns[0])
            for i in range(1, len(turns)):
                record = store.save(record["diagnosis_id"], record["version"], STATUS_WAITING_USER,
                                    state={"query": turns[0], "history": turns[:i+1]})
            return record["diagnosis_id"]
        if op == "submit":
            result = post("/api/handoff", json={
                "user_question": "human support", "user_id": data["user"],
                "conversation_id": data["session"], "client_message_id": data["client_message_id"],
                "diagnosis_id": data["diagnosis"], "diagnosis_version": record["version"]})
            if data["drop"]:
                # Commit is checked independently before replay. No payload crosses the pipe.
                if result.status_code != 201:
                    raise RuntimeError("injection point unavailable")
                return {"lost": True}
            responses.append(result)
            body = result.json()
            allowed = {k: body[k] for k in ("ticket_id", "diagnosis_linked", "idempotent_replay") if k in body}
            if "access_key" in body:
                if result.status_code == 201:
                    first_key = body["access_key"]
                allowed["access_key"] = "in-memory" if body["access_key"] else ""
            return {"status": result.status_code, "fields": allowed}
        if op == "query" and first_key:
            result = client.get("/api/handoff/"+data, params={"access_key": first_key})
            first_key = None
            return result.status_code == 200 and result.json().get("ticket_id") == data
        raise ValueError

    return handle


class FixedDate(date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 27)


def itinerary(version):
    tests = runpy.run_path("tests/test_trip_graph.py")
    # The request factory and its date validator must share the same lab clock.
    from app.models import schemas
    schemas.date = FixedDate
    tests["make_request"].__globals__["date"] = FixedDate

    def handle(op, data):
        if op == "ready":
            return True
        assert op in ("plan", "deliver")
        request = tests["make_request"](days=2)
        draft = tests["make_draft"](2)
        catalogue, plans = data["map"], data["plans"]
        for day, stops in zip(draft["days"], plans.get(version, plans["baseline"]), strict=True):
            for attraction, stop in zip(day["attractions"], stops, strict=True):
                attraction.update(stop)
                if data.get("wireIds") and "id" in stop:
                    attraction["poi_id"] = stop["id"]
        item = TimeoutError() if version == "timeout" else json.dumps(draft)
        planner = tests["FakePlanner"]([item])
        pool = []
        for key, names in catalogue.items():
            for name in names:
                poi = tests["make_poi"](name)
                poi.id = key
                pool.append(poi)
        planner.candidates["南京"]["attractions"] = pool
        direct, _ = tests["TripFactValidator"]().validate(draft, request, {"南京": [p.name for p in pool]})
        state = tests["run_graph"](planner, request, max_retries=0)
        errors = state.get("validation_errors", [])
        plan = state.get("draft_plan")
        if op == "deliver":
            # The upstream FakePlanner returns mocks at both exits. Keep only its tool/LLM stubs.
            from unittest.mock import Mock, patch
            agent = tests["MultiAgentTripPlanner"]
            with patch("app.services.amap_service.get_amap_service", return_value=Mock()):
                live = agent()
            live.amap_service.plan_route.return_value = None
            live.amap_service.search_poi.return_value = []
            live.collect_external_data = planner.collect_external_data
            live.build_data_context = planner.build_data_context
            live.run_llm_planning = tests["FakePlanner"]([item]).run_llm_planning
            with patch("app.agents.trip_planner_agent.get_amap_service", return_value=live.amap_service):
                result = tests["run_graph"](live, request, max_retries=0)
            final = result.get("final_plan")
            return dict(originalDuplicate=any("重复" in e for e in direct) if version != "timeout" else None,
                        controlFallback=bool(planner.fallback_called), controlErrors=len(errors),
                        graphCounts=[len(d["attractions"]) for d in plan["days"]] if plan else None,
                        liveErrors=len(result.get("validation_errors", [])),
                        liveCounts=[len(d["attractions"]) for d in result["draft_plan"]["days"]]
                        if result.get("draft_plan") else None,
                        timeout=bool(result.get("llm_error")) and version == "timeout",
                        fallback=(result.get("degradation_info") or {}).get("fallback_source"),
                        final=[[dict(name=a.name, **({"id": a.poi_id} if a.poi_id else {}))
                                for a in day.attractions] for day in final.days] if final else None)
        if state.get("llm_error") and planner.fallback_called:
            return {"timeout": True, "fallback": True}
        # The schema parser removes names before the graph's fact check. Compare
        # the exact pre-parser draft and also retain the observed graph outcome.
        return {"duplicate": any("重复" in e for e in direct), "blocking": len(errors),
                "graphCounts": [len(d["attractions"]) for d in plan["days"]],
                "graphDuplicate": any("重复" in e for e in errors),
                "countError": any("景点数量" in e for e in errors),
                "source": "draft" if planner.fallback_called else "accepted",
                "fallback": bool(planner.fallback_called),
                "plan": [[{k: a[k] for k in ("id", "name") if k in a}
                          for a in d["attractions"]] for d in (draft if planner.fallback_called else plan)["days"]]}

    return handle


try:
    dispatch = {"zhisaotong": handoff, "tourism": itinerary}[sys.argv[1]](sys.argv[2])
    for line in sys.stdin:
        reply = dispatch(*json.loads(line))
        print(json.dumps(reply), file=pipe, flush=True)
except Exception as exc:
    # Only an error class and code locations, never a body, URL, query string or exception text.
    import traceback
    print(json.dumps({"driverError": type(exc).__name__,
                      "frames": [(Path(f.filename).name, f.lineno) for f in traceback.extract_tb(exc.__traceback__)]}),
          file=pipe, flush=True)
    sys.exit(1)
