from collections.abc import Mapping
from typing import Literal

from pydantic import BaseModel, ConfigDict

import clyde_chat.utils as utils
from clyde_chat.config import TOKEN_ENV_VAR
from clyde_chat.errors import NotLoggedInError

from .credentials import StoredLogin, read_stored_login

# "token": CLAUDE_CODE_OAUTH_TOKEN from `claude setup-token`. "stored": the interactive claude.ai login.
type LoginKind = Literal["token", "stored"]


class Login(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: LoginKind
    stored: StoredLogin | None = None


def get_token(parent: Mapping[str, str]) -> str | None:
    token = parent.get(TOKEN_ENV_VAR, "").strip()
    return token or None


# Layer 1: some subscription login must exist. The env token wins, as it does inside claude.
def find_login(parent: Mapping[str, str]) -> utils.Result[Login]:
    if get_token(parent) is not None:
        return utils.ok(Login(kind="token"))
    stored, error = read_stored_login()
    if error:
        return utils.err(NotLoggedInError(f"not logged in: {TOKEN_ENV_VAR} is not set and {error}"))
    return utils.ok(Login(kind="stored", stored=stored))
