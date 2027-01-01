"""The emails of members and invitations (plan 07 sections 4.6 and 3.4), in the
same plain branded layout as phase 00's emails."""

from __future__ import annotations

from html import escape

from app.config import get_settings
from app.core.mail import Mail
from app.services.emails import _html


def invitation(to: str, workspace: str, inviter: str, role: str, url: str) -> Mail:
    brand = get_settings().brand_name
    lines = [
        f"{inviter} invited you to the {workspace} workspace on {brand}, as {role}.",
        "Use this link to join. It works once and expires in 7 days.",
    ]
    return Mail(
        to=to,
        subject=f"{inviter} invited you to {workspace} on {brand}",
        text="\n\n".join([*lines, url]),
        html=_html(f"Join {workspace}", [escape(line) for line in lines], button=("Join workspace", url)),
        meta={"kind": "invitation", "url": url},
    )


def added_to_workspace(to: str, first_name: str, workspace: str, sign_in_url: str, new_account: bool) -> Mail:
    """Create user's notice (4.6). Never carries the temporary password: the admin passes that on."""
    brand = get_settings().brand_name
    how = (
        "An admin will give you a temporary password; change it after you first sign in."
        if new_account
        else "Sign in with your own password."
    )
    lines = [f"Hi {first_name},", f"You've been added to the {workspace} workspace on {brand}.", how]
    return Mail(
        to=to,
        subject=f"You've been added to {workspace}",
        text="\n\n".join([*lines, sign_in_url]),
        html=_html(
            f"You've been added to {workspace}", [escape(line) for line in lines], button=("Sign in", sign_in_url)
        ),
        meta={"kind": "added_to_workspace", "url": sign_in_url},
    )
