"""AI connectors settings API (plan 09 sections 6.1 to 6.4): overview, workspace policy, personal keys and
connections, and "Confirm it's you" codes.

- `GET /mcp/overview`: any signed-in member (the role editor of phase 07 calls it too). Ours adds `member`, what
  this member may pick in the key and consent dialogs, with the reason for every locked card (4.2).
- `GET/PUT /mcp/settings`: `mcp.manage`. PUT takes any subset of the fields plus `version` (409 when stale).
- `GET /mcp/connections`: the member's own keys and apps; `scope=all` (`mcp.manage`) lists everyone's.
- `PATCH /mcp/connections/{id}`: narrow a key or app (never widen). `DELETE`: revoke or disconnect; a manager can
  revoke anyone's.
- `POST /mcp/verification-code` and `POST /mcp/keys`: the one-time code, then the key (shown once).

The work is in `app/mcp/` (policy, grants, confirm, keys, connections).
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.tools import registry
from app.api.deps import Auth, check_permission, get_db, require, workspace_auth
from app.core.envelope import ERROR_RESPONSES, ApiError, Envelope, PageMeta, ok
from app.governance import access
from app.mcp import confirm, grants, hosts, keys, policy, toolsets
from app.plans.service import require_plan_feature
from app.schemas import UtcDatetime

router = APIRouter(tags=["mcp"], responses=ERROR_RESPONSES)

PAGE_SIZE = 50


# --- Shapes ---------------------------------------------------------------------------------------------------


class McpToolsetOut(BaseModel):
    key: str
    title: str
    default: bool
    description: str


class McpChoiceOut(BaseModel):
    """One access level or toolset card in the dialogs: locked (`allowed` false) with the reason, or open."""

    key: str
    title: str
    description: str
    allowed: bool
    reason: str | None
    default: bool | None = None  # toolsets only: in the workspace defaults


class McpDefaultsOut(BaseModel):
    access: list[str]
    toolsets: list[str]


class McpMemberOut(BaseModel):
    levels: list[McpChoiceOut]
    toolsets: list[McpChoiceOut]
    defaults: McpDefaultsOut
    email_masked: str
    code_method: Literal["totp", "email"]
    pat_max_days: int


class McpOverviewOut(BaseModel):
    enabled: bool
    module_off: bool
    mcp_url: str | None
    can_connect: bool
    can_manage: bool
    toolsets: list[McpToolsetOut]
    member: McpMemberOut


class McpSettingsOut(BaseModel):
    enabled: bool
    allowed_client_hosts: list[str]
    allow_loopback_clients: bool
    admin_tools_enabled: bool
    raw_sql_mode: Literal["off", "policy_gated"]
    default_toolsets: list[str]
    allowed_toolsets: list[str]
    allowed_scopes: list[str]
    disabled_tools: list[str]
    write_policy: Literal["drafts_direct", "approval_required"]
    report_allowed_domains: list[str]
    daily_tool_call_cap: int
    pat_max_days: int
    access_token_minutes: int
    refresh_token_days: int
    version: int


class McpSettingsIn(BaseModel):
    """Any subset; each field is checked in `app/mcp/policy.validate` (the texts of 3.14)."""

    enabled: bool | None = None
    allowed_client_hosts: list[str] | None = None
    allow_loopback_clients: bool | None = None
    admin_tools_enabled: bool | None = None
    raw_sql_mode: str | None = None
    default_toolsets: list[str] | None = None
    allowed_toolsets: list[str] | None = None
    allowed_scopes: list[str] | None = None
    disabled_tools: list[str] | None = None
    write_policy: str | None = None
    report_allowed_domains: list[str] | None = None
    daily_tool_call_cap: int | None = None
    pat_max_days: int | None = None
    access_token_minutes: int | None = None
    refresh_token_days: int | None = None
    version: int | None = None


class McpPersonOut(BaseModel):
    id: int
    name: str
    email: str


class McpClientOut(BaseModel):
    name: str
    family: str | None  # claude, chatgpt, gemini, other; null for a key's last-seen client


class McpConnectionOut(BaseModel):
    id: int
    kind: Literal["personal_key", "oauth"]
    name: str
    key_prefix: str | None
    client: McpClientOut | None
    access: list[str]
    toolsets: list[str]
    created_at: UtcDatetime
    last_used_at: UtcDatetime | None
    expires_at: UtcDatetime
    ended_at: UtcDatetime | None
    ended_reason: str | None
    ended_by: McpPersonOut | None
    # scope=all only
    user: McpPersonOut | None = None
    last_ip: str | None = None
    calls_30d: int | None = None


class McpConnectionsMeta(PageMeta):
    members: int | None = None  # scope=all: members with an active connection
    active: int | None = None  # scope=all: active connections


class McpConnectionsEnvelope(BaseModel):
    success: Literal[True] = True
    data: list[McpConnectionOut]
    meta: McpConnectionsMeta


class McpConnectionPatchIn(BaseModel):
    access: list[str] | None = None
    toolsets: list[str] | None = None


class McpEndedOut(BaseModel):
    ended: bool
    message: str


class McpCodeIn(BaseModel):
    purpose: Literal["api_key", "connect_ai"]
    request: str | None = Field(None, max_length=80, description="connect_ai: the sign-in request id.")
    name: str | None = Field(None, max_length=200, description="api_key: the key's name, for the email.")


class McpCodeOut(BaseModel):
    method: Literal["totp", "email"]
    sent_to: str | None = None
    resend_in: int | None = None


class McpKeyIn(BaseModel):
    name: str = Field(max_length=200)
    expires_in_days: int
    access: list[str] = Field(default_factory=lambda: ["read"])
    toolsets: list[str] = Field(default_factory=lambda: ["core"])
    code: str | None = Field(None, max_length=12)


class McpKeyOut(BaseModel):
    connection: McpConnectionOut
    key: str  # shown once
    claude_code_command: str


# --- Helpers --------------------------------------------------------------------------------------------------


def mcp_tool_names() -> set[str]:
    """Every tool AI clients can be offered (the "Disabled tools" field accepts these)."""
    return {name for name, spec in registry.load_tools().items() if "mcp" in spec.surfaces}


def _mcp_url(db: Session, request: Request) -> str | None:
    found = hosts.resolve(db, request)
    return found.mcp_url if found is not None else None


def _workspace_name(auth: Auth) -> str:
    org = auth.organization
    return org.name if org is not None else "your workspace"


# --- Overview and settings -----------------------------------------------------------------------------------


@router.get("/mcp/overview", name="mcp_overview", response_model=Envelope[McpOverviewOut])
def mcp_overview(request: Request, auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)) -> JSONResponse:
    """The AI connectors page's state for this member."""
    current = policy.read(db, auth.org_id)
    rights = set(auth.permissions)
    picks = grants.choices(current, rights)
    data = {
        "enabled": current.enabled,
        "module_off": "mcp.mcp" in access.switched_off(db, auth.org_id),
        "mcp_url": _mcp_url(db, request),
        "can_connect": auth.can("mcp.execute"),
        "can_manage": auth.can("mcp.manage"),
        "toolsets": [
            {"key": t.key, "title": t.title, "default": t.key in current.default_toolsets, "description": t.description}
            for t in toolsets.TOOLSETS
        ],
        "member": {
            **picks,
            "email_masked": confirm.mask_email(auth.user.email),
            "code_method": confirm.method_for(db, auth.user.id),
            "pat_max_days": current.pat_max_days,
        },
    }
    db.commit()  # the settings row is made on first read
    return ok(McpOverviewOut.model_validate(data))


@router.get("/mcp/settings", name="mcp_settings_get", response_model=Envelope[McpSettingsOut])
def mcp_settings_get(auth: Auth = Depends(require("mcp.manage")), db: Session = Depends(get_db)) -> JSONResponse:
    current = policy.read(db, auth.org_id)
    db.commit()
    return ok(McpSettingsOut.model_validate(policy.as_dict(current)))


@router.put("/mcp/settings", name="mcp_settings_put", response_model=Envelope[McpSettingsOut])
def mcp_settings_put(
    body: McpSettingsIn, auth: Auth = Depends(require("mcp.manage")), db: Session = Depends(get_db)
) -> JSONResponse:
    """Save the fields sent. The next MCP call of every connection uses the new policy."""
    saved, _ = policy.update(db, auth.org_id, auth.user.id, body.model_dump(exclude_unset=True), mcp_tool_names())
    db.commit()
    return ok(McpSettingsOut.model_validate(policy.as_dict(saved)))


# --- Connections -----------------------------------------------------------------------------------------------


@router.get("/mcp/connections", name="mcp_connections_list", response_model=McpConnectionsEnvelope)
def mcp_connections_list(
    scope: Literal["mine", "all"] = "mine",
    include_ended: bool = False,
    kind: Literal["personal_key", "oauth"] | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(PAGE_SIZE, ge=1, le=100),
    auth: Auth = Depends(workspace_auth),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Own keys and apps (newest first), or with `scope=all` everyone's (active first, by last use)."""
    everyone = scope == "all"
    if everyone:
        check_permission(auth, "mcp.manage")
    data, meta = keys.listing(
        db,
        auth.org_id,
        auth.user.id,
        everyone=everyone,
        include_ended=include_ended,
        kind=kind,
        page=page,
        page_size=page_size,
    )
    return ok([McpConnectionOut.model_validate(r) for r in data], meta=meta)


@router.patch(
    "/mcp/connections/{mcp_connection_id}", name="mcp_connection_update", response_model=Envelope[McpConnectionOut]
)
def mcp_connection_update(
    mcp_connection_id: int,
    body: McpConnectionPatchIn,
    auth: Auth = Depends(workspace_auth),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Edit key: untick access or toolsets. Widening needs a new key (422 `cannot_widen`)."""
    row = keys.find(db, auth.org_id, mcp_connection_id)
    keys.narrow(db, row, auth.user.id, body.access, body.toolsets)
    db.commit()
    return ok(McpConnectionOut.model_validate(keys.out(db, row)))


@router.delete("/mcp/connections/{mcp_connection_id}", name="mcp_connection_end", response_model=Envelope[McpEndedOut])
def mcp_connection_end(
    mcp_connection_id: int, auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    """Revoke a key or disconnect an app. Clients using it stop working at their next call."""
    row = keys.find(db, auth.org_id, mcp_connection_id)
    message = keys.stop(db, row, auth.user, manager=auth.can("mcp.manage"), workspace=_workspace_name(auth))
    db.commit()
    return ok(McpEndedOut(ended=True, message=message))


# --- Codes and keys --------------------------------------------------------------------------------------------


def _code_action(auth: Auth, body: McpCodeIn) -> str:
    if body.purpose == "api_key":
        name = " ".join((body.name or "").split())
        return f'create the personal API key "{name}"' if name else "create a personal API key"
    from app.mcp import oauth  # agent-built sign-in server; imported late so the API loads without it in tests

    client = oauth.pending_client_name(auth.org_id, body.request or "")
    if client is None:
        raise ApiError(404, "request_expired", "This sign-in request has expired. Start again from your AI app.")
    return f"connect {client}"


@router.post("/mcp/verification-code", name="mcp_verification_code", response_model=Envelope[McpCodeOut])
def mcp_verification_code(
    body: McpCodeIn, auth: Auth = Depends(require("mcp.execute")), db: Session = Depends(get_db)
) -> JSONResponse:
    """ "Email me a code" (4.9). With two-step sign-in on, nothing is sent: the authenticator app's code works."""
    action = _code_action(auth, body)
    found = confirm.send(db, auth.user, auth.org_id, _workspace_name(auth), body.purpose, action)
    db.commit()
    return ok(McpCodeOut.model_validate(found))


@router.post(
    "/mcp/keys",
    name="mcp_key_create",
    status_code=201,
    response_model=Envelope[McpKeyOut],
    dependencies=[Depends(require_plan_feature("service.api_keys"))],  # phase 12
)
def mcp_key_create(
    body: McpKeyIn, request: Request, auth: Auth = Depends(require("mcp.execute")), db: Session = Depends(get_db)
) -> JSONResponse:
    """Make a personal API key. The key is in this reply only; the server keeps a hash."""
    current = policy.read(db, auth.org_id)
    url = _mcp_url(db, request) or f"{hosts.base_url_of(request)}/mcp"
    row, key, command = keys.create_key(
        db,
        policy=current,
        user=auth.user,
        rights=set(auth.permissions),
        mcp_url=url,
        name=body.name,
        expires_in_days=body.expires_in_days,
        access=body.access,
        chosen_toolsets=body.toolsets,
        code=body.code,
    )
    db.commit()
    data = {"connection": keys.out(db, row), "key": key, "claude_code_command": command}
    return ok(McpKeyOut.model_validate(data), status_code=201)
