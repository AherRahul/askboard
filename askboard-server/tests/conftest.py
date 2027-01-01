"""Test fixtures (plan 7.3 item 1).

- a fresh test database per run (schema dropped, then every Alembic migration applied);
- tables emptied and Redis flushed after each test; the clock unfrozen; mail kept in memory;
- two organizations, each with an admin and a member;
- `Api` clients that act like one browser on one host (cookies + the CSRF header).
"""

from __future__ import annotations

import base64
import os

# Settings must point at the test database before anything imports the app.
os.environ.update(
    {
        "DV_ENV": "test",
        "DV_DATABASE_URL": os.environ.get(
            "DV_TEST_DATABASE_URL", "postgresql+psycopg://dataviz:dataviz@localhost:5434/dataviz_test"
        ),
        "DV_REDIS_URL": os.environ.get("DV_TEST_REDIS_URL", "redis://localhost:6380/1"),
        "DV_MAIL_BACKEND": "memory",
        "DV_ARGON2_PROFILE": "fast",
        "DV_SECRET_KEY": "test-secret-key-not-for-production",
        "DV_KEYS": "1:" + base64.b64encode(bytes(range(32))).decode(),
        "DV_ROOT_HOST": "app.localhost",
        "DV_WORKSPACE_HOST_SUFFIX": "localhost",
        "DV_PUBLIC_SCHEME": "http",
        "DV_PUBLIC_PORT": "5173",
        # Phase 01: uploads go to a throw-away folder, and the private network guard is on (the default);
        # tests that connect to the local Postgres switch it off for themselves.
        "DV_STORAGE_ROOT": os.environ.get("DV_TEST_STORAGE_ROOT", "/tmp/dataviz-test-storage"),
        "DV_ALLOW_PRIVATE_NETWORKS": "false",
        # Phase 02: query jobs run in a thread of the test process, so a test can poll and stop them.
        "DV_JOBS_RUNNER": "thread",
        "DV_DATASETS_PROFILE": "false",
    }
)

import shutil
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import httpx
import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from alembic import command
from app.config import get_settings
from app.core import clock
from app.core.mail import MemoryMailer, set_mailer
from app.core.passwords import hash_password
from app.core.redis import get_redis
from app.core.slug import slugify
from app.db import Base, get_engine, platform_session
from app.governance import catalogue
from app.main import app
from app.models import Membership, MembershipRole, Role, RolePermission, User
from app.services.accounts import add_member, create_workspace

PASSWORD = "Correct-Horse-9"


@pytest.fixture(scope="session", autouse=True)
def database() -> Iterator[None]:
    with get_engine().begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    command.upgrade(Config("alembic.ini"), "head")
    yield


@pytest.fixture(autouse=True)
def clean() -> Iterator[None]:
    get_redis().flushdb()
    yield
    # platform_status keeps its one row; the permission catalogue (migration 0009) and the plan catalogue (0015) are
    # global seeds.
    kept = {
        "platform_status", "permission_modules", "permission_submodules", "permissions",
        "plans", "plan_limit_defaults", "plan_feature_defaults",
    }  # fmt: skip
    tables = [t.name for t in Base.metadata.sorted_tables if t.name not in kept]
    with get_engine().begin() as conn:
        conn.execute(text(f"TRUNCATE TABLE {', '.join(tables)} RESTART IDENTITY CASCADE"))
        conn.execute(
            text(
                "UPDATE platform_status SET maintenance_enabled = false, maintenance_message = NULL, "
                "maintenance_until = NULL"
            )
        )
    get_redis().flushdb()
    shutil.rmtree(get_settings().storage_root, ignore_errors=True)  # stored files of this test's connections
    clock.reset()


@pytest.fixture(autouse=True)
def mailer() -> Iterator[MemoryMailer]:
    memory = MemoryMailer()
    set_mailer(memory)
    yield memory
    set_mailer(None)


class Api:
    """One browser on one host: keeps its cookies and sends the CSRF token it was given."""

    def __init__(self, host: str) -> None:
        self.host = host
        self.client = TestClient(app, base_url=f"http://{host}", raise_server_exceptions=False)
        self.client.headers["Origin"] = f"http://{host}:5173"
        self.csrf: str | None = None

    def request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        headers = dict(kwargs.pop("headers", {}) or {})
        if self.csrf and "X-CSRF-Token" not in headers:
            headers["X-CSRF-Token"] = self.csrf
        response = self.client.request(method, f"/api/v2{path}", headers=headers, **kwargs)
        data = _data(response)
        if isinstance(data, dict) and isinstance(data.get("csrf_token"), str):
            self.csrf = data["csrf_token"]
        return response

    def get(self, path: str, **kwargs: Any) -> httpx.Response:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, **kwargs: Any) -> httpx.Response:
        return self.request("POST", path, **kwargs)

    def put(self, path: str, **kwargs: Any) -> httpx.Response:
        return self.request("PUT", path, **kwargs)

    def patch(self, path: str, **kwargs: Any) -> httpx.Response:
        return self.request("PATCH", path, **kwargs)

    def delete(self, path: str, **kwargs: Any) -> httpx.Response:
        return self.request("DELETE", path, **kwargs)

    def login(self, email: str, password: str = PASSWORD, **extra: Any) -> httpx.Response:
        return self.post("/auth/login", json={"email": email, "password": password, **extra})

    def cookie(self, name: str) -> str | None:
        return self.client.cookies.get(name)


def _data(response: httpx.Response) -> Any:
    try:
        return response.json().get("data")
    except (ValueError, AttributeError):
        return None


def data(response: httpx.Response) -> Any:
    assert response.json()["success"] is True, response.text
    return response.json()["data"]


def error(response: httpx.Response) -> dict[str, Any]:
    body = response.json()
    assert body["success"] is False, response.text
    return dict(body["error"])


@dataclass
class Person:
    id: int
    email: str
    password: str = PASSWORD


@dataclass
class Org:
    id: int
    name: str
    slug: str
    admin: Person
    member: Person

    @property
    def host(self) -> str:
        return f"{self.slug}.localhost"


def make_org(name: str, admin_email: str, member_email: str) -> Org:
    with platform_session() as db:
        organization, admin = create_workspace(
            db,
            organization_name=name,
            slug=slugify(name),
            email=admin_email,
            password=PASSWORD,
            first_name="Admin",
            last_name=name.split()[0],
            mobile_number="+919876543210",
            email_verified=True,
        )
        member = User(
            email=member_email,
            first_name="Member",
            last_name=name.split()[0],
            password_hash=hash_password(PASSWORD),
            is_email_verified=True,
        )
        db.add(member)
        db.flush()
        add_member(db, organization, member, "member")
        db.commit()
        return Org(
            organization.id, name, organization.slug, Person(admin.id, admin_email), Person(member.id, member_email)
        )


def grant(org: Org, user_id: int, *codes: str, role_name: str = "Analyst") -> int:
    """Give a person a custom role holding these rights (session codes or catalogue keys); returns its id."""
    with platform_session() as db:
        role = Role(organization_id=org.id, name=role_name, description="Made by a test", is_system=False)
        db.add(role)
        db.flush()
        for code in codes:
            found = catalogue.by_code(code)
            assert found is not None, code
            db.add(RolePermission(organization_id=org.id, role_id=role.id, permission_id=found.id))
        membership = db.scalar(
            select(Membership).where(Membership.organization_id == org.id, Membership.user_id == user_id)
        )
        assert membership is not None
        db.add(MembershipRole(organization_id=org.id, membership_id=membership.id, role_id=role.id))
        db.commit()
        return role.id


@pytest.fixture
def org_a() -> Org:
    return make_org("Bluebird Traders", "asha@bluebird.example", "vikram@bluebird.example")


@pytest.fixture
def org_b() -> Org:
    return make_org("Kestrel Labs", "maya@kestrel.example", "dev@kestrel.example")


@pytest.fixture
def root() -> Api:
    return Api("app.localhost")


def browser(org: Org) -> Api:
    return Api(org.host)


def signed_in(org: Org, who: str = "admin") -> Api:
    api = browser(org)
    person: Person = getattr(org, who)
    response = api.login(person.email, person.password)
    assert response.status_code == 200, response.text
    return api
