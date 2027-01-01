"""Documents for Insight AI (plan 13 part B, sections 3.10 to 3.12, 4.9, 6.11 and the Documents tests of 7.3):
collections, uploads with type and size checks, duplicates, indexing (pages, chunks, scanned PDFs), search on the
right page, the Insight AI Documents choice and the search_documents tool (offered only with chosen documents),
deleting, rights, the plan feature and isolation between workspaces."""

from __future__ import annotations

import time
from typing import Any

import httpx
import pytest

from app.ai.model.fake import RecordedModel, text_turn, tool_turn
from app.config import get_settings
from app.db import platform_session
from app.documents import service as documents
from app.documents import text as doctext
from app.models import AuditEntry, DocumentChunk
from tests.conftest import Api, Org, data, error, grant, signed_in
from tests.test_ai_conversations import configure, new_chat
from tests.test_ai_stream import ask, events_named, text_of, use_model
from tests.test_plans_features import not_in_plan, set_feature

# --- Test files ----------------------------------------------------------------------------------------------------


def _escape(line: str) -> str:
    return line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(pages: list[list[str]]) -> bytes:
    """A small, valid PDF with one text line per entry, Helvetica, one page per list (an empty list: a page with no
    text layer, like a scan)."""
    objects: list[bytes] = []
    page_ids = [4 + 2 * i for i in range(len(pages))]
    kids = " ".join(f"{i} 0 R" for i in page_ids)
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode())
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for index, lines in enumerate(pages):
        content_id = page_ids[index] + 1
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> "
            f"/Contents {content_id} 0 R >>".encode()
        )
        ops = ["BT", "/F1 12 Tf", "72 720 Td", "14 TL"]
        for line in lines:
            ops.append(f"({_escape(line)}) Tj T*")
        ops.append("ET")
        stream = ("\n".join(ops) if lines else "").encode()
        objects.append(b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream")
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


LEAVE_POLICY = make_pdf(
    [
        ["Leave policy", "This policy covers every employee of the company."],
        ["Public holidays", "The office is closed on national holidays."],
        ["Parental leave", "Parents get twenty six weeks of paid parental leave.", "Ask HR to start it."],
    ]
)
SCANNED = make_pdf([[], []])
HANDBOOK = b"# Handbook\n\nExpense claims are paid within ten working days.\n\nTravel is booked through the portal.\n"
NOTES = b"Plain notes about the quarterly offsite in Pune."


def create(api: Api, name: str = "HR policies", description: str = "") -> dict[str, Any]:
    response = api.post("/documents/collections", json={"name": name, "description": description})
    assert response.status_code == 201, response.text
    return dict(data(response))


def upload(api: Api, collection_id: int, *files: tuple[str, bytes]) -> httpx.Response:
    return api.post(
        f"/documents/collections/{collection_id}/files",
        files=[("files", (name, body, "application/octet-stream")) for name, body in files],
    )


def wait_indexed(api: Api, collection_id: int, timeout: float = 20.0) -> list[dict[str, Any]]:
    """The collection's files once none is queued or indexing (indexing runs in a thread in tests)."""
    deadline = time.monotonic() + timeout
    while True:
        files = data(api.get(f"/documents/collections/{collection_id}/files"))
        if all(f["status"] in ("ready", "failed") for f in files) or time.monotonic() > deadline:
            return list(files)
        time.sleep(0.1)


def ready_collection(api: Api) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    collection = create(api)
    response = upload(api, collection["id"], ("Leave policy.pdf", LEAVE_POLICY), ("Handbook.md", HANDBOOK))
    assert response.status_code == 201, response.text
    files = {f["file_name"]: f for f in wait_indexed(api, collection["id"])}
    assert {f["status"] for f in files.values()} == {"ready"}, files
    return collection, files


# --- Pure text helpers ----------------------------------------------------------------------------------------------


def test_text_pages_and_chunks_overlap_at_word_breaks() -> None:
    words = " ".join(f"word{i:04d}" for i in range(2000))  # about 18,000 characters
    pages = doctext.text_pages(words)
    assert len(pages) >= 6 and all(len(p) <= doctext.PAGE_CHARS for p in pages)
    assert "".join(pages) == words  # nothing lost between pages
    pieces = doctext.chunks(pages)
    assert all(len(c.text) <= doctext.CHUNK_CHARS for c in pieces)
    assert [c.ordinal for c in pieces] == list(range(len(pieces)))
    first, second = pieces[0], pieces[1]
    assert first.page == second.page == 1
    overlap = set(first.text.split()) & set(second.text.split())
    assert 15 <= len(overlap) <= 30  # about 200 characters of whole words
    assert all(not c.text.startswith("ord") for c in pieces)  # never starts mid-word


def test_sniffing_checks_content_not_names(tmp_path: Any) -> None:
    pdf, fake = tmp_path / "a.pdf", tmp_path / "b.pdf"
    pdf.write_bytes(LEAVE_POLICY)
    fake.write_bytes(b"just text")
    assert doctext.sniff(pdf, doctext.PDF) and not doctext.sniff(fake, doctext.PDF)
    png = tmp_path / "c.md"
    png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)
    assert not doctext.sniff(png, doctext.MARKDOWN)
    assert doctext.media_type_for("Notes.MARKDOWN") == doctext.MARKDOWN and doctext.media_type_for("a.docx") is None
    assert doctext.decode("Café".encode("cp1252")) == "Café"
    assert doctext.quote("a " * 50 + "the parental leave rule " + "b " * 200, ["parental"]).startswith("...")


# --- Collections ------------------------------------------------------------------------------------------------


def test_collections_create_rename_list_and_delete(org_a: Org) -> None:
    api = signed_in(org_a)
    assert data(api.get("/documents/collections")) == []
    made = create(api, "HR policies", "Leave and travel")
    assert made["name"] == "HR policies" and made["description"] == "Leave and travel"
    assert (made["file_count"], made["size_bytes"], made["pending"], made["failed"]) == (0, 0, 0, 0)

    clash = api.post("/documents/collections", json={"name": "hr POLICIES"})
    assert clash.status_code == 409 and error(clash)["code"] == "name_taken"
    assert error(clash)["message"] == "A collection with this name already exists."
    empty = api.post("/documents/collections", json={"name": "  "})
    assert empty.status_code == 400 and error(empty)["details"]["fields"] == {"name": "This field is required."}

    renamed = data(api.patch(f"/documents/collections/{made['id']}", json={"name": "People policies"}))
    assert renamed["name"] == "People policies" and renamed["description"] == "Leave and travel"
    assert [c["name"] for c in data(api.get("/documents/collections"))] == ["People policies"]

    assert data(api.delete(f"/documents/collections/{made['id']}")) == {"deleted": True}
    assert data(api.get("/documents/collections")) == []
    with platform_session() as db:
        actions = [
            (e.entity_type, e.action)
            for e in db.query(AuditEntry)
            .filter(AuditEntry.entity_type == "document_collection")
            .order_by(AuditEntry.id)
        ]
    assert actions == [
        ("document_collection", "create"),
        ("document_collection", "update"),
        ("document_collection", "delete"),
    ]


def test_a_workspace_holds_at_most_fifty_collections(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    api = signed_in(org_a)
    monkeypatch.setattr(documents, "MAX_COLLECTIONS", 2)
    create(api, "One")
    create(api, "Two")
    refused = api.post("/documents/collections", json={"name": "Three"})
    assert refused.status_code == 409 and error(refused)["code"] == "too_many_collections"


# --- Uploads and indexing --------------------------------------------------------------------------------------


def test_upload_indexes_pdf_text_and_markdown(org_a: Org) -> None:
    api = signed_in(org_a)
    collection = create(api)
    response = upload(
        api,
        collection["id"],
        ("Leave policy.pdf", LEAVE_POLICY),
        ("Handbook.md", HANDBOOK),
        ("Notes.txt", NOTES),
    )
    assert response.status_code == 201, response.text
    body = data(response)
    assert body["rejected"] == []
    assert [f["status"] for f in body["files"]] == ["queued"] * 3
    assert body["files"][0]["uploaded_by"]["name"] == "Admin Bluebird"

    files = {f["file_name"]: f for f in wait_indexed(api, collection["id"])}
    assert {n: f["status"] for n, f in files.items()} == {
        "Leave policy.pdf": "ready",
        "Handbook.md": "ready",
        "Notes.txt": "ready",
    }
    assert files["Leave policy.pdf"]["page_count"] == 3 and files["Leave policy.pdf"]["media_type"] == "application/pdf"
    assert files["Handbook.md"]["page_count"] == 1 and files["Handbook.md"]["media_type"] == "text/markdown"
    assert files["Notes.txt"]["media_type"] == "text/plain"

    card = data(api.get("/documents/collections"))[0]
    assert card["file_count"] == 3 and card["pending"] == 0 and card["failed"] == 0
    assert card["size_bytes"] == len(LEAVE_POLICY) + len(HANDBOOK) + len(NOTES)

    # Stored where the plan says, and served inline for a source link.
    pdf_id = files["Leave policy.pdf"]["id"]
    stored = documents.storage_root() / f"org_{org_a.id}" / "documents" / str(collection["id"]) / f"{pdf_id}.pdf"
    assert stored.read_bytes() == LEAVE_POLICY
    content = api.get(f"/documents/files/{pdf_id}/content")
    assert content.status_code == 200 and content.content == LEAVE_POLICY
    assert content.headers["content-type"] == "application/pdf"
    assert content.headers["content-disposition"].startswith("inline")

    with platform_session() as db:
        pages = sorted({c.page for c in db.query(DocumentChunk).filter(DocumentChunk.file_id == pdf_id)})
    assert pages == [1, 2, 3]


def test_wrong_types_duplicates_and_size_are_refused(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    api = signed_in(org_a)
    collection = create(api)
    first = upload(api, collection["id"], ("Leave policy.pdf", LEAVE_POLICY))
    assert first.status_code == 201

    mixed = upload(
        api,
        collection["id"],
        ("Copy of leave.pdf", LEAVE_POLICY),  # the same bytes: a duplicate
        ("Photo.pdf", b"\x89PNG\r\n\x1a\n" + b"\x00" * 64),  # a PNG named .pdf
        ("Contract.docx", b"PK\x03\x04 not really"),
        ("Handbook.md", HANDBOOK),
    )
    assert mixed.status_code == 201, mixed.text
    body = data(mixed)
    assert [f["file_name"] for f in body["files"]] == ["Handbook.md"]
    assert {r["file_name"]: r["reason"] for r in body["rejected"]} == {
        "Copy of leave.pdf": "Copy of leave.pdf is already in this collection.",
        "Photo.pdf": "Photo.pdf isn't a PDF, text or Markdown file.",
        "Contract.docx": "Contract.docx isn't a PDF, text or Markdown file.",
    }

    only_bad = upload(api, collection["id"], ("Slides.pptx", b"PK\x03\x04"))
    assert only_bad.status_code == 415 and error(only_bad)["code"] == "unsupported_file_type"

    monkeypatch.setattr(documents, "MAX_FILE_BYTES", 40)
    too_big = upload(api, collection["id"], ("Big.txt", b"x" * 41))
    assert too_big.status_code == 413 and error(too_big)["code"] == "file_too_large"
    assert error(too_big)["message"] == "Big.txt is larger than 25 MB."

    empty = upload(api, collection["id"], ("Empty.txt", b""))
    assert empty.status_code == 400 and error(empty)["message"] == "Empty.txt is empty."


def test_a_collection_holds_at_most_two_hundred_files(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    api = signed_in(org_a)
    monkeypatch.setattr(documents, "MAX_FILES_PER_COLLECTION", 1)
    collection = create(api)
    body = data(upload(api, collection["id"], ("a.txt", b"first file"), ("b.txt", b"second file")))
    assert [f["file_name"] for f in body["files"]] == ["a.txt"]
    assert body["rejected"] == [
        {"file_name": "b.txt", "reason": "A collection holds at most 200 files.", "code": "collection_full"}
    ]


def test_a_scanned_pdf_fails_with_the_message(org_a: Org) -> None:
    api = signed_in(org_a)
    collection = create(api)
    assert upload(api, collection["id"], ("Scan.pdf", SCANNED)).status_code == 201
    [found] = wait_indexed(api, collection["id"])
    assert found["status"] == "failed" and found["error"] == "No text found. Scanned PDFs aren't read."
    card = data(api.get("/documents/collections"))[0]
    assert card["failed"] == 1 and card["pending"] == 0
    assert data(api.get("/documents/searchable")) == []  # only ready files can be chosen


def test_search_finds_a_phrase_on_the_right_page(org_a: Org) -> None:
    api = signed_in(org_a)
    _, files = ready_collection(api)
    pdf_id, md_id = files["Leave policy.pdf"]["id"], files["Handbook.md"]["id"]
    with platform_session() as db:
        db.info["organization_id"] = org_a.id
        found = documents.search(db, [pdf_id, md_id], "how many weeks of parental leave")
        assert found and found[0].file_name == "Leave policy.pdf" and found[0].page == 3
        assert "twenty six weeks" in found[0].text
        # Stemming: "claim" finds "claims"; only the files asked for are searched.
        claims = documents.search(db, [md_id], "expense claim")
        assert [(p.file_name, p.page) for p in claims] == [("Handbook.md", 1)]
        assert documents.search(db, [pdf_id], "expense claim") == []
        # Another workspace's session sees nothing of these files.
        db.info["organization_id"] = org_a.id + 1000
        assert documents.search(db, [pdf_id], "parental leave") == []


# --- Rights, plan, isolation ------------------------------------------------------------------------------------


def test_rights_and_the_file_uploads_plan_feature(org_a: Org) -> None:
    admin = signed_in(org_a)
    collection, files = ready_collection(admin)
    member = signed_in(org_a, "member")
    assert member.get("/documents/collections").status_code == 403
    grant(org_a, org_a.member.id, "databases.read")
    member = signed_in(org_a, "member")
    assert [c["name"] for c in data(member.get("/documents/collections"))] == ["HR policies"]
    assert len(data(member.get(f"/documents/collections/{collection['id']}/files"))) == 2
    assert member.post("/documents/collections", json={"name": "Mine"}).status_code == 403
    assert upload(member, collection["id"], ("Notes.txt", NOTES)).status_code == 403
    assert member.delete(f"/documents/files/{files['Handbook.md']['id']}").status_code == 403

    set_feature(org_a, "service.file_uploads", False)
    not_in_plan(upload(admin, collection["id"], ("Notes.txt", NOTES)), "service.file_uploads")
    # What is already there keeps working.
    assert len(data(admin.get(f"/documents/collections/{collection['id']}/files"))) == 2


def test_another_workspace_gets_404_everywhere(org_a: Org, org_b: Org) -> None:
    owner = signed_in(org_a)
    collection, files = ready_collection(owner)
    file_id = files["Leave policy.pdf"]["id"]
    other = signed_in(org_b)
    cid = collection["id"]
    for response in (
        other.get(f"/documents/collections/{cid}/files"),
        other.patch(f"/documents/collections/{cid}", json={"name": "Taken"}),
        other.delete(f"/documents/collections/{cid}"),
        upload(other, cid, ("Notes.txt", NOTES)),
        other.delete(f"/documents/files/{file_id}"),
        other.get(f"/documents/files/{file_id}/content"),
    ):
        assert response.status_code == 404, response.text
    assert data(other.get("/documents/collections")) == []
    configure(other)
    assert data(other.get("/documents/searchable")) == []
    chat = new_chat(other)
    refused = other.patch(f"/ai/conversations/{chat['id']}", json={"document_ids": [file_id]})
    assert refused.status_code == 400 and "document_ids" in error(refused)["details"]["fields"]
    # Still there for its own workspace.
    assert len(data(owner.get(f"/documents/collections/{cid}/files"))) == 2


# --- Insight AI ------------------------------------------------------------------------------------------------


@pytest.fixture
def fake_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "ai_fake_model", True)


def tool_names(params: dict[str, Any]) -> set[str]:
    return {t["name"] for t in params["tools"]}


def test_insight_ai_searches_only_chosen_documents_and_cites_pages(
    org_a: Org, fake_model: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = signed_in(org_a)
    configure(api)
    _, files = ready_collection(api)
    pdf_id = files["Leave policy.pdf"]["id"]

    searchable = data(api.get("/documents/searchable"))
    assert searchable == [
        {
            "collection_id": searchable[0]["collection_id"],
            "name": "HR policies",
            "files": [
                {"id": files["Handbook.md"]["id"], "file_name": "Handbook.md", "page_count": 1},
                {"id": pdf_id, "file_name": "Leave policy.pdf", "page_count": 3},
            ],
        }
    ]

    # No documents chosen: the tool isn't offered, and the fixed instructions carry the citation rule.
    cid = int(new_chat(api)["id"])
    plain = RecordedModel([text_turn("Nothing to look up.")])
    use_model(monkeypatch, plain)
    ask(api, cid, "Hello")
    assert "search_documents" not in tool_names(plain.calls[0])
    assert "(Leave policy.pdf, p. 3)" in plain.calls[0]["system"][0]["text"]

    # Choosing documents saves them on the conversation and offers the tool on the next question.
    chosen = data(api.patch(f"/ai/conversations/{cid}", json={"document_ids": [pdf_id]}))
    assert chosen["document_ids"] == [pdf_id]
    model = RecordedModel(
        [
            tool_turn(("search_documents", {"query": "parental leave weeks"})),
            text_turn("Parents get 26 weeks of paid leave (Leave policy.pdf, p. 3)."),
        ]
    )
    use_model(monkeypatch, model)
    events = ask(api, cid, "How long is parental leave?")
    assert "search_documents" in tool_names(model.calls[0])
    assert text_of(events) == "Parents get 26 weeks of paid leave (Leave policy.pdf, p. 3)."

    # The tool result the model saw: passages with file and page, no database ids.
    result = next(
        block
        for turn in model.calls[1]["messages"]
        if turn["role"] == "user" and isinstance(turn["content"], list)
        for block in turn["content"]
        if block.get("type") == "tool_result"
    )
    assert '"file":"Leave policy.pdf"' in result["content"] and '"page":3' in result["content"]
    assert "file_id" not in result["content"]

    # Sources under "How I got this": file, page, a short quote.
    [sources] = events_named(events, "sources")
    assert sources["summary"] is None
    [step] = sources["steps"]
    assert step["tool"] == "search_documents" and step["passages"][0]["file_id"] == pdf_id
    assert step["passages"][0]["page"] == 3 and "parental leave" in step["passages"][0]["quote"]
    stored = data(api.get(f"/ai/conversations/{cid}"))["messages"][-1]
    assert stored["sources"]["steps"][0]["passages"][0]["file_name"] == "Leave policy.pdf"


def test_deleted_documents_stop_appearing(org_a: Org, fake_model: None, monkeypatch: pytest.MonkeyPatch) -> None:
    api = signed_in(org_a)
    configure(api)
    collection, files = ready_collection(api)
    pdf_id, md_id = files["Leave policy.pdf"]["id"], files["Handbook.md"]["id"]
    cid = int(new_chat(api)["id"])
    assert data(api.patch(f"/ai/conversations/{cid}", json={"document_ids": [pdf_id, md_id]}))["document_ids"] == [
        pdf_id,
        md_id,
    ]

    assert data(api.delete(f"/documents/files/{pdf_id}")) == {"deleted": True}
    assert data(api.get(f"/ai/conversations/{cid}"))["conversation"]["document_ids"] == [md_id]
    assert [f["file_name"] for f in data(api.get("/documents/searchable"))[0]["files"]] == ["Handbook.md"]
    assert api.get(f"/documents/files/{pdf_id}/content").status_code == 404
    with platform_session() as db:
        assert db.query(DocumentChunk).filter(DocumentChunk.file_id == pdf_id).count() == 0

    assert data(api.delete(f"/documents/collections/{collection['id']}")) == {"deleted": True}
    assert data(api.get(f"/ai/conversations/{cid}"))["conversation"]["document_ids"] == []
    assert data(api.get("/documents/searchable")) == []
    assert not (documents.storage_root() / f"org_{org_a.id}" / "documents" / str(collection["id"])).exists()

    model = RecordedModel([text_turn("No documents now.")])
    use_model(monkeypatch, model)
    ask(api, cid, "And now?")
    assert "search_documents" not in tool_names(model.calls[0])


def test_choosing_documents_needs_read_databases(org_a: Org, fake_model: None) -> None:
    admin = signed_in(org_a)
    configure(admin)
    _, files = ready_collection(admin)
    grant(org_a, org_a.member.id, "insight_ai.use")
    member = signed_in(org_a, "member")
    assert data(member.get("/documents/searchable")) == []
    chat = new_chat(member)
    refused = member.patch(f"/ai/conversations/{chat['id']}", json={"document_ids": [files["Handbook.md"]["id"]]})
    assert refused.status_code == 403
    assert data(member.patch(f"/ai/conversations/{chat['id']}", json={"document_ids": []}))["document_ids"] == []
