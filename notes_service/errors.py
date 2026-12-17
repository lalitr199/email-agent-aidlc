"""Uniform 422 error responses.

HTTPException (including the 401 from notes_service.auth) uses FastAPI's default
handler, which keeps the WWW-Authenticate header and returns {"detail": ...}.
"""

from collections.abc import Sequence
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from notes_service.auth import authenticate_request, is_protected_path

_LOCATION_PREFIXES = {"body", "query", "path", "header", "cookie"}


def _clean_message(message: str) -> str:
    # Pydantic prefixes errors raised from validators with "Value error, ".
    prefix = "Value error, "
    return message[len(prefix) :] if message.startswith(prefix) else message


def _describe(error: dict[str, Any]) -> tuple[str, str, str]:
    """Return (field, message, sentence) for one pydantic error."""
    loc = [str(part) for part in error.get("loc", ())]
    field = ".".join(loc)
    error_type = error.get("type", "")
    message = _clean_message(str(error.get("msg", "Invalid value")))

    if error_type == "json_invalid":
        return field, message, "Request body is not valid JSON"
    if error_type == "missing" and loc == ["body"]:
        return field, "Field required", "Request body is required"

    short = loc[1:] if loc and loc[0] in _LOCATION_PREFIXES else loc
    name = ".".join(short)
    if error_type == "extra_forbidden":
        message = "Unknown field"
    sentence = f"{name}: {message}" if name else message
    return field, message, sentence


def build_validation_payload(errors: Sequence[Any]) -> dict[str, Any]:
    items: list[dict[str, str]] = []
    sentences: list[str] = []
    for error in errors:
        field, message, sentence = _describe(dict(error))
        items.append({"field": field, "message": message})
        if sentence not in sentences:
            sentences.append(sentence)
    detail = "; ".join(sentences) if sentences else "Invalid request"
    return {"detail": detail, "errors": items}


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    # Authentication takes precedence over validation on protected routes.
    if is_protected_path(request.url.path):
        auth_error = await authenticate_request(request)
        if auth_error is not None:
            return JSONResponse(
                status_code=auth_error.status_code,
                content={"detail": auth_error.detail},
                headers=auth_error.headers,
            )
    return JSONResponse(status_code=422, content=build_validation_payload(exc.errors()))


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
