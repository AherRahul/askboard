"""Exception handlers: every error leaves the server in the error envelope (plan 7.1 step 3)."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.envelope import REQUIRED, ApiError, error_body
from app.core.middleware import INTERNAL_MESSAGE

_HTTP_CODES = {
    400: ("bad_request", "That request isn't valid."),
    401: ("not_authenticated", "Sign in to continue."),
    403: ("forbidden", "You don't have permission to do that."),
    404: ("not_found", "Not found."),
    405: ("method_not_allowed", "That method isn't allowed here."),
    429: ("rate_limited", "Too many requests. Wait a moment and try again."),
}


def _field_name(loc: tuple[Any, ...]) -> str:
    # ("body", "user", "email") -> "user.email"; ("query", "page") -> "page"
    parts = (
        [str(p) for p in loc[1:]]
        if loc and loc[0] in ("body", "query", "path", "header", "cookie")
        else [str(p) for p in loc]
    )
    return ".".join(parts) or "body"


def _field_message(error: dict[str, Any]) -> str:
    kind = error.get("type", "")
    if kind == "missing":
        return REQUIRED
    if kind == "json_invalid":
        return "The request body isn't valid JSON."
    return "This value isn't valid."


async def _api_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ApiError)
    return JSONResponse(error_body(exc.code, exc.message, exc.details), status_code=exc.status, headers=exc.headers)


async def _validation_error(_: Request, exc: Exception) -> JSONResponse:
    # FastAPI's own 422 becomes our 400 validation_error with details.fields (plan 4.13).
    assert isinstance(exc, RequestValidationError)
    fields: dict[str, str] = {}
    for error in exc.errors():
        fields.setdefault(_field_name(tuple(error.get("loc", ()))), _field_message(error))
    return JSONResponse(
        error_body("validation_error", "Check the highlighted fields.", {"fields": fields}), status_code=400
    )


async def _http_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    code, message = _HTTP_CODES.get(exc.status_code, ("error", "That didn't work."))
    if exc.status_code >= 500:
        code, message = "internal_error", INTERNAL_MESSAGE
    return JSONResponse(error_body(code, message), status_code=exc.status_code, headers=exc.headers)


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _api_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(StarletteHTTPException, _http_error)
