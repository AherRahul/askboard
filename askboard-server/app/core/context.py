"""Per-request context: the request id and the fields the access log line carries.

Sync endpoints run in a thread pool with a copy of the context, so the log fields are kept in one
mutable dict that both the middleware and the endpoint see.
"""

from __future__ import annotations

from contextvars import ContextVar
from typing import Any

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)
log_fields_var: ContextVar[dict[str, Any] | None] = ContextVar("log_fields", default=None)


def current_request_id() -> str | None:
    return request_id_var.get()


def bind_log(**fields: Any) -> None:
    """Add fields (organization_id, user_id...) to this request's access log line."""
    target = log_fields_var.get()
    if target is not None:
        target.update(fields)
