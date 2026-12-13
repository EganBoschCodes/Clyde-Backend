from starlette.requests import Request
from starlette.responses import JSONResponse

from clyde_chat.services import RUNNER


async def health_route(request: Request) -> JSONResponse:
    del request
    return JSONResponse({"ok": True, "logged_in": RUNNER.logged_in(), "busy": RUNNER.busy()})
