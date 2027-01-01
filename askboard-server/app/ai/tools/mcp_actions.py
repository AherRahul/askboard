"""Two MCP-only changes on existing items (plan 09 sections 3.19, 4.4.2 rows 11 and 14, 4.12; tasks 10 and 11):

- `share_dashboard` (Dashboards, Asks first): phase 06's People tab through `sharing.access.grant`, so its rules
  hold (members only, the role must open or edit dashboards, never the owner, 200 people at most). A draft is
  refused ("Publish the dashboard before sharing it."), as is anyone who isn't a member. The approval texts are
  those of 3.19. Nobody gets a right their role lacks: each person sees only the data their own rights
  allow. Not undoable (the AI changes list shows it without an undo button).
- `refresh_dataset` (Semantic layer, Write): queues phase 03's import of an imported dataset, as "Refresh now"
  does; under the workspace's "approval required" rule it asks first like every Write tool. Not undoable.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.ai import approvals
from app.ai.tools.base import Change, ToolContext, ToolError, ToolResult
from app.ai.tools.charts import DATASETS_MANAGE, arguments_of
from app.ai.tools.core import app_url, dataset_for
from app.ai.tools.dashboards import DASH_MANAGE, board_for, board_url
from app.ai.tools.mcp_common import ASKING, ASKS_FIRST, people_count
from app.ai.tools.registry import tool
from app.datasets import imports
from app.governance import roles
from app.models import Dashboard, Membership, MembershipRole, Role, Share, User
from app.sharing import access
from app.sharing import policy as sharing_policy

# The approval texts (plan 09 3.19) and the refusals of 4.4.2 row 11.
SHARE_REASON = "Gives other people access to it."
SHARE_SUMMARY = "Each person sees only the data their own rights allow."
NOT_PUBLISHED = "Publish the board before sharing it."
NOT_A_MEMBER = "{email} isn't a member of this workspace."
LEVEL_WORDS = {"view": "can view", "edit": "can edit"}


# --- share_dashboard --------------------------------------------------------------------------------------------


class PersonIn(BaseModel):
    email: str = Field(min_length=3, max_length=320, description="A workspace member's email")
    access: Literal["view", "edit"] = Field("view", description="view (Can view) or edit (Can edit)")


class ShareDashboardIn(BaseModel):
    dashboard: str = Field(description="The board's code (dash_...)")
    people: list[PersonIn] = Field(min_length=1, max_length=20)


def _active_member(ctx: ToolContext, email: str) -> User:
    user = ctx.db.scalar(
        select(User)
        .join(Membership, Membership.user_id == User.id)
        .where(
            func.lower(User.email) == email.strip().lower(),
            Membership.organization_id == ctx.organization_id,
            Membership.is_active.is_(True),
            Membership.removed_at.is_(None),
        )
    )
    if user is None:
        raise ToolError("not_a_member", NOT_A_MEMBER.format(email=email.strip()))
    return user


def _roles_of(ctx: ToolContext, user_id: int) -> list[Role]:
    return list(
        ctx.db.scalars(
            select(Role)
            .join(MembershipRole, MembershipRole.role_id == Role.id)
            .join(Membership, Membership.id == MembershipRole.membership_id)
            .where(Membership.user_id == user_id, Membership.organization_id == ctx.organization_id,
                   Role.is_active.is_(True))
        )
    )  # fmt: skip


def checked_people(ctx: ToolContext, board: Dashboard, people: list[PersonIn]) -> list[tuple[User, str]]:
    """Each person once (the last access given wins), with phase 06's checks made before anyone is asked; the
    approved run checks again through `access.grant`."""
    wanted: dict[str, str] = {}
    for person in people:
        wanted[person.email.strip().lower()] = person.access
    out = []
    for email, level in wanted.items():
        user = _active_member(ctx, email)
        name = roles.full_name(user.first_name, user.last_name) or user.email
        if user.id == board.created_by:
            raise ToolError("is_owner", access.IS_OWNER.format(name=name))
        found = _roles_of(ctx, user.id)
        if not any(sharing_policy.role_can_open(r) for r in found):
            raise ToolError("role_cannot_open", access.ROLE_CANNOT_OPEN.format(name=name))
        if level == "edit" and not any(sharing_policy.role_can_edit(r) for r in found):
            raise ToolError("role_cannot_edit", access.ROLE_CANNOT_EDIT.format(name=name))
        out.append((user, level))
    return out


def _levels(ctx: ToolContext, board: Dashboard, user_ids: list[int]) -> dict[str, str | None]:
    """Each person's level on the People tab now (None: not added)."""
    found = dict(
        ctx.db.execute(
            select(Share.user_id, Share.level).where(
                Share.object_type == "dashboard", Share.object_id == board.id, Share.user_id.in_(user_ids)
            )
        ).all()
    )
    return {str(i): found.get(i) for i in user_ids}


@tool(
    "share_dashboard",
    group="dashboards",
    description="Share a published board with workspace members, as viewers or editors." + ASKS_FIRST,
    input_model=ShareDashboardIn,
    risk="asks_first",
    rights=(DASH_MANAGE,),
    surfaces=("mcp",),
    step_label=ASKING,
)
def share_dashboard(ctx: ToolContext, args: ShareDashboardIn) -> ToolResult:
    board = board_for(ctx, args.dashboard, DASH_MANAGE)
    if board.publish_state == "draft-only":
        raise ToolError("not_published", NOT_PUBLISHED)
    people = checked_people(ctx, board, args.people)
    if not ctx.approved:
        listed = [f"{roles.full_name(u.first_name, u.last_name) or u.email} <{u.email}> - {LEVEL_WORDS[level]}"
                  for u, level in people]  # fmt: skip
        return approvals.request(
            ctx,
            arguments_of(args),
            title=f'Share "{board.name}"',
            summary=SHARE_SUMMARY,
            reasons=[SHARE_REASON],
            details=[{"label": "People", "items": listed}, {"label": "Board", "value": board.name}],
            targets=[approvals.target(ctx.db, "dashboard", board.id)],
        )
    ids = [u.id for u, _ in people]
    before = _levels(ctx, board, ids)
    for user, level in people:
        access.grant(ctx.db, board, ctx.user_id, user.id, level)  # phase 06: checks again, commits, audits
    after = _levels(ctx, board, ids)
    summary = f'Shared the board "{board.name}" with {people_count(len(people))}'
    change = Change("share", "dashboard", board.id, board.name, summary, {"levels": before}, {"levels": after},
                    undoable=False)  # fmt: skip
    content: dict[str, Any] = {
        "dashboard": ctx.code("dashboard", board.id),
        "people": [{"email": u.email, "access": level} for u, level in people],
        "url": board_url(ctx, board),
    }
    return ToolResult(content=content, changes=[change], summary=summary[:400])


# --- refresh_dataset --------------------------------------------------------------------------------------------


class RefreshDatasetIn(BaseModel):
    dataset: str = Field(description="The dataset's code (ds_...); it must be an imported dataset")


@tool(
    "refresh_dataset",
    group="semantic",
    description="Refresh an imported dataset.",
    input_model=RefreshDatasetIn,
    risk="write",
    rights=(DATASETS_MANAGE,),
    surfaces=("mcp",),
    step_label="Refreshing the dataset",
)
def refresh_dataset(ctx: ToolContext, args: RefreshDatasetIn) -> ToolResult:
    dataset = dataset_for(ctx, args.dataset, DATASETS_MANAGE)
    if dataset.source_type == "python":
        raise ToolError("not_imported", imports.PYTHON_NO_REFRESH)
    if dataset.query_mode != "import":
        raise ToolError("not_imported", imports.NOT_IMPORTED)
    if approvals.needs_policy_approval(ctx):
        return approvals.request(
            ctx,
            arguments_of(args),
            title=f'Refresh "{dataset.name}"',
            reasons=[approvals.STRICT_REASON],
            details=[{"label": "Dataset", "value": dataset.name}],
        )
    started = imports.start(ctx.db, dataset, trigger="manual", user_id=ctx.user_id)  # 409 while one runs
    summary = f'Refreshed the dataset "{dataset.name}"'
    change = Change("refresh", "dataset", dataset.id, dataset.name, summary, undoable=False)
    content = {
        "dataset": ctx.code("dataset", dataset.id),
        "refresh": started.status,
        "url": app_url(ctx, f"/app/datasets/{dataset.id}"),
    }
    return ToolResult(content=content, changes=[change], summary=summary[:400])
