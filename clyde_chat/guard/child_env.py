from collections.abc import Mapping

import clyde_chat.utils as utils
from clyde_chat.config import HOME_DIR, TOKEN_ENV_VAR
from clyde_chat.errors import BillingGuardError, NotLoggedInError

from .forbidden import is_forbidden_env_key

# The child env is built from scratch: only these are copied from the runner's own env.
PASSTHROUGH_VARS = ("HOME", "USER", "LOGNAME", "LANG", "LC_ALL", "LC_CTYPE", "TZ")
CHILD_PATH = ":".join((
    str(HOME_DIR / ".local" / "bin"),
    str(HOME_DIR / ".bun" / "bin"),
    "/usr/local/sbin",
    "/usr/local/bin",
    "/usr/sbin",
    "/usr/bin",
    "/sbin",
    "/bin",
))
CHILD_FIXED_VARS = {
    "PATH": CHILD_PATH,
    "SHELL": "/bin/bash",
    "DISABLE_AUTOUPDATER": "1",
    "GIT_TERMINAL_PROMPT": "0",
    # The frontend ./restart (bun build) takes minutes; the Bash tool default is 2.
    "BASH_DEFAULT_TIMEOUT_MS": "600000",
    "BASH_MAX_TIMEOUT_MS": "900000",
}


def get_token(parent: Mapping[str, str]) -> str | None:
    token = parent.get(TOKEN_ENV_VAR, "").strip()
    return token or None


def build_child_env(parent: Mapping[str, str]) -> utils.Result[dict[str, str]]:
    token = get_token(parent)
    if token is None:
        return utils.err(NotLoggedInError(f"not logged in: {TOKEN_ENV_VAR} is not set"))

    env = {key: parent[key] for key in PASSTHROUGH_VARS if key in parent}
    env.update(CHILD_FIXED_VARS)
    env[TOKEN_ENV_VAR] = token

    leaked = sorted(key for key in env if is_forbidden_env_key(key))
    if leaked:
        return utils.err(BillingGuardError(f"child env would contain forbidden vars: {', '.join(leaked)}"))
    return utils.ok(env)
