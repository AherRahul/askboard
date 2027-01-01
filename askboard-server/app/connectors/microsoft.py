"""Microsoft Excel in OneDrive or SharePoint (plan 13 section 4.12), read-only, with httpx.

Sign-in: "Your organization's own app" (the client-credentials grant at Microsoft Entra's token endpoint, scope
`https://graph.microsoft.com/.default`, the app needing the application permission Files.Read.All), the person's own
Microsoft sign-in (oauth.py), or "An open link" (the share link's download, no sign-in).

The share link is resolved with Microsoft Graph `GET /shares/{u!base64url(link)}/driveItem`, the workbook downloaded
from `/driveItem/content` and read with openpyxl's computed values: one table per sheet.

The endpoints and reply shapes follow Microsoft's public Graph references; check them against the current
documentation before relying on them (plan 13 section 9).
"""

from __future__ import annotations

import base64
import io
from typing import Any

import httpx

from app.connections.config import ConnConfig
from app.connectors.common import (
    HTTP_TIMEOUT,
    MAX_DOWNLOAD,
    SyncFailed,
    Table,
    frame_from_rows,
    http_failure,
    parse_names,
    pick,
    table_name,
    unique_names,
    unreachable,
)

GRAPH = "https://graph.microsoft.com/v1.0"
LOGIN = "https://login.microsoftonline.com"
GRAPH_SCOPE = "https://graph.microsoft.com/.default"

GONE = "The workbook wasn't found: it was moved or deleted, or it isn't shared with this account."
REFUSED = "Microsoft refused access: check the app's Files.Read.All permission, or sign in again."
APP_REFUSED = "Microsoft refused the app's sign-in. Check the tenant ID, client ID and client secret."
NOT_XLSX = "The link doesn't open an .xlsx workbook."
TOO_LARGE = "The workbook is larger than 200 MB."
NOT_OPEN = "The workbook isn't open to anyone with the link. Share it that way, or use an app or a sign-in."


def share_id(link: str) -> str:
    """Graph's id for a sharing URL: "u!" + the URL in unpadded base64url."""
    return "u!" + base64.urlsafe_b64encode(link.strip().encode()).rstrip(b"=").decode()


def client_credentials_token(tenant: str, client_id: str, client_secret: str) -> str:
    body = {
        "grant_type": "client_credentials",
        "client_id": client_id,
        "client_secret": client_secret,
        "scope": GRAPH_SCOPE,
    }
    try:
        response = httpx.post(f"{LOGIN}/{tenant}/oauth2/v2.0/token", data=body, timeout=HTTP_TIMEOUT)
    except httpx.HTTPError as exc:
        raise unreachable("Microsoft") from exc
    token = response.json().get("access_token") if response.status_code == 200 else None
    if not token:
        raise SyncFailed(APP_REFUSED)
    return str(token)


def _download(url: str, headers: dict[str, str]) -> bytes:
    try:
        with httpx.stream("GET", url, headers=headers, timeout=HTTP_TIMEOUT, follow_redirects=True) as response:
            if response.status_code != 200:
                response.read()
                raise http_failure("Microsoft", response, GONE, REFUSED)
            body = bytearray()
            for chunk in response.iter_bytes():
                body += chunk
                if len(body) > MAX_DOWNLOAD:
                    raise SyncFailed(TOO_LARGE)
            return bytes(body)
    except httpx.HTTPError as exc:
        raise unreachable("Microsoft") from exc


def workbook_bytes(link: str, token: str | None) -> bytes:
    if token is None:  # An open link: the share link's own download
        url = link.strip() + ("&" if "?" in link else "?") + "download=1"
        content = _download(url, {})
        if not content.startswith(b"PK\x03\x04"):
            raise SyncFailed(NOT_OPEN)
        return content
    headers = {"Authorization": f"Bearer {token}"}
    item_url = f"{GRAPH}/shares/{share_id(link)}/driveItem"
    try:
        response = httpx.get(item_url, headers=headers, timeout=HTTP_TIMEOUT)
    except httpx.HTTPError as exc:
        raise unreachable("Microsoft") from exc
    if response.status_code != 200:
        raise http_failure("Microsoft", response, GONE, REFUSED)
    item: dict[str, Any] = response.json()
    if not str(item.get("name", "")).lower().endswith((".xlsx", ".xlsm")):
        raise SyncFailed(NOT_XLSX)
    if int(item.get("size") or 0) > MAX_DOWNLOAD:
        raise SyncFailed(TOO_LARGE)
    return _download(f"{item_url}/content", headers)


def read_workbook(cfg: ConnConfig, token: str | None, *, sample: bool = False) -> list[Table]:
    """One table per sheet (the chosen ones, or all), computed values; `sample`: the test checks the sheets only."""
    import openpyxl

    content = workbook_bytes(str(cfg.options.get("link") or ""), token)
    try:
        book = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:  # openpyxl raises many kinds for a broken file
        raise SyncFailed(NOT_XLSX) from exc
    try:
        chosen = pick(list(book.sheetnames), parse_names(cfg.options.get("tabs")), "sheet")
        header_row = int(cfg.options.get("header_row") or 1)
        names = unique_names([table_name(s) for s in chosen])
        tables: list[Table] = []
        for sheet, name in zip(chosen, names, strict=True):
            rows: list[list[Any]] = []
            for row in book[sheet].iter_rows(values_only=True):
                rows.append(list(row))
                if sample and len(rows) >= header_row + 5:
                    break
            tables.append(Table(name, frame_from_rows(rows, header_row), sheet))
        return tables
    finally:
        book.close()
