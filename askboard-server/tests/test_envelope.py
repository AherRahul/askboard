"""Reply envelopes and request ids (plan 7.3 item 2)."""

from __future__ import annotations

import re

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.errors import install_error_handlers
from app.core.middleware import RequestContextMiddleware
from tests.conftest import Api, error

HEX32 = re.compile(r"^[0-9a-f]{32}$")


def test_every_error_has_the_four_fields_and_the_request_id_header(root: Api) -> None:
    response = root.post("/auth/refresh")
    assert response.status_code == 401
    body = error(response)
    assert set(body) == {"code", "message", "details", "request_id"}
    assert body == {
        "code": "invalid_refresh_token",
        "message": "Missing refresh token",
        "details": {},
        "request_id": body["request_id"],
    }
    assert HEX32.match(body["request_id"])
    assert response.headers["x-request-id"] == body["request_id"]


def test_success_replies_carry_a_request_id_too(root: Api) -> None:
    response = root.get("/auth/signup/status")
    assert response.json() == {
        "success": True,
        "data": {"open": True, "message": None, "support_email": None, "support_url": None},
    }
    assert HEX32.match(response.headers["x-request-id"])


def test_framework_validation_errors_become_400_with_fields(root: Api) -> None:
    response = root.post("/auth/login", json={"email": "a@b.co", "password": "x", "remember": "not-a-bool"})
    assert response.status_code == 400
    body = error(response)
    assert body["code"] == "validation_error"
    assert body["message"] == "Check the highlighted fields."
    assert "remember" in body["details"]["fields"]


def test_bad_json_is_a_validation_error(root: Api) -> None:
    response = root.post("/auth/login", content=b"{nope", headers={"Content-Type": "application/json"})
    assert response.status_code == 400
    assert error(response)["code"] == "validation_error"


def test_unknown_path_is_404_not_found(root: Api) -> None:
    response = root.get("/nothing-here")
    assert response.status_code == 404
    assert error(response)["code"] == "not_found"


def test_unhandled_exceptions_become_500_internal_error() -> None:
    mini = FastAPI()
    install_error_handlers(mini)
    mini.add_middleware(RequestContextMiddleware)

    @mini.get("/boom")
    def boom() -> None:
        raise RuntimeError("kaboom")

    response = TestClient(mini, raise_server_exceptions=False).get("/boom")
    assert response.status_code == 500
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "internal_error"
    assert "quote the request ID" in body["error"]["message"]
    assert body["error"]["request_id"] == response.headers["x-request-id"]
    assert "kaboom" not in response.text


def test_openapi_is_published_with_stable_operation_ids(root: Api) -> None:
    spec = root.client.get("/api/v2/openapi.json").json()
    operation_ids = {op["operationId"] for path in spec["paths"].values() for op in path.values()}
    assert {"auth_login", "auth_refresh", "workspace_stats", "members_list"} <= operation_ids
