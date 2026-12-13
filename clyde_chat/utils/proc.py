import asyncio
import os
import signal
from collections import deque
from pathlib import Path

from pydantic import BaseModel

from .result import Result, err, ok


class CommandOutput(BaseModel):
    returncode: int
    stdout: str
    stderr: str


def signal_group(pid: int, sig: signal.Signals) -> None:
    # Children are spawned with start_new_session, so their pgid equals their pid.
    try:
        os.killpg(pid, sig)
    except (ProcessLookupError, PermissionError):
        pass


async def terminate_group(process: asyncio.subprocess.Process, grace_seconds: float) -> None:
    if process.returncode is not None:
        return
    signal_group(process.pid, signal.SIGTERM)
    try:
        await asyncio.wait_for(process.wait(), grace_seconds)
    except TimeoutError:
        signal_group(process.pid, signal.SIGKILL)
        await process.wait()


async def spawn(argv: list[str], cwd: Path, env: dict[str, str], stdin_text: str, line_limit: int) -> Result[asyncio.subprocess.Process]:
    try:
        process = await asyncio.create_subprocess_exec(
            *argv,
            cwd=cwd,
            env=env,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            start_new_session=True,
            limit=line_limit,
        )
    except OSError as e:
        return err(e, f"Failed to start {argv[0]}")

    if process.stdin is None:
        return err(RuntimeError("child process has no stdin pipe"))
    try:
        process.stdin.write(stdin_text.encode("utf-8"))
        await process.stdin.drain()
        process.stdin.close()
    except (BrokenPipeError, ConnectionResetError) as e:
        return err(e, "Failed to send prompt to claude")
    return ok(process)


async def drain_lines(reader: asyncio.StreamReader, tail: deque[str]) -> None:
    try:
        while line := await reader.readline():
            tail.append(line.decode("utf-8", "replace").rstrip())
    except ValueError:
        tail.append("[stderr line exceeded buffer limit]")


async def run_command(argv: list[str], cwd: Path, env: dict[str, str], timeout_seconds: float) -> Result[CommandOutput]:
    try:
        process = await asyncio.create_subprocess_exec(
            *argv,
            cwd=cwd,
            env=env,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            start_new_session=True,
        )
    except OSError as e:
        return err(e, f"Failed to start {argv[0]}")

    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout_seconds)
    except TimeoutError:
        await terminate_group(process, 2)
        return err(TimeoutError(f"{' '.join(argv)} timed out after {timeout_seconds}s"))

    return ok(CommandOutput(
        returncode=process.returncode if process.returncode is not None else -1,
        stdout=stdout.decode("utf-8", "replace"),
        stderr=stderr.decode("utf-8", "replace"),
    ))
