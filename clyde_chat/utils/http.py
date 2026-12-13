from starlette.requests import Request
from starlette.responses import JSONResponse

from .result import Result, err, ok


async def safe_json(request: Request) -> Result[dict[str, object]]:
    try:
        body = await request.json()
    except Exception as e:
        return err(ValueError(f"Failed to parse JSON body: {e}"))
    if not isinstance(body, dict):
        return err(ValueError("request body must be a JSON object"))
    return ok(body)


def json_error(message: str, status_code: int) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status_code)
