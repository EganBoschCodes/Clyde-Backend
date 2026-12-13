import asyncio
import time
from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict

import clyde_chat.guard as guard
import clyde_chat.utils as utils
from clyde_chat.config import AUTH_CACHE_SECONDS


class AuthState(BaseModel):
    model_config = ConfigDict(frozen=True)

    logged_in: bool
    reason: str | None = None
    warning: str | None = None
    login_expires_at: str | None = None


def to_state(report: guard.AuthReport | None, error: Exception | None) -> AuthState:
    if error or report is None:
        return AuthState(logged_in=False, reason=str(error))
    expires_at = report.login_expires_at.isoformat() if report.login_expires_at is not None else None
    return AuthState(logged_in=True, warning=report.warning, login_expires_at=expires_at)


# Health polls often; `claude auth status` is cheap but not free, so share one result for a short while.
class AuthCache:
    def __init__(self) -> None:
        self.state: AuthState | None = None
        self.checked_at = 0.0
        self.lock = asyncio.Lock()

    def remember(self, state: AuthState) -> None:
        self.state = state
        self.checked_at = time.monotonic()

    async def get(self, parent: Mapping[str, str]) -> AuthState:
        async with self.lock:
            if self.state is not None and time.monotonic() - self.checked_at < AUTH_CACHE_SECONDS:
                return self.state
            report, error = await guard.run_auth_check(parent)
            state = to_state(report, error)
            self.remember(state)
            return state

    async def check(self, parent: Mapping[str, str]) -> utils.Result[guard.AuthReport]:
        report, error = await guard.run_auth_check(parent)
        self.remember(to_state(report, error))
        if error:
            return utils.err(error)
        return utils.ok(report)
