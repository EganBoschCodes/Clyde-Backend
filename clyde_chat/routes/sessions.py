from starlette.requests import Request
from starlette.responses import JSONResponse

from clyde_chat.services import RUNNER, STORE

from .helpers import error_response, read_message


async def list_sessions_route(request: Request) -> JSONResponse:
    del request
    return JSONResponse([meta.public() for meta in STORE.newest_first()])


async def create_session_route(request: Request) -> JSONResponse:
    message, error = await read_message(request)
    if error:
        return error_response(error)
    meta, error = RUNNER.start_session(message)
    if error:
        return error_response(error)
    return JSONResponse({"id": meta.id}, status_code=201)
