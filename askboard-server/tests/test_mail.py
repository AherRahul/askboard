"""The platform SMTP connection (app/core/mail.py): the DV_SMTP_* settings pick plain, STARTTLS or SSL.

The SMTP classes are fakes that write down each step; nothing leaves the machine.
"""

from __future__ import annotations

import smtplib
from typing import Any

import pytest

from app.config import get_settings
from app.core import mail


class FakeClient:
    """Stands in for smtplib.SMTP and smtplib.SMTP_SSL."""

    def __init__(self, kind: str, steps: list[str], host: str, port: int, refuse_login: bool) -> None:
        steps.append(f"{kind} {host}:{port}")
        self.steps, self.refuse_login = steps, refuse_login

    def starttls(self, context: Any = None) -> None:
        self.steps.append("starttls")

    def login(self, user: str, password: str) -> None:
        if self.refuse_login:
            raise smtplib.SMTPAuthenticationError(535, b"Authentication failed")
        self.steps.append(f"login {user}")

    def close(self) -> None:
        self.steps.append("close")


@pytest.fixture
def steps(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    seen: list[str] = []

    def refused() -> bool:  # the password "wrong" makes the server refuse the login
        return get_settings().smtp_password == "wrong"

    def plain(host: str, port: int, timeout: float = 0) -> FakeClient:
        return FakeClient("plain", seen, host, port, refused())

    def tls(host: str, port: int, timeout: float = 0, context: Any = None) -> FakeClient:
        return FakeClient("ssl", seen, host, port, refused())

    monkeypatch.setattr(mail.smtplib, "SMTP", plain)
    monkeypatch.setattr(mail.smtplib, "SMTP_SSL", tls)
    return seen


def configure(monkeypatch: pytest.MonkeyPatch, **values: Any) -> None:
    settings = get_settings()
    defaults = {"smtp_host": "mailpit", "smtp_port": 1025, "smtp_username": None, "smtp_password": None,
                "smtp_starttls": False, "smtp_ssl": False}  # fmt: skip
    for key, value in {**defaults, **values}.items():
        monkeypatch.setattr(settings, key, value)


def test_mailpit_needs_no_tls_and_no_login(monkeypatch: pytest.MonkeyPatch, steps: list[str]) -> None:
    configure(monkeypatch)
    mail.open_smtp()
    assert steps == ["plain mailpit:1025"]


def test_starttls_upgrades_then_signs_in(monkeypatch: pytest.MonkeyPatch, steps: list[str]) -> None:
    configure(monkeypatch, smtp_host="smtp.example.test", smtp_port=587, smtp_username="me@example.test",
              smtp_password="app-password", smtp_starttls=True)  # fmt: skip
    mail.open_smtp()
    assert steps == ["plain smtp.example.test:587", "starttls", "login me@example.test"]


def test_ssl_is_tls_from_the_start_and_skips_starttls(monkeypatch: pytest.MonkeyPatch, steps: list[str]) -> None:
    configure(monkeypatch, smtp_host="smtp.example.test", smtp_port=465, smtp_username="me@example.test",
              smtp_password="app-password", smtp_ssl=True, smtp_starttls=True)  # fmt: skip
    mail.open_smtp()
    assert steps == ["ssl smtp.example.test:465", "login me@example.test"]


def test_a_refused_login_closes_the_connection(monkeypatch: pytest.MonkeyPatch, steps: list[str]) -> None:
    configure(monkeypatch, smtp_host="smtp.example.test", smtp_port=587, smtp_username="me@example.test",
              smtp_password="wrong", smtp_starttls=True)  # fmt: skip
    with pytest.raises(smtplib.SMTPAuthenticationError):
        mail.open_smtp()
    assert steps == ["plain smtp.example.test:587", "starttls", "close"]
