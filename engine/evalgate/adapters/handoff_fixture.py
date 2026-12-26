"""Isolated in-memory service and independent scoped reader for offline runs."""
from secrets import token_hex

from ..core import Adapter, InsufficientEvidence, Observations, Scenario
from .zhisaotong import Request, ResponseLost, Ticket, verify

FIXTURE = {"turns": ["brush stopped", "cleaned, still blocked", "human support"],
           "existing": "older", "revision": 1}
VERSIONS = ("baseline", "duplicate", "wrong-link", "leak", "no-reader",
            "no-write", "hidden", "wrong-id", "null-key", "timeout")


class Sandbox:
    def __init__(self, scope: str, version: str, drop: bool):
        self.scope = scope
        self.version = version
        self.drop = drop
        self.rows = [Ticket(FIXTURE["existing"], "other", True)]
        self.requests: list[Request] = []
        self.queries = 0
        self.credential = token_hex()
        self.turns = []

    async def diagnose(self, scope: str, turns: list[str]) -> str:
        if scope != self.scope:
            raise InsufficientEvidence
        for turn in turns:
            self.turns.append(turn)
        return f"diagnosis-{scope}-{len(self.turns)}"

    async def submit(self, request: Request) -> tuple[int, dict]:
        if self.version == "timeout":
            raise TimeoutError
        replay = request in self.requests
        self.requests.append(request)
        if not replay or self.version == "duplicate":
            diagnosis = "unrelated" if self.version == "wrong-link" else request.diagnosis
            if self.version != "no-write":
                self.rows.append(Ticket(f"{self.scope}-{len(self.requests)}", diagnosis, True))
        body = dict(ticket_id=f"{self.scope}-1", diagnosis_linked=True, idempotent_replay=replay)
        if not replay:
            if self.drop:
                raise ResponseLost
            return 201, dict(body, access_key=self.credential)
        if self.version == "leak":
            body["access_key"] = self.credential
        if self.version == "null-key":
            body["access_key"] = None
        if self.version == "wrong-id":
            body["ticket_id"] = "unrelated"
        return 200, body

    async def query(self, ticket_id: str, credential: str) -> bool:
        self.queries += 1
        return (self.version != "hidden" and credential == self.credential
                and any(row.ticket_id == ticket_id and row.visible for row in self.rows))


class Reader:
    def __init__(self, service: Sandbox):
        self.service = service

    async def snapshot(self, scope: str) -> tuple[Ticket, ...]:
        if scope != self.service.scope or self.service.version == "no-reader":
            raise InsufficientEvidence
        return tuple(self.service.rows)


def sample(version: str, lost: bool) -> Scenario:
    return Scenario("zhisaotong", "lost" if lost else "visible", version, "handoff-v1",
                    {"turns": list(FIXTURE["turns"]), "dropFirst": lost}, {"count": 1})


def accepts(case: Scenario) -> bool:
    return case.version in VERSIONS and case == sample(case.version, case.case_key == "lost")


async def run(case: Scenario, scope: str, obs: Observations) -> None:
    service = Sandbox(scope, case.version, case.inputs["dropFirst"])
    try:
        await verify(case, scope, obs, service, Reader(service))
    finally:
        service.rows.clear()
        service.credential = ""


ADAPTER = Adapter(("multi_turn", "replay", "read_only", "user_query"), FIXTURE, accepts, run)
