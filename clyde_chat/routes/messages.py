from starlette.requests import Request
from starlette.responses import JSONResponse

from clyde_chat.services import RUNNER

from .helpers import error_response, read_message


async def post_message_route(request: Request) -> JSONResponse:
    session_id = str(request.path_params["session_id"])
    message, error = await read_message(request)
    if error:
        return error_response(error)
    _, error = RUNNER.continue_session(session_id, message)
    if error:
        return error_response(error)
    return JSONResponse({"id": session_id}, status_code=202)
