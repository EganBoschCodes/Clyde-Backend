from starlette.requests import Request
from starlette.responses import JSONResponse

from clyde_chat.services import RUNNER


# The frontend reads ok/logged_in/busy; reason, warning and login_expires_at are additive diagnostics.
async def health_route(request: Request) -> JSONResponse:
    del request
    auth = await RUNNER.auth_state()
    return JSONResponse({
        "ok": True,
        "logged_in": auth.logged_in,
        "busy": RUNNER.busy(),
        "reason": auth.reason,
        "warning": auth.warning,
        "login_expires_at": auth.login_expires_at,
    })
