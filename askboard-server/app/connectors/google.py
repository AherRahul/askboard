"""Google Sheets and Google Forms (plan 13 section 4.12), read-only, with httpx.

Sign-in: a service account (a JWT signed RS256 with the key's private key, exchanged at Google's token endpoint for
an access token; scopes read-only), the person's own Google sign-in (oauth.py), or, for Sheets, "An open link"
(each tab's CSV export, no sign-in).

- Sheets API v4: `spreadsheets.get` for the tab names, then `values:batchGet` with unformatted values.
- Forms API v1: `forms.get` for the questions, `forms.responses.list` paged for the answers; one table `responses`.

The endpoints and reply shapes follow Google's public API references; check them against the current
documentation before relying on them (plan 13 section 9).
"""

from __future__ import annotations

import base64
import csv
import io
import json
import time
from typing import Any
from urllib.parse import quote

import httpx

from app.connections.config import ConnConfig
from app.connectors import forms as links
from app.connectors.common import (
    HTTP_TIMEOUT,
    SyncFailed,
    Table,
    frame_from_records,
    frame_from_rows,
    http_failure,
    parse_names,
    pick,
    table_name,
    unique_names,
    unreachable,
)

TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105 - an address, not a secret
SHEETS_API = "https://sheets.googleapis.com/v4/spreadsheets"
FORMS_API = "https://forms.googleapis.com/v1/forms"
DOCS = "https://docs.google.com"

SHEETS_SCOPE = "https://www.googleapis.com/auth/spreadsheets.readonly"
FORMS_SCOPE = (
    "https://www.googleapis.com/auth/forms.body.readonly https://www.googleapis.com/auth/forms.responses.readonly"
)

SHEET_GONE = "The spreadsheet wasn't found: it was moved or deleted, or it isn't shared with this account."
SHEET_REFUSED = "Google refused access: share the spreadsheet with the service account, or sign in again."
FORM_GONE = "The form wasn't found: it was moved or deleted, or it isn't shared with this account."
FORM_REFUSED = "Google refused access: share the form with the service account as an editor, or sign in again."
NOT_OPEN = "The spreadsheet isn't open to anyone with the link. Share it that way, or use a service account."
KEY_REFUSED = "Google refused the service account key. Check that the key is current."


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def service_account_assertion(key: dict[str, Any], scope: str, now: int | None = None) -> str:
    """The signed JWT a service account trades for an access token (RFC 7523, RS256)."""
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding, rsa

    issued = int(now if now is not None else time.time())
    header = {"alg": "RS256", "typ": "JWT"}
    if key.get("private_key_id"):
        header["kid"] = str(key["private_key_id"])
    claims = {
        "iss": key["client_email"],
        "scope": scope,
        "aud": key.get("token_uri") or TOKEN_URL,
        "iat": issued,
        "exp": issued + 3600,
    }
    signing_input = f"{_b64(json.dumps(header).encode())}.{_b64(json.dumps(claims).encode())}".encode()
    try:
        private_key = serialization.load_pem_private_key(str(key["private_key"]).encode(), password=None)
    except (ValueError, TypeError) as exc:
        raise SyncFailed("The service account key's private_key can't be read.") from exc
    if not isinstance(private_key, rsa.RSAPrivateKey):
        raise SyncFailed("The service account key's private_key can't be read.")
    signature = private_key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    return f"{signing_input.decode()}.{_b64(signature)}"


def service_account_token(key: dict[str, Any], scope: str) -> str:
    """Google's token endpoint: the JWT bearer grant."""
    body = {
        "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
        "assertion": service_account_assertion(key, scope),
    }
    try:
        response = httpx.post(TOKEN_URL, data=body, timeout=HTTP_TIMEOUT)
    except httpx.HTTPError as exc:
        raise unreachable("Google") from exc
    if response.status_code != 200:
        raise SyncFailed(KEY_REFUSED)
    token = response.json().get("access_token")
    if not token:
        raise SyncFailed(KEY_REFUSED)
    return str(token)


def _get(url: str, token: str | None, params: Any = None, *, gone: str, refused: str) -> httpx.Response:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        response = httpx.get(url, params=params, headers=headers, timeout=HTTP_TIMEOUT)
    except httpx.HTTPError as exc:
        raise unreachable("Google") from exc
    if response.status_code != 200:
        raise http_failure("Google", response, gone, refused)
    return response


def _range(title: str, last_row: int | None = None) -> str:
    quoted = "'" + title.replace("'", "''") + "'"
    return f"{quoted}!1:{last_row}" if last_row else quoted


def _header_row(cfg: ConnConfig) -> int:
    return int(cfg.options.get("header_row") or 1)


# --- Sheets ---------------------------------------------------------------------------------------------------------


def _tab_titles(sid: str, token: str) -> list[str]:
    reply = _get(
        f"{SHEETS_API}/{sid}",
        token,
        {"fields": "sheets.properties(title,sheetType)"},
        gone=SHEET_GONE,
        refused=SHEET_REFUSED,
    ).json()
    return [
        s["properties"]["title"]
        for s in reply.get("sheets", [])
        if s.get("properties", {}).get("sheetType", "GRID") == "GRID"
    ]


def _values(sid: str, token: str, ranges: list[str]) -> list[list[list[Any]]]:
    params: list[tuple[str, str]] = [("ranges", r) for r in ranges]
    params += [("valueRenderOption", "UNFORMATTED_VALUE"), ("dateTimeRenderOption", "FORMATTED_STRING")]
    params += [("majorDimension", "ROWS")]
    reply = _get(f"{SHEETS_API}/{sid}/values:batchGet", token, params, gone=SHEET_GONE, refused=SHEET_REFUSED).json()
    return [list(vr.get("values", [])) for vr in reply.get("valueRanges", [])]


def _csv_rows(url: str) -> list[list[Any]]:
    try:
        response = httpx.get(url, timeout=HTTP_TIMEOUT, follow_redirects=True)
    except httpx.HTTPError as exc:
        raise unreachable("Google") from exc
    if response.status_code == 404:
        raise SyncFailed(SHEET_GONE)
    kind = response.headers.get("content-type", "")
    if response.status_code != 200 or "text/csv" not in kind:
        raise SyncFailed(NOT_OPEN)
    return [list(row) for row in csv.reader(io.StringIO(response.text))]


def _open_link_tabs(sid: str, wanted: list[str], header_row: int, limit: int | None) -> list[Table]:
    """No sign-in: the CSV export of each named tab; with Tabs empty, the first tab (its name isn't public)."""
    if not wanted:
        rows = _csv_rows(f"{DOCS}/spreadsheets/d/{sid}/export?format=csv")
        return [Table("sheet1", frame_from_rows(rows[: limit or None], header_row), None)]
    tables: list[Table] = []
    names = unique_names([table_name(t) for t in wanted])
    for title, name in zip(wanted, names, strict=True):
        rows = _csv_rows(f"{DOCS}/spreadsheets/d/{sid}/gviz/tq?tqx=out:csv&sheet={quote(title)}")
        tables.append(Table(name, frame_from_rows(rows[: limit or None], header_row), title))
    return tables


def read_sheets(cfg: ConnConfig, token: str | None, *, sample: bool = False) -> list[Table]:
    """One table per tab (the chosen ones, or all). `sample`: the test reads the first 5 rows of the first tab."""
    sid = links.sheet_id(str(cfg.options.get("link") or ""))
    if not sid:
        raise SyncFailed(links.NOT_A_SHEET)
    header_row = _header_row(cfg)
    wanted = parse_names(cfg.options.get("tabs"))
    if cfg.options.get("auth") == "open_link":
        tabs = wanted[:1] if sample else wanted
        return _open_link_tabs(sid, tabs, header_row, header_row + 5 if sample else None)
    assert token is not None
    chosen = pick(_tab_titles(sid, token), wanted, "tab")
    if not chosen:
        raise SyncFailed("The spreadsheet has no tabs to read.")
    if sample:
        chosen = chosen[:1]
    ranges = [_range(t, header_row + 5 if sample else None) for t in chosen]
    values = _values(sid, token, ranges)
    names = unique_names([table_name(t) for t in chosen])
    return [
        Table(name, frame_from_rows(rows, header_row), title)
        for title, name, rows in zip(chosen, names, values, strict=False)
    ]


# --- Forms ----------------------------------------------------------------------------------------------------------


def _questions(form: dict[str, Any]) -> list[tuple[str, str]]:
    """(question id, column title) in the form's order; a grid's rows are one column each."""
    out: list[tuple[str, str]] = []
    for item in form.get("items", []):
        title = str(item.get("title") or "Question")
        if "questionItem" in item:
            qid = item["questionItem"].get("question", {}).get("questionId")
            if qid:
                out.append((qid, title))
        elif "questionGroupItem" in item:
            for question in item["questionGroupItem"].get("questions", []):
                row = question.get("rowQuestion", {}).get("title", "")
                if question.get("questionId"):
                    out.append((question["questionId"], f"{title} [{row}]" if row else title))
    return out


def _answer_text(answer: dict[str, Any]) -> str | None:
    """Multi-choice answers joined with ", " (4.12); file uploads by file name."""
    values = [str(a.get("value", "")) for a in answer.get("textAnswers", {}).get("answers", [])]
    values += [str(f.get("fileName", "")) for f in answer.get("fileUploadAnswers", {}).get("answers", [])]
    values = [v for v in values if v]
    return ", ".join(values) if values else None


def read_form(cfg: ConnConfig, token: str, *, sample: bool = False) -> list[Table]:
    fid = links.form_id(str(cfg.options.get("link") or ""))
    if not fid:
        raise SyncFailed(links.NOT_A_FORM)
    form = _get(f"{FORMS_API}/{fid}", token, gone=FORM_GONE, refused=FORM_REFUSED).json()
    questions = _questions(form)
    responses: list[dict[str, Any]] = []
    page_token: str | None = None
    while True:
        params = {"pageSize": 1 if sample else 5000}
        if page_token:
            params["pageToken"] = page_token  # type: ignore[assignment]
        reply = _get(f"{FORMS_API}/{fid}/responses", token, params, gone=FORM_GONE, refused=FORM_REFUSED).json()
        responses.extend(reply.get("responses", []))
        page_token = reply.get("nextPageToken")
        if sample or not page_token:
            break
    with_email = any(r.get("respondentEmail") for r in responses)
    columns = ["response_id", "submitted_at", *(["respondent_email"] if with_email else []), *(t for _, t in questions)]
    records: list[dict[str, Any]] = []
    for response in responses:
        record: dict[str, Any] = {
            "response_id": response.get("responseId"),
            "submitted_at": response.get("lastSubmittedTime") or response.get("createTime"),
            "respondent_email": response.get("respondentEmail"),
        }
        answers = response.get("answers", {})
        for qid, title in questions:
            record[title] = _answer_text(answers[qid]) if qid in answers else None
        records.append(record)
    return [Table("responses", frame_from_records(records, columns), None)]
