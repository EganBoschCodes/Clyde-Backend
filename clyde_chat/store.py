import asyncio
import uuid
from pathlib import Path

import clyde_chat.utils as utils
from clyde_chat.config import TITLE_MAX_CHARS
from clyde_chat.errors import SessionNotFoundError
from clyde_chat.models import ChatEvent, EventData, PendingEvent, SessionIndex, SessionMeta, SessionStatus


def make_title(message: str) -> str:
    collapsed = " ".join(message.split())
    if len(collapsed) <= TITLE_MAX_CHARS:
        return collapsed
    return collapsed[:TITLE_MAX_CHARS].rstrip() + "…"


class SessionStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.index_path = root / "sessions.json"
        self.sessions: dict[str, SessionMeta] = {}
        self.last_seq: dict[str, int] = {}
        self.subscribers: dict[str, set[asyncio.Queue[ChatEvent]]] = {}

    def log_path(self, session_id: str) -> Path:
        return self.root / f"{session_id}.jsonl"

    def load(self) -> utils.Result[None]:
        _, error = utils.ensure_dir(self.root)
        if error:
            return utils.err(error)
        if not self.index_path.exists():
            return utils.ok(None)

        raw, error = utils.read_text(self.index_path)
        if error:
            return utils.err(error)
        index, error = utils.safe_validate_json(SessionIndex, raw)
        if error:
            return utils.err(error, "Session index is corrupt")

        for meta in index.sessions:
            self.sessions[meta.id] = meta
            events = self.read_events(meta.id, 0)
            self.last_seq[meta.id] = events[-1].seq if events else 0
        return utils.ok(None)

    def save_index(self) -> utils.Result[None]:
        index = SessionIndex(sessions=list(self.sessions.values()))
        return utils.write_text_atomic(self.index_path, index.model_dump_json(indent=1))

    def get(self, session_id: str) -> SessionMeta | None:
        return self.sessions.get(session_id)

    def newest_first(self) -> list[SessionMeta]:
        return sorted(self.sessions.values(), key=lambda meta: meta.created_at, reverse=True)

    def create(self, first_message: str) -> utils.Result[SessionMeta]:
        now = utils.now_iso()
        meta = SessionMeta(id=str(uuid.uuid4()), title=make_title(first_message), status="running", created_at=now, updated_at=now)
        self.sessions[meta.id] = meta
        self.last_seq[meta.id] = 0
        _, error = self.save_index()
        if error:
            return utils.err(error)
        return utils.ok(meta)

    def update(self, session_id: str, changes: dict[str, object]) -> utils.Result[SessionMeta]:
        meta = self.sessions.get(session_id)
        if meta is None:
            return utils.err(SessionNotFoundError(f"unknown session {session_id}"))
        updated = meta.model_copy(update={**changes, "updated_at": utils.now_iso()})
        self.sessions[session_id] = updated
        _, error = self.save_index()
        if error:
            return utils.err(error)
        return utils.ok(updated)

    def set_status(self, session_id: str, status: SessionStatus) -> utils.Result[SessionMeta]:
        meta, error = self.update(session_id, {"status": status})
        if error:
            return utils.err(error)
        _, error = self.append(session_id, PendingEvent(type="status", data={"state": status}))
        if error:
            return utils.err(error)
        return utils.ok(meta)

    def append(self, session_id: str, pending: PendingEvent) -> utils.Result[ChatEvent]:
        if session_id not in self.sessions:
            return utils.err(SessionNotFoundError(f"unknown session {session_id}"))

        seq = self.last_seq.get(session_id, 0) + 1
        payload: EventData = {**pending.data, "seq": seq, "ts": utils.now_iso(), "type": pending.type}
        event = ChatEvent.model_validate(payload)
        _, error = utils.append_line(self.log_path(session_id), event.model_dump_json())
        if error:
            return utils.err(error)

        self.last_seq[session_id] = seq
        for queue in self.subscribers.get(session_id, set()):
            queue.put_nowait(event)
        return utils.ok(event)

    def read_events(self, session_id: str, after: int) -> list[ChatEvent]:
        path = self.log_path(session_id)
        if not path.exists():
            return []
        raw, error = utils.read_text(path)
        if error:
            return []

        events: list[ChatEvent] = []
        for line in raw.splitlines():
            if not line.strip():
                continue
            event, error = utils.safe_validate_json(ChatEvent, line)
            if error:
                continue
            if event.seq <= after:
                continue
            events.append(event)
        return events

    def subscribe(self, session_id: str) -> asyncio.Queue[ChatEvent]:
        queue: asyncio.Queue[ChatEvent] = asyncio.Queue()
        self.subscribers.setdefault(session_id, set()).add(queue)
        return queue

    def unsubscribe(self, session_id: str, queue: asyncio.Queue[ChatEvent]) -> None:
        queues = self.subscribers.get(session_id)
        if queues is None:
            return
        queues.discard(queue)
        if not queues:
            del self.subscribers[session_id]

    def mark_interrupted(self) -> utils.Result[list[str]]:
        orphaned = [meta.id for meta in self.sessions.values() if meta.status == "running"]
        for session_id in orphaned:
            _, error = self.append(session_id, PendingEvent(type="error", data={"message": "The chat runner restarted while this session was running."}))
            if error:
                return utils.err(error)
            _, error = self.set_status(session_id, "interrupted")
            if error:
                return utils.err(error)
        return utils.ok(orphaned)
