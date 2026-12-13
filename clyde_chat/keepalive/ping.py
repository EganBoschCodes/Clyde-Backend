import asyncio
from collections import deque

import clyde_chat.guard as guard
import clyde_chat.utils as utils
from clyde_chat.config import (
    CLAUDE_BIN,
    DATA_DIR,
    KEEPALIVE_PING_MODEL,
    KEEPALIVE_PING_TIMEOUT_SECONDS,
    KILL_GRACE_SECONDS,
    STDERR_TAIL_LINES,
    STREAM_LINE_LIMIT,
)
from clyde_chat.errors import BillingGuardError
from clyde_chat.translate import InitEvent, ResultEvent, StreamEnvelope

PING_PROMPT = "Reply with the single word OK."
PING_COMMAND = [
    str(CLAUDE_BIN),
    "-p",
    "--model", KEEPALIVE_PING_MODEL,
    "--output-format", "stream-json",
    "--verbose",
    "--tools", "",
    "--strict-mcp-config",
    "--setting-sources", "user",
    "--permission-mode", "dontAsk",
    "--no-session-persistence",
]


def check_init(raw: object) -> utils.Result[str]:
    init, error = utils.safe_validate(InitEvent, raw)
    source = None if error else init.apiKeySource
    if not guard.is_subscription_source(source):
        return utils.err(BillingGuardError(f"keepalive ping: apiKeySource={source!r} is not subscription auth; killed before any model call"))
    return utils.ok(source or "none")


# Same layer-5 rule as sessions: nothing may arrive before an init event whose apiKeySource is "none".
async def read_ping(stdout: asyncio.StreamReader) -> utils.Result[str]:
    source: str | None = None
    while line := await stdout.readline():
        raw, error = utils.parse_json(line.decode("utf-8", "replace"))
        if error:
            continue
        envelope, error = utils.safe_validate(StreamEnvelope, raw)
        if error:
            continue

        if source is None:
            if envelope.type == "system" and envelope.subtype == "init":
                source, error = check_init(raw)
                if error:
                    return utils.err(error)
            elif envelope.type in guard.PRE_INIT_OUTPUT_TYPES:
                return utils.err(BillingGuardError("keepalive ping: output arrived before the init event"))
            continue

        if envelope.type != "result":
            continue
        result, error = utils.safe_validate(ResultEvent, raw)
        if error or result.is_error:
            return utils.err(RuntimeError(f"keepalive ping returned an error result: {line.decode('utf-8', 'replace')[:300]}"))
        return utils.ok(source)
    return utils.err(RuntimeError("keepalive ping ended without a result"))


# Last resort when `claude doctor` didn't refresh: one tiny haiku turn with no tools, same stripped env.
async def ping_model(env: dict[str, str]) -> utils.Result[str]:
    process, error = await utils.spawn(PING_COMMAND, DATA_DIR, env, PING_PROMPT, STREAM_LINE_LIMIT)
    if error:
        return utils.err(error)
    if process.stdout is None:
        await utils.terminate_group(process, KILL_GRACE_SECONDS)
        return utils.err(RuntimeError("keepalive ping has no stdout pipe"))

    stderr_tail: deque[str] = deque(maxlen=STDERR_TAIL_LINES)
    stderr_task = asyncio.create_task(utils.drain_lines(process.stderr, stderr_tail)) if process.stderr else None
    try:
        async with asyncio.timeout(KEEPALIVE_PING_TIMEOUT_SECONDS):
            source, error = await read_ping(process.stdout)
    except TimeoutError:
        source, error = utils.err(TimeoutError(f"keepalive ping timed out after {KEEPALIVE_PING_TIMEOUT_SECONDS}s"))
    finally:
        await utils.terminate_group(process, KILL_GRACE_SECONDS)
        if stderr_task is not None:
            await stderr_task

    if error:
        detail = " | ".join(stderr_tail)
        return utils.err(error, f"stderr: {detail[-500:]}" if detail else None)
    return utils.ok(source)
