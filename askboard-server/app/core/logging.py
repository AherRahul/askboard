"""JSON logs with the request id on every line, and secrets scrubbed before anything is written."""

from __future__ import annotations

import logging
import sys
from collections.abc import MutableMapping
from typing import Any

import structlog

from app.core.context import current_request_id

# Any key containing one of these words is replaced, at any depth.
_SECRET_WORDS = ("password", "token", "secret", "cookie", "authorization", "csrf", "code", "key_ring")
# Keys that contain a secret word but are safe and useful.
_SAFE_KEYS = {"status_code", "error_code", "code_purpose"}


def _redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: ("<redacted>" if _is_secret_key(k) else _redact(v)) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_redact(v) for v in value]
    return value


def _is_secret_key(key: object) -> bool:
    k = str(key).lower()
    return k not in _SAFE_KEYS and any(word in k for word in _SECRET_WORDS)


def _redact_processor(_: Any, __: str, event: MutableMapping[str, Any]) -> MutableMapping[str, Any]:
    for key in list(event.keys()):
        if key == "event":
            continue
        event[key] = "<redacted>" if _is_secret_key(key) else _redact(event[key])
    return event


def _add_request_id(_: Any, __: str, event: MutableMapping[str, Any]) -> MutableMapping[str, Any]:
    rid = current_request_id()
    if rid is not None:
        event.setdefault("request_id", rid)
    return event


def configure_logging(level: str = "INFO") -> None:
    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=level)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            _add_request_id,
            _redact_processor,
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelName(level)),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str = "dataviz") -> Any:
    return structlog.get_logger(name)
