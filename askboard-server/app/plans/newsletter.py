"""The product-updates list on the website (plan 12 sections 4.14 and 6.6).

Double opt-in: a sign-up stores the address as `pending` and sends one email with a confirm link; the link confirms.
Every email carries an unsubscribe link. The list is only collected; no mailing is built.

- The reply to a sign-up is the same whatever the address's state (`pending`), so the form can't be used to find
  out who is on the list.
- Rate limits: 5 sign-ups per IP address per hour (the `newsletter` bucket, 429 `rate_limited`), and at most one
  confirmation email per address per 10 minutes (a quicker repeat is accepted and sends nothing).
- Tokens are stored as SHA-256 hashes. The confirm token is random and replaced with each new email, and it is good
  for 7 days. The unsubscribe token is derived from the address with the server secret, so the link in an
  older email keeps working.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from datetime import timedelta
from html import escape

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core import clock, ratelimit
from app.core.envelope import ApiError, validation_error
from app.core.mail import Mail, send_mail
from app.core.security import random_token
from app.core.validation import BAD_EMAIL, EMAIL_RE
from app.models import NewsletterSubscriber
from app.services.emails import _html

BUCKET = "newsletter"
ratelimit.BUCKETS.setdefault(BUCKET, (5, 3600))  # sign-ups per IP address per hour (4.14)
RESEND_AFTER = timedelta(minutes=10)  # one confirmation email per address per 10 minutes (4.14)
CONFIRM_FOR = timedelta(days=7)  # how long a confirm link works
SOURCE_RE = re.compile(r"^[a-z0-9_-]{1,40}$")
DEFAULT_SOURCE = "resources"

INVALID_TOKEN = "This link isn't valid any more. Sign up again from the website."  # noqa: S105 - a message
TOO_MANY = "Too many sign-ups from your network. Try again in an hour."


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _ip_hash(ip: str | None) -> str | None:
    """The address a sign-up came from, kept only as a keyed hash."""
    if not ip:
        return None
    return hmac.new(get_settings().secret_key.encode(), f"newsletter-ip:{ip}".encode(), hashlib.sha256).hexdigest()


def unsubscribe_token(email: str) -> str:
    """The same token for an address every time, so every email's unsubscribe link keeps working."""
    digest = hmac.new(get_settings().secret_key.encode(), f"newsletter-unsubscribe:{email.lower()}".encode(),
                      hashlib.sha256).hexdigest()  # fmt: skip
    return digest[:48]


def _links(confirm: str, unsubscribe: str) -> tuple[str, str]:
    site = get_settings().site_url()
    return f"{site}/newsletter/confirm#token={confirm}", f"{site}/newsletter/unsubscribe#token={unsubscribe}"


def confirmation_mail(to: str, confirm: str, unsubscribe: str) -> Mail:
    """Our own words."""
    brand = get_settings().brand_name
    confirm_url, unsubscribe_url = _links(confirm, unsubscribe)
    lines = [
        f"Someone, we hope you, asked to get product updates from {brand} at this address.",
        "Confirm with the button below. Until you do, we won't send you anything else. The link works for 7 days.",
    ]
    paragraphs = [escape(line) for line in lines]
    paragraphs.append(f'Changed your mind? <a href="{escape(unsubscribe_url)}">Unsubscribe</a>.')
    return Mail(
        to=to,
        subject=f"Confirm your {brand} updates",
        text="\n\n".join([*lines, f"Confirm: {confirm_url}", f"Changed your mind? Unsubscribe: {unsubscribe_url}"]),
        html=_html("Confirm your email", paragraphs, button=("Confirm subscription", confirm_url)),
        meta={"kind": "newsletter_confirm"},
    )


def subscribe(db: Session, email: str | None, source: str | None, ip: str | None) -> None:
    """Add the address as pending and send the confirmation email (see the module notes for when none is sent).
    Commits."""
    ratelimit.hit(BUCKET, f"ip:{ip or '-'}", TOO_MANY)
    address = (email or "").strip().lower()
    if not address or len(address) > 254 or not EMAIL_RE.match(address):
        raise validation_error({"email": BAD_EMAIL})
    origin = (source or "").strip().lower()
    origin = origin if SOURCE_RE.match(origin) else DEFAULT_SOURCE
    now = clock.now()
    row = db.scalar(select(NewsletterSubscriber).where(NewsletterSubscriber.email == address))
    if row is not None and row.status == "confirmed":
        return  # on the list already: nothing to send, the same reply
    if row is not None and row.confirmation_sent_at and now - row.confirmation_sent_at < RESEND_AFTER:
        return  # one confirmation email per address per 10 minutes
    confirm, unsubscribe = random_token(), unsubscribe_token(address)
    if row is None:
        row = NewsletterSubscriber(email=address, unsubscribe_token_hash=_hash(unsubscribe))
        db.add(row)
    row.status = "pending"
    row.confirm_token_hash = _hash(confirm)
    row.unsubscribe_token_hash = _hash(unsubscribe)
    row.source = origin
    row.ip_hash = _ip_hash(ip)
    row.confirmation_sent_at = now
    row.unsubscribed_at = None
    db.commit()
    send_mail(confirmation_mail(address, confirm, unsubscribe))


def _by(db: Session, column: str, token: str | None) -> NewsletterSubscriber | None:
    """The subscriber whose `column` (a token hash) matches the token."""
    value = (token or "").strip()
    if not value or len(value) > 200:
        return None
    return db.scalar(select(NewsletterSubscriber).where(getattr(NewsletterSubscriber, column) == _hash(value)))


def confirm(db: Session, token: str | None) -> None:
    """The link in the confirmation email; clicking it again is fine. 400 `invalid_token` otherwise. Commits."""
    row = _by(db, "confirm_token_hash", token)
    if row is None or row.status == "unsubscribed":
        raise ApiError(400, "invalid_token", INVALID_TOKEN)
    if row.status == "confirmed":
        return
    if row.confirmation_sent_at is None or clock.now() - row.confirmation_sent_at > CONFIRM_FOR:
        raise ApiError(400, "invalid_token", INVALID_TOKEN)
    row.status = "confirmed"
    row.confirmed_at = clock.now()
    db.commit()


def unsubscribe(db: Session, token: str | None) -> None:
    """The link in every email; works any number of times. 400 `invalid_token` for a token we never made. Commits."""
    row = _by(db, "unsubscribe_token_hash", token)
    if row is None:
        raise ApiError(400, "invalid_token", INVALID_TOKEN)
    if row.status != "unsubscribed":
        row.status = "unsubscribed"
        row.unsubscribed_at = clock.now()
        db.commit()
