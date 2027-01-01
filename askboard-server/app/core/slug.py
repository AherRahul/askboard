"""Workspace address slugs (plan 4.3 step 2).

"acme marketing 2" -> "acme-marketing-2": lower-case, every run of characters other than a-z and 0-9
becomes one hyphen, hyphens trimmed, at most 63 characters (one DNS label).
"""

from __future__ import annotations

import re

MAX_LENGTH = 63

RESERVED = frozenset(
    {
        "app", "www", "api", "admin", "docs", "status", "mail", "static", "assets",
        "cdn", "help", "support", "blog", "auth", "login", "signup",
    }
)  # fmt: skip


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug[:MAX_LENGTH].rstrip("-")


def is_reserved(slug: str) -> bool:
    return slug in RESERVED
