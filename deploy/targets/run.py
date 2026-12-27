"""Run from engine/. Disposable, pinned test environments only. No model calls."""
import asyncio
import json
import os
import sqlite3
import subprocess
import sys
import tarfile
from contextlib import asynccontextmanager, closing
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "engine"))
from evalgate.adapters import tourism, zhisaotong
from evalgate.core import Adapter, Scenario, evaluate

REPOS = {
    "zhisaotong": ("zhisaotong-agent", "695d69dfc1c3bc51f9b9a97ecd9e058b9a617c85"),
    "tourism": ("tourism_planning", "cdeb266687fedfa7c5c0860b66003826397bb408"),
}
MAP = {"poi-1": ["Harbour", "Old Port"], "poi-2": ["Museum", "Exhibit"],
       "poi-3": ["Museum", "Gallery", "Exhibit"], "poi-4": ["Garden"]}
DAY = [{"id": "poi-1", "name": "Harbour"}, {"id": "poi-2", "name": "Museum"}]
LAST = {"id": "poi-4", "name": "Garden"}
TRIP = dict(map=MAP, plans={name: [DAY, [stop, LAST]] for name, stop in {
    "baseline": {"id": "poi-3", "name": "Gallery"},
    "alias": {"id": "poi-1", "name": "Old Port"},
    "same-name": {"id": "poi-3", "name": "Museum"},
    "same-id": DAY[0], "ambiguous": {"name": "Exhibit"}}.items()}, date="2026-12-27")
TURNS = ["brush stopped", "cleaned, still blocked", "human support"]


@asynccontextmanager
async def target(root, app, version):
    repo, sha = REPOS[app]
    checkout = root / repo
    backend = Path("backend" if app == "tourism" else ".")
    python = checkout / backend / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    with TemporaryDirectory() as temp:
        base = Path(temp)
        archive = base/"src.tar"
        subprocess.run(["git", "-C", checkout, "archive", "--output", archive, sha], check=True)
        with tarfile.open(archive) as tar:
            tar.extractall(base/"src", filter="data")
        work = base/"src"/backend
        db = base/"tickets.db"
        env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "PATH") if k in os.environ}
        env.update(HANDOFF_DB_PATH=str(db), DIAGNOSIS_DB_PATH=str(base/"diag.db"),
                   SESSION_DB_PATH=str(base/"sessions.db"), HF_HUB_OFFLINE="1",
                   ANONYMIZED_TELEMETRY="False", HOME=temp, USERPROFILE=temp, TEMP=temp, TMP=temp)
        proc = await asyncio.create_subprocess_exec(python, "-I", "-B", "-X", "utf8",
            Path(__file__).with_name("target.py").resolve(), app, version, cwd=work, env=env,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        try:
            async def call(op, data=None):
                proc.stdin.write(json.dumps([op, data]).encode()+b"\n")
                await proc.stdin.drain()
                answer = json.loads(await proc.stdout.readline())
                if isinstance(answer, dict) and "driverError" in answer:
                    print(answer["driverError"], answer["frames"], file=sys.stderr)
                    raise RuntimeError
                return answer
            yield call, db
        finally:
            proc.stdin.close()
            try:
                await asyncio.wait_for(proc.wait(), 5)
            except TimeoutError:
                proc.kill()
                await proc.wait()


class Client:
    def __init__(self, call, drop):
        self.call, self.drop = call, drop

    async def diagnose(self, scope, turns):
        return await self.call("diagnose", dict(scope=scope, turns=turns))

    async def submit(self, request):
        response = await self.call("submit", dict(**asdict(request), drop=self.drop))
        if response.get("lost"):
            self.drop = False
            raise zhisaotong.ResponseLost
        return response["status"], response["fields"]

    async def query(self, ticket_id, credential):
        return await self.call("query", ticket_id)


class Observer:
    def __init__(self, db):
        self.db = db

    async def snapshot(self, scope):
        with closing(sqlite3.connect(self.db.as_uri()+"?mode=ro", uri=True)) as conn:
            rows = conn.execute("SELECT ticket_id,diagnosis_id FROM handoff_tickets "
                                "WHERE user_id=? AND conversation_id=?", ("user-"+scope, scope))
            return tuple(zhisaotong.Ticket(ticket, diagnosis, True) for ticket, diagnosis in rows)


async def run_case(root, case, index, original):
    app = case.adapter_key
    fixture = dict(commit=REPOS[app][1], data=TRIP if app == "tourism" else TURNS)

    async def run(scenario, scope, observed):
        async with target(root, app, scenario.version) as (call, db):
            if app == "zhisaotong":
                # Wait for DB initialization before opening the independent read-only connection.
                await call("ready")
                observed.facts["originalVisibleTest"] = original
                await zhisaotong.verify(scenario, scope, observed,
                    Client(call, scenario.inputs["dropFirst"]), Observer(db))
            else:
                async def planner(days, candidates):
                    output = await call("plan", TRIP)
                    observed.facts["fallback"] = output["fallback"]
                    if output.get("timeout"):
                        raise TimeoutError
                    observed.facts.update(originalDuplicate=output["duplicate"],
                                          blocking=output["blocking"], graphCounts=output["graphCounts"],
                                          graphDuplicate=output["graphDuplicate"], source=output["source"],
                                          countError=output["countError"])
                    return output["plan"]
                await tourism.verify(scenario, observed, planner, MAP)

    adapter = Adapter(("pinned-subprocess",), fixture, lambda c: c == case, run)
    result = await evaluate(str(index), uuid4().hex, case, {app: adapter})
    print(json.dumps(dict(commit=fixture["commit"], **asdict(result)), separators=(",", ":")), flush=True)
    return result


async def main(root):
    if not __debug__:
        raise RuntimeError("assertions required")
    idx = 0
    for version in ("baseline", "wrong-link"):
        async with asyncio.timeout(120), target(root, "zhisaotong", version) as (call, _):
            original = await call("original")
            assert original == "PASS"
        for lost in (False, True):
            idx += 1
            case = Scenario("zhisaotong", "lost" if lost else "visible", version, "api-v1",
                            {"turns": TURNS, "dropFirst": lost}, {"count": 1})
            result = await run_case(root, case, idx, original)
            assert result.outcome == ("PASS" if version == "baseline" else "BUSINESS_FAIL")
            assert result.evidence["facts"]["userQuery"] == ("unverified" if lost else "visible")
            assert [a["rule"] for a in result.assertions if not a["passed"]] == (
                [] if version == "baseline" else ["stored_diagnosis"])
    for version in [*TRIP["plans"], "timeout"]:
        idx += 1
        case = Scenario("tourism", "two-days", version, "graph-v1",
                        {"days": 2, "candidates": list(MAP)}, {"days": 2, "duplicates": []})
        result = await run_case(root, case, idx, None)
        facts = result.evidence["facts"]
        if version in ("timeout", "ambiguous"):
            assert result.outcome == "EXECUTION_ERROR"
            assert result.errorCode == ("TIMEOUT" if version == "timeout" else "INSUFFICIENT_EVIDENCE")
        else:
            duplicate = version in ("alias", "same-id")
            assert result.outcome == ("BUSINESS_FAIL" if duplicate else "PASS")
            if duplicate:
                assert result.assertions[-1]["actual"] == [{"id":"poi-1", "days":[1, 2]}]
            blocked = version in ("same-name", "same-id")
            assert facts["originalDuplicate"] == facts["fallback"] == blocked
            assert facts["blocking"] == int(blocked)
            assert not facts["graphDuplicate"] and facts["countError"] == blocked
            assert facts["graphCounts"] == ([2, 1] if blocked else [2, 2])
            assert facts["source"] == ("draft" if blocked else "accepted")


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1]).resolve()))
