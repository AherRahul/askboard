"""Trusted sites of an embed (plan 06 sections 3.7 and 4.4).

A trusted site is an origin: scheme, host and an optional port, with no path. `https://*.example.com` stands
for every subdomain of example.com (not example.com itself); `*.` may only be the first label. Plain
`http://` is allowed only for localhost, so a dashboard is never framed by a page that could be tampered
with on the way. The browser enforces the list through `Content-Security-Policy: frame-ancestors`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

MAX_SITES = 20
LINE_PROBLEM = "Line {line} isn't a site address. Use the form https://www.example.com."
HTTP_PROBLEM = "Line {line} uses http://, which is allowed for localhost only. Use https://."
TOO_MANY = "An embed can trust up to 20 sites."

_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_ORIGIN = re.compile(
    rf"^(?P<scheme>https?)://(?P<wild>\*\.)?(?P<host>{_LABEL}(?:\.{_LABEL})*)(?::(?P<port>\d{{1,5}}))?/?$"
)
_LOCAL_HOSTS = {"localhost", "127.0.0.1"}


@dataclass(frozen=True)
class OriginProblem:
    line: int
    message: str


def _is_local(host: str) -> bool:
    return host in _LOCAL_HOSTS or host.endswith(".localhost")


def normalize(raw: str) -> str | None:
    """The origin written the one way we store it ("https://www.example.com"), or None when it isn't one."""
    match = _ORIGIN.match(raw.strip().lower())
    if match is None:
        return None
    port = match.group("port")
    if port is not None and not 0 < int(port) < 65536:
        return None
    host = match.group("host")
    # An all-digit host must be a real IPv4 address (an intranet page may have no name); "*." never fits one.
    if host.replace(".", "").isdigit():
        parts = host.split(".")
        if match.group("wild") or len(parts) != 4 or any(int(p) > 255 for p in parts):
            return None
    default_port = "443" if match.group("scheme") == "https" else "80"
    shown_port = f":{port}" if port and port != default_port else ""
    return f"{match.group('scheme')}://{match.group('wild') or ''}{host}{shown_port}"


def parse_sites(lines: list[str]) -> tuple[list[str], OriginProblem | None]:
    """The trusted sites from the form's lines (blank lines skipped, duplicates dropped), or the first problem."""
    sites: list[str] = []
    for number, raw in enumerate(lines, start=1):
        if not raw.strip():
            continue
        site = normalize(raw)
        if site is None:
            return [], OriginProblem(number, LINE_PROBLEM.format(line=number))
        host = site.split("://", 1)[1].split(":", 1)[0].removeprefix("*.")
        if site.startswith("http://") and not _is_local(host):
            return [], OriginProblem(number, HTTP_PROBLEM.format(line=number))
        if site not in sites:
            sites.append(site)
    if len(sites) > MAX_SITES:
        return [], OriginProblem(MAX_SITES + 1, TOO_MANY)
    return sites, None


def matches(origin: str, site: str) -> bool:
    """Whether a page's origin (as a browser reports it) is the trusted site, wildcards included."""
    seen = normalize(origin)
    if seen is None or "*" in seen:
        return False
    if "*." not in site:
        return seen == site
    scheme, rest = site.split("://", 1)
    suffix = rest.removeprefix("*")  # ".example.com" or ".example.com:8443"
    seen_scheme, seen_rest = seen.split("://", 1)
    if seen_scheme != scheme:
        return False
    seen_host, _, seen_port = seen_rest.partition(":")
    want_host, _, want_port = suffix.partition(":")
    return seen_port == want_port and seen_host.endswith(want_host) and len(seen_host) > len(want_host)


def frame_ancestors(sites: list[str]) -> str:
    """The CSP directive for a page that these sites may frame (always our own pages too)."""
    return " ".join(["frame-ancestors", "'self'", *sites])
