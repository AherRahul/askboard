"""Insight AI foundation (plan 08): signed codes, the tool registry's offering rules, and the runner's checks and
records (AI Activity, the `ai.tool_call` audit row, AI changes)."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.ai import activity
from app.ai.codes import CodeError, CodeSigner
from app.ai.tools import registry
from app.ai.tools.base import Caller, Change, OfferContext, ToolContext, ToolError, ToolResult, ToolSpec, fit_content
from app.ai.tools.runner import build_auth, offer_context, org_session, run_tool
from app.db import platform_session
from app.models import AiAction, AiActivity, AuditEntry
from tests.conftest import Org

# --- Codes ---------------------------------------------------------------------------------------------------


def test_codes_round_trip_and_refuse_everything_else() -> None:
    mine, theirs = CodeSigner(1), CodeSigner(2)
    code = mine.encode("dataset", 22)
    assert code.startswith("ds_")
    assert mine.decode("dataset", code) == 22
    assert mine.decode_any(code) == ("dataset", 22)
    assert mine.decode("dataset", mine.encode("dataset", 10**12)) == 10**12

    bad: list[Any] = [
        22,  # a number
        "22",
        "ds_22",
        code.upper(),
        code[:-1] + ("a" if code[-1] != "a" else "b"),  # tampered signature
        "ds_a" + code[3:],  # a second spelling of the same id
        mine.encode("chart", 22),  # another kind
        "zz_" + code[3:],  # unknown prefix
        "",
        None,
    ]
    for value in bad:
        with pytest.raises(CodeError):
            mine.decode("dataset", value)
    with pytest.raises(CodeError):
        theirs.decode("dataset", code)  # another workspace's code
    assert mine.try_decode("dataset", "ds_nope") is None


def test_fit_content_caps_rows_then_text() -> None:
    rows = [{"name": "x" * 50, "value": i} for i in range(1000)]
    text = fit_content({"columns": ["name", "value"], "rows": rows, "row_count": 1000})
    assert len(text) <= 20_000
    assert '"truncated":true' in text
    assert len(fit_content({"note": "y" * 50_000})) <= 20_000


# --- A tool for these tests ------------------------------------------------------------------------------------


class EchoIn(BaseModel):
    dataset: str
    times: int = Field(1, ge=1, le=3)
    api_key: str | None = None
    fail: str | None = None


def _echo(ctx: ToolContext, args: EchoIn) -> ToolResult:
    if args.fail == "refuse":
        raise ToolError("nope", "Not this one.")
    if args.fail == "crash":
        raise RuntimeError("boom")
    dataset_id = ctx.id_of("dataset", args.dataset)
    return ToolResult(
        content={"dataset": args.dataset, "id_seen": dataset_id, "times": args.times},
        changes=[Change("create", "chart", 7, "Revenue", 'Created the chart "Revenue"')],
        summary="Echoed a dataset",
    )


ECHO = ToolSpec(
    name="echo_test",
    group="core",
    description="Echo for tests.",
    input_model=EchoIn,
    handler=_echo,
    risk="write",
    rights=("roles.manage",),
)


@pytest.fixture
def echo_tool(monkeypatch: pytest.MonkeyPatch) -> ToolSpec:
    registry.load_tools()
    monkeypatch.setitem(registry.TOOLS, ECHO.name, ECHO)
    return ECHO


def _caller(org: Org, who: str = "admin") -> Caller:
    return Caller(organization_id=org.id, user_id=getattr(org, who).id, conversation_id=None)


def _activity(org: Org) -> list[AiActivity]:
    with platform_session() as db:
        return list(db.scalars(select(AiActivity).where(AiActivity.organization_id == org.id).order_by(AiActivity.id)))


def test_runner_runs_a_tool_and_records_it(org_a: Org, echo_tool: ToolSpec) -> None:
    code = CodeSigner(org_a.id).encode("dataset", 5)
    done = run_tool(
        _caller(org_a), "echo_test", {"dataset": code, "times": 2, "api_key": "sk-secret"}, tool_use_id="t1"
    )
    assert done.outcome == "ok", done.content
    assert '"id_seen":5' in done.content
    assert done.tool_result_block() == {"type": "tool_result", "tool_use_id": "t1", "content": done.content}
    [card] = done.blocks  # the change the tool made becomes a "change done" card with its undo button
    assert (card["type"], card["summary"], card["undo_label"]) == ("change", 'Created the chart "Revenue"', "Delete it")

    [row] = _activity(org_a)
    assert (row.kind, row.result, row.tool, row.summary, row.through) == (
        "tool_call",
        "ok",
        "echo_test",
        "Echoed a dataset",
        "insight_ai",
    )
    assert row.arguments == {"dataset": code, "times": 2, "api_key": activity.MASK}
    assert row.user_id == org_a.admin.id
    with platform_session() as db:
        audit_row = db.scalar(select(AuditEntry).where(AuditEntry.action == "ai.tool_call"))
        assert audit_row is not None
        assert (audit_row.entity_type, audit_row.entity_id, audit_row.actor_type) == ("ai_tool_call", str(row.id), "ai")
        [change] = db.scalars(select(AiAction).where(AiAction.organization_id == org_a.id)).all()
        assert (change.action, change.entity_type, change.entity_id, change.activity_id) == (
            "create",
            "chart",
            7,
            row.id,
        )


def test_runner_refuses_and_records_why(org_a: Org, org_b: Org, echo_tool: ToolSpec) -> None:
    mine = CodeSigner(org_a.id).encode("dataset", 5)
    theirs = CodeSigner(org_b.id).encode("dataset", 5)
    cases: list[tuple[Caller, str, dict[str, Any], dict[str, Any], str]] = [
        (_caller(org_a), "no_such_tool", {}, {}, "refused"),
        (_caller(org_a), "echo_test", {"dataset": mine, "times": 9}, {}, "error"),  # invalid input
        (_caller(org_a), "echo_test", {"dataset": theirs}, {}, "refused"),  # another workspace's code
        (_caller(org_a), "echo_test", {"dataset": 5}, {}, "error"),  # a number is not even a string
        (_caller(org_a), "echo_test", {"dataset": mine, "fail": "refuse"}, {}, "refused"),
        (_caller(org_a), "echo_test", {"dataset": mine, "fail": "crash"}, {}, "error"),
        (_caller(org_a, "member"), "echo_test", {"dataset": mine}, {}, "refused"),  # lacks roles.manage
        (_caller(org_a), "echo_test", {"dataset": mine}, {"offered": {"list_datasets"}}, "refused"),  # not offered
    ]
    for caller, name, args, extra, expected in cases:
        done = run_tool(caller, name, args, tool_use_id="t", **extra)
        assert done.outcome == expected, (name, args, done.content)
        assert done.tool_result_block()["is_error"] is True
    rows = _activity(org_a)
    assert [r.result for r in rows] == [c[4] for c in cases]
    assert all(r.reason for r in rows)
    with platform_session() as db:
        assert db.scalars(select(AiAction)).all() == []  # nothing that failed counts as a change


def test_offering_follows_rights_and_settings(org_a: Org) -> None:
    def offered(who: str) -> set[str]:
        with org_session(org_a.id) as db:
            auth, _ = build_auth(db, _caller(org_a, who))
            assert auth is not None
            return {s.name for s in registry.offerable(offer_context(db, auth, "insight_ai"))}

    admin = offered("admin")
    member = offered("member")
    assert member <= admin
    with org_session(org_a.id) as db:
        auth, _ = build_auth(db, _caller(org_a))
        assert auth is not None
        offer = OfferContext(auth=auth, through="insight_ai", raw_sql="off", built_phases=registry.BUILT_PHASES)
        assert registry.offer_reason(ECHO, offer) is None
        later = ToolSpec(
            "later", "schedules", "d", EchoIn, _echo, needs_phase="12"
        )  # plans and onboarding: not built yet
        assert registry.offer_reason(later, offer) == "This tool isn't available yet."
        mcp_only = ToolSpec("mcp_only", "core", "d", EchoIn, _echo, surfaces=frozenset({"mcp"}))
        assert registry.offer_reason(mcp_only, offer) == "This tool isn't available here."
        gated = ToolSpec("gated", "raw", "d", EchoIn, _echo, condition=lambda o: None if o.raw_sql != "off" else "Off.")
        assert registry.offer_reason(gated, offer) == "Off."
        assert registry.insight_groups(["raw"]) == ["core", "charts", "dashboards", "schedules", "raw"]


def test_an_empty_session_id_means_no_browser_session(org_a: Org) -> None:
    """An Auth built outside a request carries the session id "": tools must treat it like None, not as an
    ended session (seen when a chat-built Auth reached Ask AI)."""
    with org_session(org_a.id) as db:
        for session_id in (None, ""):
            caller = Caller(
                organization_id=org_a.id, user_id=org_a.admin.id, conversation_id=None, session_id=session_id
            )
            auth, why = build_auth(db, caller)
            assert auth is not None, why
            assert auth.session.id == ""
        gone = Caller(organization_id=org_a.id, user_id=org_a.admin.id, conversation_id=None, session_id="no-such")
        auth, why = build_auth(db, gone)
        assert auth is None and why  # a real id that no longer exists still ends the session


def test_definitions_are_stable_and_lean() -> None:
    first = registry.definition(ECHO)
    assert first["eager_input_streaming"] is True
    assert "title" not in first["input_schema"]
    assert set(first["input_schema"]["properties"]) == {"dataset", "times", "api_key", "fail"}
    assert all("title" not in p for p in first["input_schema"]["properties"].values())
    assert registry.definition(ECHO) == first

    class TitleIn(BaseModel):
        title: str

    spec = ToolSpec("t", "core", "d", TitleIn, _echo)
    assert "title" in registry.input_schema(spec)["properties"]  # a property called title is kept
