"""Application half of the private HTTP lab. Only live, per-operation evidence."""
from dataclasses import asdict

from run import Client, MAP, Observer, TRIP, TURNS, tourism, zhisaotong
from evalgate.core import InsufficientEvidence, Observations, Scenario, fingerprint

TICKET = dict(create_status=201, initial_credential=True, first_commit_count=1, replay_status=200,
              idempotent_replay=True, diagnosis_linked=True, credential_omitted=True, ticket_delta=1,
              stable_ticket=True, stored_diagnosis=True, visible_to_reader=True, same_as_first=True,
              visible_to_user=True)
LOST = {k: v for k, v in TICKET.items()
        if k not in ("create_status", "initial_credential", "same_as_first", "visible_to_user")}


def cross_day(visits):
    return {key.replace("-", "") + "_days1_2": visits.get(key) == [1, 2] for key in MAP}


TRAVEL = dict(day_count=2, nonempty_days=True, duplicateCount=0, **cross_day({}))
TRIPS = ["alias", "same-name", "same-id", "ambiguous", "timeout"]
GROUPS = [
    ("visible", "tickets", ["wrong-link"], dict(dropFirst=False), TICKET),
    ("lost", "tickets", ["wrong-link", "no-reader"], dict(dropFirst=True), LOST),
    ("original", "trip", TRIPS, dict(wireIds=False), TRAVEL),
    ("mapped", "trip", TRIPS, dict(wireIds=True), TRAVEL),
]


class AuditReader(Observer):
    def __init__(self, db, snapshots, unavailable):
        super().__init__(db)
        self.snapshots = snapshots
        self.unavailable = unavailable

    async def snapshot(self, scope):
        if self.unavailable and self.snapshots:
            raise InsufficientEvidence
        rows = await super().snapshot(scope)
        self.snapshots.append([asdict(row) for row in rows])
        return rows


class AuditClient(Client):
    async def diagnose(self, scope, turns):
        self.diagnosis = await super().diagnose(scope, turns)
        return self.diagnosis


async def tickets(call, db, ref, scope, inputs):
    lost = inputs["dropFirst"]
    case = Scenario("zhisaotong", "ticket", ref, "none", dict(turns=TURNS, **inputs), {"count": 1})
    client = AuditClient(call, lost)
    obs = Observations()
    snapshots = []
    reader = AuditReader(db, snapshots, ref == "no-reader")
    try:
        await zhisaotong.verify(case, scope, obs, client, reader)
    except InsufficientEvidence:
        obs.facts["incomplete"] = True
    original = None if lost else await call("compare")
    audit = dict(originalVisibleTest=original, diagnosis=client.diagnosis, snapshots=snapshots,
                 turnsHash=fingerprint(TURNS), **obs.facts)
    if len(snapshots) != 3 or obs.facts["stage"] != "checked":
        return audit, dict(errorCode="INSUFFICIENT_EVIDENCE")
    return audit, dict(output={a["rule"]: a["actual"] for a in obs.assertions})


async def trip(call, ref, inputs):
    data = dict(TRIP, **inputs)
    audit = await call("deliver", data)
    audit.update(inputHash=fingerprint(data), draft=None if ref == "timeout" else
                 TRIP["plans"]["baseline" if ref == "trip" else ref])
    final = audit["final"]
    obs = Observations()

    async def delivered(days, candidates):
        return final

    case = Scenario("tourism", "trip", ref, "none", {"days": 2, "candidates": list(MAP)},
                    {"days": 2, "duplicates": []})
    try:
        if not final:
            raise InsufficientEvidence
        await tourism.verify(case, obs, delivered, MAP)
    except InsufficientEvidence:
        audit.update(obs.facts)
        return audit, dict(errorCode="INSUFFICIENT_EVIDENCE")
    audit.update(obs.facts)
    if audit["timeout"]:
        return audit, dict(errorCode="TIMEOUT")
    return audit, dict(output=dict(day_count=len(final), nonempty_days=all(final),
                                   **cross_day(obs.facts["visits"]),
                                   duplicateCount=sum(len(days) > 1 for days in obs.facts["visits"].values())))
