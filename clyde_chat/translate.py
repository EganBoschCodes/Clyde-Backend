import json

from pydantic import BaseModel, ConfigDict

import clyde_chat.utils as utils
from clyde_chat.config import SUMMARY_MAX_CHARS
from clyde_chat.models import PendingEvent


class StreamEnvelope(BaseModel):
    type: str
    subtype: str | None = None
    parent_tool_use_id: str | None = None


class InitEvent(BaseModel):
    session_id: str
    apiKeySource: str | None = None


class ContentBlock(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: str
    text: str | None = None
    name: str | None = None
    input: dict[str, object] | None = None
    content: str | list[dict[str, object]] | None = None
    is_error: bool | None = None


class StreamMessage(BaseModel):
    content: list[ContentBlock] | str = []


class MessageEvent(BaseModel):
    message: StreamMessage


class ResultEvent(BaseModel):
    subtype: str | None = None
    is_error: bool = False
    duration_ms: int = 0
    num_turns: int = 0
    result: str | None = None


# Which tool input field best describes the call, in priority order.
SUMMARY_FIELDS: dict[str, tuple[str, ...]] = {
    "Bash": ("command",),
    "Read": ("file_path",),
    "Edit": ("file_path",),
    "Write": ("file_path",),
    "NotebookEdit": ("notebook_path",),
    "Glob": ("pattern", "path"),
    "Grep": ("pattern", "path"),
    "Skill": ("skill", "args"),
}


def truncate(text: str) -> str:
    if len(text) <= SUMMARY_MAX_CHARS:
        return text
    return text[:SUMMARY_MAX_CHARS] + "…"


def summarize_tool_input(name: str, tool_input: dict[str, object]) -> str:
    if name == "TodoWrite":
        todos = tool_input.get("todos")
        return f"{len(todos)} todo items" if isinstance(todos, list) else "update todos"

    fields = SUMMARY_FIELDS.get(name)
    if fields is None:
        return truncate(json.dumps(tool_input, default=str))
    parts = [str(tool_input[field]) for field in fields if tool_input.get(field)]
    return truncate(" in ".join(parts) if name in ("Glob", "Grep") else " ".join(parts))


def summarize_tool_result(content: str | list[dict[str, object]] | None) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return truncate(content.strip())
    texts = [str(block.get("text", "")) for block in content if block.get("type") == "text"]
    return truncate("\n".join(texts).strip())


def translate_assistant(raw: object) -> list[PendingEvent]:
    event, error = utils.safe_validate(MessageEvent, raw)
    if error or isinstance(event.message.content, str):
        return []

    pending: list[PendingEvent] = []
    for block in event.message.content:
        if block.type == "text" and block.text and block.text.strip():
            pending.append(PendingEvent(type="assistant_text", data={"text": block.text}))
            continue
        if block.type == "tool_use" and block.name:
            summary = summarize_tool_input(block.name, block.input or {})
            pending.append(PendingEvent(type="tool_use", data={"tool": block.name, "summary": summary}))
    return pending


def translate_user(raw: object) -> list[PendingEvent]:
    event, error = utils.safe_validate(MessageEvent, raw)
    if error or isinstance(event.message.content, str):
        return []

    return [
        PendingEvent(type="tool_result", data={"ok": not block.is_error, "summary": summarize_tool_result(block.content)})
        for block in event.message.content
        if block.type == "tool_result"
    ]


def translate_result(raw: object) -> list[PendingEvent]:
    event, error = utils.safe_validate(ResultEvent, raw)
    if error:
        return [PendingEvent(type="error", data={"message": f"Unreadable result event: {error}"})]

    pending = [PendingEvent(type="result", data={"is_error": event.is_error, "duration_ms": event.duration_ms, "num_turns": event.num_turns})]
    if event.is_error:
        pending.append(PendingEvent(type="error", data={"message": truncate(event.result or event.subtype or "Claude reported an error")}))
    return pending


# Turns one post-init stream-json line into zero or more chat events.
def translate(envelope: StreamEnvelope, raw: object) -> list[PendingEvent]:
    if envelope.parent_tool_use_id is not None:
        return []
    match envelope.type:
        case "assistant":
            return translate_assistant(raw)
        case "user":
            return translate_user(raw)
        case "result":
            return translate_result(raw)
        case _:
            return []
