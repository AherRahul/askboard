"""One door to the five app connectors (plan 13 section 4.12): the credentials each type signs in with, a full read
for a sync, and "Test connection" (what each type checks is in the plan's table). MongoDB's copy comes through here
too (connectors/mongodb.py)."""

from __future__ import annotations

import time
from datetime import date
from pathlib import Path

from sqlalchemy.orm import Session

from app.connections.config import ConnConfig
from app.connections.tester import Outcome, StepResult
from app.connectors import forms as links
from app.connectors import google, microsoft, oauth, tallyprime, tallyso
from app.connectors.common import SyncFailed, Table, last_financial_year_start, parse_names
from app.core import clock
from app.db import new_session


def _ms(start: float) -> int:
    return int((time.perf_counter() - start) * 1000)


def bearer(db: Session | None, cfg: ConnConfig) -> str | None:
    """The access token a read uses: None for an open link (and for tally.so, which takes its key itself)."""
    auth = cfg.options.get("auth")
    if cfg.db_type in ("google_sheets", "google_forms"):
        if auth == "open_link":
            return None
        if auth == "oauth":
            return _grant_token(db, cfg, "google")
        key = links.service_account_key(cfg.secrets.get("service_account_json"))
        if key is None:
            raise SyncFailed(links.NOT_A_KEY)
        scope = google.SHEETS_SCOPE if cfg.db_type == "google_sheets" else google.FORMS_SCOPE
        return google.service_account_token(key, scope)
    if cfg.db_type == "excel_online":
        if auth == "open_link":
            return None
        if auth == "oauth":
            return _grant_token(db, cfg, "microsoft")
        return microsoft.client_credentials_token(
            str(cfg.options.get("tenant_id") or ""),
            str(cfg.options.get("client_id") or ""),
            str(cfg.secrets.get("client_secret") or ""),
        )
    return None


def _grant_token(db: Session | None, cfg: ConnConfig, provider: str) -> str:
    if db is not None:
        return oauth.access_token(db, cfg.options.get("oauth_grant_id"), provider)
    with _session(cfg) as own:
        return oauth.access_token(own, cfg.options.get("oauth_grant_id"), provider)


def _session(cfg: ConnConfig) -> Session:
    db = new_session()
    db.info["organization_id"] = cfg.organization_id
    return db


def tally_dates(cfg: ConnConfig, today: date) -> date:
    chosen = links.vouchers_from(cfg.options.get("vouchers_from"))
    return chosen.date() if chosen else last_financial_year_start(today)


def tally_address(cfg: ConnConfig) -> tuple[str, int]:
    return str(cfg.host or ""), int(cfg.port or tallyprime.DEFAULT_PORT)


def read(db: Session | None, cfg: ConnConfig, upload: Path | None = None) -> list[Table]:
    """Everything the copy holds, read from the source (or, for the Tally program, from its upload)."""
    if cfg.db_type == "mongodb":
        from app.connectors import mongodb  # pymongo loads only where MongoDB is used

        return mongodb.read(cfg)
    if cfg.db_type == "google_sheets":
        return google.read_sheets(cfg, bearer(db, cfg))
    if cfg.db_type == "google_forms":
        token = bearer(db, cfg)
        assert token is not None
        return google.read_form(cfg, token)
    if cfg.db_type == "excel_online":
        return microsoft.read_workbook(cfg, bearer(db, cfg))
    if cfg.db_type == "tally_forms":
        return tallyso.read(cfg)
    if cfg.db_type == "tallyprime":
        if upload is not None:
            return tallyprime.tables_from_replies(tallyprime.read_upload(upload))
        if cfg.options.get("reach") != "direct":
            raise SyncFailed(tallyprime.WAITING)
        host, port = tally_address(cfg)
        today = clock.now().date()
        tallyprime.check_company(host, port, cfg.options.get("company"))
        replies = tallyprime.fetch_direct(host, port, cfg.options.get("company"), tally_dates(cfg, today), today)
        return tallyprime.tables_from_replies(replies)
    raise SyncFailed("This connection type isn't an app connector.")


# --- Test connection ----------------------------------------------------------------------------------------------


def _counted(n: int, one: str, many: str | None = None) -> str:
    return f"{n:,} {one if n == 1 else (many or one + 's')}"


def _tally_program_message(cfg: ConnConfig) -> str:
    """Before the first upload the test passes with "Waiting for the Tally program."; afterwards the last time."""
    if cfg.connection_id is None:
        return tallyprime.WAITING
    from app.connectors.agent import last_seen

    with _session(cfg) as db:
        seen = last_seen(db, cfg.connection_id)
    if seen is None:
        return tallyprime.WAITING
    minutes = max(0, int((clock.now() - seen).total_seconds() // 60))
    ago = "just now" if minutes < 1 else f"{_counted(minutes, 'minute')} ago"
    return f"The Tally program last sent data {ago}."


def _check(cfg: ConnConfig) -> str:
    if cfg.db_type == "google_sheets":
        tables = google.read_sheets(cfg, bearer(None, cfg), sample=True)
        first = tables[0]
        wanted = parse_names(cfg.options.get("tabs"))
        return (
            f"Opened the spreadsheet and read {_counted(len(first.frame), 'row')} from the tab "
            f'"{first.source or first.name}".' + (f" {_counted(len(wanted), 'tab')} chosen." if wanted else "")
        )
    if cfg.db_type == "google_forms":
        token = bearer(None, cfg)
        assert token is not None
        table = google.read_form(cfg, token, sample=True)[0]
        fixed = {"response_id", "submitted_at", "respondent_email"}
        questions = sum(1 for column in table.frame.columns if column not in fixed)
        return f"Opened the form: {_counted(questions, 'question')}, and its answers can be read."
    if cfg.db_type == "excel_online":
        tables = microsoft.read_workbook(cfg, bearer(None, cfg), sample=True)
        return f"Opened the workbook: {_counted(len(tables), 'sheet')} to copy."
    if cfg.db_type == "tally_forms":
        return f'The API key works and the form "{tallyso.check(cfg)}" can be read.'
    if cfg.db_type == "tallyprime":
        if cfg.options.get("reach") != "direct":
            return _tally_program_message(cfg)
        host, port = tally_address(cfg)
        names = tallyprime.check_company(host, port, cfg.options.get("company"))
        return f"Tally answered with {_counted(len(names), 'company', 'companies')} open."
    raise SyncFailed("This connection type isn't an app connector.")


def test(cfg: ConnConfig) -> Outcome:
    if cfg.db_type == "mongodb":  # a database server: its test has the server steps (address, sign in, open)
        from app.connectors import mongodb

        return mongodb.test(cfg)
    start = time.perf_counter()
    try:
        message = _check(cfg)
    except SyncFailed as failed:
        return Outcome(
            False, failed.message, _ms(start), failed_step="source", steps=[StepResult("source", False, _ms(start))]
        )
    return Outcome(True, message, _ms(start), steps=[StepResult("source", True, _ms(start))])
