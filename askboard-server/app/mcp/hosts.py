"""Which workspace an AI client request is for, and the public address it was made on (plan 09 sections 4.3 and
4.7).

`/mcp`, `/oauth/*` and `/.well-known/*` answer only on a workspace host (`<slug>.<app domain>`); on the root host
they are 404. In development, `mcp_dev_hosts` can also map a tunnel's host name (or 127.0.0.1) to a workspace, so a
cloud AI app can reach the local server. The base URL comes from the request itself (scheme from the proxy's
X-Forwarded-Proto, host from Host), so discovery documents, the resource URL and links always name the address the
client actually used.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.requests import HTTPConnection

from app.config import get_settings
from app.core.hosts import hostname_of, parse_host
from app.models import Organization


@dataclass(frozen=True)
class WorkspaceHost:
    organization_id: int
    slug: str
    name: str
    base_url: str  # https://acme.example.com (no trailing slash)
    is_suspended: bool

    @property
    def mcp_url(self) -> str:
        return f"{self.base_url}/mcp"


def dev_host_map() -> dict[str, str]:
    settings = get_settings()
    if settings.env == "production" or not settings.mcp_dev_hosts.strip():
        return {}
    found: dict[str, str] = {}
    for pair in settings.mcp_dev_hosts.split(","):
        host, _, slug = pair.partition("=")
        if host.strip() and slug.strip():
            found[host.strip().lower()] = slug.strip().lower()
    return found


def slug_for_host(raw_host: str) -> str | None:
    info = parse_host(raw_host, get_settings())
    if info.is_workspace:
        return info.slug
    return dev_host_map().get(hostname_of(raw_host))


def base_url_of(conn: HTTPConnection) -> str:
    """The scheme and host the client used (the Vite proxy and a tunnel both send X-Forwarded-Proto)."""
    forwarded = conn.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    scheme = forwarded if forwarded in ("http", "https") else get_settings().public_scheme
    host = conn.headers.get("x-forwarded-host") or conn.headers.get("host", "")
    return f"{scheme}://{host.split(',')[0].strip()}"


def resolve(db: Session, conn: HTTPConnection) -> WorkspaceHost | None:
    """The workspace for this request's host, or None (root host, unknown slug, deleted workspace)."""
    slug = slug_for_host(conn.headers.get("host", ""))
    if slug is None:
        return None
    org = db.scalar(select(Organization).where(Organization.slug == slug))
    if org is None or not org.is_active or org.status == "deleting":
        return None
    return WorkspaceHost(org.id, org.slug, org.name, base_url_of(conn), bool(org.is_suspended))
