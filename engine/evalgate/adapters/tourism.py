"""Check entity identity against an independent candidate catalogue."""
from collections.abc import Awaitable, Callable

from ..core import InsufficientEvidence, Observations, Scenario

type Stop = dict[str, str]
type Plan = list[list[Stop]]
type Planner = Callable[[int, list[str]], Awaitable[Plan]]


def resolve(stop: Stop, catalogue: dict[str, list[str]]) -> str:
    matches = [key for key, aliases in catalogue.items() if stop.get("name") in aliases]
    if "id" in stop:
        if stop["id"] in matches:
            return stop["id"]
    elif len(matches) == 1:
        return matches[0]
    raise InsufficientEvidence


async def verify(case: Scenario, obs: Observations, planner: Planner,
                 catalogue: dict[str, list[str]]) -> None:
    obs.facts["stage"] = "plan"
    plan = await planner(case.inputs["days"], case.inputs["candidates"])
    obs.facts.update(stage="resolve", dayCount=len(plan))
    obs.check("day_count", case.expected["days"], len(plan))
    obs.check("nonempty_days", True, all(plan))
    visits: dict[str, list[int]] = {}
    for day, stops in enumerate(plan, start=1):
        for position, stop in enumerate(stops, start=1):
            try:
                entity = resolve(stop, catalogue)
            except InsufficientEvidence:
                obs.facts.update(unresolvedDay=day, unresolvedPosition=position)
                raise
            days = visits.setdefault(entity, [])
            if day not in days:
                days.append(day)
    conflicts = [{"id": key, "days": days} for key, days in visits.items() if len(days) > 1]
    obs.facts.update(stage="checked", visits=visits)
    obs.check("cross_day_duplicates", case.expected["duplicates"], conflicts)
