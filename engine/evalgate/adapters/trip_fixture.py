"""Fixed two-day planning outputs and synthetic map records."""
from copy import deepcopy

from ..core import Adapter, Observations, Scenario
from .tourism import Plan, verify

MAP = {"poi-1": ["Harbour", "Old Port"], "poi-2": ["Museum"], "poi-3": ["Museum"]}
FIRST = [{"id": "poi-1", "name": "Harbour"}, {"id": "poi-2", "name": "Museum"}]
SECOND = [{"id": "poi-3", "name": "Museum"}]
PLANS = {
    "baseline": [FIRST, SECOND],
    "reordered": [SECOND, FIRST],
    "alias": [FIRST, [{"id": "poi-1", "name": "Old Port"}]],
    "unique-alias": [FIRST, [{"name": "Old Port"}]],
    "ambiguous": [FIRST, [{"name": "Museum"}]],
    "unknown": [FIRST, [{"id": "unknown", "name": "Museum"}]],
    "inconsistent": [FIRST, [{"id": "poi-1", "name": "Museum"}]],
    "short": [FIRST],
    "empty-day": [FIRST, []],
}
FIXTURE = {"map": MAP, "plans": PLANS, "revision": 1}


def sample(version: str) -> Scenario:
    return Scenario("tourism", "two-days", version, "map-v1",
                    {"days": 2, "candidates": list(MAP)}, {"days": 2, "duplicates": []})


def accepts(case: Scenario) -> bool:
    return (case.version in PLANS or case.version == "timeout") and case == sample(case.version)


async def run(case: Scenario, scope: str, obs: Observations) -> None:
    async def planner(days: int, candidates: list[str]) -> Plan:
        if case.version == "timeout":
            raise TimeoutError
        return deepcopy(PLANS[case.version])

    await verify(case, obs, planner, MAP)


ADAPTER = Adapter(("fixed_map", "entity_identity"), FIXTURE, accepts, run)
