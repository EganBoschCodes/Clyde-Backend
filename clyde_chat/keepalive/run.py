import os
from datetime import UTC, datetime

import clyde_chat.guard as guard
import clyde_chat.utils as utils
from clyde_chat.config import DATA_DIR

from .doctor import run_doctor
from .ping import ping_model


def log(message: str) -> None:
    print(f"[clyde-chat-keepalive] {message}", flush=True)


def failed(reason: str, method: str | None = None) -> guard.KeepaliveStatus:
    return guard.KeepaliveStatus(ok=False, checked_at=datetime.now(UTC), reason=reason, method=method)


def succeeded(method: str, before: guard.StoredLogin | None, after: guard.StoredLogin | None) -> guard.KeepaliveStatus:
    refreshed = before is not None and after is not None and after.access_expires_at != before.access_expires_at
    return guard.KeepaliveStatus(
        ok=True,
        checked_at=datetime.now(UTC),
        method=method,
        refreshed=refreshed,
        access_expires_at=after.access_expires_at if after is not None else None,
        login_expires_at=after.refresh_expires_at if after is not None else None,
    )


# Make sure the stored login's access token is fresh, preferring paths that make no model call.
async def refresh_stored_login(env: dict[str, str]) -> utils.Result[tuple[str, guard.StoredLogin]]:
    _, error = await run_doctor(env)
    if error:
        log(f"warning: {error}")
    after, error = guard.read_stored_login()
    if error:
        return utils.err(error)
    if after.access_valid():
        return utils.ok(("doctor", after))

    log("access token still expired after `claude doctor`; falling back to a minimal haiku ping")
    source, error = await ping_model(env)
    if error:
        return utils.err(error, "haiku ping failed")
    log(f"haiku ping ok, apiKeySource={source}")
    after, error = guard.read_stored_login()
    if error:
        return utils.err(error)
    if not after.access_valid():
        return utils.err(RuntimeError("access token is still expired even after a model call; the refresh token is likely dead"))
    return utils.ok(("doctor+haiku-ping", after))


# Checks layers 1-4 directly (not via run_auth_check) so an earlier failure verdict can't block recovery.
async def run_keepalive() -> guard.KeepaliveStatus:
    _, error = utils.ensure_dir(DATA_DIR)
    if error:
        return failed(str(error))
    child, error = guard.build_child_env(os.environ)
    if error:
        return failed(str(error))
    _, error = guard.scan_settings()
    if error:
        return failed(str(error))

    before = child.login.stored
    method, after = "auth-status", before
    if child.login.kind == "stored":
        refreshed, error = await refresh_stored_login(child.env)
        if error:
            return failed(str(error), "doctor")
        method, after = refreshed

    _, error = await guard.check_auth_status(child.env, child.login.kind)
    if error:
        return failed(str(error), method)
    return succeeded(method, before, after)
