from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict

import clyde_chat.utils as utils
from clyde_chat.config import CREDENTIALS_PATH
from clyde_chat.errors import NotLoggedInError


class OAuthMetadata(BaseModel):
    expiresAt: int | None = None
    refreshTokenExpiresAt: int | None = None
    subscriptionType: str | None = None
    scopes: list[str] = []


# Non-secret facts about the stored login. Token values are never copied into this.
class StoredLogin(BaseModel):
    model_config = ConfigDict(frozen=True)

    access_expires_at: datetime | None
    refresh_expires_at: datetime | None
    subscription_type: str | None
    modified_at: datetime

    def access_valid(self) -> bool:
        return self.access_expires_at is not None and self.access_expires_at > datetime.now(UTC)


OAUTH_KEY = "claudeAiOauth"
TOKEN_KEYS = ("accessToken", "refreshToken")
METADATA_KEYS = tuple(OAuthMetadata.model_fields)
INFERENCE_SCOPE = "user:inference"


def from_millis(value: int | None) -> datetime | None:
    return None if value is None else datetime.fromtimestamp(value / 1000, UTC)


def has_token(oauth: dict[object, object], key: str) -> bool:
    value = oauth.get(key)
    return isinstance(value, str) and bool(value.strip())


def not_logged_in(detail: str) -> NotLoggedInError:
    return NotLoggedInError(f"{detail}; log in again by running `claude` on the server")


def read_stored_login() -> utils.Result[StoredLogin]:
    if not CREDENTIALS_PATH.exists():
        return utils.err(not_logged_in(f"no stored claude.ai login ({CREDENTIALS_PATH} is missing)"))
    raw, error = utils.read_text(CREDENTIALS_PATH)
    if error:
        return utils.err(error)
    modified_at, error = utils.file_mtime(CREDENTIALS_PATH)
    if error:
        return utils.err(error)
    data, error = utils.parse_json(raw)
    if error or not isinstance(data, dict):
        return utils.err(not_logged_in(f"{CREDENTIALS_PATH} is not a JSON object"))

    oauth = data.get(OAUTH_KEY)
    if not isinstance(oauth, dict):
        return utils.err(not_logged_in(f"{CREDENTIALS_PATH} has no {OAUTH_KEY} login"))
    missing = [key for key in TOKEN_KEYS if not has_token(oauth, key)]
    if missing:
        return utils.err(not_logged_in(f"stored login is missing {', '.join(missing)}"))

    # Validate only the metadata keys so a token value can never end up in an error message.
    metadata, error = utils.safe_validate(OAuthMetadata, {key: oauth[key] for key in METADATA_KEYS if key in oauth})
    if error:
        return utils.err(not_logged_in(f"stored login metadata is malformed: {error}"))
    if INFERENCE_SCOPE not in metadata.scopes:
        return utils.err(not_logged_in(f"stored login lacks the {INFERENCE_SCOPE} scope"))

    login = StoredLogin(
        access_expires_at=from_millis(metadata.expiresAt),
        refresh_expires_at=from_millis(metadata.refreshTokenExpiresAt),
        subscription_type=metadata.subscriptionType,
        modified_at=modified_at,
    )
    if login.refresh_expires_at is not None and login.refresh_expires_at <= datetime.now(UTC):
        return utils.err(not_logged_in(f"stored login expired at {login.refresh_expires_at.isoformat()}"))
    return utils.ok(login)
