"""Reply and error envelopes shared by every endpoint (plan 4.13).

Success: {"success": true, "data": ..., "meta": {...}}   (meta only when there is something to say)
Error:   {"success": false, "error": {"code", "message", "details", "request_id"}}
"""

from __future__ import annotations

from typing import Any, Generic, Literal, TypeVar

from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.core.context import current_request_id


class ApiError(Exception):
    """Raise anywhere in a request to answer with the error envelope."""

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details or {}
        self.headers = headers


def error_body(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "success": False,
        "error": {"code": code, "message": message, "details": details or {}, "request_id": current_request_id()},
    }


def ok(data: Any, meta: dict[str, Any] | None = None, status_code: int = 200) -> JSONResponse:
    """Wrap a reply. Pydantic models go through their own serializers (UTC timestamps end in Z)."""
    body: dict[str, Any] = {"success": True, "data": jsonable_encoder(data)}
    if meta is not None:
        body["meta"] = jsonable_encoder(meta)
    return JSONResponse(body, status_code=status_code)


# --- Common errors, with the plan's wording (4.4) ---------------------------------------------

REQUIRED = "This field is required."


def validation_error(fields: dict[str, str]) -> ApiError:
    return ApiError(400, "validation_error", "Check the highlighted fields.", {"fields": fields})


def not_found() -> ApiError:
    return ApiError(404, "not_found", "Not found.")


def forbidden() -> ApiError:
    return ApiError(403, "forbidden", "You don't have permission to do that.")


def rate_limited(retry_after: int, message: str = "Too many requests. Wait a moment and try again.") -> ApiError:
    return ApiError(
        429, "rate_limited", message, {"retry_after": retry_after}, headers={"Retry-After": str(retry_after)}
    )


# --- OpenAPI shapes (documentation; endpoints build the JSON with ok()) -----------------------


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict[str, Any]
    request_id: str | None


class ErrorEnvelope(BaseModel):
    success: Literal[False] = False
    error: ErrorDetail


T = TypeVar("T")


class Envelope(BaseModel, Generic[T]):  # noqa: UP046 - pydantic generic models use Generic[T]
    success: Literal[True] = True
    data: T


class PageMeta(BaseModel):
    page: int
    page_size: int
    total: int


class PagedEnvelope(BaseModel, Generic[T]):  # noqa: UP046
    success: Literal[True] = True
    data: list[T]
    meta: PageMeta


ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    400: {"model": ErrorEnvelope},
    401: {"model": ErrorEnvelope},
    403: {"model": ErrorEnvelope},
    404: {"model": ErrorEnvelope},
    429: {"model": ErrorEnvelope},
}
