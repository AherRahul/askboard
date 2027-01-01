"""Which workspace a request is for, from its Host header (plan 4.2).

- the root app host (app.localhost in development) is no workspace, except during sign-in;
- <slug>.<suffix> is that workspace;
- anything else (for example localhost:8000 when calling the API directly) is treated like the root.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlsplit

from app.config import Settings

SLUG_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")


@dataclass(frozen=True)
class HostInfo:
    kind: Literal["root", "workspace", "other"]
    hostname: str
    slug: str | None = None

    @property
    def is_workspace(self) -> bool:
        return self.kind == "workspace"


def hostname_of(raw_host: str) -> str:
    """Lower-cased host without its port."""
    host = raw_host.strip().lower()
    if host.startswith("["):  # IPv6 literal
        return host.split("]")[0] + "]"
    return host.rsplit(":", 1)[0] if ":" in host else host


def parse_host(raw_host: str, settings: Settings) -> HostInfo:
    hostname = hostname_of(raw_host)
    if hostname == settings.root_host.lower():
        return HostInfo("root", hostname)
    suffix = "." + settings.workspace_host_suffix.lower()
    if hostname.endswith(suffix):
        label = hostname[: -len(suffix)]
        if SLUG_RE.match(label):
            return HostInfo("workspace", hostname, label)
    return HostInfo("other", hostname)


def origin_allowed(origin: str | None, settings: Settings) -> bool:
    """Pre-session endpoints must be called from one of our own pages (plan 4.7)."""
    if not origin:
        return False
    parts = urlsplit(origin)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return False
    return parse_host(parts.hostname, settings).kind in ("root", "workspace")
