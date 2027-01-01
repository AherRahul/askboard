"""Field checks with the plan's messages (4.4). Endpoints collect every problem, then raise once."""

from __future__ import annotations

import re

from app.core.envelope import REQUIRED, validation_error

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s.]+$")
# E.164: "+", then 8 to 15 digits, the first not 0 (plan 4.3 step 7).
MOBILE_RE = re.compile(r"^\+[1-9]\d{7,14}$")

BAD_EMAIL = "Enter a valid email address."
BAD_MOBILE = "Enter a valid mobile number."


class FieldErrors:
    def __init__(self) -> None:
        self.fields: dict[str, str] = {}

    def add(self, field: str, message: str) -> None:
        self.fields.setdefault(field, message)

    def required(self, field: str, value: str | None) -> str | None:
        """The trimmed value, or None after recording "This field is required."."""
        cleaned = (value or "").strip()
        if not cleaned:
            self.add(field, REQUIRED)
            return None
        return cleaned

    def email(self, field: str, value: str | None) -> str | None:
        cleaned = self.required(field, value)
        if cleaned is not None and (len(cleaned) > 254 or not EMAIL_RE.match(cleaned)):
            self.add(field, BAD_EMAIL)
            return None
        return cleaned.lower() if cleaned else None

    def length(self, field: str, value: str | None, low: int, high: int, label: str) -> None:
        if value is not None and not low <= len(value) <= high:
            self.add(field, f"{label} must be {low} to {high} characters.")

    def raise_if_any(self) -> None:
        if self.fields:
            raise validation_error(self.fields)


def normalise_mobile(value: str | None) -> str | None:
    """Strip spaces, dashes and brackets; None for an empty value."""
    if value is None:
        return None
    cleaned = re.sub(r"[\s\-()]", "", value)
    return cleaned or None
