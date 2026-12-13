from starlette.requests import Request
from starlette.responses import JSONResponse

from clyde_chat.services import RUNNER

from .helpers import error_response


async def cancel_session_route(request: Request) -> JSONResponse:
    session_id = str(request.path_params["session_id"])
    cancelled, error = await RUNNER.cancel(session_id)
    if error:
        return error_response(error)
    return JSONResponse({"ok": True, "cancelled": cancelled}, status_code=200)
