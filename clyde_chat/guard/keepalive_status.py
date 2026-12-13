from datetime import datetime

from pydantic import BaseModel, ConfigDict

import clyde_chat.utils as utils
from clyde_chat.config import KEEPALIVE_STATUS_PATH


# Written by `python -m clyde_chat.keepalive` after each daily run; read by health and preflight.
class KeepaliveStatus(BaseModel):
    model_config = ConfigDict(frozen=True)

    ok: bool
    checked_at: datetime
    reason: str | None = None
    method: str | None = None
    refreshed: bool = False
    access_expires_at: datetime | None = None
    login_expires_at: datetime | None = None


def read_keepalive_status() -> utils.Result[KeepaliveStatus | None]:
    if not KEEPALIVE_STATUS_PATH.exists():
        return utils.ok(None)
    raw, error = utils.read_text(KEEPALIVE_STATUS_PATH)
    if error:
        return utils.err(error)
    status, error = utils.safe_validate_json(KeepaliveStatus, raw)
    if error:
        return utils.err(error, f"Invalid {KEEPALIVE_STATUS_PATH}")
    return utils.ok(status)


def write_keepalive_status(status: KeepaliveStatus) -> utils.Result[None]:
    _, error = utils.ensure_dir(KEEPALIVE_STATUS_PATH.parent)
    if error:
        return utils.err(error)
    return utils.write_text_atomic(KEEPALIVE_STATUS_PATH, status.model_dump_json(indent=2))
