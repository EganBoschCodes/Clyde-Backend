import asyncio
import sys

import clyde_chat.guard as guard

from .run import log, run_keepalive


def describe(status: guard.KeepaliveStatus) -> str:
    if not status.ok:
        return f"FAILED ({status.method or 'precheck'}): {status.reason}"
    access = status.access_expires_at.isoformat() if status.access_expires_at else "n/a"
    login = status.login_expires_at.isoformat() if status.login_expires_at else "n/a"
    return f"ok via {status.method}, refreshed={status.refreshed}, access token valid until {access}, login expires {login}"


async def main() -> int:
    status = await run_keepalive()
    log(describe(status))
    _, error = guard.write_keepalive_status(status)
    if error:
        log(f"failed to write status file: {error}")
        return 1
    return 0 if status.ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
