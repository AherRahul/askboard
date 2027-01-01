"""The conversation tools of Insight AI (plan 08 section 4.6, rows 1 and 38).

- `ask_user`: when a choice changes the answer, the assistant asks; the chat shows a question card (3.10) and the
  answer stops with status `awaiting_user`. The member's reply (a choice or typed text) comes back as this call's
  tool result, `{"answer": "..."}` (the loop holds the result until then).
- `request_tools`: adds tool groups (workflows, semantic, context, warehouse, raw) for the rest of the
  conversation, only those the member's rights and the workspace settings allow. The added groups are kept on
  `ai_conversations.tool_groups`; the loop offers them from the next model call.

Both exist only in Insight AI: an MCP client asks its own user and picks its own toolsets (phase 09).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.ai.tools import registry
from app.ai.tools.base import EXTRA_GROUPS, GROUPS, ToolContext, ToolError, ToolResult
from app.ai.tools.runner import offer_context
from app.models import AiConversation

ExtraGroup = Literal["workflows", "semantic", "context", "warehouse", "raw"]
NOTHING_THERE = "No tools in this group are available to you."
NO_CONVERSATION = "Tools can only be added inside a conversation."


class AskUserIn(BaseModel):
    question: str = Field(min_length=1, max_length=300, description="The question, in one short sentence.")
    choices: list[str] = Field(
        default_factory=list,
        max_length=4,
        description="Up to 4 short answers the member can pick; they can also type their own.",
    )


@registry.tool(
    "ask_user",
    group="core",
    description=(
        "Ask the member a question when a choice would change the answer (for example gross or net revenue). "
        "The answer stops until they reply; their reply comes back as this tool's result."
    ),
    input_model=AskUserIn,
    surfaces=("insight_ai",),
    step_label=None,
)
def ask_user(ctx: ToolContext, args: AskUserIn) -> ToolResult:
    choices = [c.strip() for c in args.choices if c.strip()][:4]
    card = {"type": "question", "question": args.question.strip(), "choices": choices, "tool_use_id": ctx.tool_use_id}
    return ToolResult(
        content={"status": "waiting_for_member"},
        ui_blocks=[card],
        summary="Asked the member a question",
        ends_turn=True,
    )


class RequestToolsIn(BaseModel):
    groups: list[ExtraGroup] = Field(min_length=1, max_length=5, description="The tool groups to add.")


@registry.tool(
    "request_tools",
    group="core",
    description=(
        "Add groups of tools for the rest of this conversation: workflows (automations), semantic (dataset "
        "descriptions and metrics), context (the Data glossary and verified queries), warehouse (sources and table "
        "structure), raw (SQL and Python). Use it when a tool you need isn't offered."
    ),
    input_model=RequestToolsIn,
    surfaces=("insight_ai",),
    step_label="Loading more tools",
)
def request_tools(ctx: ToolContext, args: RequestToolsIn) -> ToolResult:
    if ctx.caller.conversation_id is None:
        raise ToolError("no_conversation", NO_CONVERSATION)
    conv = ctx.db.get(AiConversation, ctx.caller.conversation_id)
    if conv is None:
        raise ToolError("not_found", NO_CONVERSATION)
    offer = offer_context(ctx.db, ctx.auth, ctx.caller.through)
    added: list[str] = []
    refused: list[dict[str, str]] = []
    for group in dict.fromkeys(args.groups):  # each once, in the order asked
        if group not in EXTRA_GROUPS:
            continue
        specs = [s for s in registry.load_tools().values() if s.group == group]
        offered = [s for s in specs if registry.offer_reason(s, offer) is None]
        if offered:
            added.append(group)
        else:
            reasons = [r for s in specs if (r := registry.offer_reason(s, offer)) is not None]
            refused.append({"group": group, "reason": reasons[0] if reasons else NOTHING_THERE})
    current = set(conv.tool_groups or [])
    if set(added) - current:
        # Kept in the registry's group order, so the tool list (and its cached prefix) is the same however asked.
        conv.tool_groups = [g for g in GROUPS if g in current or g in added]
    return ToolResult(
        content={"added": added, "refused": refused},
        summary=f"Added tools: {', '.join(added)}" if added else "Added no tools",
    )
