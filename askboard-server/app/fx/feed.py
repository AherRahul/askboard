"""The optional daily rate feed: the European Central Bank's reference rates, in its XML format.

Off unless the server sets `DV_FX_FEED_URL` (settings.fx_feed_url), and then only for workspaces that switch it on.
The ECB quotes everything against the euro ("1 EUR = 1.0412 USD"); `quote_against` turns those into the workspace's
base. A day's feed rate never replaces a rate a person typed or imported for the same day.

Tests never reach the network: they replace `fetch` with a stub.
"""

from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from datetime import date
from decimal import Decimal
from typing import Any
from urllib.parse import urlparse

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core import audit, clock
from app.core.envelope import ApiError
from app.data import currencies
from app.db import new_session, platform_session
from app.fx import rates
from app.models import ExchangeRate, WorkspacePreferences

log = logging.getLogger(__name__)

MAX_BYTES = 2 * 1024 * 1024
FEED_BASE = "EUR"
UNAVAILABLE = "This server has no rate feed set up."
NO_BASE_RATE = "The feed has no {code} rate, so it can't quote rates against {code}. Change the base to use it."

Quotes = dict[date, dict[str, Decimal]]  # day -> code -> "1 EUR = rate code"


def available() -> bool:
    return bool(get_settings().fx_feed_url.strip())


def source_name() -> str:
    host = urlparse(get_settings().fx_feed_url).hostname or ""
    return "European Central Bank" if host.endswith("ecb.europa.eu") or not host else host


def info(prefs: WorkspacePreferences) -> dict[str, Any]:
    """The Settings page's feed card."""
    return {
        "available": available(),
        "enabled": bool(prefs.fx_feed_enabled) and available(),
        "source": source_name(),
        "last_run_at": prefs.fx_feed_last_run_at,
        "last_error": prefs.fx_feed_last_error,
    }


def fetch() -> bytes:
    """The feed's XML (at most 2 MB). Replaced by a stub in tests."""
    with (
        httpx.Client(timeout=20, follow_redirects=True) as client,
        client.stream("GET", get_settings().fx_feed_url) as response,
    ):
        response.raise_for_status()
        body = b""
        for chunk in response.iter_bytes():
            body += chunk
            if len(body) > MAX_BYTES:
                raise ValueError("The rate feed sent more than 2 MB.")
        return body


def parse(xml: bytes) -> Quotes:
    """ECB XML: <Cube time="YYYY-MM-DD"><Cube currency="USD" rate="1.0412"/>...</Cube>, namespaces ignored."""
    root = ET.fromstring(xml)  # noqa: S314 - the server's own configured feed, size-capped above
    out: Quotes = {}
    for node in root.iter():
        if not node.tag.endswith("Cube") or "time" not in node.attrib:
            continue
        try:
            day = date.fromisoformat(node.attrib["time"])
        except ValueError:
            continue
        found: dict[str, Decimal] = {}
        for child in node:
            code = child.attrib.get("currency", "").upper()
            rate = rates.parse_rate(child.attrib.get("rate"))
            if currencies.known(code) and rate is not None:
                found[code] = rate
        if found:
            out[day] = found
    return out


def quote_against(quotes: Quotes, base: str) -> Quotes:
    """The same days with every rate quoted against `base` (the euro gets a row when it isn't the base)."""
    if base == FEED_BASE:
        return quotes
    out: Quotes = {}
    for day, row in quotes.items():
        pivot = row.get(base)
        if pivot is None:
            continue
        moved = {code: value / pivot for code, value in row.items() if code != base}
        moved[FEED_BASE] = Decimal(1) / pivot
        out[day] = {code: Decimal(f"{value:.10f}") for code, value in moved.items()}
    return out


def apply(db: Session, organization_id: int, quotes: Quotes, *, nightly_run: bool = False) -> dict[str, Any]:
    """Store one workspace's feed rates. Days a person already gave a rate for keep theirs. The nightly run is
    written to the audit trail as the system; Run now as the person who pressed it."""
    prefs = rates.preferences(db, organization_id)
    base = prefs.fx_base or prefs.currency or "USD"
    if base != FEED_BASE and not any(base in row for row in quotes.values()):
        raise ApiError(409, "feed_no_base", NO_BASE_RATE.format(code=base))
    quoted = quote_against(quotes, base)
    existing = {(r.currency, r.effective_on): r for r in db.scalars(select(ExchangeRate))}
    added = updated = 0
    for day, row in sorted(quoted.items()):
        for code, value in row.items():
            if code == base:
                continue
            found = existing.get((code, day))
            if found is None:
                db.add(ExchangeRate(organization_id=organization_id, currency=code, rate=value, effective_on=day,
                                    source="feed"))  # fmt: skip
                added += 1
            elif found.source == "feed" and found.rate != value:
                found.rate = value
                updated += 1
    if prefs.fx_base is None:
        prefs.fx_base = base
    prefs.fx_feed_last_run_at = clock.now()
    prefs.fx_feed_last_error = None
    if added or updated:
        audit.write(
            db, organization_id=organization_id, action="import", entity_type="exchange_rates",
            entity_id=organization_id, after={"source": "feed", "added": added, "updated": updated},
            actor={"actor_type": "system"} if nightly_run else None,
        )  # fmt: skip
    db.commit()
    rates.forget_book(db, organization_id)
    newest = max(quoted) if quoted else None
    return {"added": added, "updated": updated, "as_of": newest.isoformat() if newest else None}


def run_now(db: Session, organization_id: int) -> dict[str, Any]:
    """POST /fx/feed/run: fetch and store for this workspace."""
    if not available():
        raise ApiError(409, "feed_unavailable", UNAVAILABLE)
    prefs = rates.preferences(db, organization_id)
    try:
        quotes = parse(fetch())
    except (httpx.HTTPError, ET.ParseError, ValueError) as exc:
        prefs.fx_feed_last_run_at = clock.now()
        prefs.fx_feed_last_error = f"The feed couldn't be read: {str(exc)[:200]}"
        db.commit()
        raise ApiError(502, "feed_failed", prefs.fx_feed_last_error) from exc
    return apply(db, organization_id, quotes)


def nightly() -> int:
    """The beat's daily run: one fetch, stored in every workspace that switched the feed on."""
    if not available():
        return 0
    with platform_session() as db:
        ids = list(db.scalars(select(WorkspacePreferences.organization_id).where(WorkspacePreferences.fx_feed_enabled)))
    if not ids:
        return 0
    try:
        quotes = parse(fetch())
    except (httpx.HTTPError, ET.ParseError, ValueError) as exc:
        message = f"The feed couldn't be read: {str(exc)[:200]}"
        with platform_session() as db:
            for row in db.scalars(select(WorkspacePreferences).where(WorkspacePreferences.organization_id.in_(ids))):
                row.fx_feed_last_run_at, row.fx_feed_last_error = clock.now(), message
            db.commit()
        log.warning("fx feed: %s", message)
        return 0
    done = 0
    for organization_id in ids:
        db = new_session()
        db.info["organization_id"] = organization_id
        try:
            apply(db, organization_id, quotes, nightly_run=True)
            done += 1
        except ApiError as refusal:
            db.rollback()
            prefs = rates.preferences(db, organization_id)
            prefs.fx_feed_last_run_at, prefs.fx_feed_last_error = clock.now(), refusal.message
            db.commit()
        finally:
            db.close()
    return done
