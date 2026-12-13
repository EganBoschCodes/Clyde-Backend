from typing import Literal

from pydantic import BaseModel, ConfigDict

type SessionStatus = Literal["running", "done", "error", "cancelled", "interrupted"]
type JsonScalar = str | int | float | bool | None
type EventData = dict[str, JsonScalar]

PUBLIC_SESSION_FIELDS = {"id", "title", "status", "created_at", "updated_at"}


class SessionMeta(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    title: str
    status: SessionStatus
    created_at: str
    updated_at: str
    claude_session_id: str | None = None

    def public(self) -> dict[str, object]:
        return self.model_dump(include=PUBLIC_SESSION_FIELDS)


class SessionIndex(BaseModel):
    sessions: list[SessionMeta] = []


class ChatEvent(BaseModel):
    model_config = ConfigDict(frozen=True, extra="allow")

    seq: int
    ts: str
    type: str


class PendingEvent(BaseModel):
    model_config = ConfigDict(frozen=True)

    type: str
    data: EventData = {}
