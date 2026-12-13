from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from starlette.applications import Starlette
from starlette.routing import Route

import clyde_chat.routes as routes
from clyde_chat.services import RUNNER, STORE


@asynccontextmanager
async def lifespan(app: Starlette) -> AsyncIterator[None]:
    del app
    _, error = STORE.load()
    if error:
        raise RuntimeError(f"[clyde-chat] failed to load sessions: {error}")
    orphaned, error = STORE.mark_interrupted()
    if error:
        print(f"[clyde-chat] failed to mark orphaned sessions: {error}")
    elif orphaned:
        print(f"[clyde-chat] marked {len(orphaned)} orphaned session(s) interrupted")
    try:
        yield
    finally:
        await RUNNER.shutdown()


app = Starlette(
    routes=[
        Route("/chat/health", routes.health_route, methods=["GET"]),
        Route("/chat/sessions", routes.list_sessions_route, methods=["GET"]),
        Route("/chat/sessions", routes.create_session_route, methods=["POST"]),
        Route("/chat/sessions/{session_id}/messages", routes.post_message_route, methods=["POST"]),
        Route("/chat/sessions/{session_id}/cancel", routes.cancel_session_route, methods=["POST"]),
        Route("/chat/sessions/{session_id}/events", routes.stream_events_route, methods=["GET"]),
    ],
    lifespan=lifespan,
)
