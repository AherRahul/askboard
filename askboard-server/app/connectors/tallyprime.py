"""TallyPrime (plan 13 sections 3.15 and 4.12): the XML requests, the parser and the six tables.

TallyPrime answers XML "Export Collection" requests on its port (9000 by default). Two ways in:

- **The program** (recommended): a small program on the Tally computer (tally_program/askboard_tally.py, zipped with
  its config by agent.py) posts the requests below to `localhost:9000` and sends the raw XML replies, gzip-compressed
  JSON lines `{"request": "ledgers", "xml": "<ENVELOPE>..."}`, to `POST /connectors/tally/ingest`. The server parses
  them here, so the program stays a few lines of standard-library Python and the parser lives in one place.
- **A private-network address**: the server posts the same requests to Host:Port itself, only when the instance
  allows private addresses (the private network guard of plan 01 4.5).

Tables: `ledgers`, `ledger_groups`, `stock_items`, `vouchers`, `voucher_entries`, `voucher_items`. The request and
reply shapes follow TallyPrime's XML interface; check them against Tally's current documentation (plan 13 section 9).
"""

from __future__ import annotations

import gzip
import json
import re
import xml.etree.ElementTree as ET
from datetime import date
from typing import Any
from xml.sax.saxutils import escape

import httpx

from app.connections.guard import AddressRefused, resolve
from app.connectors.common import SyncFailed, Table, frame_from_records

DEFAULT_PORT = 9000
REQUEST_TIMEOUT = httpx.Timeout(120.0, connect=10.0)
MAX_UNPACKED = 1024 * 1024 * 1024  # an upload may unpack to at most 1 GB
TO_DATE = "{TO_DATE}"  # the program puts the day it runs here (yyyymmdd)

# name -> (Tally object type, fields fetched)
COLLECTIONS: dict[str, tuple[str, str]] = {
    "ledgers": ("Ledger", "NAME, PARENT, OPENINGBALANCE, CLOSINGBALANCE, GUID"),
    "ledger_groups": ("Group", "NAME, PARENT, GUID"),
    "stock_items": (
        "StockItem",
        "NAME, PARENT, BASEUNITS, OPENINGBALANCE, OPENINGVALUE, CLOSINGBALANCE, CLOSINGVALUE, GUID",
    ),
    "vouchers": (
        "Voucher",
        "DATE, VOUCHERTYPENAME, VOUCHERNUMBER, PARTYLEDGERNAME, NARRATION, GUID, ALLLEDGERENTRIES.LIST, "
        "ALLINVENTORYENTRIES.LIST",
    ),
}  # fmt: skip
REQUESTS = tuple(COLLECTIONS)

NO_ANSWER = (
    "Tally didn't answer on {where}. Check that TallyPrime is open and lets other programs connect on that port."
)
NO_COMPANY = 'Tally has no company called "{name}".'
WAITING = "Waiting for the Tally program."
BAD_UPLOAD = "The Tally program sent something that couldn't be read."


def request_xml(name: str, company: str | None, from_date: date | None, to_date: str) -> str:
    """One Export Collection request. `to_date` is yyyymmdd, or TO_DATE for the program to fill in."""
    if name == "companies":
        kind, fetch = "Company", "NAME"
    else:
        kind, fetch = COLLECTIONS[name]
    statics = "<SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>"
    if company:
        statics += f"<SVCURRENTCOMPANY>{escape(company)}</SVCURRENTCOMPANY>"
    if name == "vouchers" and from_date is not None:
        statics += f"<SVFROMDATE>{from_date:%Y%m%d}</SVFROMDATE><SVTODATE>{to_date}</SVTODATE>"
    collection_id = f"DV{name.title().replace('_', '')}"
    return (
        "<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Collection</TYPE>"
        f"<ID>{collection_id}</ID></HEADER><BODY><DESC><STATICVARIABLES>{statics}</STATICVARIABLES>"
        f'<TDL><TDLMESSAGE><COLLECTION NAME="{collection_id}" ISMODIFY="No"><TYPE>{kind}</TYPE>'
        f"<FETCH>{fetch}</FETCH></COLLECTION></TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>"
    )


# --- Parsing --------------------------------------------------------------------------------------------------------

_BAD_REFS = re.compile(r"&#(?:x0*[0-8bcef]|x0*1[0-9a-f]|0*[0-8]|0*1[1-9]|0*2[0-9]|0*3[01]);", re.I)
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _parse(text: str) -> ET.Element:
    """Tally's XML, without the control characters it sometimes writes; DTDs and entities are refused."""
    if re.search(r"<!(DOCTYPE|ENTITY)", text, re.I):
        raise SyncFailed(BAD_UPLOAD)
    cleaned = _CONTROL.sub("", _BAD_REFS.sub("", text))
    try:
        return ET.fromstring(cleaned)  # noqa: S314 - no DTD or entity can be present (checked above)
    except ET.ParseError as exc:
        raise SyncFailed(BAD_UPLOAD) from exc


def _text(node: ET.Element | None, tag: str) -> str | None:
    if node is None:
        return None
    child = node.find(tag)
    value = child.text.strip() if child is not None and child.text else ""
    return value or None


def _number(value: str | None) -> float | None:
    """ "1,000.00", "-250.50 Dr" or " 5 Nos" -> the number; None when there's none."""
    if not value:
        return None
    found = re.search(r"-?\d[\d,]*(\.\d+)?", value)
    return float(found.group(0).replace(",", "")) if found else None


def _unit(value: str | None) -> str | None:
    if not value:
        return None
    found = re.search(r"[A-Za-z][\w.]*\s*$", value.split("/")[-1])
    return found.group(0).strip() if found else None


def _date(value: str | None) -> str | None:
    """Tally's yyyymmdd as an ISO date, which the copy's type inference turns into a date column."""
    if value and re.fullmatch(r"\d{8}", value):
        return date(int(value[:4]), int(value[4:6]), int(value[6:])).isoformat()
    return None


def _objects(root: ET.Element, tag: str) -> list[ET.Element]:
    return list(root.iter(tag))


def _name(node: ET.Element) -> str | None:
    return node.get("NAME") or _text(node, "NAME")


def parse_masters(name: str, text: str) -> list[dict[str, Any]]:
    root = _parse(text)
    if name == "ledgers":
        return [
            {
                "name": _name(n),
                "parent": _text(n, "PARENT"),
                "opening_balance": _number(_text(n, "OPENINGBALANCE")),
                "closing_balance": _number(_text(n, "CLOSINGBALANCE")),
                "guid": _text(n, "GUID"),
            }
            for n in _objects(root, "LEDGER")
        ]
    if name == "ledger_groups":
        return [
            {"name": _name(n), "parent": _text(n, "PARENT"), "guid": _text(n, "GUID")} for n in _objects(root, "GROUP")
        ]
    return [
        {
            "name": _name(n),
            "parent": _text(n, "PARENT"),
            "base_units": _text(n, "BASEUNITS"),
            "opening_quantity": _number(_text(n, "OPENINGBALANCE")),
            "opening_value": _number(_text(n, "OPENINGVALUE")),
            "closing_quantity": _number(_text(n, "CLOSINGBALANCE")),
            "closing_value": _number(_text(n, "CLOSINGVALUE")),
            "guid": _text(n, "GUID"),
        }
        for n in _objects(root, "STOCKITEM")
    ]


def parse_vouchers(text: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Vouchers, their ledger entries and their inventory items (joined on `voucher_guid`)."""
    vouchers: list[dict[str, Any]] = []
    entries: list[dict[str, Any]] = []
    items: list[dict[str, Any]] = []
    for v in _objects(_parse(text), "VOUCHER"):
        guid = _text(v, "GUID")
        vouchers.append(
            {
                "guid": guid,
                "date": _date(_text(v, "DATE")),
                "voucher_type": _text(v, "VOUCHERTYPENAME") or v.get("VCHTYPE"),
                "voucher_number": _text(v, "VOUCHERNUMBER"),
                "party_ledger": _text(v, "PARTYLEDGERNAME"),
                "narration": _text(v, "NARRATION"),
            }
        )
        for entry in v.findall("ALLLEDGERENTRIES.LIST") + v.findall("LEDGERENTRIES.LIST"):
            entries.append(
                {"voucher_guid": guid, "ledger": _text(entry, "LEDGERNAME"), "amount": _number(_text(entry, "AMOUNT"))}
            )
        for item in v.findall("ALLINVENTORYENTRIES.LIST") + v.findall("INVENTORYENTRIES.LIST"):
            quantity = _text(item, "ACTUALQTY") or _text(item, "BILLEDQTY")
            items.append(
                {
                    "voucher_guid": guid,
                    "stock_item": _text(item, "STOCKITEMNAME"),
                    "quantity": _number(quantity),
                    "unit": _unit(quantity),
                    "rate": _number(_text(item, "RATE")),
                    "amount": _number(_text(item, "AMOUNT")),
                }
            )
    return vouchers, entries, items


COLUMNS: dict[str, list[str]] = {
    "ledgers": ["name", "parent", "opening_balance", "closing_balance", "guid"],
    "ledger_groups": ["name", "parent", "guid"],
    "stock_items": [
        "name", "parent", "base_units", "opening_quantity", "opening_value", "closing_quantity", "closing_value",
        "guid",
    ],
    "vouchers": ["guid", "date", "voucher_type", "voucher_number", "party_ledger", "narration"],
    "voucher_entries": ["voucher_guid", "ledger", "amount"],
    "voucher_items": ["voucher_guid", "stock_item", "quantity", "unit", "rate", "amount"],
}  # fmt: skip


def tables_from_replies(replies: dict[str, str]) -> list[Table]:
    """The six tables from Tally's XML replies, keyed by request name."""
    missing = [name for name in REQUESTS if name not in replies]
    if missing:
        raise SyncFailed(BAD_UPLOAD)
    rows: dict[str, list[dict[str, Any]]] = {name: parse_masters(name, replies[name]) for name in REQUESTS[:3]}
    rows["vouchers"], rows["voucher_entries"], rows["voucher_items"] = parse_vouchers(replies["vouchers"])
    return [Table(name, frame_from_records(rows[name], COLUMNS[name]), None) for name in COLUMNS]


def read_upload(path: Any) -> dict[str, str]:
    """The program's upload: gzip-compressed JSON lines `{"request", "xml"}` (at most 1 GB unpacked)."""
    replies: dict[str, str] = {}
    size = 0
    try:
        with gzip.open(path, "rt", encoding="utf-8") as lines:
            for line in lines:
                size += len(line)
                if size > MAX_UNPACKED:
                    raise SyncFailed("The Tally program's upload is too large.")
                if not line.strip():
                    continue
                record = json.loads(line)
                if (
                    isinstance(record, dict)
                    and record.get("request") in REQUESTS
                    and isinstance(record.get("xml"), str)
                ):
                    replies[record["request"]] = record["xml"]
    except (OSError, EOFError, ValueError) as exc:
        raise SyncFailed(BAD_UPLOAD) from exc
    return replies


# --- A private-network address ----------------------------------------------------------------------------------


def _post(host: str, port: int, body: str) -> str:
    where = f"{host}:{port}"
    try:
        address = resolve(host, port).address
    except AddressRefused as refused:
        raise SyncFailed(refused.message) from refused
    target = f"[{address}]" if ":" in address else address
    try:
        response = httpx.post(
            f"http://{target}:{port}",
            content=body.encode("utf-8"),
            headers={"Content-Type": "text/xml; charset=utf-8"},
            timeout=REQUEST_TIMEOUT,
        )
    except httpx.HTTPError as exc:
        raise SyncFailed(NO_ANSWER.format(where=where)) from exc
    if response.status_code != 200:
        raise SyncFailed(NO_ANSWER.format(where=where))
    return response.text


def companies(host: str, port: int) -> list[str]:
    root = _parse(_post(host, port, request_xml("companies", None, None, "")))
    return [name for n in _objects(root, "COMPANY") if (name := _name(n))]


def check_company(host: str, port: int, company: str | None) -> list[str]:
    """Tally answers, and the company exists when one is named (4.12)."""
    names = companies(host, port)
    if company and company.lower() not in {n.lower() for n in names}:
        raise SyncFailed(NO_COMPANY.format(name=company))
    return names


def fetch_direct(host: str, port: int, company: str | None, from_date: date, today: date) -> dict[str, str]:
    return {name: _post(host, port, request_xml(name, company, from_date, f"{today:%Y%m%d}")) for name in REQUESTS}
