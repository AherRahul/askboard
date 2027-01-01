"""Plain, branded email templates (plan 7.1 step 11). Every email names our own product, the configured
brand.
"""

from __future__ import annotations

from html import escape

from app.config import get_settings
from app.core.mail import Mail

COBALT = "#003edd"
INK = "#0a1633"
MUTED = "#56627c"


def _html(title: str, paragraphs: list[str], button: tuple[str, str] | None = None, code: str | None = None) -> str:
    brand = escape(get_settings().brand_name)
    body = "".join(f'<p style="margin:0 0 14px;color:{INK};line-height:1.55">{p}</p>' for p in paragraphs)
    if code:
        body += (
            f'<p style="margin:18px 0;font:700 28px/1 ui-monospace,Menlo,Consolas,monospace;letter-spacing:6px;'
            f'color:{INK}">{escape(code)}</p>'
        )
    if button:
        label, url = button
        body += (
            f'<p style="margin:22px 0"><a href="{escape(url)}" style="background:{COBALT};color:#fff;'
            f'padding:11px 20px;border-radius:8px;text-decoration:none;font-weight:600">{escape(label)}</a></p>'
            f'<p style="margin:0 0 14px;color:{MUTED};font-size:13px">Or paste this link into your browser:<br>'
            f"{escape(url)}</p>"
        )
    return (
        '<!doctype html><html><body style="margin:0;background:#f3f6fb;font-family:Inter,Segoe UI,Arial,sans-serif">'
        '<div style="max-width:520px;margin:32px auto;background:#fff;border:1px solid #dde3ee;border-radius:12px;'
        'padding:28px 32px">'
        f'<p style="margin:0 0 22px;font-weight:800;color:{COBALT};font-size:15px">{brand}</p>'
        f'<h1 style="margin:0 0 16px;font-size:20px;color:{INK}">{escape(title)}</h1>{body}'
        f'<p style="margin:24px 0 0;color:{MUTED};font-size:12px">If you didn\'t ask for this, you can ignore this '
        "email.</p></div></body></html>"
    )


def signup_code(to: str, first_name: str, code: str, minutes: int) -> Mail:
    brand = get_settings().brand_name
    lines = [f"Hi {first_name},", f"Use this code to confirm your email for {brand}. It expires in {minutes} minutes."]
    return Mail(
        to=to,
        subject=f"Your {brand} code: {code}",
        text="\n\n".join([*lines, code]),
        html=_html("Confirm your email", [escape(line) for line in lines], code=code),
        meta={"kind": "signup_code", "code": code},
    )


def magic_link(to: str, first_name: str, url: str, workspace: str | None) -> Mail:
    brand = get_settings().brand_name
    where = f"the {workspace} workspace" if workspace else brand
    lines = [f"Hi {first_name},", f"Use this link to sign in to {where}. It works once and expires in 15 minutes."]
    return Mail(
        to=to,
        subject=f"Your sign-in link for {brand}",
        text="\n\n".join([*lines, url]),
        html=_html("Sign in", [escape(line) for line in lines], button=("Sign in", url)),
        meta={"kind": "magic_link", "url": url},
    )


def password_reset(to: str, first_name: str, url: str) -> Mail:
    brand = get_settings().brand_name
    lines = [
        f"Hi {first_name},",
        f"Someone asked to reset the password for your {brand} account. "
        "Use this link to choose a new one. It works once and expires in 60 minutes.",
    ]
    return Mail(
        to=to,
        subject=f"Reset your {brand} password",
        text="\n\n".join([*lines, url]),
        html=_html("Reset your password", [escape(line) for line in lines], button=("Choose a new password", url)),
        meta={"kind": "password_reset", "url": url},
    )


def find_workspaces(to: str, first_name: str, workspaces: list[tuple[str, str]]) -> Mail:
    brand = get_settings().brand_name
    intro = [f"Hi {first_name},", f"These are the {brand} workspaces your email belongs to:"]
    text_list = "\n".join(f"- {name}: {url}" for name, url in workspaces)
    html_list = "".join(
        f'<a href="{escape(url)}" style="color:{COBALT};font-weight:600">{escape(name)}</a><br>'
        f'<span style="color:{MUTED};font-size:13px">{escape(url)}</span><br><br>'
        for name, url in workspaces
    )
    return Mail(
        to=to,
        subject=f"Your {brand} workspaces",
        text="\n\n".join([*intro, text_list]),
        html=_html("Your workspaces", [*(escape(line) for line in intro), html_list]),
        meta={"kind": "find_workspaces", "urls": " ".join(url for _, url in workspaces)},
    )


def confirm_ai_code(to: str, first_name: str, code: str, action: str, workspace: str, minutes: int) -> Mail:
    """Phase 09 "Confirm it's you": `action` is 'create the personal API key "Laptop"' or 'connect Claude'."""
    brand = get_settings().brand_name
    lines = [
        f"Hi {first_name},",
        f"Use this code to {action} in {workspace}. It expires in {minutes} minutes.",
        "If this wasn't you, change your password.",
    ]
    return Mail(
        to=to,
        subject=f"Your {brand} code: {code}",
        text="\n\n".join([*lines[:2], code, lines[2]]),
        html=_html("Confirm it's you", [escape(line) for line in lines], code=code),
        meta={"kind": "confirm_ai_code", "code": code},
    )
