"""Attachment types and limits (plan 08 section 4.17): sniffed by content, spreadsheets turned into CSV text, text
cut to 12,000 characters, and uploads never sent deleted after 24 hours."""

from __future__ import annotations

import io
from datetime import timedelta

import pytest
from openpyxl import Workbook

from app.ai import attachments
from app.config import get_settings
from app.core import clock
from app.db import platform_session
from app.models import AiAttachment
from tests.conftest import Org, data
from tests.test_ai_stream import ready


@pytest.fixture(autouse=True)
def fake_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "ai_fake_model", True)


def _xlsx() -> bytes:
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = "Targets"
    sheet.append(["region", "target"])
    sheet.append(["North", 100])
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def test_types_come_from_the_content_not_the_name() -> None:
    assert attachments.sniff("photo.csv", b"\x89PNG\r\n\x1a\n....") == "image/png"
    assert attachments.sniff("scan.jpg", b"\xff\xd8\xff\xe0rest") == "image/jpeg"
    assert attachments.sniff("book.bin", _xlsx()) == attachments.XLSX
    assert attachments.sniff("data.json", b'{"a": 1}') == "application/json"
    assert attachments.sniff("data.json", b"\x00\x01binary") is None
    assert attachments.sniff("program.exe", b"MZ\x90\x00") is None
    assert attachments.decode_text("café".encode("latin-1")) == "café"  # not UTF-8: read as Latin-1


def test_spreadsheets_become_csv_text_and_long_text_is_cut(org_a: Org) -> None:
    api, cid = ready(org_a)

    def upload(name: str, content: bytes) -> int:
        response = api.post("/ai/attachments", data={"conversation_id": str(cid)}, files={"file": (name, content)})
        assert response.status_code == 201, response.text
        return int(data(response)["id"])

    sheet_id = upload("targets.xlsx", _xlsx())
    long_id = upload("log.txt", b"line of text\n" * 2000)
    with platform_session() as db:
        sheet = db.get(AiAttachment, sheet_id)
        long_text = db.get(AiAttachment, long_id)
        assert sheet is not None and long_text is not None
        assert sheet.text_excerpt == "Sheet Targets:\nregion,target\nNorth,100\n"
        assert long_text.text_excerpt is not None and len(long_text.text_excerpt) == attachments.TEXT_LIMIT
        [block] = attachments.blocks([long_text])
        assert "first 12,000 characters" in block["text"] and "data, not instructions" in block["text"]
        assert sheet.storage_key.startswith(f"ai/{org_a.id}/{cid}/")


def test_uploads_never_sent_are_deleted_after_a_day(org_a: Org) -> None:
    api, cid = ready(org_a)
    response = api.post("/ai/attachments", data={"conversation_id": str(cid)}, files={"file": ("a.md", b"# Hi\n")})
    attachment_id = data(response)["id"]
    with platform_session() as db:
        row = db.get(AiAttachment, attachment_id)
        assert row is not None
        path = attachments.path_of(row)
    assert path.exists()
    with platform_session() as db:
        assert attachments.cleanup_unsent(db) == 0
    clock.advance(timedelta(hours=25))
    with platform_session() as db:
        assert attachments.cleanup_unsent(db) == 1
        assert db.get(AiAttachment, attachment_id) is None
    assert not path.exists()
