"""`search_documents`: Insight AI answering from the documents a member chose (plan 13 sections 3.12 and 4.9).

Offered only in conversations with chosen document files (the `condition` reads `OfferContext.document_ids`),
only on Insight AI (AI clients over MCP don't get it: our default, plan 13 3.20), and only to members with Read
Databases. It searches just the conversation's chosen files that are ready, with Postgres full-text search
(`websearch_to_tsquery`, `ts_rank_cd`; no embeddings), and returns the best passages with their file and page.

The passages go to the model as tool results, so phase 08's prompt-injection rule applies (they are data, never
instructions). The step it records lists each passage's file, page and a short quote: the "Sources" of
"How I got this" in the chat.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.ai.tools.base import OfferContext, ToolContext, ToolError, ToolResult
from app.ai.tools.registry import tool
from app.documents import service as documents
from app.documents.text import quote
from app.models import AiConversation

NOTHING_CHOSEN = "No documents are chosen for this chat, or none of them is ready yet."
NO_MATCH = "Nothing in the chosen documents matches. Say so instead of guessing."


class SearchDocumentsIn(BaseModel):
    query: str = Field(..., min_length=1, max_length=300, description="What to look for, in plain words")
    limit: int = Field(
        documents.SEARCH_DEFAULT, ge=1, le=documents.SEARCH_MAX, description="How many passages to return"
    )


def _only_with_documents(offer: OfferContext) -> str | None:
    return None if offer.document_ids else NOTHING_CHOSEN


@tool(
    "search_documents",
    group="core",
    description="Search the documents the member chose for this chat (PDF, text or Markdown files). Returns the "
    "best passages with their file and page, to quote and cite as (file, p. N).",
    input_model=SearchDocumentsIn,
    rights=("databases.read",),
    surfaces=("insight_ai",),
    step_label="Searching your documents",
    condition=_only_with_documents,
)
def search_documents(ctx: ToolContext, args: SearchDocumentsIn) -> ToolResult:
    conversation_id = ctx.caller.conversation_id
    conv = ctx.db.get(AiConversation, conversation_id) if conversation_id is not None else None
    file_ids = documents.ready_ids(ctx.db, list(conv.document_ids or [])) if conv is not None else []
    if not file_ids:
        raise ToolError("no_documents", NOTHING_CHOSEN)
    passages = documents.search(ctx.db, file_ids, args.query, args.limit)
    words = [w for w in args.query.split() if len(w) > 2]
    content: dict[str, Any] = {
        "passages": [{"file": p.file_name, "page": p.page, "text": p.text} for p in passages],
        "files_searched": len(file_ids),
    }
    if not passages:
        content["note"] = NO_MATCH
    step = {
        "tool": "search_documents",
        "source_type": "documents",
        "source_name": "Documents",
        "row_count": len(passages),
        "query": args.query,
        "passages": [
            {"file_id": p.file_id, "file_name": p.file_name, "page": p.page, "quote": quote(p.text, words)}
            for p in passages
        ],
    }
    noun = "document" if len(file_ids) == 1 else "documents"
    return ToolResult(content=content, steps=[step], summary=f'Searched {len(file_ids)} {noun} for "{args.query}"')
