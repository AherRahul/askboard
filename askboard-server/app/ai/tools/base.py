"""The shapes every AI tool shares (plan 08 section 4.5): the spec, who the AI acts for, the context a handler
gets, and the result it returns.

Handlers are plain functions, run in a worker thread with a database session of their own (the loop runs read
tools in parallel, and the session is not thread-safe). They call the same service functions as the REST
endpoints, never HTTP and never their own SQL, so rights, reach, row and column rules, validation and audit are
the same as in the app.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.ai.codes import CodeError, CodeSigner
from app.governance import catalogue

if TYPE_CHECKING:
    from app.api.deps import Auth

Risk = Literal["read", "write", "asks_first"]
Outcome = Literal["ok", "refused", "error", "needs_approval"]

# Insight AI groups, in the order tools are sent (so the cached prefix never moves).
GROUPS = ("core", "charts", "dashboards", "schedules", "workflows", "semantic", "context", "warehouse", "raw")
# Sent with every question; request_tools adds the others for the rest of the conversation.
STARTING_GROUPS = ("core", "charts", "dashboards", "schedules")
EXTRA_GROUPS = tuple(g for g in GROUPS if g not in STARTING_GROUPS)
# MCP toolsets (phase 09).
TOOLSETS = (*GROUPS, "manage", "admin")
SURFACES = ("insight_ai", "mcp")

# What a tool result may send to the model (4.15).
MAX_ROWS = 100
MAX_CHARS = 20_000
# Rows kept for a chart or table block.
MAX_BLOCK_ROWS = 1000

KIND_LABELS = {
    "dataset": "dataset",
    "chart": "chart",
    "dashboard": "dashboard",
    "connection": "source",
    "schedule": "alert or digest",
    "workflow": "automation",
    "run": "automation run",
    "verified_answer": "verified answer",
    "result": "result",
    "proposal": "proposal",
    "approval": "approval",
    "member": "member",
    "role": "role",
    "policy": "access rule",
}


class ToolError(Exception):
    """Raise in a handler to end the call with a message for the model. `outcome` is what AI Activity shows:
    `refused` (not allowed, not found, a rule says no) or `error` (it failed)."""

    def __init__(self, code: str, message: str, outcome: Outcome = "refused") -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.outcome = outcome


def not_found(kind: str, code: object) -> ToolError:
    return ToolError("not_found", f'No {KIND_LABELS.get(kind, kind)} has the code "{code}".')


@dataclass(frozen=True)
class Caller:
    """Who the AI acts for, and through what. Enough to rebuild the member's rights in any session."""

    organization_id: int
    user_id: int
    through: Literal["insight_ai", "mcp"] = "insight_ai"
    # The browser session the question came from (Insight AI) or the approval was decided in. Phase 09's MCP
    # clients act without one.
    session_id: str | None = None
    connection_id: int | None = None  # phase 09: the MCP connection
    client_label: str | None = None  # phase 09: "Claude Desktop" and the like
    conversation_id: int | None = None
    message_id: int | None = None
    scope_connection_id: int | None = None  # a conversation scoped to one database
    approval_id: int | None = None  # set when an approved request runs


@dataclass
class Change:
    """One change for AI changes and undo (4.9): becomes an `ai_actions` row."""

    action: str  # create, update, publish, schedule, delete, restore, send
    entity_type: str  # chart, dataset, dashboard, schedule, workflow, verified_answer, data_context_table
    entity_id: int
    entity_name: str
    summary: str  # 'Built the dashboard "Revenue by Category and Region"'
    before: dict[str, Any] | None = None
    after: dict[str, Any] | None = None
    after_fingerprint: str | None = None
    undoable: bool = True


@dataclass
class ToolResult:
    """What a handler returns. `content` goes to the model as JSON (capped, see fit_content); the rest is for the
    chat, How I got this, undo and AI Activity."""

    content: Any
    ui_blocks: list[dict[str, Any]] = field(default_factory=list)
    steps: list[dict[str, Any]] = field(default_factory=list)  # How I got this entries (4.10)
    changes: list[Change] = field(default_factory=list)
    approval: dict[str, Any] | None = None  # set when the call is waiting for the member's approval
    refusal: str | None = None  # set when a rule refused it (outcome `refused`, the model gets the reason)
    unfiltered: bool = False  # raw SQL or Python ran (the "Unfiltered query" flag)
    summary: str | None = None  # the AI Activity summary; default "Called {tool}"
    ends_turn: bool = False  # ask_user: the answer stops and waits for the member


@dataclass
class ToolContext:
    """What a handler gets besides its validated input."""

    db: Session
    auth: Auth
    caller: Caller
    signer: CodeSigner
    spec: ToolSpec
    raw_sql: str  # off, policy_gated, always
    write_policy: str  # drafts_direct (the default) or approval_required (plan 09 3.12)
    tool_use_id: str | None = None

    @property
    def organization_id(self) -> int:
        return self.caller.organization_id

    @property
    def user_id(self) -> int:
        return self.caller.user_id

    @property
    def approved(self) -> bool:
        """The member approved this exact request (an approval is being carried out): don't ask again."""
        return self.caller.approval_id is not None

    def can(self, right: str) -> bool:
        return self.auth.can(right)

    def require(self, right: str) -> None:
        """Refuse unless the member holds this right now."""
        if not self.auth.can(right):
            raise ToolError("forbidden", missing_right_message(right))

    def code(self, kind: str, item_id: int) -> str:
        return self.signer.encode(kind, item_id)

    def id_of(self, kind: str, code: object) -> int:
        """The id behind a code, or a `not_found` refusal (numbers, made-up and foreign codes)."""
        try:
            return self.signer.decode(kind, code)
        except CodeError:
            raise not_found(kind, code) from None

    def kind_and_id(self, code: object, kinds: tuple[str, ...]) -> tuple[str, int]:
        """For inputs that take one of several kinds (an alert's source: `ch_` or `ds_`)."""
        try:
            return self.signer.decode_any(code, kinds)
        except CodeError:
            raise not_found(kinds[0], code) from None

    def check_scope(self, connection_id: int | None) -> None:
        """A conversation scoped to one database sees nothing else (4.12)."""
        scope = self.caller.scope_connection_id
        if scope is not None and connection_id is not None and connection_id != scope:
            raise ToolError("out_of_scope", "This chat is limited to another source. Change the scope to use it.")


Handler = Callable[[ToolContext, Any], ToolResult]


@dataclass(frozen=True)
class OfferContext:
    """What the offering rules look at (4.5)."""

    auth: Auth
    through: str
    raw_sql: str
    built_phases: frozenset[str]
    # Phase 13: the document files the conversation has chosen; search_documents is offered only with some.
    document_ids: tuple[int, ...] = ()


@dataclass(frozen=True)
class ToolSpec:
    name: str
    group: str
    description: str  # one or two sentences for the model
    input_model: type[BaseModel]
    handler: Handler
    risk: Risk = "read"
    rights: tuple[str, ...] = ()  # every one is needed
    any_rights: tuple[str, ...] = ()  # at least one is needed (get_documentation_gaps)
    toolset: str = ""  # MCP toolset; defaults to the group
    surfaces: frozenset[str] = frozenset(SURFACES)
    step_label: str | None = "Looking it up"  # None: no step line (ask_user)
    needs_phase: str | None = None  # "10" (schedules, workflows), "11" (run_python): not offered until built
    # An extra offering rule: returns why the tool isn't offered, or None (run_sql: Raw SQL access isn't Off).
    condition: Callable[[OfferContext], str | None] | None = None

    @property
    def mcp_toolset(self) -> str:
        return self.toolset or self.group


def missing_right_message(right: str) -> str:
    found = catalogue.by_code(catalogue.code_for(right))
    label = catalogue.editor_label(found) if found is not None else right
    return f"You need the right {label} for this."


# --- What goes back to the model ---------------------------------------------------------------------------


def to_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str, separators=(",", ":"))


def rows_payload(columns: list[Any], rows: list[Any], row_count: int | None = None, **extra: Any) -> dict[str, Any]:
    """Columns and the first MAX_ROWS rows, with the full count and whether rows were left out."""
    total = len(rows) if row_count is None else row_count
    kept = rows[:MAX_ROWS]
    return {"columns": columns, "rows": kept, "row_count": total, "truncated": total > len(kept), **extra}


def fit_content(content: Any) -> str:
    """The JSON text sent as the tool result: at most MAX_CHARS characters. Rows are dropped from the end first;
    anything else that is still too long is cut, and says so."""
    text = to_json(content)
    if len(text) <= MAX_CHARS:
        return text
    if isinstance(content, dict) and isinstance(content.get("rows"), list):
        trimmed = dict(content)
        rows = list(trimmed["rows"])
        while rows and len(text) > MAX_CHARS:
            rows = rows[: max(0, int(len(rows) * MAX_CHARS / len(text)) - 1)]
            trimmed["rows"], trimmed["truncated"] = rows, True
            text = to_json(trimmed)
        if len(text) <= MAX_CHARS:
            return text
    return to_json({"truncated": True, "partial_json": text[: MAX_CHARS - 200]})
