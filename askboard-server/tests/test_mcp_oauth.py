"""OAuth sign-in for AI clients (plan 09 sections 4.7, 4.10, 4.11, 6.5 to 6.7; tests 8, 9 and the OAuth parts of 10):
discovery, registration host rules and the loopback switch, authorize, the consent page with its one-time code,
tokens with PKCE, refresh rotation and reuse, the stay-signed-in end, revoke, one account of each AI app, admin-made
OAuth clients, the cleanup job, and another workspace's host, token, client and request being refused."""

from __future__ import annotations

import base64
import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core import clock
from app.db import platform_session
from app.main import app
from app.mcp import oauth, policy, secrets
from app.models import AiActivity, AuditEntry, McpConnection, McpOAuthClient, McpOAuthCode, McpToken
from app.services import codes
from tests.conftest import Api, Org, data, error, grant, signed_in

CLAUDE = "https://claude.ai/api/mcp/auth_callback"
CLAUDE_COM = "https://claude.com/api/mcp/auth_callback"
CHATGPT = "https://chatgpt.com/connector_platform_oauth_redirect"
GEMINI = "https://gemini.google.com/oauth/callback"
LOOPBACK = "http://localhost:53682/callback"
PARTNER = "https://partner.example/oauth/callback"


# --- Helpers ---------------------------------------------------------------------------------------------------------


def ai_client(org: Org) -> TestClient:
    """An AI app talking to the workspace host: no cookies, and it sees redirects instead of following them."""
    return TestClient(app, base_url=f"http://{org.host}", follow_redirects=False)


def set_policy(org: Org, **fields: Any) -> None:
    """Write the workspace's MCP policy row directly (AI connectors on unless a test says otherwise)."""
    with platform_session() as db:
        row = policy.settings_row(db, org.id)
        row.enabled = True
        for key, value in fields.items():
            setattr(row, key, value)
        db.commit()


def register(ai: TestClient, name: str = "Claude", *uris: str, **extra: Any) -> httpx.Response:
    body = {
        "client_name": name,
        "redirect_uris": list(uris) or [CLAUDE],
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": "none",
        **extra,
    }
    return ai.post("/oauth/register", json=body)


def registered(ai: TestClient, name: str = "Claude", *uris: str) -> str:
    response = register(ai, name, *uris)
    assert response.status_code == 201, response.text
    return str(response.json()["client_id"])


def pkce(seed: str = "a") -> tuple[str, str]:
    verifier = (seed * 64)[:64]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def authorize(ai: TestClient, client_id: str, challenge: str, redirect: str = CLAUDE, **extra: str) -> httpx.Response:
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "state": "xyz",
        **extra,
    }
    return ai.get("/oauth/authorize", params=params)


def query_of(url: str) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}


def request_id(response: httpx.Response) -> str:
    assert response.status_code == 302, response.text
    location = response.headers["location"]
    assert urlsplit(location).path == "/app/connect-ai", location
    return query_of(location)["request"]


def email_code(org: Org, who: str = "admin") -> str:
    """A "Confirm it's you" code as if "Email me a code" had been pressed."""
    person = getattr(org, who)
    with platform_session() as db:
        issued = codes.issue_code(
            db,
            user_id=person.id,
            organization_id=org.id,
            purpose="connect_ai",
            channel="email",
            destination=person.email,
            token_hash=None,
        )
        db.commit()
        return issued.code


def allow(
    api: Api,
    rid: str,
    code: str | None,
    access: tuple[str, ...] = ("read", "write"),
    toolsets: tuple[str, ...] = ("core", "charts"),
) -> httpx.Response:
    return api.post(
        f"/mcp/connect/{rid}/allow", json={"access": list(access), "toolsets": list(toolsets), "code": code}
    )


def exchange(
    ai: TestClient, client_id: str, code: str, verifier: str, redirect: str = CLAUDE, **extra: Any
) -> httpx.Response:
    form = {
        "grant_type": "authorization_code",
        "code": code,
        "code_verifier": verifier,
        "redirect_uri": redirect,
        "client_id": client_id,
    }
    auth = extra.pop("auth", None)
    form.update(extra)
    return ai.post("/oauth/token", data=form, auth=auth)


def refresh(ai: TestClient, client_id: str, token: str, **extra: Any) -> httpx.Response:
    auth = extra.pop("auth", None)
    form = {"grant_type": "refresh_token", "refresh_token": token, "client_id": client_id, **extra}
    return ai.post("/oauth/token", data=form, auth=auth)


@dataclass
class Signed:
    client_id: str
    access: str
    refresh: str
    connection_id: int


def connect(
    org: Org,
    ai: TestClient,
    api: Api,
    client_id: str,
    *,
    redirect: str = CLAUDE,
    who: str = "admin",
    access: tuple[str, ...] = ("read", "write"),
    toolsets: tuple[str, ...] = ("core", "charts"),
    token_auth: Any = None,
) -> Signed:
    """The whole sign-in: authorize, consent with a code, and the token exchange."""
    verifier, challenge = pkce(client_id[-1])
    rid = request_id(authorize(ai, client_id, challenge, redirect))
    redirect_to = data(allow(api, rid, email_code(org, who), access, toolsets))["redirect_to"]
    assert redirect_to.startswith(redirect + "?")
    reply = exchange(ai, client_id, query_of(redirect_to)["code"], verifier, redirect, auth=token_auth)
    assert reply.status_code == 200, reply.text
    body = reply.json()
    found = connection(org, body["access_token"])
    assert found is not None
    return Signed(client_id, body["access_token"], body["refresh_token"], found.id)


def connection(org: Org, access_token: str) -> McpConnection | None:
    with platform_session() as db:
        return oauth.connection_for_access_token(db, org.id, access_token)


def row(connection_id: int) -> McpConnection:
    with platform_session() as db:
        found = db.get(McpConnection, connection_id)
        assert found is not None
        return found


def activity_rows(org: Org) -> list[AiActivity]:
    with platform_session() as db:
        return list(
            db.scalars(
                select(AiActivity)
                .where(AiActivity.organization_id == org.id, AiActivity.kind == "connection")
                .order_by(AiActivity.id)
            )
        )


def audit_actions(org: Org) -> list[str]:
    with platform_session() as db:
        return list(
            db.scalars(
                select(AuditEntry.action)
                .where(AuditEntry.organization_id == org.id, AuditEntry.action.like("mcp.%"))
                .order_by(AuditEntry.id)
            )
        )


def oauth_error(response: httpx.Response, status: int = 400) -> str:
    assert response.status_code == status, response.text
    return str(response.json()["error"])


# --- Discovery (6.7) -------------------------------------------------------------------------------------------------


def test_discovery_documents_name_this_workspace(org_a: Org) -> None:
    ai = ai_client(org_a)
    base = f"http://{org_a.host}"
    for path in ("/.well-known/oauth-protected-resource/mcp", "/.well-known/oauth-protected-resource"):
        resource = ai.get(path)
        assert resource.status_code == 200
        assert resource.json() == {
            "resource": f"{base}/mcp",
            "authorization_servers": [base],
            "scopes_supported": ["aidv:read", "aidv:write", "aidv:admin"],
            "bearer_methods_supported": ["header"],
            "resource_name": "Askboard",
        }
    server = ai.get("/.well-known/oauth-authorization-server").json()
    assert server["issuer"] == base
    assert server["authorization_endpoint"] == f"{base}/oauth/authorize"
    assert server["token_endpoint"] == f"{base}/oauth/token"
    assert server["registration_endpoint"] == f"{base}/oauth/register"
    assert server["revocation_endpoint"] == f"{base}/oauth/revoke"
    assert server["code_challenge_methods_supported"] == ["S256"]
    assert server["grant_types_supported"] == ["authorization_code", "refresh_token"]
    assert server["token_endpoint_auth_methods_supported"] == ["none", "client_secret_basic", "client_secret_post"]

    # Behind the proxy the address the client used is what the documents name.
    proxied = ai.get("/.well-known/oauth-protected-resource/mcp", headers={"X-Forwarded-Proto": "https"})
    assert proxied.json()["resource"] == f"https://{org_a.host}/mcp"

    # Only a workspace host answers; any origin may read them (no credentials).
    root = TestClient(app, base_url="http://app.localhost", follow_redirects=False)
    assert root.get("/.well-known/oauth-authorization-server").status_code == 404
    assert root.post("/oauth/register", json={"redirect_uris": [CLAUDE]}).status_code == 404
    cors = ai.get("/.well-known/oauth-authorization-server", headers={"Origin": "https://inspector.example"})
    assert cors.headers["access-control-allow-origin"] == "*"


# --- Registration (4.7 step 2) ---------------------------------------------------------------------------------------


def test_registration_host_rules_and_the_loopback_switch(org_a: Org) -> None:
    set_policy(org_a)
    ai = ai_client(org_a)

    reply = register(ai, "Claude", CLAUDE)
    assert reply.status_code == 201
    body = reply.json()
    assert body["client_id"].startswith("aidv_oc_") and len(body["client_id"]) == len("aidv_oc_") + 24
    assert body["token_endpoint_auth_method"] == "none" and "client_secret" not in body
    assert body["redirect_uris"] == [CLAUDE] and body["client_name"] == "Claude"
    assert register(ai, "ChatGPT", CHATGPT).status_code == 201
    assert register(ai, "Gemini", GEMINI).status_code == 201
    assert register(ai, "Claude Code", LOOPBACK, "http://127.0.0.1:9/cb", "http://[::1]:7777/cb").status_code == 201

    # Anything else: refused unless an admin added the host.
    refused = register(ai, "Mystery", PARTNER)
    assert oauth_error(refused) == "invalid_redirect_uri"
    assert "Extra allowed client hosts" in refused.json()["error_description"]
    assert oauth_error(register(ai, "Plain http", "http://partner.example/cb")) == "invalid_redirect_uri"
    assert oauth_error(register(ai, "Lookalike", "https://claude.ai.evil.example/cb")) == "invalid_redirect_uri"
    assert oauth_error(register(ai, "App scheme", "cursor://anysphere.cursor/cb")) == "invalid_redirect_uri"
    assert oauth_error(register(ai, "Fragment", CLAUDE + "#x")) == "invalid_redirect_uri"
    set_policy(org_a, allowed_client_hosts=["partner.example"])
    assert register(ai, "Partner", PARTNER).status_code == 201

    # "Allow CLI & desktop sign-in" off: loopback registrations are refused with the consent page's text.
    set_policy(org_a, allow_loopback_clients=False)
    off = register(ai, "Claude Code", LOOPBACK)
    assert oauth_error(off) == "invalid_redirect_uri"
    assert off.json()["error_description"] == oauth.LOOPBACK_OFF

    # Bad metadata.
    assert oauth_error(ai.post("/oauth/register", content=b"not json")) == "invalid_client_metadata"
    assert oauth_error(register(ai, "No uris", redirect_uris=[])) == "invalid_redirect_uri"
    assert oauth_error(register(ai, "Robot", grant_types=["client_credentials"])) == "invalid_client_metadata"
    assert oauth_error(register(ai, "Implicit", response_types=["token"])) == "invalid_client_metadata"

    with platform_session() as db:
        families = {
            c.name: (c.client_family, c.origin, c.token_endpoint_auth_method)
            for c in db.scalars(select(McpOAuthClient).where(McpOAuthClient.organization_id == org_a.id))
        }
    assert families == {
        "Claude": ("claude", "registered", "none"),
        "ChatGPT": ("chatgpt", "registered", "none"),
        "Gemini": ("gemini", "registered", "none"),
        "Claude Code": ("claude", "registered", "none"),  # a loopback client named Claude counts as Claude (4.10)
        "Partner": ("other", "registered", "none"),
    }


def test_a_registered_client_may_ask_for_a_secret(org_a: Org) -> None:
    set_policy(org_a)
    ai = ai_client(org_a)
    body = register(ai, "Claude", CLAUDE, token_endpoint_auth_method="client_secret_post").json()
    assert body["client_secret"].startswith("aidv_ocs_") and body["client_secret_expires_at"] == 0
    with platform_session() as db:
        client = db.scalar(select(McpOAuthClient).where(McpOAuthClient.client_id == body["client_id"]))
        assert client is not None and client.secret_hash == secrets.fingerprint(body["client_secret"])


def test_registrations_are_limited_to_20_an_hour_per_address(org_a: Org) -> None:
    set_policy(org_a)
    ai = ai_client(org_a)
    for _ in range(20):
        assert register(ai).status_code == 201
    limited = register(ai)
    assert oauth_error(limited, 429) == "rate_limited"
    assert int(limited.headers["retry-after"]) > 0


# --- Authorize (4.7 step 3) ------------------------------------------------------------------------------------------


def test_authorize_refuses_bad_requests_safely(org_a: Org) -> None:
    set_policy(org_a)
    ai = ai_client(org_a)
    client_id = registered(ai)
    _, challenge = pkce()

    # A bad client or redirect URI gets our own page, never a redirect.
    for response in (
        authorize(ai, "aidv_oc_unknown", challenge),
        authorize(ai, client_id, challenge, "https://claude.ai/somewhere/else"),
        authorize(ai, client_id, challenge, ""),
    ):
        assert response.status_code == 400
        assert "location" not in response.headers
        assert response.headers["content-type"].startswith("text/html")
        assert "This sign-in can't continue" in response.text

    def sent_back(response: httpx.Response) -> dict[str, str]:
        assert response.status_code == 302, response.text
        assert response.headers["location"].startswith(CLAUDE + "?")
        return query_of(response.headers["location"])

    assert sent_back(authorize(ai, client_id, challenge, response_type="token"))["error"] == "unsupported_response_type"
    no_pkce = sent_back(authorize(ai, client_id, "", code_challenge_method=""))
    assert (no_pkce["error"], no_pkce["state"]) == ("invalid_request", "xyz")
    assert sent_back(authorize(ai, client_id, challenge, code_challenge_method="plain"))["error"] == "invalid_request"
    assert sent_back(authorize(ai, client_id, "short"))["error"] == "invalid_request"
    assert sent_back(authorize(ai, client_id, challenge, scope="dataviz:read"))["error"] == "invalid_scope"
    wrong_resource = authorize(ai, client_id, challenge, resource="http://kestrel-labs.localhost/mcp")
    assert sent_back(wrong_resource)["error"] == "invalid_target"

    # A good one waits for the member on the consent page.
    good = authorize(ai, client_id, challenge, resource=f"http://{org_a.host}/mcp", scope="aidv:read aidv:write")
    rid = request_id(good)
    assert good.headers["location"].startswith(f"http://{org_a.host}/app/connect-ai?request=")
    assert oauth.pending_client_name(org_a.id, rid) == "Claude"


def test_a_loopback_client_may_come_back_on_another_port(org_a: Org) -> None:
    set_policy(org_a)
    ai = ai_client(org_a)
    client_id = registered(ai, "Claude Code", LOOPBACK)
    _, challenge = pkce()
    assert authorize(ai, client_id, challenge, "http://localhost:61000/callback").status_code == 302
    assert authorize(ai, client_id, challenge, "http://localhost:61000/other").status_code == 400
    assert authorize(ai, client_id, challenge, "http://127.0.0.1:53682/callback").status_code == 400


# --- Consent and tokens (4.7 steps 4 to 7; test 8) -------------------------------------------------------------------


def test_sign_in_with_consent_code_and_pkce(org_a: Org) -> None:
    clock.freeze(datetime.now(UTC))
    set_policy(org_a)
    ai = ai_client(org_a)
    api = signed_in(org_a)
    client_id = registered(ai)
    verifier, challenge = pkce("v")
    rid = request_id(authorize(ai, client_id, challenge))

    view = data(api.get(f"/mcp/connect/{rid}"))
    assert view["client"] == {"name": "Claude", "family": "claude", "logo_url": None}
    assert view["workspace"] == {"name": org_a.name, "address": f"http://{org_a.host}"}
    assert view["email_masked"] == "a•••@bluebird.example" and view["code_method"] == "email"
    assert [lv["key"] for lv in view["levels"]] == ["read", "write", "admin"]
    admin_level = view["levels"][2]
    assert (admin_level["allowed"], admin_level["reason"]) == (
        False,
        "Turned off by the workspace (admin tools are off).",
    )
    assert len(view["toolsets"]) == 11
    assert view["defaults"]["access"] == ["read", "write"]
    assert view["stay_signed_in_days"] == 30 and view["refusal"] is None

    # The one-time code is required and checked.
    assert error(allow(api, rid, None))["code"] == "invalid_code"
    assert error(allow(api, rid, "000000"))["code"] == "invalid_code"
    # Choices beyond the three layers are refused.
    assert error(allow(api, rid, email_code(org_a), access=("read", "admin")))["code"] == "not_allowed"

    redirect_to = data(allow(api, rid, email_code(org_a)))["redirect_to"]
    sent = query_of(redirect_to)
    assert redirect_to.startswith(CLAUDE + "?") and sent["state"] == "xyz"
    assert sent["code"].startswith("aidv_oac_")
    # The request is used up.
    gone = error(api.get(f"/mcp/connect/{rid}"))
    assert gone["code"] == "request_expired"
    assert gone["message"] == "This sign-in request has expired. Start again from your AI app."

    # The code is stored only as a hash.
    with platform_session() as db:
        stored = db.scalar(select(McpOAuthCode).where(McpOAuthCode.organization_id == org_a.id))
        assert stored is not None and stored.code_hash == secrets.fingerprint(sent["code"])
        assert stored.expires_at - stored.created_at == timedelta(minutes=5)

    reply = exchange(ai, client_id, sent["code"], verifier)
    assert reply.status_code == 200, reply.text
    assert reply.headers["cache-control"] == "no-store"
    tokens = reply.json()
    assert tokens["token_type"] == "Bearer" and tokens["expires_in"] == 3600
    assert tokens["scope"] == "aidv:read aidv:write"
    assert secrets.looks_like(tokens["access_token"], "aidv_oat_")
    assert secrets.looks_like(tokens["refresh_token"], "aidv_ort_")

    found = connection(org_a, tokens["access_token"])
    assert found is not None
    assert (found.kind, found.name, found.client_family, found.user_id) == ("oauth", "Claude", "claude", org_a.admin.id)
    assert (found.access, found.toolsets) == (["read", "write"], ["core", "charts"])
    assert found.verification_code_id is not None
    assert found.expires_at - found.created_at == timedelta(days=30)  # "Stay signed in for (days)", from sign-in
    with platform_session() as db:
        hashes = set(db.scalars(select(McpToken.token_hash).where(McpToken.connection_id == found.id)))
    assert hashes == {secrets.fingerprint(tokens["access_token"]), secrets.fingerprint(tokens["refresh_token"])}
    assert connection(org_a, tokens["refresh_token"]) is None  # a refresh token doesn't work as an access token

    # A code works once; using it again fails and ends nothing.
    assert oauth_error(exchange(ai, client_id, sent["code"], verifier)) == "invalid_grant"
    assert connection(org_a, tokens["access_token"]) is not None

    [connected] = activity_rows(org_a)
    assert (connected.summary, connected.result, connected.connection_id) == ("Connected Claude", "ok", found.id)
    assert audit_actions(org_a) == ["mcp.connection.create"]


def test_bad_verifier_or_redirect_uri_is_refused(org_a: Org) -> None:
    set_policy(org_a)
    ai = ai_client(org_a)
    api = signed_in(org_a)
    client_id = registered(ai)

    verifier, challenge = pkce("q")
    code = query_of(data(allow(api, request_id(authorize(ai, client_id, challenge)), email_code(org_a)))["redirect_to"])
    wrong = exchange(ai, client_id, code["code"], pkce("z")[0])
    assert oauth_error(wrong) == "invalid_grant"
    assert "code_verifier" in wrong.json()["error_description"]
    # A failed try uses the code up, so guessing verifiers gets nowhere.
    assert oauth_error(exchange(ai, client_id, code["code"], verifier)) == "invalid_grant"

    verifier, challenge = pkce("r")
    code = query_of(data(allow(api, request_id(authorize(ai, client_id, challenge)), email_code(org_a)))["redirect_to"])
    assert oauth_error(exchange(ai, client_id, code["code"], verifier, CLAUDE + "/other")) == "invalid_grant"
    # Missing parts and unknown grants.
    assert oauth_error(ai.post("/oauth/token", data={"client_id": client_id})) == "invalid_request"
    assert oauth_error(ai.post("/oauth/token", data={"grant_type": "authorization_code", "client_id": client_id})) == (
        "invalid_request"
    )
    unsupported = ai.post("/oauth/token", data={"grant_type": "client_credentials", "client_id": client_id})
    assert oauth_error(unsupported) == "unsupported_grant_type"
    assert oauth_error(exchange(ai, "aidv_oc_nobody", "x", verifier), 401) == "invalid_client"


def test_expired_code_and_expired_request(org_a: Org) -> None:
    clock.freeze(datetime.now(UTC))
    set_policy(org_a)
    ai = ai_client(org_a)
    api = signed_in(org_a)
    client_id = registered(ai)
    verifier, challenge = pkce()
    code = query_of(data(allow(api, request_id(authorize(ai, client_id, challenge)), email_code(org_a)))["redirect_to"])
    clock.advance(timedelta(minutes=5, seconds=1))
    assert oauth_error(exchange(ai, client_id, code["code"], verifier)) == "invalid_grant"

    rid = request_id(authorize(ai, client_id, challenge))
    clock.advance(timedelta(minutes=10, seconds=1))
    assert oauth.pending_client_name(org_a.id, rid) is None
    assert error(signed_in(org_a).get(f"/mcp/connect/{rid}"))["code"] == "request_expired"


def test_refresh_rotates_and_reuse_ends_the_connection(org_a: Org) -> None:
    set_policy(org_a, access_token_minutes=15)
    ai = ai_client(org_a)
    signed = connect(org_a, ai, signed_in(org_a), registered(ai))

    first = refresh(ai, signed.client_id, signed.refresh)
    assert first.status_code == 200, first.text
    rotated = first.json()
    assert rotated["expires_in"] == 900 and rotated["refresh_token"] != signed.refresh
    assert connection(org_a, rotated["access_token"]) is not None
    with platform_session() as db:
        old = db.scalar(select(McpToken).where(McpToken.token_hash == secrets.fingerprint(signed.refresh)))
        assert old is not None and old.revoked_at is not None and old.replaced_by is not None

    second = refresh(ai, signed.client_id, rotated["refresh_token"])
    assert second.status_code == 200

    # The first refresh token again: someone may hold a copy, so the connection ends and every token stops.
    assert oauth_error(refresh(ai, signed.client_id, signed.refresh)) == "invalid_grant"
    ended = row(signed.connection_id)
    assert ended.ended_at is not None and ended.ended_reason == "token_reuse"
    assert connection(org_a, second.json()["access_token"]) is None
    assert oauth_error(refresh(ai, signed.client_id, second.json()["refresh_token"])) == "invalid_grant"
    assert [a.summary for a in activity_rows(org_a)][-1] == "Ended Claude: an old sign-in token was used again"

    # Another client's ID can't use the token.
    other = connect(org_a, ai, signed_in(org_a), registered(ai, "Partner app", LOOPBACK), redirect=LOOPBACK)
    assert oauth_error(refresh(ai, registered(ai, "Third app", LOOPBACK), other.refresh)) == "invalid_grant"
    assert row(other.connection_id).ended_at is None


def test_access_tokens_expire_and_sign_ins_end_after_the_stay_signed_in_days(org_a: Org) -> None:
    clock.freeze(datetime.now(UTC))
    set_policy(org_a, refresh_token_days=2)
    ai = ai_client(org_a)
    signed = connect(org_a, ai, signed_in(org_a), registered(ai))

    clock.advance(timedelta(minutes=61))
    assert connection(org_a, signed.access) is None  # 60 minutes by default
    renewed = refresh(ai, signed.client_id, signed.refresh)
    assert renewed.status_code == 200

    # Counted from sign-in, not sliding: two days after it the client must sign in again.
    clock.advance(timedelta(days=2))
    assert connection(org_a, renewed.json()["access_token"]) is None
    assert oauth_error(refresh(ai, signed.client_id, renewed.json()["refresh_token"])) == "invalid_grant"
    ended = row(signed.connection_id)
    assert ended.ended_reason == "signed_out"


def test_revoke_always_answers_200(org_a: Org) -> None:
    set_policy(org_a)
    ai = ai_client(org_a)
    signed = connect(org_a, ai, signed_in(org_a), registered(ai))

    assert ai.post("/oauth/revoke", data={"token": "nonsense"}).status_code == 200
    assert ai.post("/oauth/revoke", data={}).status_code == 200
    # Another client's ID: nothing happens.
    stranger = registered(ai, "Stranger", LOOPBACK)
    assert ai.post("/oauth/revoke", data={"token": signed.access, "client_id": stranger}).status_code == 200
    assert connection(org_a, signed.access) is not None

    # An access token stops; the connection stays.
    revoked = ai.post("/oauth/revoke", data={"token": signed.access, "client_id": signed.client_id})
    assert revoked.status_code == 200
    assert connection(org_a, signed.access) is None
    assert row(signed.connection_id).ended_at is None
    fresh = refresh(ai, signed.client_id, signed.refresh).json()

    # A refresh token ends the connection: "disconnected".
    assert (
        ai.post("/oauth/revoke", data={"token": fresh["refresh_token"], "token_type_hint": "refresh_token"}).status_code
        == 200
    )
    ended = row(signed.connection_id)
    assert (ended.ended_reason, ended.ended_by) == ("disconnected", org_a.admin.id)
    assert connection(org_a, fresh["access_token"]) is None


def test_deny_sends_access_denied_back(org_a: Org) -> None:
    set_policy(org_a)
    ai = ai_client(org_a)
    api = signed_in(org_a)
    client_id = registered(ai)
    rid = request_id(authorize(ai, client_id, pkce()[1]))
    redirect_to = data(api.post(f"/mcp/connect/{rid}/deny"))["redirect_to"]
    assert redirect_to.startswith(CLAUDE + "?")
    assert query_of(redirect_to) == {"error": "access_denied", "state": "xyz"}
    assert error(api.post(f"/mcp/connect/{rid}/deny"))["code"] == "request_expired"
    with platform_session() as db:
        assert db.scalar(select(McpConnection).where(McpConnection.organization_id == org_a.id)) is None


def test_scope_narrows_the_levels_offered(org_a: Org) -> None:
    set_policy(org_a)
    ai = ai_client(org_a)
    api = signed_in(org_a)
    client_id = registered(ai)
    verifier, challenge = pkce()
    rid = request_id(authorize(ai, client_id, challenge, scope="aidv:read"))
    view = data(api.get(f"/mcp/connect/{rid}"))
    assert [lv["key"] for lv in view["levels"]] == ["read"]
    assert view["defaults"]["access"] == ["read"]
    refused = error(allow(api, rid, email_code(org_a), access=("read", "write")))
    assert (refused["code"], refused["message"]) == ("not_allowed", "Claude didn't ask for this access level.")
    code = query_of(data(allow(api, rid, email_code(org_a), access=("read",)))["redirect_to"])["code"]
    assert exchange(ai, client_id, code, verifier).json()["scope"] == "aidv:read"


def test_consent_refusals(org_a: Org) -> None:
    set_policy(org_a, enabled=False)
    ai = ai_client(org_a)
    api = signed_in(org_a)
    client_id = registered(ai)
    rid = request_id(authorize(ai, client_id, pkce()[1]))

    def refusal(api_: Api = api) -> dict[str, Any] | None:
        found = data(api_.get(f"/mcp/connect/{rid}"))["refusal"]
        return dict(found) if found else None

    # AI connectors off.
    off = refusal()
    assert off == {"code": "connectors_off", "message": oauth.CONNECTORS_OFF}
    assert error(allow(api, rid, email_code(org_a)))["code"] == "connectors_off"
    set_policy(org_a)
    assert refusal() is None

    # A member whose role doesn't include Connect AI Clients.
    member = signed_in(org_a, "member")
    assert "mcp.execute" not in data(member.get("/me"))["permissions"]
    assert refusal(member) == {"code": "no_connect_right", "message": oauth.NO_CONNECT_RIGHT}
    assert error(allow(member, rid, email_code(org_a, "member")))["code"] == "no_connect_right"
    grant(org_a, org_a.member.id, "mcp.execute")
    assert refusal(member) is None

    # A loopback client after CLI sign-in was turned off.
    cli = registered(ai, "Claude Code", LOOPBACK)
    cli_rid = request_id(authorize(ai, cli, pkce()[1], LOOPBACK))
    set_policy(org_a, allow_loopback_clients=False)
    assert data(api.get(f"/mcp/connect/{cli_rid}"))["refusal"]["code"] == "loopback_off"
    assert error(allow(api, cli_rid, email_code(org_a)))["code"] == "loopback_off"

    # A host an admin no longer allows.
    set_policy(org_a, allowed_client_hosts=["partner.example"])
    partner = registered(ai, "Partner", PARTNER)
    partner_rid = request_id(authorize(ai, partner, pkce()[1], PARTNER))
    set_policy(org_a, allowed_client_hosts=[])
    assert data(api.get(f"/mcp/connect/{partner_rid}"))["refusal"] == {
        "code": "client_not_allowed",
        "message": oauth.CLIENT_NOT_ALLOWED,
    }

    # Unknown requests.
    assert error(api.get("/mcp/connect/notarealrequest"))["code"] == "request_expired"
    assert error(allow(api, "notarealrequest", "123456"))["code"] == "request_expired"


# --- One account of each AI app (4.10; test 9) -----------------------------------------------------------------------


def test_one_account_of_each_ai_app(org_a: Org) -> None:
    set_policy(org_a)
    ai = ai_client(org_a)
    api = signed_in(org_a)
    claude_one = registered(ai, "Claude", CLAUDE)
    first = connect(org_a, ai, api, claude_one)

    # A second Claude client (another Claude account) is refused: "already in use".
    claude_two = registered(ai, "Claude", CLAUDE_COM)
    rid = request_id(authorize(ai, claude_two, pkce()[1], CLAUDE_COM))
    message = (
        "Your account is already in use with another Claude account. Disconnect it in Settings, AI connectors (MCP), "
        "Personal keys and clients, then connect again."
    )
    assert data(api.get(f"/mcp/connect/{rid}"))["refusal"] == {"code": "already_in_use", "message": message}
    refused = error(allow(api, rid, email_code(org_a)))
    assert (refused["code"], refused["message"]) == ("already_in_use", message)
    last = activity_rows(org_a)[-1]
    assert (last.summary, last.result, last.connection_id) == (
        "Refused a sign-in: already in use",
        "refused",
        first.connection_id,
    )
    # Claude Code signing in through localhost counts as Claude too.
    cli = registered(ai, "Claude Code", LOOPBACK)
    cli_rid = request_id(authorize(ai, cli, pkce()[1], LOOPBACK))
    assert data(api.get(f"/mcp/connect/{cli_rid}"))["refusal"]["code"] == "already_in_use"

    # The same client signing in again replaces its old connection.
    again = connect(org_a, ai, api, claude_one)
    assert again.connection_id != first.connection_id
    assert row(first.connection_id).ended_reason == "replaced"
    assert connection(org_a, first.access) is None and connection(org_a, again.access) is not None
    assert "Replaced Claude with a new sign-in" in [a.summary for a in activity_rows(org_a)]

    # Other apps are other families; personal keys never count; another member has their own Claude.
    with platform_session() as db:
        db.add(
            McpConnection(
                organization_id=org_a.id,
                user_id=org_a.admin.id,
                kind="personal_key",
                name="Claude Code on my laptop",
                client_family=None,
                key_prefix="aidv_pat_abcd",
                key_hash=secrets.fingerprint(secrets.new_secret(secrets.PAT_PREFIX)),
                expires_at=datetime.now(UTC) + timedelta(days=30),
            )
        )
        db.commit()
    connect(org_a, ai, api, registered(ai, "ChatGPT", CHATGPT), redirect=CHATGPT)
    connect(org_a, ai, api, registered(ai, "Tool one", LOOPBACK), redirect=LOOPBACK)
    connect(org_a, ai, api, registered(ai, "Tool two", LOOPBACK), redirect=LOOPBACK)
    grant(org_a, org_a.member.id, "mcp.execute", "mcp.scopes.allow_write", "mcp.toolsets.use_charts")
    connect(org_a, ai, signed_in(org_a, "member"), claude_two, redirect=CLAUDE_COM, who="member")


# --- Admin-made OAuth clients (4.11, 6.5) ----------------------------------------------------------------------------


def test_admin_oauth_clients(org_a: Org) -> None:
    set_policy(org_a)
    admin = signed_in(org_a)
    member = signed_in(org_a, "member")
    assert error(member.get("/mcp/oauth-clients"))["code"] == "forbidden"
    assert error(member.post("/mcp/oauth-clients", json={"name": "X"}))["code"] == "forbidden"

    invalid = admin.post(
        "/mcp/oauth-clients", json={"name": " ", "redirect_uris": [], "token_endpoint_auth_method": "x"}
    )
    assert invalid.status_code == 422
    assert error(invalid)["details"]["fields"] == {
        "name": "Give the client a name.",
        "redirect_uris": "Enter at least one redirect URI.",
        "token_endpoint_auth_method": "Choose how the client sends its secret.",
    }
    not_https = admin.post("/mcp/oauth-clients", json={"name": "G", "redirect_uris": ["http://partner.example/cb"]})
    assert error(not_https)["details"]["fields"] == {
        "redirect_uris": "http://partner.example/cb isn't an https address."
    }

    created = admin.post(
        "/mcp/oauth-clients", json={"name": "Gemini Enterprise", "redirect_uris": [PARTNER, "", "http://localhost/cb"]}
    )
    assert created.status_code == 201, created.text
    client = data(created)
    assert client["client_id"].startswith("aidv_oc_") and len(client["client_id"]) == 32
    assert secrets.looks_like(client["client_secret"], "aidv_ocs_")
    assert client["redirect_uris"] == [PARTNER, "http://localhost/cb"]
    assert client["token_endpoint_auth_method"] == "client_secret_basic" and client["last_used_at"] is None
    listed = data(admin.get("/mcp/oauth-clients"))
    assert [c["client_id"] for c in listed] == [client["client_id"]] and "client_secret" not in listed[0]

    # Members sign in through it like any app (its redirect URI needs no host list); the token step needs the secret.
    ai = ai_client(org_a)
    basic = (client["client_id"], client["client_secret"])
    verifier, challenge = pkce("g")
    rid = request_id(authorize(ai, client["client_id"], challenge, PARTNER))
    view = data(admin.get(f"/mcp/connect/{rid}"))
    assert view["client"]["name"] == "Gemini Enterprise" and view["refusal"] is None
    code = query_of(data(allow(admin, rid, email_code(org_a)))["redirect_to"])["code"]
    assert oauth_error(exchange(ai, client["client_id"], code, verifier, PARTNER), 401) == "invalid_client"
    wrong = exchange(ai, client["client_id"], code, verifier, PARTNER, auth=(client["client_id"], "aidv_ocs_wrong"))
    assert oauth_error(wrong, 401) == "invalid_client"
    assert wrong.headers["www-authenticate"].startswith("Basic")
    in_body = exchange(ai, client["client_id"], code, verifier, PARTNER, client_secret=client["client_secret"])
    assert oauth_error(in_body, 401) == "invalid_client"  # it said Basic, so the body doesn't count
    tokens = exchange(ai, client["client_id"], code, verifier, PARTNER, auth=basic)
    assert tokens.status_code == 200, tokens.text
    signed = connection(org_a, tokens.json()["access_token"])
    assert signed is not None and signed.client_family == "other"
    assert data(admin.get("/mcp/oauth-clients"))[0]["last_used_at"] is not None

    # Rotate: the old secret stops at once.
    rotated = data(admin.post(f"/mcp/oauth-clients/{client['id']}/rotate"))["client_secret"]
    assert rotated != client["client_secret"]
    assert oauth_error(refresh(ai, client["client_id"], tokens.json()["refresh_token"], auth=basic), 401) == (
        "invalid_client"
    )
    renewed = refresh(ai, client["client_id"], tokens.json()["refresh_token"], auth=(client["client_id"], rotated))
    assert renewed.status_code == 200

    # Delete: its connections end, and it can't sign anyone in any more.
    deleted = data(admin.delete(f"/mcp/oauth-clients/{client['id']}"))
    assert deleted == {"deleted": True, "ended_connections": 1}
    assert row(signed.id).ended_reason == "client_deleted"
    assert data(admin.get("/mcp/oauth-clients")) == []
    assert error(admin.delete(f"/mcp/oauth-clients/{client['id']}"))["code"] == "not_found"
    assert authorize(ai, client["client_id"], challenge, PARTNER).status_code == 400

    # A self-registered client isn't managed here.
    registered_id = registered(ai)
    with platform_session() as db:
        own = db.scalar(select(McpOAuthClient.id).where(McpOAuthClient.client_id == registered_id))
    assert error(admin.post(f"/mcp/oauth-clients/{own}/rotate"))["code"] == "not_found"

    summaries = [a.summary for a in activity_rows(org_a)]
    for summary in ("Created an OAuth client", "Rotated an OAuth client secret", "Deleted an OAuth client"):
        assert summary in summaries
    actions = audit_actions(org_a)
    for action in ("mcp.oauth_client.create", "mcp.oauth_client.rotate", "mcp.oauth_client.delete"):
        assert action in actions
    with platform_session() as db:
        stored = db.scalar(select(McpOAuthClient).where(McpOAuthClient.client_id == client["client_id"]))
        assert stored is not None and stored.deleted_at is not None
        assert stored.secret_hash == secrets.fingerprint(rotated)


def test_a_client_secret_post_client(org_a: Org) -> None:
    set_policy(org_a)
    admin = signed_in(org_a)
    client = data(
        admin.post(
            "/mcp/oauth-clients",
            json={"name": "Agent", "redirect_uris": [PARTNER], "token_endpoint_auth_method": "client_secret_post"},
        )
    )
    ai = ai_client(org_a)
    verifier, challenge = pkce("p")
    code = query_of(
        data(allow(admin, request_id(authorize(ai, client["client_id"], challenge, PARTNER)), email_code(org_a)))[
            "redirect_to"
        ]
    )["code"]
    basic = exchange(
        ai, client["client_id"], code, verifier, PARTNER, auth=(client["client_id"], client["client_secret"])
    )
    assert oauth_error(basic, 401) == "invalid_client"
    good = exchange(ai, client["client_id"], code, verifier, PARTNER, client_secret=client["client_secret"])
    assert good.status_code == 200, good.text


# --- Another workspace (test 10, OAuth parts) ------------------------------------------------------------------------


def test_another_workspaces_host_token_client_and_request_are_refused(org_a: Org, org_b: Org) -> None:
    set_policy(org_a)
    set_policy(org_b)
    ai_a, ai_b = ai_client(org_a), ai_client(org_b)
    admin_a, admin_b = signed_in(org_a), signed_in(org_b)
    client_id = registered(ai_a)
    signed = connect(org_a, ai_a, admin_a, client_id)

    # A's client isn't known on B's host.
    _, challenge = pkce()
    assert authorize(ai_b, client_id, challenge).status_code == 400
    assert oauth_error(refresh(ai_b, client_id, signed.refresh), 401) == "invalid_client"
    # A's tokens don't work on B, even with a client B knows.
    b_client = registered(ai_b)
    assert oauth_error(refresh(ai_b, b_client, signed.refresh)) == "invalid_grant"
    assert connection(org_b, signed.access) is None
    assert connection(org_a, signed.access) is not None
    ai_b.post("/oauth/revoke", data={"token": signed.refresh})
    assert row(signed.connection_id).ended_at is None

    # A's sign-in request can't be used on B.
    rid = request_id(authorize(ai_a, client_id, challenge))
    assert oauth.pending_client_name(org_b.id, rid) is None
    assert error(admin_b.get(f"/mcp/connect/{rid}"))["code"] == "request_expired"
    assert error(allow(admin_b, rid, email_code(org_b)))["code"] == "request_expired"
    assert error(admin_b.post(f"/mcp/connect/{rid}/deny"))["code"] == "request_expired"
    assert data(admin_a.get(f"/mcp/connect/{rid}"))["refusal"] is None

    # An admin of B can't see or change A's OAuth clients.
    made = data(admin_a.post("/mcp/oauth-clients", json={"name": "Gemini Enterprise", "redirect_uris": [PARTNER]}))
    assert data(admin_b.get("/mcp/oauth-clients")) == []
    assert error(admin_b.post(f"/mcp/oauth-clients/{made['id']}/rotate"))["code"] == "not_found"
    assert error(admin_b.delete(f"/mcp/oauth-clients/{made['id']}"))["code"] == "not_found"
    assert len(data(admin_a.get("/mcp/oauth-clients"))) == 1


# --- Cleanup ---------------------------------------------------------------------------------------------------------


def test_cleanup_removes_old_tokens_codes_and_unused_registrations(org_a: Org) -> None:
    clock.freeze(datetime.now(UTC))
    set_policy(org_a, refresh_token_days=1)
    ai = ai_client(org_a)
    signed = connect(org_a, ai, signed_in(org_a), registered(ai))
    unused = registered(ai, "Never used")
    _, challenge = pkce()
    rid = request_id(authorize(ai, signed.client_id, challenge))
    query_of(data(allow(signed_in(org_a), rid, email_code(org_a)))["redirect_to"])  # an unused, live code

    with platform_session() as db:
        assert oauth.cleanup(db) == {"tokens": 0, "codes": 1, "clients": 0}  # the first sign-in's used code

    clock.advance(timedelta(days=31))
    with platform_session() as db:
        done = oauth.cleanup(db)
    # The sign-in's two tokens ran out a day after it; the second code expired; the unused client is gone.
    assert done == {"tokens": 2, "codes": 1, "clients": 1}
    with platform_session() as db:
        names = set(db.scalars(select(McpOAuthClient.client_id).where(McpOAuthClient.organization_id == org_a.id)))
    assert unused not in names and signed.client_id in names
