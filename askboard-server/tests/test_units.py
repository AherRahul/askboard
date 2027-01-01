"""Small pieces: slugs, passwords, encryption, hosts, tokens, organization scoping."""

from __future__ import annotations

import base64

import pytest
from cryptography.exceptions import InvalidTag
from sqlalchemy import select

from app.config import get_settings
from app.core.crypto import KeyRing, KeyRingError
from app.core.hosts import origin_allowed, parse_host
from app.core.passwords import RULE_MESSAGE, hash_password, password_problem, verify_password
from app.core.security import make_access_token, read_access_token
from app.core.slug import is_reserved, slugify
from app.db import OrgScopeMissing, new_session
from app.models import Membership, User


@pytest.mark.parametrize(
    ("name", "slug"),
    [
        ("acme marketing 2", "acme-marketing-2"),
        ("  Acme  Marketing  ", "acme-marketing"),
        ("Bluebird & Sons, Ltd.", "bluebird-sons-ltd"),
        ("--hello--", "hello"),
        ("Café Ünïcode", "caf-n-code"),
        ("!!!", ""),
        ("x" * 80, "x" * 63),
        ("a" * 62 + " b", "a" * 62),  # cut at 63 never leaves a trailing hyphen
    ],
)
def test_slugify(name: str, slug: str) -> None:
    assert slugify(name) == slug


def test_reserved_slugs() -> None:
    assert is_reserved("app") and is_reserved("admin") and not is_reserved("acme")


@pytest.mark.parametrize(
    ("password", "ok"),
    [
        ("short1A!", False),
        ("alllowercaseletters", False),
        ("lowercase12345", False),  # two kinds
        ("Lowercase12345", True),  # three kinds
        ("lowercase-1234", True),
        ("UPPER-lower-xx", True),
    ],
)
def test_password_rule(password: str, ok: bool) -> None:
    assert (password_problem(password) is None) is ok
    if not ok:
        assert password_problem(password) == RULE_MESSAGE


def test_workspace_minimum_can_only_raise_the_bar() -> None:
    assert password_problem("Lowercase12345", min_length=16) is not None
    assert password_problem("Lowercase12345", min_length=8) is None


def test_password_hashing() -> None:
    hashed = hash_password("Lowercase12345")
    assert hashed.startswith("$argon2id$")
    assert verify_password(hashed, "Lowercase12345")
    assert not verify_password(hashed, "Lowercase12346")
    assert not verify_password(None, "anything")


def test_keyring_encrypt_decrypt_and_rotation() -> None:
    k1 = base64.b64encode(b"\x01" * 32).decode()
    k2 = base64.b64encode(b"\x02" * 32).decode()
    old = KeyRing(f"1:{k1}")
    blob, version = old.encrypt("smtp-password", aad="workspace_settings:1:smtp")
    assert version == 1 and b"smtp-password" not in blob
    both = KeyRing(f"1:{k1},2:{k2}")
    assert both.current_version == 2
    assert both.decrypt(blob, 1, aad="workspace_settings:1:smtp") == "smtp-password"
    new_blob, new_version = both.encrypt("smtp-password", aad="workspace_settings:1:smtp")
    assert new_version == 2
    # Bound to its row: the same ciphertext under another row's label fails.
    with pytest.raises(InvalidTag):
        both.decrypt(new_blob, 2, aad="workspace_settings:2:smtp")
    with pytest.raises(KeyRingError):
        old.decrypt(new_blob, 2)
    with pytest.raises(KeyRingError):
        KeyRing("1:" + base64.b64encode(b"short").decode())


def test_hosts() -> None:
    s = get_settings()
    assert parse_host("app.localhost:5173", s).kind == "root"
    ws = parse_host("Acme-Marketing-2.localhost:5173", s)
    assert (ws.kind, ws.slug, ws.hostname) == ("workspace", "acme-marketing-2", "acme-marketing-2.localhost")
    assert parse_host("localhost:8000", s).kind == "other"
    assert parse_host("a.b.localhost", s).kind == "other"
    assert origin_allowed("http://app.localhost:5173", s)
    assert origin_allowed("http://acme.localhost:5173", s)
    assert not origin_allowed("https://evil.example", s)
    assert not origin_allowed(None, s)


def test_access_token_signature_and_expiry() -> None:
    token = make_access_token("abc", 2_000, "secret")
    assert read_access_token(token, "secret", 1_999) == "abc"
    assert read_access_token(token, "secret", 2_000) is None
    assert read_access_token(token, "other", 1_999) is None
    assert read_access_token(token.replace("abc", "abd"), "secret", 1_999) is None


def test_org_scope_fails_closed() -> None:
    db = new_session()
    try:
        with pytest.raises(OrgScopeMissing):
            db.scalars(select(Membership)).all()
        db.scalars(select(User)).all()  # not org-owned: fine
        db.scalars(select(Membership).execution_options(skip_org_scope=True)).all()  # explicit escape hatch
    finally:
        db.close()
