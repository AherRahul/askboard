"""AI connectors OAuth endpoints inside /api/v2 (plan 09 sections 6.5 and 6.6): admin-made OAuth clients and the
Connect an AI app (consent) page.

- `GET /mcp/connect/{request_id}`, `POST .../allow`, `POST .../deny`: the consent page (3.18). Any signed-in member of
  the host's workspace may open a request; allowing needs Connect AI Clients and the one-time code (4.9).
- `GET /mcp/oauth-clients`, `POST /mcp/oauth-clients`, `POST /mcp/oauth-clients/{oauth_client_id}/rotate`,
  `DELETE /mcp/oauth-clients/{oauth_client_id}`: OAuth clients made by admins (3.16, 4.11), `mcp.manage` only.

The standard OAuth and discovery endpoints outside /api/v2 are in `app/mcp/oauth_routes.py`; the work for both is in
`app/mcp/oauth.py`.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import Auth, get_db, require, workspace_auth
from app.core.envelope import ERROR_RESPONSES, Envelope, ok
from app.mcp import hosts, oauth
from app.schemas import UtcDatetime

router = APIRouter(tags=["mcp oauth"], responses=ERROR_RESPONSES)


# --- Shapes -----------------------------------------------------------------------------------------------------------


class McpConnectClient(BaseModel):
    name: str  # "Claude", "ChatGPT", "Gemini" or the registered client name
    family: str  # claude, chatgpt, gemini, other
    logo_url: str | None


class McpConnectWorkspace(BaseModel):
    name: str
    address: str  # https://acme.example.com


class McpConnectLevel(BaseModel):
    key: str  # read, write, admin
    title: str
    description: str
    allowed: bool
    reason: str | None  # why it can't be picked (4.2)


class McpConnectToolset(BaseModel):
    key: str
    title: str
    description: str
    default: bool
    allowed: bool
    reason: str | None


class McpConnectDefaults(BaseModel):
    access: list[str]
    toolsets: list[str]


class McpConnectRefusal(BaseModel):
    # connectors_off, feature_disabled, no_connect_right, client_not_allowed, loopback_off, already_in_use
    code: str
    message: str


class McpConnectOut(BaseModel):
    client: McpConnectClient
    workspace: McpConnectWorkspace
    email_masked: str
    code_method: str  # email, totp
    levels: list[McpConnectLevel]
    toolsets: list[McpConnectToolset]
    defaults: McpConnectDefaults  # what the cards start with (the workspace defaults the member may have)
    stay_signed_in_days: int
    refusal: McpConnectRefusal | None


class McpConnectAllowIn(BaseModel):
    access: list[str] = []
    toolsets: list[str] = []
    code: str | None = None


class McpConnectRedirectOut(BaseModel):
    redirect_to: str


class McpOAuthClientOut(BaseModel):
    id: int
    name: str
    client_id: str
    redirect_uris: list[str]
    token_endpoint_auth_method: str  # client_secret_basic, client_secret_post
    created_at: UtcDatetime
    last_used_at: UtcDatetime | None


class McpOAuthClientCreatedOut(McpOAuthClientOut):
    client_secret: str  # shown once


class McpOAuthClientIn(BaseModel):
    # Loose on purpose: the service answers with the plan's own field messages.
    name: Any = None
    redirect_uris: Any = None
    token_endpoint_auth_method: Any = None


class McpOAuthSecretOut(BaseModel):
    client_secret: str


class McpOAuthClientDeletedOut(BaseModel):
    deleted: bool
    ended_connections: int


# --- Connect an AI app (6.6) ------------------------------------------------------------------------------------------


@router.get("/mcp/connect/{request_id}", name="mcp_connect_get", response_model=Envelope[McpConnectOut])
def mcp_connect_get(
    request_id: str, request: Request, auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    view = oauth.consent_view(db, auth, request_id, hosts.base_url_of(request))
    return ok(McpConnectOut(**view))


@router.post(
    "/mcp/connect/{request_id}/allow", name="mcp_connect_allow", response_model=Envelope[McpConnectRedirectOut]
)
def mcp_connect_allow(
    request_id: str, body: McpConnectAllowIn, auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    redirect_to = oauth.allow(db, auth, request_id, body.access, body.toolsets, body.code)
    return ok(McpConnectRedirectOut(redirect_to=redirect_to))


@router.post("/mcp/connect/{request_id}/deny", name="mcp_connect_deny", response_model=Envelope[McpConnectRedirectOut])
def mcp_connect_deny(
    request_id: str, auth: Auth = Depends(workspace_auth), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(McpConnectRedirectOut(redirect_to=oauth.deny(db, auth, request_id)))


# --- OAuth clients made by admins (6.5) -------------------------------------------------------------------------------


@router.get("/mcp/oauth-clients", name="mcp_oauth_clients_list", response_model=Envelope[list[McpOAuthClientOut]])
def mcp_oauth_clients_list(auth: Auth = Depends(require("mcp.manage")), db: Session = Depends(get_db)) -> JSONResponse:
    return ok([McpOAuthClientOut(**oauth.client_out(c)) for c in oauth.list_clients(db, auth.org_id)])


@router.post(
    "/mcp/oauth-clients",
    name="mcp_oauth_client_create",
    status_code=201,
    response_model=Envelope[McpOAuthClientCreatedOut],
)
def mcp_oauth_client_create(
    body: McpOAuthClientIn, auth: Auth = Depends(require("mcp.manage")), db: Session = Depends(get_db)
) -> JSONResponse:
    client, secret = oauth.create_client(db, auth, body.model_dump())
    return ok(McpOAuthClientCreatedOut(**oauth.client_out(client), client_secret=secret), status_code=201)


@router.post(
    "/mcp/oauth-clients/{oauth_client_id}/rotate",
    name="mcp_oauth_client_rotate",
    response_model=Envelope[McpOAuthSecretOut],
)
def mcp_oauth_client_rotate(
    oauth_client_id: int, auth: Auth = Depends(require("mcp.manage")), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(McpOAuthSecretOut(client_secret=oauth.rotate_client(db, auth, oauth_client_id)))


@router.delete(
    "/mcp/oauth-clients/{oauth_client_id}",
    name="mcp_oauth_client_delete",
    response_model=Envelope[McpOAuthClientDeletedOut],
)
def mcp_oauth_client_delete(
    oauth_client_id: int, auth: Auth = Depends(require("mcp.manage")), db: Session = Depends(get_db)
) -> JSONResponse:
    ended = oauth.delete_client(db, auth, oauth_client_id)
    return ok(McpOAuthClientDeletedOut(deleted=True, ended_connections=ended))
