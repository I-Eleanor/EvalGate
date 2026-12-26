"""Handoff assertions. Only the visible group can use the original credential."""
from dataclasses import dataclass
from typing import Protocol

from ..core import InsufficientEvidence, Observations, Scenario


@dataclass(frozen=True)
class Request:
    user: str
    session: str
    client_message_id: str
    diagnosis: str


@dataclass(frozen=True)
class Ticket:
    ticket_id: str
    diagnosis: str
    visible: bool


class ResponseLost(Exception):
    """Injected at the transport boundary after the first commit."""


class Handoff(Protocol):
    async def diagnose(self, scope: str, turns: list[str]) -> str: ...
    async def submit(self, request: Request) -> tuple[int, dict]: ...
    async def query(self, ticket_id: str, credential: str) -> bool: ...


class ReadOnly(Protocol):
    async def snapshot(self, scope: str) -> tuple[Ticket, ...]: ...


async def verify(case: Scenario, scope: str, obs: Observations,
                 app: Handoff, reader: ReadOnly) -> None:
    obs.facts.update(stage="snapshot", userQuery="unverified")
    before = await reader.snapshot(scope)
    obs.facts["stage"] = "diagnose"
    diagnosis = await app.diagnose(scope, case.inputs["turns"])
    if not diagnosis:
        raise InsufficientEvidence
    request = Request(f"user-{scope}", scope, f"message-{scope}", diagnosis)
    lost = case.inputs["dropFirst"]
    obs.facts["stage"] = "submit"
    try:
        status, first = await app.submit(request)
    except ResponseLost:
        if not lost:
            raise InsufficientEvidence from None
        first = None
    else:
        if lost:
            raise InsufficientEvidence
        obs.check("create_status", 201, status)
        obs.check("initial_credential", True, bool(first.get("access_key")))

    obs.facts.update(firstResponse="lost" if lost else "visible", stage="observe_commit")
    original = {row.ticket_id for row in before}
    committed = [r for r in await reader.snapshot(scope) if r.ticket_id not in original]
    obs.facts["afterFirst"] = len(committed)
    obs.check("first_commit_count", case.expected["count"], len(committed))
    if lost and not committed:
        # A successful read established zero writes. Do not mask it with a second write.
        return

    obs.facts["stage"] = "replay"
    status, replay = await app.submit(request)
    obs.check("replay_status", 200, status)
    obs.check("idempotent_replay", True, replay.get("idempotent_replay") is True)
    obs.check("diagnosis_linked", True, replay.get("diagnosis_linked") is True)
    obs.check("credential_omitted", True, "access_key" not in replay)
    ticket_id = replay.get("ticket_id")
    obs.facts["stage"] = "observe_replay"
    created = [r for r in await reader.snapshot(scope) if r.ticket_id not in original]
    obs.facts.update(afterReplay=len(created), source="read_only")
    obs.check("ticket_delta", case.expected["count"], len(created))
    obs.check("stable_ticket", True, bool(ticket_id) and
              any(r.ticket_id == ticket_id for r in committed) and
              any(r.ticket_id == ticket_id for r in created))
    obs.check("stored_diagnosis", True, bool(created) and
              all(r.diagnosis == diagnosis for r in created))
    obs.check("visible_to_reader", True, any(r.visible and r.ticket_id == ticket_id
                                             for r in created))
    if first is not None:
        obs.check("same_as_first", True, bool(ticket_id) and first.get("ticket_id") == ticket_id)
        if first.get("access_key") and first.get("ticket_id"):
            obs.facts["stage"] = "query"
            visible = await app.query(first["ticket_id"], first["access_key"])
            obs.facts["userQuery"] = "visible" if visible else "missing"
            obs.check("visible_to_user", True, visible)
    obs.facts["stage"] = "checked"
