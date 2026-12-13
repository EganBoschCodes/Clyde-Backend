from pydantic import BaseModel

import clyde_chat.utils as utils
from clyde_chat.config import AUTH_STATUS_TIMEOUT_SECONDS, CLAUDE_BIN, SMART_HOME_DIR
from clyde_chat.errors import BillingGuardError


class AuthStatus(BaseModel):
    loggedIn: bool = False
    authMethod: str | None = None
    apiProvider: str | None = None
    apiKeySource: str | None = None


# `claude auth status` reports authMethod "oauth_token" for CLAUDE_CODE_OAUTH_TOKEN and
# "api_key" (plus an apiKeySource) when an API key or apiKeyHelper is in play.
SUBSCRIPTION_AUTH_METHODS = frozenset({"oauth_token"})
FIRST_PARTY_PROVIDER = "firstParty"


def describe(status: AuthStatus) -> str:
    return f"authMethod={status.authMethod} apiProvider={status.apiProvider} apiKeySource={status.apiKeySource}"


async def check_auth_status(env: dict[str, str]) -> utils.Result[AuthStatus]:
    output, error = await utils.run_command([str(CLAUDE_BIN), "auth", "status", "--json"], SMART_HOME_DIR, env, AUTH_STATUS_TIMEOUT_SECONDS)
    if error:
        return utils.err(BillingGuardError(str(error)))

    status, error = utils.safe_validate_json(AuthStatus, output.stdout)
    if error:
        return utils.err(BillingGuardError(f"could not parse `claude auth status`: {output.stdout[:200]} {output.stderr[:200]}"))

    if not status.loggedIn:
        return utils.err(BillingGuardError("claude reports not logged in"))
    if status.authMethod not in SUBSCRIPTION_AUTH_METHODS or status.apiProvider != FIRST_PARTY_PROVIDER or status.apiKeySource is not None:
        return utils.err(BillingGuardError(f"claude is not using subscription auth ({describe(status)})"))
    return utils.ok(status)
