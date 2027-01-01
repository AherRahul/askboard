"""OAuth 2.1 sign-in for AI clients (plan 09 sections 4.7, 4.10, 4.11, 4.14 to 4.16, 5.3 to 5.6 and 6.5 to 6.7).

Claude, ChatGPT, Gemini and CLIs that sign in through localhost connect like this, all on the workspace's own host:

1. Discovery: a call to /mcp without a token gets 401 with `resource_metadata`; the client reads the protected
   resource document, then the authorization server document (`protected_resource`, `authorization_server`).
2. Registration (RFC 7591, `register`): the client registers itself with its redirect URIs. Each must be on a
   built-in AI app host, a host in the policy's Extra allowed client hosts, or a loopback address when "Allow CLI &
   desktop sign-in" is on. 20 registrations an hour per IP; ones never used are deleted after 30 days (`cleanup`).
3. Authorize (`authorize`): exact redirect URI, PKCE S256 required. The request waits in Redis for 10 minutes
   (`mcp:authreq:{id}`, bound to the workspace) and the browser goes to the consent page `/app/connect-ai`.
4. Consent (`consent_view`, `allow`, `deny`): the member chooses access levels and toolsets within the three layers
   (4.2), confirms with a one-time code (4.9) and allows. One account of each AI app (4.10): the same client
   reconnecting replaces its old connection; a different client of the same family is refused, "already in use".
   Allowing creates the `mcp_connections` row and a hashed, single-use, 5-minute authorization code.
5. Token (`token`): the code with its PKCE verifier, or a refresh token. Refresh tokens rotate; using an old one
   again ends the connection (`token_reuse`); after the stay-signed-in time (counted from sign-in) the connection
   ends (`signed_out`) and the client must sign in again. Admin-made clients authenticate with their secret.
6. Revoke (RFC 7009, `revoke`): always succeeds; revoking a refresh token ends the connection (`disconnected`).

Admin-made OAuth clients (4.11, `create_client` and friends) are for products that need a client ID and secret
(Gemini Enterprise); their redirect URIs are trusted without the host list.

Every key, token, code and secret is random, shown once and stored only as an HMAC (`app/mcp/secrets.py`).

The OAuth endpoints raise `OAuthError` (standard `{"error", "error_description"}` JSON, no envelope); the consent and
admin endpoints under /api/v2 raise `ApiError` (the envelope).
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import re
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import parse_qsl, unquote_plus, urlencode, urlsplit, urlunsplit

from sqlalchemy import delete, exists, or_, select
from sqlalchemy.orm import Session

from app.ai import activity
from app.api.deps import Auth, feature_disabled
from app.config import get_settings
from app.core import audit, clock
from app.core.envelope import ApiError
from app.core.redis import get_redis
from app.governance import access as gov_access
from app.governance import catalogue
from app.mcp import confirm, connections, grants, secrets, toolsets
from app.mcp import policy as mcp_policy
from app.mcp.hosts import WorkspaceHost
from app.mcp.policy import Policy
from app.models import McpConnection, McpOAuthClient, McpOAuthCode, McpToken
from app.models.mcp import ALL_SCOPES

RESOURCE_NAME = "Askboard"

REQUEST_TTL = timedelta(minutes=10)  # a pending authorize request (5.6)
CODE_TTL = timedelta(minutes=5)  # an authorization code (4.16)
REGISTRATIONS_PER_HOUR = 20  # per IP (4.13)
UNUSED_CLIENT_DAYS = 30  # registered clients never used are deleted after this (4.7 step 2)
TOKEN_KEEP_DAYS = 7  # expired token rows are deleted after this (5.5)

PENDING_KEY = "mcp:authreq:{id}"
REGISTRATION_KEY = "mcp:reg:{ip}"

GRANT_TYPES = ("authorization_code", "refresh_token")
AUTH_METHODS = ("none", "client_secret_basic", "client_secret_post")
SECRET_METHODS = ("client_secret_basic", "client_secret_post")

MAX_REDIRECT_URIS = 10
MAX_URI_LENGTH = 2000
MAX_NAME = 120  # mcp_oauth_clients.name
MAX_CONNECTION_NAME = 80  # mcp_connections.name
KEPT_METADATA = ("client_uri", "logo_uri", "software_id", "software_version", "tos_uri", "policy_uri", "scope")

# Redirect hosts of the AI apps that register themselves (4.7 step 2; plan 9 unknown 7). A host here also covers its
# subdomains. Google is limited to Gemini's own hosts on purpose: other google.com hosts (sites.google.com,
# script.google.com) serve pages anyone can write. Gemini Enterprise uses an admin-made client (4.11), whose
# redirect URIs need no host list; admins can add any other host to Extra allowed client hosts.
BUILT_IN_HOSTS: dict[str, tuple[str, ...]] = {
    "claude": ("claude.ai", "claude.com"),
    "chatgpt": ("chatgpt.com", "openai.com"),
    "gemini": ("gemini.google.com", "vertexaisearch.cloud.google.com"),
}
LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "::1")  # urlsplit drops the brackets of [::1]

# PKCE (RFC 7636): verifiers and S256 challenges are 43 to 128 unreserved characters.
PKCE_RE = re.compile(r"^[A-Za-z0-9._~-]{43,128}$")
REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9]{32}$")
REQUEST_ID_CHARS = 32

# --- Texts (3.18 refusals, 6.9 errors) -------------------------------------------------------------------------------

CONNECTORS_OFF = "AI connectors are off for this workspace. Ask an admin to turn them on."
NO_CONNECT_RIGHT = "Your role doesn't include Connect AI Clients. Ask an admin if you need it."
CLIENT_NOT_ALLOWED = (
    "This app isn't allowed to connect to this workspace. Ask an admin to add its address to Extra allowed client "
    "hosts."
)
LOOPBACK_OFF = "Signing in from a command-line tool is turned off here. Use a personal API key instead."
ALREADY_IN_USE = (
    "Your account is already in use with another {client} account. Disconnect it in Settings, AI connectors (MCP), "
    "Personal keys and clients, then connect again."
)
REQUEST_EXPIRED = "This sign-in request has expired. Start again from {client}."
NOT_ASKED = "{client} didn't ask for this access level."
ANY_APP = "your AI app"

# Our error page for authorize requests we can't send back (never redirect to an untrusted URI).
UNKNOWN_CLIENT = "This app isn't registered with this workspace. Start again from your AI app."
NO_REDIRECT = "The app didn't say where to send you back. Start again from your AI app."
WRONG_REDIRECT = "The app asked to send you back to an address it didn't register. Start again from your AI app."

# Admin-made OAuth clients (3.16, 6.5).
CLIENT_NAME_REQUIRED = "Give the client a name."
CLIENT_NAME_LONG = f"Use at most {MAX_NAME} characters."
URIS_REQUIRED = "Enter at least one redirect URI."
URIS_TOO_MANY = f"Enter at most {MAX_REDIRECT_URIS} redirect URIs."
NOT_HTTPS = "{uri} isn't an https address."
CHOOSE_METHOD = "Choose how the client sends its secret."
CHECK_FIELDS = "Check the highlighted fields."


class OAuthError(Exception):
    """An error in OAuth's own format: `{"error": ..., "error_description": ...}` with a 400 (or 401, 429)."""

    def __init__(self, error: str, description: str, status: int = 400, headers: dict[str, str] | None = None) -> None:
        super().__init__(description)
        self.error = error
        self.description = description
        self.status = status
        self.headers = headers or {}

    def body(self) -> dict[str, str]:
        return {"error": self.error, "error_description": self.description}


# --- Discovery (6.7) -------------------------------------------------------------------------------------------------


def protected_resource(host: WorkspaceHost) -> dict[str, Any]:
    """`/.well-known/oauth-protected-resource/mcp` (RFC 9728): this workspace's /mcp and who signs clients in."""
    return {
        "resource": host.mcp_url,
        "authorization_servers": [host.base_url],
        "scopes_supported": list(ALL_SCOPES),
        "bearer_methods_supported": ["header"],
        "resource_name": RESOURCE_NAME,
    }


def authorization_server(host: WorkspaceHost) -> dict[str, Any]:
    """`/.well-known/oauth-authorization-server` (RFC 8414)."""
    base = host.base_url
    return {
        "issuer": base,
        "authorization_endpoint": f"{base}/oauth/authorize",
        "token_endpoint": f"{base}/oauth/token",
        "registration_endpoint": f"{base}/oauth/register",
        "revocation_endpoint": f"{base}/oauth/revoke",
        "response_types_supported": ["code"],
        "grant_types_supported": list(GRANT_TYPES),
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": list(AUTH_METHODS),
        "scopes_supported": list(ALL_SCOPES),
    }


# --- Redirect URIs and client families (4.7 step 2, 4.10) ------------------------------------------------------------


@dataclass(frozen=True)
class Redirect:
    uri: str
    scheme: str
    host: str  # lower-case, no brackets, no trailing dot
    port: int | None
    path: str
    query: str

    @property
    def loopback(self) -> bool:
        return self.host in LOOPBACK_HOSTS


def parse_redirect(uri: Any) -> Redirect | None:
    """An absolute http(s) URI without user info or fragment, or None."""
    if not isinstance(uri, str) or not uri or len(uri) > MAX_URI_LENGTH or uri != uri.strip() or "#" in uri:
        return None
    try:
        parts = urlsplit(uri)
        port = parts.port
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
        return None
    return Redirect(uri, parts.scheme, parts.hostname.lower().rstrip("."), port, parts.path, parts.query)


def builtin_family(host: str) -> str | None:
    """`claude`, `chatgpt` or `gemini` when the host is one of their built-in hosts (or a subdomain of one)."""
    for family, known in BUILT_IN_HOSTS.items():
        if any(host == h or host.endswith("." + h) for h in known):
            return family
    return None


def redirect_problem(policy: Policy, redirect: Redirect) -> str | None:
    """Why a self-registered client may not use this redirect URI now, or None. Loopback addresses need "Allow CLI &
    desktop sign-in"; anything else must be https on a built-in host or an Extra allowed client host."""
    if redirect.loopback:
        return None if policy.allow_loopback_clients else LOOPBACK_OFF
    if redirect.scheme != "https":
        return NOT_HTTPS.format(uri=redirect.uri)
    if builtin_family(redirect.host) is not None or redirect.host in policy.allowed_client_hosts:
        return None
    return CLIENT_NOT_ALLOWED


def family_for(redirects: list[Redirect], name: str) -> str:
    """4.10: the redirect host names Claude, ChatGPT or Gemini; a loopback client whose name contains "Claude" or
    "Gemini" belongs to that family; anything else is `other` (each client ID its own family)."""
    for redirect in redirects:
        found = builtin_family(redirect.host)
        if found is not None:
            return found
    if any(r.loopback for r in redirects):
        lowered = name.lower()
        if "claude" in lowered:
            return "claude"
        if "gemini" in lowered:
            return "gemini"
    return "other"


def client_title(client: McpOAuthClient) -> str:
    """How pages name the app: "Claude", "ChatGPT", "Gemini", or the registered client name for others."""
    return connections.FAMILY_NAMES.get(client.client_family) or client.name


def redirect_registered(client: McpOAuthClient, uri: str) -> bool:
    """Exactly one of the client's redirect URIs. A loopback URI may differ only in its port (RFC 8252 7.3: a CLI
    picks a free port each time it signs in)."""
    if uri in client.redirect_uris:
        return True
    asked = parse_redirect(uri)
    if asked is None or not asked.loopback:
        return False
    for registered in client.redirect_uris:
        known = parse_redirect(registered)
        if (
            known is not None
            and known.loopback
            and (known.scheme, known.host, known.path, known.query)
            == (asked.scheme, asked.host, asked.path, asked.query)
        ):
            return True
    return False


def with_params(uri: str, **params: str | None) -> str:
    """The URI with these query parameters added (None values left out), keeping the ones it already has."""
    parts = urlsplit(uri)
    query = parse_qsl(parts.query, keep_blank_values=True)
    query.extend((k, v) for k, v in params.items() if v is not None)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


def _same_resource(asked: str, mcp_url: str) -> bool:
    a, b = urlsplit(asked), urlsplit(mcp_url)
    return (a.scheme.lower(), a.netloc.lower(), a.path.rstrip("/"), a.query) == (
        b.scheme.lower(),
        b.netloc.lower(),
        b.path.rstrip("/"),
        b.query,
    )


# --- Clients ---------------------------------------------------------------------------------------------------------


def _client_by_public_id(db: Session, organization_id: int, client_id: str) -> McpOAuthClient | None:
    if not client_id or len(client_id) > 64:
        return None
    return db.scalar(
        select(McpOAuthClient).where(
            McpOAuthClient.organization_id == organization_id,
            McpOAuthClient.client_id == client_id,
            McpOAuthClient.deleted_at.is_(None),
        )
    )


def _client_row(db: Session, organization_id: int, row_id: int) -> McpOAuthClient | None:
    return db.scalar(
        select(McpOAuthClient).where(
            McpOAuthClient.organization_id == organization_id,
            McpOAuthClient.id == row_id,
            McpOAuthClient.deleted_at.is_(None),
        )
    )


def _count_registration(ip: str | None) -> None:
    """20 registrations an hour per IP (`mcp:reg:{ip}`); 429 with Retry-After after that."""
    if not get_settings().rate_limits_enabled:
        return
    r = get_redis()
    key = REGISTRATION_KEY.format(ip=ip or "unknown")
    count = int(r.incr(key))
    if count == 1:
        r.expire(key, 3600)
    if count > REGISTRATIONS_PER_HOUR:
        retry = max(int(r.ttl(key)), 1)
        raise OAuthError(
            "rate_limited",
            "Too many registrations from this address. Try again later.",
            429,
            {"Retry-After": str(retry)},
        )


def register(db: Session, host: WorkspaceHost, body: Any, ip: str | None) -> dict[str, Any]:
    """Dynamic client registration (RFC 7591). Returns the 201 reply; the client secret is in it only for a client
    that asked for `client_secret_basic` or `client_secret_post` (shown this once). Commits."""
    _count_registration(ip)
    if not isinstance(body, dict):
        raise OAuthError("invalid_client_metadata", "Send the client's metadata as a JSON object.")
    policy = mcp_policy.read(db, host.organization_id)

    uris = body.get("redirect_uris")
    if not isinstance(uris, list) or not uris:
        raise OAuthError("invalid_redirect_uri", "Send at least one redirect URI.")
    if len(uris) > MAX_REDIRECT_URIS:
        raise OAuthError("invalid_redirect_uri", f"Send at most {MAX_REDIRECT_URIS} redirect URIs.")
    redirects: list[Redirect] = []
    for uri in uris:
        redirect = parse_redirect(uri)
        if redirect is None:
            raise OAuthError("invalid_redirect_uri", f"{str(uri)[:200]} isn't a valid redirect URI.")
        problem = redirect_problem(policy, redirect)
        if problem is not None:
            raise OAuthError("invalid_redirect_uri", problem)
        if all(r.uri != redirect.uri for r in redirects):
            redirects.append(redirect)

    raw_name = body.get("client_name")
    if raw_name is not None and not isinstance(raw_name, str):
        raise OAuthError("invalid_client_metadata", "client_name must be text.")
    name = " ".join((raw_name or "").split())[:MAX_NAME]

    grant_types = body.get("grant_types", list(GRANT_TYPES))
    if not isinstance(grant_types, list) or not grant_types or any(g not in GRANT_TYPES for g in grant_types):
        raise OAuthError("invalid_client_metadata", "Only the authorization_code and refresh_token grants work here.")
    response_types = body.get("response_types", ["code"])
    if not isinstance(response_types, list) or not response_types or any(t != "code" for t in response_types):
        raise OAuthError("invalid_client_metadata", "Only response_type code works here.")
    method = body.get("token_endpoint_auth_method", "none")
    if method not in AUTH_METHODS:
        raise OAuthError(
            "invalid_client_metadata",
            "token_endpoint_auth_method must be none, client_secret_basic or client_secret_post.",
        )

    family = family_for(redirects, name)
    if not name:
        name = connections.FAMILY_NAMES.get(family) or redirects[0].host
    metadata = {k: str(body[k])[:500] for k in KEPT_METADATA if isinstance(body.get(k), str)}
    client_id = secrets.new_secret(secrets.CLIENT_ID_PREFIX, secrets.CLIENT_ID_CHARS)
    secret = secrets.new_secret(secrets.CLIENT_SECRET_PREFIX) if method in SECRET_METHODS else None
    client = McpOAuthClient(
        organization_id=host.organization_id,
        client_id=client_id,
        origin="registered",
        name=name,
        redirect_uris=[r.uri for r in redirects],
        token_endpoint_auth_method=method,
        secret_hash=secrets.fingerprint(secret) if secret else None,
        client_family=family,
        metadata_=metadata,
    )
    db.add(client)
    db.commit()
    reply: dict[str, Any] = {
        "client_id": client_id,
        "client_id_issued_at": int(client.created_at.timestamp()),
        "client_name": name,
        "redirect_uris": client.redirect_uris,
        "grant_types": grant_types,
        "response_types": response_types,
        "token_endpoint_auth_method": method,
    }
    if secret is not None:
        reply["client_secret"] = secret
        reply["client_secret_expires_at"] = 0  # never
    return reply


# --- Pending authorize requests (Redis, 10 minutes) ------------------------------------------------------------------


@dataclass(frozen=True)
class Pending:
    """An authorize request waiting for the member on the consent page."""

    id: str
    organization_id: int  # only this workspace's consent page can use it
    oauth_client_id: int  # mcp_oauth_clients.id
    client_title: str
    redirect_uri: str
    state: str | None
    code_challenge: str
    levels: list[str] | None  # the access levels the client's `scope` asked for; None = it didn't say
    resource: str | None
    expires_at: str  # ISO; checked against the app clock as well as the Redis lifetime


def load_pending(organization_id: int, request_id: str) -> Pending | None:
    """A live pending request of this workspace, or None (unknown, expired, another workspace's)."""
    if not REQUEST_ID_RE.match(request_id or ""):
        return None
    raw = get_redis().get(PENDING_KEY.format(id=request_id))
    if raw is None:
        return None
    try:
        pending = Pending(**json.loads(raw))
    except (TypeError, ValueError):
        return None
    if pending.organization_id != organization_id or datetime.fromisoformat(pending.expires_at) <= clock.now():
        return None
    return pending


def drop_pending(request_id: str) -> None:
    get_redis().delete(PENDING_KEY.format(id=request_id))


def pending_client_name(organization_id: int, request_id: str) -> str | None:
    """The client of a live pending request, for the "connect {client}" code email; None if unknown, expired or
    another workspace's."""
    pending = load_pending(organization_id, request_id)
    return pending.client_title if pending is not None else None


@dataclass(frozen=True)
class AuthorizeOutcome:
    """Where `GET /oauth/authorize` sends the browser, or the message of our own error page."""

    redirect: str | None = None
    page_error: str | None = None


def authorize(db: Session, host: WorkspaceHost, params: Mapping[str, str]) -> AuthorizeOutcome:
    """4.7 step 3. A bad client or redirect URI gets our error page; every other problem goes back to the client's
    redirect URI with `error=`. A good request waits in Redis and the browser goes to the consent page."""
    client = _client_by_public_id(db, host.organization_id, params.get("client_id", ""))
    if client is None:
        return AuthorizeOutcome(page_error=UNKNOWN_CLIENT)
    redirect_uri = params.get("redirect_uri", "")
    if not redirect_uri:
        return AuthorizeOutcome(page_error=NO_REDIRECT)
    if not redirect_registered(client, redirect_uri):
        return AuthorizeOutcome(page_error=WRONG_REDIRECT)

    # From here the redirect URI is trusted: problems go back to the client.
    state = params.get("state") or None

    def back(error: str, description: str) -> AuthorizeOutcome:
        return AuthorizeOutcome(
            redirect=with_params(redirect_uri, error=error, error_description=description, state=state)
        )

    if params.get("response_type") != "code":
        return back("unsupported_response_type", "Only response_type=code is supported.")
    challenge = params.get("code_challenge", "")
    if not challenge or params.get("code_challenge_method") != "S256":
        return back("invalid_request", "PKCE is required: send code_challenge with code_challenge_method=S256.")
    if not PKCE_RE.match(challenge):
        return back("invalid_request", "code_challenge isn't valid.")
    levels: list[str] | None = None
    asked = params.get("scope", "").split()
    if asked:
        known = {toolsets.LEVEL_OF_SCOPE[s] for s in asked if s in toolsets.LEVEL_OF_SCOPE}
        if not known:
            return back("invalid_scope", "Ask for aidv:read, aidv:write or aidv:admin.")
        levels = toolsets.ordered_levels(known | {"read"})
    resource = params.get("resource") or None
    if resource is not None and not _same_resource(resource, host.mcp_url):
        return back("invalid_target", f"resource must be {host.mcp_url}.")

    request_id = secrets.random_part(REQUEST_ID_CHARS)
    pending = Pending(
        id=request_id,
        organization_id=host.organization_id,
        oauth_client_id=client.id,
        client_title=client_title(client),
        redirect_uri=redirect_uri,
        state=state,
        code_challenge=challenge,
        levels=levels,
        resource=resource,
        expires_at=(clock.now() + REQUEST_TTL).isoformat(),
    )
    get_redis().set(PENDING_KEY.format(id=request_id), json.dumps(asdict(pending)), ex=int(REQUEST_TTL.total_seconds()))
    return AuthorizeOutcome(redirect=f"{host.base_url}/app/connect-ai?{urlencode({'request': request_id})}")


# --- The consent page (6.6, 3.18) ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Refusal:
    code: str
    message: str
    status: int
    in_use: McpConnection | None = None  # for already_in_use: the connection holding the family


def _pending_or_404(db: Session, organization_id: int, request_id: str) -> tuple[Pending, McpOAuthClient]:
    pending = load_pending(organization_id, request_id)
    client = _client_row(db, organization_id, pending.oauth_client_id) if pending is not None else None
    if pending is None or client is None:
        title = pending.client_title if pending is not None else ANY_APP
        raise ApiError(404, "request_expired", REQUEST_EXPIRED.format(client=title))
    return pending, client


def _same_app(
    db: Session, auth: Auth, client: McpOAuthClient, *, lock: bool
) -> tuple[list[McpConnection], list[McpConnection]]:
    """The member's live OAuth connections that count as "the same app" (4.10), split into the ones a new sign-in
    replaces (same client ID) and the ones that make it "already in use" (another client of the same family).
    Personal keys never count; each `other` client is its own family."""
    query = select(McpConnection).where(
        McpConnection.organization_id == auth.org_id,
        McpConnection.user_id == auth.user.id,
        McpConnection.kind == "oauth",
        McpConnection.ended_at.is_(None),
        McpConnection.expires_at > clock.now(),
    )
    if client.client_family == "other":
        query = query.where(McpConnection.oauth_client_id == client.id)
    else:
        query = query.where(McpConnection.client_family == client.client_family)
    rows = list(db.scalars(query.with_for_update() if lock else query))
    replaced = [r for r in rows if r.oauth_client_id == client.id]
    in_use = [r for r in rows if r.oauth_client_id != client.id]
    return replaced, in_use


def _refusal(
    db: Session, auth: Auth, policy: Policy, pending: Pending, client: McpOAuthClient, *, lock: bool = False
) -> tuple[Refusal | None, list[McpConnection]]:
    """The first reason this member can't connect this client now (3.18 order), and the connections a successful
    sign-in would replace."""
    if not policy.enabled:
        return Refusal("connectors_off", CONNECTORS_OFF, 409), []
    if not auth.can("mcp.execute"):
        right = catalogue.by_code("mcp.execute")
        if right is not None and right.submodule in auth.access.off:
            message = feature_disabled(gov_access.feature_name("mcp.execute") or "AI Connectors").message
            return Refusal("feature_disabled", message, 403), []
        return Refusal("no_connect_right", NO_CONNECT_RIGHT, 403), []
    if client.origin == "registered":
        # The host rules of registration, checked again: an admin may have changed them since.
        redirect = parse_redirect(pending.redirect_uri)
        problem = CLIENT_NOT_ALLOWED if redirect is None else redirect_problem(policy, redirect)
        if problem == LOOPBACK_OFF:
            return Refusal("loopback_off", LOOPBACK_OFF, 409), []
        if problem is not None:
            return Refusal("client_not_allowed", CLIENT_NOT_ALLOWED, 409), []
    replaced, in_use = _same_app(db, auth, client, lock=lock)
    if in_use:
        message = ALREADY_IN_USE.format(client=pending.client_title)
        return Refusal("already_in_use", message, 409, in_use[0]), replaced
    return None, replaced


def consent_view(db: Session, auth: Auth, request_id: str, address: str) -> dict[str, Any]:
    """`GET /mcp/connect/{request_id}`: what the consent page shows. The levels and toolsets come from the three
    layers (4.2) with a reason on each one the member can't pick; levels the client's `scope` didn't ask for are left
    out. `refusal` is set when the member can't connect at all."""
    pending, client = _pending_or_404(db, auth.org_id, request_id)
    policy = mcp_policy.read(db, auth.org_id)
    found = grants.choices(policy, set(auth.permissions))
    asked = pending.levels
    levels = [lv for lv in found["levels"] if asked is None or lv["key"] in asked]
    defaults = {
        "access": [k for k in found["defaults"]["access"] if asked is None or k in asked],
        "toolsets": found["defaults"]["toolsets"],
    }
    refusal, _ = _refusal(db, auth, policy, pending, client)
    db.commit()  # the policy row may have just been created with its defaults
    return {
        "client": {"name": pending.client_title, "family": client.client_family, "logo_url": None},
        "workspace": {"name": auth.organization.name if auth.organization else "", "address": address},
        "email_masked": confirm.mask_email(auth.user.email),
        "code_method": confirm.method_for(db, auth.user.id),
        "levels": levels,
        "toolsets": found["toolsets"],
        "defaults": defaults,
        "stay_signed_in_days": policy.refresh_token_days,
        "refusal": {"code": refusal.code, "message": refusal.message} if refusal is not None else None,
    }


def allow(db: Session, auth: Auth, request_id: str, access: list[str], chosen: list[str], code: str | None) -> str:
    """`POST /mcp/connect/{request_id}/allow` (4.7 step 4): checks the refusals, the member's choice and the one-time
    code, then ends a connection of the same client (`replaced`), creates the connection and a 5-minute authorization
    code, and returns the client's redirect URI with `code` and `state`. Commits."""
    pending, client = _pending_or_404(db, auth.org_id, request_id)
    policy = mcp_policy.read(db, auth.org_id)
    rights = set(auth.permissions)
    refusal, replaced = _refusal(db, auth, policy, pending, client, lock=True)
    if refusal is not None:
        if refusal.in_use is not None:
            connections.record_event(
                db,
                refusal.in_use,
                "Refused a sign-in: already in use",
                actor_user_id=auth.user.id,
                result="refused",
                reason=refusal.message,
                arguments={"client": client.name, "client_id": client.client_id},
            )
            db.commit()
        raise ApiError(refusal.status, refusal.code, refusal.message)
    if pending.levels is not None:
        for key in access:
            if key in toolsets.LEVEL_KEYS and key not in pending.levels:
                message = NOT_ASKED.format(client=pending.client_title)
                raise ApiError(422, "not_allowed", message, {"field": "access", "key": key})
    levels, sets = grants.check_choice(policy, rights, access, chosen, None)
    # The code is checked last: a wrong one is saved (and committed) as a used try, so nothing is written before it.
    verification_id = confirm.check(db, auth.user, auth.org_id, "connect_ai", code)

    now = clock.now()
    for old in replaced:
        connections.end(db, old, "replaced", auth.user.id)
    row = McpConnection(
        organization_id=auth.org_id,
        user_id=auth.user.id,
        kind="oauth",
        name=client.name[:MAX_CONNECTION_NAME],
        oauth_client_id=client.id,
        client_family=client.client_family,
        access=levels,
        toolsets=sets,
        expires_at=now + timedelta(days=policy.refresh_token_days),
        verification_code_id=verification_id,
    )
    db.add(row)
    db.flush()
    code_value = secrets.new_secret(secrets.CODE_PREFIX)
    db.add(
        McpOAuthCode(
            organization_id=auth.org_id,
            code_hash=secrets.fingerprint(code_value),
            oauth_client_id=client.id,
            connection_id=row.id,
            redirect_uri=pending.redirect_uri,
            code_challenge=pending.code_challenge,
            resource=pending.resource,
            expires_at=now + CODE_TTL,
        )
    )
    client.last_used_at = now
    connections.record_event(
        db,
        row,
        f"Connected {pending.client_title}",
        actor_user_id=auth.user.id,
        arguments={"client_id": client.client_id, "access": levels, "toolsets": sets},
    )
    audit.write(
        db,
        organization_id=auth.org_id,
        action="mcp.connection.create",
        entity_type="mcp_connection",
        entity_id=row.id,
        after={
            "name": row.name,
            "kind": "oauth",
            "client_id": client.client_id,
            "client_family": client.client_family,
            "access": levels,
            "toolsets": sets,
            "expires_at": row.expires_at.isoformat(),
        },
    )
    db.commit()
    drop_pending(request_id)
    return with_params(pending.redirect_uri, code=code_value, state=pending.state)


def deny(db: Session, auth: Auth, request_id: str) -> str:
    """`POST /mcp/connect/{request_id}/deny` ("Cancel"): the client hears `access_denied`; nothing is connected."""
    pending, _ = _pending_or_404(db, auth.org_id, request_id)
    drop_pending(request_id)
    return with_params(pending.redirect_uri, error="access_denied", state=pending.state)


# --- The token endpoint (4.7 steps 5 and 6) --------------------------------------------------------------------------

# Sent with a 401 when the client tried Basic authentication (RFC 6749 5.2).
_BASIC_CHALLENGE = {"WWW-Authenticate": f'Basic realm="{RESOURCE_NAME}"'}


def _basic(authorization: str | None) -> tuple[str, str] | None:
    """The client ID and secret of an `Authorization: Basic` header (form-encoded, RFC 6749 2.3.1), or None."""
    if not authorization:
        return None
    scheme, _, value = authorization.partition(" ")
    if scheme.lower() != "basic":
        return None
    try:
        decoded = base64.b64decode(value.strip(), validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError):
        raise OAuthError("invalid_client", "The Authorization header isn't valid.", 401, _BASIC_CHALLENGE) from None
    user, sep, password = decoded.partition(":")
    if not sep:
        raise OAuthError("invalid_client", "The Authorization header isn't valid.", 401, _BASIC_CHALLENGE)
    return unquote_plus(user), unquote_plus(password)


def _authenticate_client(
    db: Session, host: WorkspaceHost, form: Mapping[str, str], authorization: str | None
) -> McpOAuthClient:
    """The calling client. Public clients (`none`) only name themselves; admin-made and other confidential clients
    must send their secret the way they registered (Basic header or body). 401 `invalid_client` otherwise."""
    basic = _basic(authorization)
    client_id = basic[0] if basic is not None else form.get("client_id", "")
    if basic is not None and form.get("client_id") and form["client_id"] != basic[0]:
        raise OAuthError("invalid_client", "Two different client IDs were sent.", 401, _BASIC_CHALLENGE)
    challenge = _BASIC_CHALLENGE if basic is not None else {}
    if not client_id:
        raise OAuthError("invalid_client", "Send the client_id.", 401, challenge)
    client = _client_by_public_id(db, host.organization_id, client_id)
    if client is None:
        raise OAuthError("invalid_client", "This client isn't registered with this workspace.", 401, challenge)
    method = client.token_endpoint_auth_method
    if method == "none":
        return client
    secret = basic[1] if method == "client_secret_basic" and basic is not None else None
    if method == "client_secret_post":
        secret = form.get("client_secret")
    if (
        not secret
        or client.secret_hash is None
        or not hmac.compare_digest(secrets.fingerprint(secret), client.secret_hash)
    ):
        raise OAuthError("invalid_client", "The client secret isn't right.", 401, challenge)
    return client


def _pkce_ok(verifier: str, challenge: str) -> bool:
    if not PKCE_RE.match(verifier):
        return False
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    expected = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return hmac.compare_digest(expected, challenge)


def _scope_of(connection: McpConnection) -> str:
    return " ".join(toolsets.SCOPE_OF[k] for k in toolsets.ordered_levels(connection.access))


def _issue(db: Session, connection: McpConnection, policy: Policy, now: datetime) -> tuple[dict[str, Any], McpToken]:
    """A new access token (`access_token_minutes`) and refresh token (until the connection's stay-signed-in end)."""
    access_value = secrets.new_secret(secrets.ACCESS_PREFIX)
    refresh_value = secrets.new_secret(secrets.REFRESH_PREFIX)
    access_row = McpToken(
        organization_id=connection.organization_id,
        connection_id=connection.id,
        kind="access",
        token_hash=secrets.fingerprint(access_value),
        expires_at=now + timedelta(minutes=policy.access_token_minutes),
    )
    refresh_row = McpToken(
        organization_id=connection.organization_id,
        connection_id=connection.id,
        kind="refresh",
        token_hash=secrets.fingerprint(refresh_value),
        expires_at=connection.expires_at,
    )
    db.add_all([access_row, refresh_row])
    db.flush()
    reply = {
        "access_token": access_value,
        "token_type": "Bearer",
        "expires_in": policy.access_token_minutes * 60,
        "refresh_token": refresh_value,
        "scope": _scope_of(connection),
    }
    return reply, refresh_row


def _fail(db: Session, description: str) -> OAuthError:
    """Keep what was already decided (a code used up, a connection ended), then refuse with `invalid_grant`."""
    db.commit()
    return OAuthError("invalid_grant", description)


def _live_connection(db: Session, connection_id: int) -> McpConnection | None:
    return db.scalar(select(McpConnection).where(McpConnection.id == connection_id).with_for_update())


def _exchange_code(db: Session, host: WorkspaceHost, client: McpOAuthClient, form: Mapping[str, str]) -> dict[str, Any]:
    code = form.get("code", "")
    verifier = form.get("code_verifier", "")
    redirect_uri = form.get("redirect_uri", "")
    if not code or not verifier or not redirect_uri:
        raise OAuthError("invalid_request", "Send code, code_verifier and redirect_uri.")
    resource = form.get("resource")
    if resource and not _same_resource(resource, host.mcp_url):
        raise OAuthError("invalid_target", f"resource must be {host.mcp_url}.")
    row = db.scalar(select(McpOAuthCode).where(McpOAuthCode.code_hash == secrets.fingerprint(code)).with_for_update())
    now = clock.now()
    if row is None or row.oauth_client_id != client.id:
        raise OAuthError("invalid_grant", "This sign-in code isn't valid.")
    if row.used_at is not None:
        raise OAuthError("invalid_grant", "This sign-in code was already used.")  # ends nothing (4.7)
    if row.expires_at <= now:
        raise OAuthError("invalid_grant", "This sign-in code has expired. Sign in again.")
    row.used_at = now  # single use, whatever happens next
    if row.redirect_uri != redirect_uri:
        raise _fail(db, "redirect_uri isn't the one used to sign in.")
    if not _pkce_ok(verifier, row.code_challenge):
        raise _fail(db, "code_verifier doesn't match the code_challenge.")
    connection = _live_connection(db, row.connection_id)
    if connection is None or connection.ended_at is not None or connection.expires_at <= now:
        raise _fail(db, "This connection has ended. Sign in again.")
    reply, _ = _issue(db, connection, mcp_policy.read(db, host.organization_id), now)
    client.last_used_at = now
    db.commit()
    return reply


def _refresh(db: Session, host: WorkspaceHost, client: McpOAuthClient, form: Mapping[str, str]) -> dict[str, Any]:
    value = form.get("refresh_token", "")
    if not value:
        raise OAuthError("invalid_request", "Send the refresh_token.")
    row = db.scalar(
        select(McpToken)
        .where(McpToken.token_hash == secrets.fingerprint(value), McpToken.kind == "refresh")
        .with_for_update()
    )
    connection = _live_connection(db, row.connection_id) if row is not None else None
    if row is None or connection is None or connection.oauth_client_id != client.id:
        raise OAuthError("invalid_grant", "This sign-in isn't valid. Sign in again.")
    now = clock.now()
    if row.revoked_at is not None:
        if row.replaced_by is not None and connection.ended_at is None:
            # An old refresh token used again: someone else may hold a copy, so the whole connection ends.
            connections.end(db, connection, "token_reuse", None)
        raise _fail(db, "This sign-in has ended. Sign in again.")
    if connection.ended_at is not None:
        raise OAuthError("invalid_grant", "This sign-in has ended. Sign in again.")
    if connection.expires_at <= now or row.expires_at <= now:
        connections.end(db, connection, "signed_out", None)  # "Stay signed in for (days)" is over
        raise _fail(db, "Your sign-in has ended. Sign in again.")
    reply, new_refresh = _issue(db, connection, mcp_policy.read(db, host.organization_id), now)
    row.revoked_at = now
    row.replaced_by = new_refresh.id
    client.last_used_at = now
    db.commit()
    return reply


def token(db: Session, host: WorkspaceHost, form: Mapping[str, str], authorization: str | None) -> dict[str, Any]:
    """`POST /oauth/token`: the token reply of 4.7 step 5, or an `OAuthError`. Commits."""
    grant_type = form.get("grant_type", "")
    if not grant_type:
        raise OAuthError("invalid_request", "Send the grant_type.")
    client = _authenticate_client(db, host, form, authorization)
    if grant_type == "authorization_code":
        return _exchange_code(db, host, client, form)
    if grant_type == "refresh_token":
        return _refresh(db, host, client, form)
    raise OAuthError("unsupported_grant_type", "Use authorization_code or refresh_token.")


def revoke(db: Session, host: WorkspaceHost, form: Mapping[str, str], authorization: str | None) -> None:
    """`POST /oauth/revoke` (RFC 7009): always answers 200. An access token stops; a refresh token ends its connection
    (`disconnected`). Holding a token is enough to stop it; when a client ID is sent it must be the token's own
    client, otherwise nothing happens. Commits."""
    value = form.get("token", "")
    if not value:
        return
    row = db.scalar(select(McpToken).where(McpToken.token_hash == secrets.fingerprint(value)))
    if row is None:
        return
    connection = _live_connection(db, row.connection_id)
    if connection is None:
        return
    try:
        basic = _basic(authorization)
    except OAuthError:
        basic = None
    client_id = basic[0] if basic is not None else form.get("client_id", "")
    if client_id:
        client = _client_by_public_id(db, host.organization_id, client_id)
        if client is None or client.id != connection.oauth_client_id:
            return
    if row.kind == "refresh":
        if connection.ended_at is None:
            connections.end(db, connection, "disconnected", connection.user_id)
    elif row.revoked_at is None:
        row.revoked_at = clock.now()
    db.commit()


# --- Used by /mcp and the worker -------------------------------------------------------------------------------------


def connection_for_access_token(db: Session, organization_id: int, token: str) -> McpConnection | None:
    """The live connection behind a live `aidv_oat_` access token of this workspace (not revoked, not expired, the
    connection not ended and within its stay-signed-in time); None otherwise."""
    if not secrets.looks_like(token, secrets.ACCESS_PREFIX):
        return None
    now = clock.now()
    row = db.scalar(
        select(McpToken)
        .where(
            McpToken.token_hash == secrets.fingerprint(token),
            McpToken.organization_id == organization_id,
            McpToken.kind == "access",
            McpToken.revoked_at.is_(None),
            McpToken.expires_at > now,
        )
        .execution_options(skip_org_scope=True)
    )
    if row is None:
        return None
    return db.scalar(
        select(McpConnection)
        .where(
            McpConnection.id == row.connection_id,
            McpConnection.organization_id == organization_id,
            McpConnection.kind == "oauth",
            McpConnection.ended_at.is_(None),
            McpConnection.expires_at > now,
        )
        .execution_options(skip_org_scope=True)
    )


def cleanup(db: Session) -> dict[str, int]:
    """The nightly tidy-up across workspaces: token rows expired more than 7 days ago, authorization codes that were
    used or expired, and self-registered clients never used within 30 days. Commits."""
    now = clock.now()
    skip = {"skip_org_scope": True, "synchronize_session": False}
    tokens = db.execute(
        delete(McpToken).where(McpToken.expires_at < now - timedelta(days=TOKEN_KEEP_DAYS)).execution_options(**skip)
    )
    codes = db.execute(
        delete(McpOAuthCode)
        .where(or_(McpOAuthCode.used_at.is_not(None), McpOAuthCode.expires_at < now))
        .execution_options(**skip)
    )
    clients = db.execute(
        delete(McpOAuthClient)
        .where(
            McpOAuthClient.origin == "registered",
            McpOAuthClient.last_used_at.is_(None),
            McpOAuthClient.created_at < now - timedelta(days=UNUSED_CLIENT_DAYS),
            ~exists().where(McpConnection.oauth_client_id == McpOAuthClient.id),
        )
        .execution_options(**skip)
    )
    db.commit()
    return {
        "tokens": int(getattr(tokens, "rowcount", 0) or 0),
        "codes": int(getattr(codes, "rowcount", 0) or 0),
        "clients": int(getattr(clients, "rowcount", 0) or 0),
    }


# --- Admin-made OAuth clients (4.11, 6.5) ----------------------------------------------------------------------------


def client_out(client: McpOAuthClient) -> dict[str, Any]:
    return {
        "id": client.id,
        "name": client.name,
        "client_id": client.client_id,
        "redirect_uris": list(client.redirect_uris),
        "token_endpoint_auth_method": client.token_endpoint_auth_method,
        "created_at": client.created_at,
        "last_used_at": client.last_used_at,
    }


def list_clients(db: Session, organization_id: int) -> list[McpOAuthClient]:
    """Admin-made clients, newest first (self-registered ones are not listed)."""
    return list(
        db.scalars(
            select(McpOAuthClient)
            .where(
                McpOAuthClient.organization_id == organization_id,
                McpOAuthClient.origin == "admin",
                McpOAuthClient.deleted_at.is_(None),
            )
            .order_by(McpOAuthClient.created_at.desc(), McpOAuthClient.id.desc())
        )
    )


def _admin_redirects(value: Any, problems: dict[str, str]) -> list[str]:
    """Each line an https URL (any host: admin-made clients are trusted) or a loopback http URL."""
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        problems["redirect_uris"] = URIS_REQUIRED
        return []
    cleaned: list[str] = []
    for line in value:
        uri = line.strip()
        if not uri:
            continue
        redirect = parse_redirect(uri)
        if redirect is None or (redirect.scheme != "https" and not redirect.loopback):
            problems["redirect_uris"] = NOT_HTTPS.format(uri=uri[:200])
            return []
        if uri not in cleaned:
            cleaned.append(uri)
    if not cleaned:
        problems["redirect_uris"] = URIS_REQUIRED
    elif len(cleaned) > MAX_REDIRECT_URIS:
        problems["redirect_uris"] = URIS_TOO_MANY
    return cleaned


def _client_event(db: Session, auth: Auth, client: McpOAuthClient, summary: str, action: str) -> None:
    """The AI Activity row (`connection` kind) and the audit row of an admin's change to an OAuth client."""
    activity.record(
        db,
        organization_id=auth.org_id,
        kind="connection",
        result="ok",
        summary=summary,
        through="mcp",
        user_id=auth.user.id,
        actor_user_id=auth.user.id,
        client_label=client.name,
        arguments={"client": client.name, "client_id": client.client_id},
    )
    audit.write(
        db,
        organization_id=auth.org_id,
        action=action,
        entity_type="mcp_oauth_client",
        entity_id=client.id,
        after={
            "name": client.name,
            "client_id": client.client_id,
            "redirect_uris": list(client.redirect_uris),
            "auth_method": client.token_endpoint_auth_method,
        },
    )


def create_client(db: Session, auth: Auth, body: Mapping[str, Any]) -> tuple[McpOAuthClient, str]:
    """ "New OAuth client": validates, saves, and returns the client and its secret (shown once). Commits."""
    problems: dict[str, str] = {}
    raw_name = body.get("name")
    name = " ".join(raw_name.split()) if isinstance(raw_name, str) else ""
    if not name:
        problems["name"] = CLIENT_NAME_REQUIRED
    elif len(name) > MAX_NAME:
        problems["name"] = CLIENT_NAME_LONG
    uris = _admin_redirects(body.get("redirect_uris"), problems)
    method = body.get("token_endpoint_auth_method") or "client_secret_basic"
    if method not in SECRET_METHODS:
        problems["token_endpoint_auth_method"] = CHOOSE_METHOD
    if problems:
        raise ApiError(422, "validation_error", CHECK_FIELDS, {"fields": problems})
    secret = secrets.new_secret(secrets.CLIENT_SECRET_PREFIX)
    client = McpOAuthClient(
        organization_id=auth.org_id,
        client_id=secrets.new_secret(secrets.CLIENT_ID_PREFIX, secrets.CLIENT_ID_CHARS),
        origin="admin",
        name=name,
        redirect_uris=uris,
        token_endpoint_auth_method=str(method),
        secret_hash=secrets.fingerprint(secret),
        client_family="other",
        created_by=auth.user.id,
    )
    db.add(client)
    db.flush()
    _client_event(db, auth, client, "Created an OAuth client", "mcp.oauth_client.create")
    db.commit()
    return client, secret


def _admin_client(db: Session, organization_id: int, row_id: int) -> McpOAuthClient:
    client = db.scalar(
        select(McpOAuthClient)
        .where(
            McpOAuthClient.organization_id == organization_id,
            McpOAuthClient.id == row_id,
            McpOAuthClient.origin == "admin",
            McpOAuthClient.deleted_at.is_(None),
        )
        .with_for_update()
    )
    if client is None:
        raise ApiError(404, "not_found", "Not found.")
    return client


def rotate_client(db: Session, auth: Auth, row_id: int) -> str:
    """ "Rotate secret": a new secret at once; the old one stops working. Returns it (shown once). Commits."""
    client = _admin_client(db, auth.org_id, row_id)
    secret = secrets.new_secret(secrets.CLIENT_SECRET_PREFIX)
    client.secret_hash = secrets.fingerprint(secret)
    client.secret_rotated_at = clock.now()
    _client_event(db, auth, client, "Rotated an OAuth client secret", "mcp.oauth_client.rotate")
    db.commit()
    return secret


def delete_client(db: Session, auth: Auth, row_id: int) -> int:
    """Delete an admin-made client (kept with `deleted_at`); its connections end (`client_deleted`). Returns how many
    ended. Commits."""
    client = _admin_client(db, auth.org_id, row_id)
    client.deleted_at = clock.now()
    live = db.scalars(
        select(McpConnection).where(
            McpConnection.organization_id == auth.org_id,
            McpConnection.oauth_client_id == client.id,
            McpConnection.ended_at.is_(None),
        )
    ).all()
    ended = sum(1 for row in live if connections.end(db, row, "client_deleted", auth.user.id))
    _client_event(db, auth, client, "Deleted an OAuth client", "mcp.oauth_client.delete")
    db.commit()
    return ended
