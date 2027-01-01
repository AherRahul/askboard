"""The app connector form rules (plan 13 sections 3.13 and 4.10), run by `parse_form` after the generic checks:
the link must be the right kind of link, a service-account key must be a key, the header row a row number, and
TallyPrime's "Vouchers from" a date. Also the ids read out of the links."""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any

from app.connections.config import ConnConfig

SHEET_LINK = re.compile(r"/spreadsheets/d/([A-Za-z0-9_-]{10,})")
FORM_LINK = re.compile(r"/forms/d/(?!e/)([A-Za-z0-9_-]{10,})")
RESPONDER_LINK = re.compile(r"/forms/d/e/")
TALLY_LINK = re.compile(r"^https?://(?:www\.)?tally\.so/(?:r|forms)/([A-Za-z0-9]+)")
MICROSOFT_HOSTS = re.compile(r"^https://([a-z0-9-]+\.)*(sharepoint\.com|onedrive\.live\.com|1drv\.ms)(/|$)", re.I)

NOT_A_SHEET = "Paste a Google Sheets link: it has /spreadsheets/d/ in it."
NOT_A_FORM = "Paste a Google Forms link: it has /forms/d/ in it."
RESPONDER = "Use the link of the form's editor page, not the link people use to respond."
NOT_EXCEL = "Paste a OneDrive or SharePoint link (in Excel: Share, then Copy link)."
NOT_TALLY = "Paste a tally.so form link, like https://tally.so/r/abc123."
NOT_A_KEY = "Use a service account key: JSON with client_email and private_key."
ROW_NUMBER = "Enter a row number from 1 to 1,000."
DATE_FORMAT = "Enter a date as dd-mm-yyyy."
SIGN_IN = "Sign in to continue."


def sheet_id(link: str) -> str | None:
    found = SHEET_LINK.search(link or "")
    return found.group(1) if found else None


def form_id(link: str) -> str | None:
    found = FORM_LINK.search(link or "")
    return found.group(1) if found else None


def tally_form_id(link: str) -> str | None:
    found = TALLY_LINK.search((link or "").strip())
    return found.group(1) if found else None


def service_account_key(text: Any) -> dict[str, Any] | None:
    """The parsed key, or None when it isn't a service-account key with client_email and private_key."""
    if not isinstance(text, str):
        return None
    try:
        key = json.loads(text)
    except ValueError:
        return None
    if not isinstance(key, dict) or not key.get("client_email") or not key.get("private_key"):
        return None
    return key


def vouchers_from(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    return datetime.strptime(value.strip(), "%d-%m-%Y")


def check_form(cfg: ConnConfig, fields: dict[str, str]) -> None:
    db_type, options = cfg.db_type, cfg.options
    if db_type == "mongodb":  # the connection string, database name and sample size have rules of their own
        from app.connectors import mongodb

        mongodb.check_form(cfg, fields)
        return
    link = str(options.get("link") or "")
    if link:
        if db_type == "google_sheets" and not sheet_id(link):
            fields["link"] = NOT_A_SHEET
        elif db_type == "google_forms" and RESPONDER_LINK.search(link):
            fields["link"] = RESPONDER
        elif db_type == "google_forms" and not form_id(link):
            fields["link"] = NOT_A_FORM
        elif db_type == "excel_online" and not MICROSOFT_HOSTS.match(link.strip()):
            fields["link"] = NOT_EXCEL
        elif db_type == "tally_forms" and not tally_form_id(link):
            fields["link"] = NOT_TALLY
    if "service_account_json" in cfg.secrets and service_account_key(cfg.secrets["service_account_json"]) is None:
        fields["service_account_json"] = NOT_A_KEY
    if "header_row" in options:
        number = options["header_row"]
        if not (float(number).is_integer() and 1 <= number <= 1000):
            fields["header_row"] = ROW_NUMBER
        else:
            options["header_row"] = int(number)
    grant = options.get("oauth_grant_id")
    if grant is not None and not str(grant).isdigit():
        fields["oauth_grant_id"] = SIGN_IN
    if db_type == "tallyprime" and options.get("vouchers_from"):
        try:
            vouchers_from(options["vouchers_from"])
        except ValueError:
            fields["vouchers_from"] = DATE_FORMAT
