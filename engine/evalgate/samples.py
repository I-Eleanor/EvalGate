"""Run offline with python -m evalgate.samples. Each line is one result."""
import asyncio
import json
from dataclasses import asdict
from uuid import uuid4

from .adapters import handoff_fixture, trip_fixture
from .core import evaluate

REGISTRY = {"zhisaotong": handoff_fixture.ADAPTER, "tourism": trip_fixture.ADAPTER}
CASES = [
    handoff_fixture.sample(version, lost)
    for lost in (False, True)
    for version in ("baseline", "duplicate", "wrong-link", "leak", "no-reader", "timeout")
] + [
    trip_fixture.sample(version)
    for version in ("baseline", "alias", "ambiguous", "timeout")
]


async def main() -> None:
    for index, case in enumerate(CASES, start=1):
        result = await evaluate(str(index), uuid4().hex, case, REGISTRY)
        print(json.dumps(asdict(result), separators=(",", ":"), allow_nan=False))


if __name__ == "__main__":
    asyncio.run(main())
