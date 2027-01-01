""" "Your own account" sign-in for app connectors (plan 13 sections 3.13 and 4.10), Google and Microsoft.

Offered only when the installation has the provider's OAuth app (`DV_GOOGLE_OAUTH_CLIENT_ID` and secret,
`DV_MICROSOFT_OAUTH_CLIENT_ID` and secret). The form's "Sign in to Google" opens a pop-up on
`GET /connectors/oauth/{provider}/start`, which remembers who asked (Redis, 10 minutes) and sends the browser to the
provider asking for read-only access. The provider returns to `.../callback`; the code is exchanged for tokens, the
refresh token stored encrypted in `oauth_grants` (the key ring of connection secrets), and the pop-up posts
`{grant_id, account_email}` to the form and closes.

A grant belongs to the person who signed in: only they may use it for more files (create and edit check it), and
once they leave the workspace a sync fails with "The account that connected this file has left the workspace."
"""

from __future__ import annotations

import base64
import json
import secrets
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.connectors.common import HTTP_TIMEOUT, SyncFailed, unreachable
from app.core.crypto import get_keyring
from app.core.envelope import ApiError
from app.core.redis import get_redis
from app.models import Membership, OAuthGrant

STATE_TTL = 600
LEFT = "The account that connected this file has left the workspace."
SIGNED_OUT = "The sign-in has ended. Sign in again on the connection."
CANT_USE = "Sign in again: this sign-in can't be used here."


@dataclass(frozen=True)
class Provider:
    key: str
    label: str
    authorize_url: str
    token_url: str
    scopes: str


PROVIDERS: dict[str, Provider] = {
    "google": Provider(
        "google",
        "Google",
        "https://accounts.google.com/o/oauth2/v2/auth",
        "https://oauth2.googleapis.com/token",
        "openid email https://www.googleapis.com/auth/spreadsheets.readonly "
        "https://www.googleapis.com/auth/forms.body.readonly https://www.googleapis.com/auth/forms.responses.readonly",
    ),
    "microsoft": Provider(
        "microsoft",
        "Microsoft",
        "https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
        "https://login.microsoftonline.com/common/oauth2/v2.0/token",
        "openid email offline_access Files.Read.All",
    ),
}


def client(provider: str) -> tuple[str, str]:
    settings = get_settings()
    if provider == "google":
        return settings.google_oauth_client_id, settings.google_oauth_client_secret
    return settings.microsoft_oauth_client_id, settings.microsoft_oauth_client_secret


def configured(provider: str) -> bool:
    return provider in PROVIDERS and bool(client(provider)[0])


def _provider(provider: str) -> Provider:
    if not configured(provider):
        raise ApiError(404, "not_found", "Sign-in with this provider isn't set up for this installation.")
    return PROVIDERS[provider]


def _aad(organization_id: int, user_id: int) -> str:
    return f"oauth_grant:{organization_id}:{user_id}"


# --- The pop-up -----------------------------------------------------------------------------------------------------


def start_url(provider: str, organization_id: int, user_id: int, redirect_uri: str) -> str:
    spec = _provider(provider)
    state = secrets.token_urlsafe(24)
    record = {"provider": provider, "organization_id": organization_id, "user_id": user_id, "redirect": redirect_uri}
    get_redis().set(f"oauth:connector:{state}", json.dumps(record), ex=STATE_TTL)
    params = {
        "client_id": client(provider)[0],
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": spec.scopes,
        "state": state,
    }
    if provider == "google":
        params.update(access_type="offline", prompt="consent", include_granted_scopes="true")
    else:
        params.update(prompt="select_account")
    return f"{spec.authorize_url}?{urlencode(params)}"


def _claims(id_token: str | None) -> dict[str, Any]:
    """The ID token's claims. It came straight from the provider's token endpoint over TLS, so its signature
    needn't be checked (OpenID Connect Core 3.1.3.7)."""
    if not id_token or id_token.count(".") != 2:
        return {}
    payload = id_token.split(".")[1]
    try:
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except ValueError:
        return {}
    return claims if isinstance(claims, dict) else {}


def finish(db: Session, provider: str, code: str, state: str) -> OAuthGrant:
    """The callback: check the state, trade the code for tokens and keep the refresh token, encrypted."""
    spec = _provider(provider)
    raw = get_redis().getdel(f"oauth:connector:{state}") if state else None
    record = json.loads(raw) if raw else None
    if not record or record.get("provider") != provider or not code:
        raise ApiError(400, "invalid_state", "This sign-in expired. Close this window and sign in again.")
    client_id, client_secret = client(provider)
    body = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": record["redirect"],
        "client_id": client_id,
        "client_secret": client_secret,
    }
    try:
        response = httpx.post(spec.token_url, data=body, timeout=HTTP_TIMEOUT)
    except httpx.HTTPError as exc:
        raise ApiError(502, "provider_unreachable", f"Couldn't reach {spec.label}. Try again.") from exc
    tokens = response.json() if response.status_code == 200 else {}
    refresh = tokens.get("refresh_token")
    if not refresh:
        raise ApiError(400, "sign_in_failed", f"{spec.label} didn't allow offline access. Sign in again.")
    claims = _claims(tokens.get("id_token"))
    email = str(claims.get("email") or claims.get("preferred_username") or "")[:254]
    organization_id, user_id = int(record["organization_id"]), int(record["user_id"])
    if db.info.get("organization_id") is None:  # the callback has no session: the state says which workspace
        db.info["organization_id"] = organization_id
    blob, version = get_keyring().encrypt(str(refresh), _aad(organization_id, user_id))
    grant = OAuthGrant(
        organization_id=organization_id,
        user_id=user_id,
        provider=provider,
        account_email=email or "(no email)",
        refresh_token_ct=blob,
        key_version=version,
        scopes=str(tokens.get("scope") or spec.scopes).split(),
    )
    db.add(grant)
    db.commit()
    return grant


# --- Using a grant --------------------------------------------------------------------------------------------------


def get_grant(db: Session, grant_id: int) -> OAuthGrant | None:
    return db.scalar(select(OAuthGrant).where(OAuthGrant.id == grant_id))


def check_use(db: Session, grant_id: Any, provider: str, user_id: int) -> None:
    """Create and edit: the grant is this person's own, for this provider, and still valid (4.10)."""
    grant = get_grant(db, int(grant_id)) if str(grant_id).isdigit() else None
    if grant is None or grant.user_id != user_id or grant.provider != provider or grant.revoked_at is not None:
        from app.connections.config import FormErrors

        raise FormErrors({"oauth_grant_id": CANT_USE})


def access_token(db: Session, grant_id: Any, provider: str) -> str:
    """A fresh access token from the grant's refresh token; a rotated refresh token is kept."""
    grant = get_grant(db, int(grant_id)) if str(grant_id).isdigit() else None
    if grant is None or grant.revoked_at is not None or grant.provider != provider:
        raise SyncFailed(SIGNED_OUT)
    member = db.scalar(
        select(Membership.id).where(
            Membership.organization_id == grant.organization_id, Membership.user_id == grant.user_id
        )
    )
    if member is None:
        raise SyncFailed(LEFT)
    if not configured(provider):
        raise SyncFailed(SIGNED_OUT)
    spec = PROVIDERS[provider]
    refresh = get_keyring().decrypt(
        grant.refresh_token_ct, grant.key_version, _aad(grant.organization_id, grant.user_id)
    )
    client_id, client_secret = client(provider)
    body = {
        "grant_type": "refresh_token",
        "refresh_token": refresh,
        "client_id": client_id,
        "client_secret": client_secret,
    }
    try:
        response = httpx.post(spec.token_url, data=body, timeout=HTTP_TIMEOUT)
    except httpx.HTTPError as exc:
        raise unreachable(spec.label) from exc
    tokens = response.json() if response.status_code == 200 else {}
    if not tokens.get("access_token"):
        raise SyncFailed(SIGNED_OUT)
    if tokens.get("refresh_token") and tokens["refresh_token"] != refresh:
        grant.refresh_token_ct, grant.key_version = get_keyring().encrypt(
            str(tokens["refresh_token"]), _aad(grant.organization_id, grant.user_id)
        )
        db.commit()
    return str(tokens["access_token"])


def grant_out(grant: OAuthGrant, user_id: int) -> dict[str, Any]:
    return {
        "id": grant.id,
        "provider": grant.provider,
        "account_email": grant.account_email,
        "mine": grant.user_id == user_id,
        "revoked": grant.revoked_at is not None,
    }
