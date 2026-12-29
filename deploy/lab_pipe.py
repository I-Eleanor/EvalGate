import asyncio
from contextlib import asynccontextmanager
import json


@asynccontextmanager
async def pipe(*cmd):
    process = await asyncio.create_subprocess_exec(*cmd, stdin=asyncio.subprocess.PIPE,
                                                   stdout=asyncio.subprocess.PIPE)
    try:
        yield process
    finally:
        process.stdin.close()
        try:
            await asyncio.wait_for(process.wait(), 25)
        except TimeoutError:
            process.kill()
            await process.wait()
    assert process.returncode == 0, (cmd[0], process.returncode)


def send(proc, data):
    proc.stdin.write((data if isinstance(data, str) else json.dumps(data)).encode() + b"\n")


async def read(proc):
    line = await asyncio.wait_for(proc.stdout.readline(), 90)
    if not line:
        raise RuntimeError("lab pipe closed")
    return json.loads(line)
