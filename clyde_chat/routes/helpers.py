from pydantic import BaseModel, Field
from starlette.requests import Request
from starlette.responses import JSONResponse

import clyde_chat.utils as utils
from clyde_chat.config import MESSAGE_MAX_CHARS
from clyde_chat.errors import BusyError, NotLoggedInError, SessionNotFoundError


class MessageRequest(BaseModel):
    message: str = Field(min_length=1, max_length=MESSAGE_MAX_CHARS)


ERROR_STATUS_CODES: dict[type[Exception], int] = {
    NotLoggedInError: 503,
    BusyError: 409,
    SessionNotFoundError: 404,
    ValueError: 422,
}


def error_response(error: Exception) -> JSONResponse:
    for error_type, status_code in ERROR_STATUS_CODES.items():
        if isinstance(error, error_type):
            return utils.json_error(str(error), status_code)
    return utils.json_error(str(error), 500)


async def read_message(request: Request) -> utils.Result[str]:
    body, error = await utils.safe_json(request)
    if error:
        return utils.err(error)
    parsed, error = utils.safe_validate(MessageRequest, body)
    if error:
        return utils.err(error)
    message = parsed.message.strip()
    if not message:
        return utils.err(ValueError("message must not be blank"))
    return utils.ok(message)
