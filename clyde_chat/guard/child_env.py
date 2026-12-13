from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict

import clyde_chat.utils as utils
from clyde_chat.config import HOME_DIR, TOKEN_ENV_VAR
from clyde_chat.errors import BillingGuardError

from .forbidden import is_forbidden_env_key
from .login import Login, find_login, get_token

# The child env is built from scratch: only these are copied from the runner's own env.
PASSTHROUGH_VARS = ("USER", "LOGNAME", "LANG", "LC_ALL", "LC_CTYPE", "TZ")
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
    # claude finds the stored login and user settings under $HOME/.claude.
    "HOME": str(HOME_DIR),
    "PATH": CHILD_PATH,
    "SHELL": "/bin/bash",
    "DISABLE_AUTOUPDATER": "1",
    "GIT_TERMINAL_PROMPT": "0",
    # The frontend ./restart (bun build) takes minutes; the Bash tool default is 2.
    "BASH_DEFAULT_TIMEOUT_MS": "600000",
    "BASH_MAX_TIMEOUT_MS": "900000",
}


class ChildEnv(BaseModel):
    model_config = ConfigDict(frozen=True)

    login: Login
    env: dict[str, str]


def build_child_env(parent: Mapping[str, str]) -> utils.Result[ChildEnv]:
    login, error = find_login(parent)
    if error:
        return utils.err(error)

    env = {key: parent[key] for key in PASSTHROUGH_VARS if key in parent}
    env.update(CHILD_FIXED_VARS)
    token = get_token(parent)
    if login.kind == "token" and token is not None:
        env[TOKEN_ENV_VAR] = token

    leaked = sorted(key for key in env if is_forbidden_env_key(key))
    if leaked:
        return utils.err(BillingGuardError(f"child env would contain forbidden vars: {', '.join(leaked)}"))
    return utils.ok(ChildEnv(login=login, env=env))
