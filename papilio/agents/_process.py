"""Stream native events and cancel only the child started by this invocation."""

import asyncio
import json
import os
import signal
from pathlib import Path
from typing import Any

from ._clients import Reply


async def stop(process: asyncio.subprocess.Process) -> None:
    if process.returncode is not None:
        return
    try:
        if os.name == "posix":
            os.killpg(process.pid, signal.SIGTERM)
        else:
            process.terminate()
        try:
            exited = process.wait()
            await asyncio.wait_for(exited, timeout=3)
        except TimeoutError:
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGKILL)
            else:
                process.kill()
            await process.wait()
    except ProcessLookupError:
        pass


async def consume(
    process: asyncio.subprocess.Process, client: str, prompt: str, reply: Reply
) -> int:
    assert process.stdin and process.stdout
    payload = prompt.encode()
    process.stdin.write(payload)
    await process.stdin.drain()
    process.stdin.close()
    accept = reply.handler(client)
    async for line in process.stdout:
        if not line.strip():
            continue
        event: dict[str, Any] | None = json.loads(line)
        if not isinstance(event, dict):
            raise ValueError("Unexpected client event.")
        accept(event)
    return await process.wait()


async def execute(args: list[str], work: Path, client: str, prompt: str, reply: Reply) -> int:
    env = os.environ.copy()
    for key in ("VIRTUAL_ENV", "CONDA_PREFIX", "PYTHONPATH", "PAPILIO_CONFIG"):
        env.pop(key, None)
    env["PWD"] = str(work)
    env.pop("OLDPWD", None)
    process = await asyncio.create_subprocess_exec(
        *args,
        cwd=work,
        env=env,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        start_new_session=os.name == "posix",
        limit=8 * 1024 * 1024,
    )
    reader = consume(process, client, prompt, reply)
    task = asyncio.create_task(reader)
    cancel = work.parent / "cancel"
    try:
        while not task.done():
            await asyncio.wait({task}, timeout=0.3)
            if cancel.exists():
                raise InterruptedError("Cancelled by the user.")
        return task.result()
    finally:
        if not task.done():
            task.cancel()
        await stop(process)
