from collections.abc import Mapping
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel, ConfigDict

import clyde_chat.utils as utils
from clyde_chat.config import LOGIN_EXPIRY_WARNING_DAYS
from clyde_chat.errors import NotLoggedInError

from .auth_status import AuthStatus, check_auth_status
from .child_env import ChildEnv, build_child_env
from .credentials import StoredLogin
from .keepalive_status import read_keepalive_status
from .settings_scan import scan_settings


class AuthReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    child: ChildEnv
    status: AuthStatus
    login_expires_at: datetime | None
    warning: str | None


def keepalive_verdict(stored: StoredLogin) -> utils.Result[None]:
    status, error = read_keepalive_status()
    if error:
        print(f"[clyde-chat] ignoring unreadable keepalive status: {error}")
        return utils.ok(None)
    # A failure only counts until the credentials change again (a new login or a successful refresh).
    if status is None or status.ok or status.checked_at < stored.modified_at:
        return utils.ok(None)
    return utils.err(NotLoggedInError(f"keepalive at {status.checked_at.isoformat()} failed: {status.reason}"))


def expiry_warning(expires_at: datetime | None) -> str | None:
    if expires_at is None or expires_at - datetime.now(UTC) > timedelta(days=LOGIN_EXPIRY_WARNING_DAYS):
        return None
    return f"the claude.ai login expires at {expires_at.isoformat()}; log in again by running `claude` on the server before then"


# Layers 1-4 without spawning a session: login present, clean env, clean settings, subscription auth status.
async def run_auth_check(parent: Mapping[str, str]) -> utils.Result[AuthReport]:
    child, error = build_child_env(parent)
    if error:
        return utils.err(error)
    stored = child.login.stored
    if stored is not None:
        _, error = keepalive_verdict(stored)
        if error:
            return utils.err(error)
    _, error = scan_settings()
    if error:
        return utils.err(error)
    status, error = await check_auth_status(child.env, child.login.kind)
    if error:
        return utils.err(error)

    expires_at = stored.refresh_expires_at if stored is not None else None
    return utils.ok(AuthReport(child=child, status=status, login_expires_at=expires_at, warning=expiry_warning(expires_at)))
