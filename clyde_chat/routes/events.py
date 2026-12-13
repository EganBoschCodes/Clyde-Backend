import asyncio
from collections.abc import AsyncIterator

from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse

import clyde_chat.utils as utils
from clyde_chat.config import PING_INTERVAL_SECONDS
from clyde_chat.models import ChatEvent
from clyde_chat.services import STORE

SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"}


def format_event(event: ChatEvent) -> str:
    return f"id: {event.seq}\ndata: {event.model_dump_json()}\n\n"


def parse_after(request: Request) -> utils.Result[int]:
    raw = request.query_params.get("after") or request.headers.get("last-event-id") or "0"
    if not raw.isdigit():
        return utils.err(ValueError("after must be a non-negative integer"))
    return utils.ok(int(raw))


async def event_stream(session_id: str, after: int) -> AsyncIterator[str]:
    # Subscribe before replaying so nothing emitted during the replay is lost.
    queue = STORE.subscribe(session_id)
    try:
        last_seq = after
        yield ": connected\n\n"
        for event in STORE.read_events(session_id, after):
            yield format_event(event)
            last_seq = event.seq

        while True:
            try:
                event = await asyncio.wait_for(queue.get(), PING_INTERVAL_SECONDS)
            except TimeoutError:
                yield ": ping\n\n"
                continue
            if event.seq <= last_seq:
                continue
            yield format_event(event)
            last_seq = event.seq
    finally:
        STORE.unsubscribe(session_id, queue)


async def stream_events_route(request: Request) -> Response:
    session_id = str(request.path_params["session_id"])
    if STORE.get(session_id) is None:
        return utils.json_error(f"unknown session {session_id}", 404)
    after, error = parse_after(request)
    if error:
        return JSONResponse({"error": str(error)}, status_code=422)
    return StreamingResponse(event_stream(session_id, after), media_type="text/event-stream", headers=SSE_HEADERS)
