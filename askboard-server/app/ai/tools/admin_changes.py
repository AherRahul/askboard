"""Workspace admin, the MCP-only toolset `admin`: the changes (plan 09 sections 4.4.2 rows 27 to 34 and the
approval texts under the table; task 15).

Every tool here asks the member first (the approval page shows the exact change) and then calls the phase 07
service the web pages use, so the same rules hold: nobody gets a right the member doesn't hold (the granting
rule), the member can't remove themselves, the owner or the last admin, invitations follow the workspace's
allowed domains, and security policies go through the rule editor's checks. The checks also run before asking,
so a request that can't succeed is refused at once instead of waiting for an approval.

Undo (AI changes, `app/ai/changes.py`): a removed member is brought back with their roles; member roles, roles
(including AI access and scopes) and security policies are put back from the recorded state; a created role or
policy is deleted; a deleted policy is made again (a new id); an invitation is cancelled while still open.

Differences from the plan's inputs (phase 07 has no place for them): an invitation gives one role and sends phase
07's own email (no personal `message`); phase 07 has no seat limits, so there is no seat check.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select

from app.ai import approvals, changes
from app.ai.tools.admin import (
    MCP_MANAGE,
    MEMBERS_MANAGE,
    POLICIES_MANAGE,
    ROLES_MANAGE,
    dataset_by_code,
    member_for,
    person_name,
    policies_url,
    policy_for,
    role_for,
    role_ref,
    role_url,
    users_url,
)
from app.ai.tools.base import Change, ToolContext, ToolError, ToolResult, not_found
from app.ai.tools.charts import arguments_of
from app.ai.tools.mcp_common import ASKING, ASKS_FIRST, said_plainly
from app.ai.tools.registry import tool
from app.core import clock
from app.core.validation import FieldErrors
from app.governance import access, catalogue, invitations, members, reach, roles
from app.governance.policies import service as policies
from app.mcp import toolsets
from app.models import Dataset, Invitation, Membership, Role, SecurityPolicy, User

# Approval reasons (plan 09 4.4.2, the table under the tools).
PEOPLE_REASON = "Changes who can use this workspace."
RIGHTS_REASON = "Changes what people can do in this workspace."
POLICY_REASON = "Changes which rows and columns people can see."

ONE_ROLE = "An invitation gives one role. Invite with one, then add more with set_member_role once they join."
NO_CHANGE = "Nothing would change: {what}."
UNKNOWN_RIGHT = '"{key}" isn\'t a right. Use catalogue keys such as "dashboards.dashboards.read".'
ROLE_OFF = 'The role "{name}" is switched off. Switch it on first, or pick another role.'
NEEDS_WHO = "Say who it applies to: applies_to with everyone, roles or members."
NEEDS_DATASET = "Say which dataset the rule is on (dataset)."
RULE_SHAPE = {
    "row": "A row rule is a list of conditions: [{column, operator, value}].",
    "column": "A column rule is a list of column names to hide.",
}


def name_of(user: User) -> str:
    return person_name(user.first_name, user.last_name, user.email)


def keeps_an_admin(db: Any, row: members.Row, wanted: list[Role] | None) -> None:
    """Phase 07's guards, checked before asking: the owner keeps the admin role, and the workspace keeps an active
    admin (`wanted` None means the member is being removed)."""
    was_admin = any(access.is_admin_role(r) for r in row.roles)
    stays_admin = wanted is not None and any(access.is_admin_role(r) for r in wanted)
    if not was_admin or stays_admin:
        return
    if wanted is not None and row.membership.is_owner:
        raise ToolError("cannot_change_owner", "The workspace owner keeps the admin role.")
    if row.membership.is_active and members.active_admins(db) <= {row.membership.id}:
        raise ToolError("last_admin", members.LAST_ADMIN)


def distinct_roles(ctx: ToolContext, refs: list[str]) -> list[Role]:
    found: dict[int, Role] = {}
    for ref in refs:
        role = role_for(ctx, ref)
        found.setdefault(role.id, role)
    return list(found.values())


def check_switched_on(found: list[Role]) -> None:
    for role in found:
        if not role.is_active:
            raise ToolError("invalid_input", ROLE_OFF.format(name=role.name))


def editable_role(ctx: ToolContext, ref: str) -> Role:
    role = role_for(ctx, ref)
    if role.is_system:
        raise ToolError("role_is_system", roles.IS_SYSTEM)
    return role


def labels(codes: set[str]) -> list[str]:
    found = [p for c in codes if (p := catalogue.by_code(c)) is not None]
    return [catalogue.editor_label(p) for p in sorted(found, key=lambda p: (p.submodule, p.place))]


def role_codes(ctx: ToolContext, role: Role) -> set[str]:
    ids = roles.permission_ids_of(ctx.db, [role.id]).get(role.id, [])
    return {p.code for i in ids if (p := catalogue.by_id(i)) is not None}


def ids_of(codes: set[str]) -> list[int]:
    return sorted(p.id for c in codes if (p := catalogue.by_code(c)) is not None)


# --- invite_member ----------------------------------------------------------------------------------------------


class InviteMemberIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    roles: list[str] = Field(min_length=1, max_length=10, description="Role codes (role_...) or names; one role")


@tool(
    "invite_member",
    group="admin",
    description="Invite a member." + ASKS_FIRST,
    input_model=InviteMemberIn,
    risk="asks_first",
    rights=(MEMBERS_MANAGE,),
    surfaces=("mcp",),
    step_label=ASKING,
)
def invite_member(ctx: ToolContext, args: InviteMemberIn) -> ToolResult:
    errors = FieldErrors()
    address = errors.email("email", args.email)
    with said_plainly():
        errors.raise_if_any()
    assert address is not None
    wanted = distinct_roles(ctx, args.roles)
    if len(wanted) > 1:
        raise ToolError("one_role", ONE_ROLE)
    role = wanted[0]
    with said_plainly():
        members.check_domain(ctx.db, ctx.organization_id, address)
        members.givable_role(ctx.db, ctx.auth, role.id, field="roles")  # switched on, and no rights you don't hold
    member = ctx.db.scalar(
        select(Membership.id)
        .join(User, User.id == Membership.user_id)
        .where(func.lower(User.email) == address, Membership.removed_at.is_(None))
    )
    if member is not None:
        raise ToolError("already_member", members.ALREADY_MEMBER.format(email=address))
    open_invite = ctx.db.scalar(
        select(Invitation.id).where(
            Invitation.email == address, Invitation.status == "pending", Invitation.expires_at > clock.now()
        )
    )
    if open_invite is not None:
        raise ToolError("invite_exists", invitations.INVITE_EXISTS.format(email=address))
    if not ctx.approved:
        return approvals.request(
            ctx,
            arguments_of(args),
            title=f"Invite {address}",
            reasons=[PEOPLE_REASON],
            summary=f"They get an email invitation (it works for 7 days) and join with the role {role.name}.",
            details=[{"label": "Email", "value": address}, {"label": "Role", "value": role.name}],
        )
    with said_plainly():
        invitation, _ = invitations.create(ctx.db, ctx.auth, email=address, role_id=role.id)  # sends the email
    ctx.db.commit()
    summary = f"Invited {invitation.email}"
    after = {"email": invitation.email}
    change = Change("create", "invitation", invitation.id, invitation.email, summary,
                    after={**after, "role": role.name}, after_fingerprint=changes.fingerprint(after))  # fmt: skip
    content = {"email": invitation.email, "role": role_ref(ctx, role), "status": "pending", "url": users_url(ctx),
               "email_sent": invitation.email_sent, "expires_at": invitation.expires_at}  # fmt: skip
    return ToolResult(content=content, changes=[change], summary=summary)


# --- remove_member and set_member_role ----------------------------------------------------------------------------


class RemoveMemberIn(BaseModel):
    member: str = Field(description="The member's code (mem_...)")


@tool(
    "remove_member",
    group="admin",
    description="Remove a member." + ASKS_FIRST,
    input_model=RemoveMemberIn,
    risk="asks_first",
    rights=(MEMBERS_MANAGE,),
    surfaces=("mcp",),
    step_label=ASKING,
)
def remove_member(ctx: ToolContext, args: RemoveMemberIn) -> ToolResult:
    row = member_for(ctx, args.member)
    name = name_of(row.user)
    if row.user.id == ctx.user_id:
        raise ToolError("cannot_remove_self", "You can't remove yourself.")
    if row.membership.is_owner:
        raise ToolError("cannot_remove_owner", "The workspace owner can't be removed.")
    keeps_an_admin(ctx.db, row, None)
    if not ctx.approved:
        return approvals.request(
            ctx,
            arguments_of(args),
            title=f"Remove {name} from the workspace",
            reasons=[PEOPLE_REASON],
            summary="They lose access at once: their sessions and AI connections here end. What they made stays.",
            details=[{"label": "Member", "value": f"{name} <{row.user.email}>"},
                     {"label": "Roles", "items": [r.name for r in row.roles] or ["none"]}],
        )  # fmt: skip
    before = {**members.snapshot(row), "role_ids": sorted(r.id for r in row.roles)}  # what undo gives back
    with said_plainly():
        members.remove_member(ctx.db, ctx.auth, row)
    ctx.db.commit()
    summary = f"Removed {name} from the workspace"
    change = Change("delete", "member", row.user.id, name, summary, before=before)
    content = {"member": ctx.code("member", row.user.id), "name": name, "removed": True, "url": users_url(ctx)}
    return ToolResult(content=content, changes=[change], summary=summary[:400])


class SetMemberRoleIn(BaseModel):
    member: str = Field(description="The member's code (mem_...)")
    roles: list[str] = Field(min_length=1, max_length=20, description="Every role they should hold (codes or names)")


@tool(
    "set_member_role",
    group="admin",
    description="Change a member's role." + ASKS_FIRST,
    input_model=SetMemberRoleIn,
    risk="asks_first",
    rights=(MEMBERS_MANAGE,),
    surfaces=("mcp",),
    step_label=ASKING,
)
def set_member_role(ctx: ToolContext, args: SetMemberRoleIn) -> ToolResult:
    row = member_for(ctx, args.member)
    name = name_of(row.user)
    wanted = distinct_roles(ctx, args.roles)
    check_switched_on(wanted)
    current_ids = {r.id for r in row.roles}
    if {r.id for r in wanted} == current_ids:
        raise ToolError("no_change", NO_CHANGE.format(what=f"{name} already holds exactly these roles"))
    with said_plainly():
        roles.check_can_give(ctx.db, ctx.auth, [r for r in wanted if r.id not in current_ids])
    keeps_an_admin(ctx.db, row, wanted)
    if not ctx.approved:
        return approvals.request(
            ctx,
            arguments_of(args),
            title=f"Change {name}'s roles",
            reasons=[RIGHTS_REASON],
            details=[{"label": "Member", "value": f"{name} <{row.user.email}>"},
                     {"label": "Roles now", "items": [r.name for r in row.roles] or ["none"]},
                     {"label": "New roles", "items": [r.name for r in wanted]}],
        )  # fmt: skip
    before = changes.member_roles_state(ctx.db, row.user.id)
    with said_plainly():
        members.update_member(ctx.db, ctx.auth, row, first_name=None, last_name=None, full_name=None,
                              role_ids=[r.id for r in wanted], is_active=None, fields={"role_ids"})  # fmt: skip
    ctx.db.commit()
    after = changes.member_roles_state(ctx.db, row.user.id)
    summary = f"Changed {name}'s roles"
    change = Change("update", "member", row.user.id, name, summary, before, after, changes.fingerprint(after))
    content = {"member": ctx.code("member", row.user.id), "name": name, "roles": [role_ref(ctx, r) for r in wanted]}
    return ToolResult(content=content, changes=[change], summary=summary[:400])


# --- upsert_role, set_role_scope and grant_ai_access ------------------------------------------------------------


class UpsertRoleIn(BaseModel):
    role: str | None = Field(None, description="The role to change (a role_ code or name); leave out for a new role")
    name: str = Field(min_length=2, max_length=roles.NAME_MAX)
    description: str | None = Field(None, max_length=roles.DESCRIPTION_MAX)
    rights: list[str] = Field(
        max_length=100,
        description='Every right the role gives, as catalogue keys such as "dashboards.dashboards.read" '
        "(list_roles with rights shows the ones roles hold)",
    )


def wanted_codes(keys: list[str]) -> set[str]:
    out: set[str] = set()
    for key in keys:
        found = catalogue.by_code(key.strip())
        if found is None:
            raise ToolError("unknown_right", UNKNOWN_RIGHT.format(key=key))
        out.add(found.code)
    return out


def check_role_name(ctx: ToolContext, name: str, current: Role | None) -> str:
    text = name.strip()
    clash = ctx.db.scalar(select(Role.id).where(func.lower(Role.name) == text.lower()))
    if text.lower() in roles.RESERVED or (clash is not None and (current is None or clash != current.id)):
        raise ToolError("role_name_taken", roles.NAME_TAKEN)
    return text


@tool(
    "upsert_role",
    group="admin",
    description="Create or change a role." + ASKS_FIRST,
    input_model=UpsertRoleIn,
    risk="asks_first",
    rights=(ROLES_MANAGE,),
    surfaces=("mcp",),
    step_label=ASKING,
)
def upsert_role(ctx: ToolContext, args: UpsertRoleIn) -> ToolResult:
    current = editable_role(ctx, args.role) if args.role else None
    name = check_role_name(ctx, args.name, current)
    codes = wanted_codes(args.rights)
    held = role_codes(ctx, current) if current is not None else set()
    with said_plainly():
        roles.check_grant(ctx.db, ctx.auth, codes - held)  # only added rights are checked (phase 07)
    keeps_description = current is not None and "description" not in args.model_fields_set
    if current is not None and name == current.name and codes == held and keeps_description:
        raise ToolError("no_change", NO_CHANGE.format(what=f'the role "{name}" is already like this'))
    if not ctx.approved:
        details: list[dict[str, Any]] = [{"label": "Name", "value": name}]
        if args.description:
            details.append({"label": "Description", "value": args.description})
        if current is None:
            details.append({"label": "Rights", "items": labels(codes) or ["none"]})
        else:
            if codes - held:
                details.append({"label": "Rights added", "items": labels(codes - held)})
            if held - codes:
                details.append({"label": "Rights taken away", "items": labels(held - codes)})
        title = f'Create the role "{name}"' if current is None else f'Change the role "{current.name}"'
        return approvals.request(ctx, arguments_of(args), title=title, reasons=[RIGHTS_REASON], details=details)
    if current is None:
        with said_plainly():
            role = roles.create_role(ctx.db, ctx.auth, name=name, description=args.description, ids=ids_of(codes),
                                     active=None)  # fmt: skip
        ctx.db.commit()
        after = changes.role_state(ctx.db, role)
        summary = f'Created the role "{role.name}"'
        change = Change("create", "role", role.id, role.name, summary, after=after,
                        after_fingerprint=changes.fingerprint(after))  # fmt: skip
    else:
        role = current
        before = changes.role_state(ctx.db, role)
        fields = {"name"} if keeps_description else {"name", "description"}
        with said_plainly():
            roles.update_role(ctx.db, ctx.auth, role, name=name, description=args.description, active=None,
                              fields=fields)  # fmt: skip
            roles.replace_permissions(ctx.db, ctx.auth, role, ids_of(codes))
        ctx.db.commit()
        after = changes.role_state(ctx.db, role)
        summary = f'Changed the role "{role.name}"'
        change = Change("update", "role", role.id, role.name, summary, before, after, changes.fingerprint(after))
    content = {**role_ref(ctx, role), "rights": len(codes), "url": role_url(ctx, role)}
    return ToolResult(content=content, changes=[change], summary=summary[:400])


class RoleScopeIn(BaseModel):
    dashboards: list[str] = Field(default_factory=list, max_length=200, description="Board codes (dash_...)")
    charts: list[str] = Field(default_factory=list, max_length=200, description="Chart codes (ch_...)")
    datasets: list[str] = Field(default_factory=list, max_length=200, description="Dataset codes (ds_...)")
    databases: list[str] = Field(default_factory=list, max_length=200, description="Source codes (conn_...)")


class SetRoleScopeIn(BaseModel):
    role: str = Field(description="A role_ code or name")
    scope: Literal["all"] | RoleScopeIn = Field(
        description='"all" (everything the rights allow), or only these items (and what they lead to)'
    )


# Phase 07 scope kind -> what the approval page calls it ("Board: Sales overview")
SCOPE_LABELS = {"dashboard": "Board", "chart": "Chart", "dataset": "Dataset", "database": "Source"}
# input field -> (code kind, phase 07 scope kind)
SCOPE_FIELDS = {"dashboards": ("dashboard", "dashboard"), "charts": ("chart", "chart"),
                "datasets": ("dataset", "dataset"), "databases": ("connection", "database")}  # fmt: skip


def scope_items(ctx: ToolContext, scope: RoleScopeIn) -> list[tuple[str, int]]:
    items: list[tuple[str, int]] = []
    for field, (code_kind, kind) in SCOPE_FIELDS.items():
        for code in getattr(scope, field):
            item_id = ctx.id_of(code_kind, code)
            if not reach.exists(ctx.db, kind, item_id):
                raise not_found(code_kind, code)
            if (kind, item_id) not in items:
                items.append((kind, item_id))
    if not items:
        raise ToolError("invalid_input", 'Pick at least one item, or use "all".')
    return items


@tool(
    "set_role_scope",
    group="admin",
    description="Restrict what a role can reach to chosen resources." + ASKS_FIRST,
    input_model=SetRoleScopeIn,
    risk="asks_first",
    rights=(ROLES_MANAGE,),
    surfaces=("mcp",),
    step_label=ASKING,
)
def set_role_scope(ctx: ToolContext, args: SetRoleScopeIn) -> ToolResult:
    role = editable_role(ctx, args.role)
    items = [] if args.scope == "all" else scope_items(ctx, args.scope)
    now = reach.scope_rows(ctx.db, [role.id]).get(role.id) or {}
    if {(kind, i) for kind, ids in now.items() for i in ids} == set(items):
        raise ToolError("no_change", NO_CHANGE.format(what=f'the role "{role.name}" already reaches exactly this'))
    if not ctx.approved:
        if items:
            scoped: dict[str, set[int]] = {}
            for kind, item_id in items:
                scoped.setdefault(kind, set()).add(item_id)
            shown = [
                f"{SCOPE_LABELS.get(i['resource_type'], i['resource_type'].capitalize())}: {i['name']}"
                for i in reach.describe(ctx.db, scoped)
            ]
            title, details = f'Limit the role "{role.name}"', [{"label": "Only these", "items": shown}]
        else:
            title, details = f'Remove the limits of the role "{role.name}"', [{"label": "Reach", "value": "Everything"}]
        return approvals.request(ctx, arguments_of(args), title=title, reasons=[RIGHTS_REASON],
                                 summary="Holders reach only these items and what they lead to." if items else "",
                                 details=details)  # fmt: skip
    before = changes.role_state(ctx.db, role)
    with said_plainly():
        roles.replace_scopes(ctx.db, ctx.auth, role, "only" if items else "all",
                             [(kind, item_id) for kind, item_id in items])  # fmt: skip
    ctx.db.commit()
    after = changes.role_state(ctx.db, role)
    summary = f'Limited the role "{role.name}"' if items else f'Removed the limits of the role "{role.name}"'
    change = Change("update", "role", role.id, role.name, summary, before, after, changes.fingerprint(after))
    content = {**role_ref(ctx, role), "scope": reach.summary(reach.scope_rows(ctx.db, [role.id]).get(role.id)) or "all",
               "url": role_url(ctx, role)}  # fmt: skip
    return ToolResult(content=content, changes=[change], summary=summary[:400])


ToolsetKey = Literal["core", "charts", "dashboards", "schedules", "workflows", "semantic", "context", "warehouse",
                     "raw", "manage", "admin"]  # fmt: skip


class GrantAiAccessIn(BaseModel):
    role: str = Field(description="A role_ code or name")
    toolsets: list[ToolsetKey] = Field(default_factory=list, description="Toolsets its AI connections may use")
    write: bool = Field(False, description="AI connections may create and change things (Write level)")
    admin: bool = Field(False, description="AI connections may use the Workspace admin tools (Admin level)")


def ai_codes(args: GrantAiAccessIn) -> set[str]:
    """The role's `mcp.*` rights for this access: connecting (Core), each toolset, and the levels."""
    wanted = {toolsets.BY_KEY["core"].right} | {toolsets.BY_KEY[t].right for t in args.toolsets}
    if args.write:
        wanted.add(toolsets.LEVEL_BY_KEY["write"].right)
    if args.admin:
        wanted.add(toolsets.LEVEL_BY_KEY["admin"].right)
    return wanted


@tool(
    "grant_ai_access",
    group="admin",
    description="Let a role use AI connections." + ASKS_FIRST,
    input_model=GrantAiAccessIn,
    risk="asks_first",
    rights=(ROLES_MANAGE, MCP_MANAGE),
    surfaces=("mcp",),
    step_label=ASKING,
)
def grant_ai_access(ctx: ToolContext, args: GrantAiAccessIn) -> ToolResult:
    role = editable_role(ctx, args.role)
    held = role_codes(ctx, role)
    # The role's AI access rights are replaced; its other rights (Manage AI Connectors among them) stay.
    access_rights = {"mcp.execute"} | {t.right for t in toolsets.TOOLSETS} | {lv.right for lv in toolsets.LEVELS}
    codes = {c for c in held if c not in access_rights} | ai_codes(args)
    if codes == held:
        raise ToolError("no_change", NO_CHANGE.format(what=f'the role "{role.name}" already has this AI access'))
    with said_plainly():
        roles.check_grant(ctx.db, ctx.auth, codes - held)
    picked = ["core", *[t for t in toolsets.KEYS if t in args.toolsets and t != "core"]]
    levels = ["Read", *(["Write"] if args.write else []), *(["Admin"] if args.admin else [])]
    if not ctx.approved:
        return approvals.request(
            ctx,
            arguments_of(args),
            title=f'Let the role "{role.name}" use AI connections',
            reasons=[RIGHTS_REASON],
            summary="Its members can connect AI clients; a connection only ever acts with the member's own rights.",
            details=[{"label": "Toolsets", "items": [toolsets.title_of(t) for t in picked]},
                     {"label": "Access", "items": levels}],
        )  # fmt: skip
    before = changes.role_state(ctx.db, role)
    with said_plainly():
        roles.replace_permissions(ctx.db, ctx.auth, role, ids_of(codes))
    ctx.db.commit()
    after = changes.role_state(ctx.db, role)
    summary = f'Let the role "{role.name}" use AI connections'
    change = Change("update", "role", role.id, role.name, summary, before, after, changes.fingerprint(after))
    content = {**role_ref(ctx, role), "toolsets": picked, "access": [lv.lower() for lv in levels],
               "url": role_url(ctx, role)}  # fmt: skip
    return ToolResult(content=content, changes=[change], summary=summary[:400])


# --- upsert_security_policy and delete_security_policy ------------------------------------------------------------

RuleOperator = Literal["=", "!=", "<", "<=", ">", ">=", "in", "not_in", "contains", "starts_with", "like", "between",
                       "is_null", "is_not_null"]  # fmt: skip
VARIABLE = re.compile(r"^\$\{\s*user\.(email|id|name|roles)\s*\}$")
LIST_OPERATORS = ("in", "not_in", "between")
SQL_OF = {"=": "=", "!=": "<>", "<": "<", "<=": "<=", ">": ">", ">=": ">="}


class RuleCondition(BaseModel):
    """One condition of a row rule; the conditions are joined with AND into phase 07's condition text."""

    column: str = Field(min_length=1, max_length=200)
    operator: RuleOperator = "="
    value: Any = Field(
        None,
        description="Text, a number, or a variable: ${user.email}, ${user.id}, ${user.name}; for in and not_in a "
        "list (or ${user.roles}); for between [low, high]; left out for is_null and is_not_null",
    )

    @model_validator(mode="after")
    def value_fits(self) -> RuleCondition:
        if self.operator in ("is_null", "is_not_null"):
            return self
        if self.value in (None, "", []):
            raise ValueError(f"The {self.operator} operator needs a value.")
        if self.operator == "between" and not (isinstance(self.value, list) and len(self.value) == 2):
            raise ValueError("between needs [low, high].")
        if self.operator in ("in", "not_in") and not isinstance(self.value, list) and self.value != "${user.roles}":
            self.value = [self.value]
        return self

    def sql(self) -> str:
        """The condition in phase 07's grammar (4.8.2): the column quoted, values as literals or variables."""
        column = '"' + self.column.replace('"', '""') + '"'
        op = self.operator
        if op == "is_null":
            return f"{column} IS NULL"
        if op == "is_not_null":
            return f"{column} IS NOT NULL"
        if op in ("in", "not_in"):
            inside = self.value if isinstance(self.value, str) else ", ".join(literal(v) for v in self.value)
            return f"{column} {'IN' if op == 'in' else 'NOT IN'} ({inside})"
        if op == "between":
            return f"{column} BETWEEN {literal(self.value[0])} AND {literal(self.value[1])}"
        if op == "contains":
            return f"{column} ILIKE {literal('%' + str(self.value) + '%')}"
        if op == "starts_with":
            return f"{column} ILIKE {literal(str(self.value) + '%')}"
        if op == "like":
            return f"{column} LIKE {literal(str(self.value))}"
        return f"{column} {SQL_OF[op]} {literal(self.value)}"


def literal(value: Any) -> str:
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value).strip()
    if VARIABLE.match(text):
        return text
    return "'" + text.replace("'", "''") + "'"


class AppliesToIn(BaseModel):
    everyone: bool = False
    roles: list[str] = Field(default_factory=list, max_length=50, description="Role codes (role_...) or names")
    members: list[str] = Field(default_factory=list, max_length=200, description="Member codes (mem_...)")


class UpsertPolicyIn(BaseModel):
    policy: str | None = Field(None, description="The access rule to change (pol_...); leave out for a new one")
    dataset: str | None = Field(None, description="The dataset it is on (ds_...); needed for a new rule")
    name: str = Field(min_length=1, max_length=policies.MAX_NAME)
    description: str | None = Field(None, max_length=policies.MAX_DESCRIPTION)
    kind: Literal["row", "column"] = Field(description="row: which rows people see; column: columns hidden from them")
    rule: list[RuleCondition] | list[str] = Field(
        min_length=1, max_length=50, description="row: [{column, operator, value}] (all must hold); column: names"
    )
    applies_to: AppliesToIn | None = Field(None, description="Who it covers; needed for a new rule")
    status: Literal["active", "draft"] | None = Field(None, description="active (the default) or draft")

    @model_validator(mode="after")
    def rule_fits_kind(self) -> UpsertPolicyIn:
        rows = all(isinstance(r, RuleCondition) for r in self.rule)
        names = all(isinstance(r, str) for r in self.rule)
        if (self.kind == "row" and not rows) or (self.kind == "column" and not names):
            raise ValueError(RULE_SHAPE[self.kind])
        return self


def policy_body(ctx: ToolContext, args: UpsertPolicyIn, current: SecurityPolicy | None) -> dict[str, Any]:
    """Phase 07's save body (6.6) from the tool's input."""
    body: dict[str, Any] = {"name": args.name.strip(), "policy_type": "rls" if args.kind == "row" else "cls"}
    if args.dataset is not None:
        body["dataset_id"] = dataset_by_code(ctx, args.dataset).id
    elif current is None:
        raise ToolError("invalid_input", NEEDS_DATASET)
    if "description" in args.model_fields_set or current is None:
        body["description"] = args.description
    body["status"] = args.status or (current.status if current is not None else "active")
    if args.kind == "row":
        body["condition"] = " AND ".join(r.sql() for r in args.rule if isinstance(r, RuleCondition))
    else:
        body["hidden_columns"] = [str(r) for r in args.rule]
    if args.applies_to is not None:
        targets = [{"type": "role", "id": r.id} for r in distinct_roles(ctx, args.applies_to.roles)]
        targets += [{"type": "user", "id": member_for(ctx, m).user.id} for m in dict.fromkeys(args.applies_to.members)]
        body["applies_to_everyone"] = args.applies_to.everyone
        body["targets"] = targets
    elif current is None:
        raise ToolError("invalid_input", NEEDS_WHO)
    return body


def rule_text(policy_type: str, condition: str | None, hidden: list[str] | None) -> str:
    if policy_type == "rls":
        return condition or ""
    return "Hides " + ", ".join(hidden or [])


def target_names(ctx: ToolContext, targets: list[tuple[str, int]]) -> list[str]:
    """Who a policy covers, by name (roles first, then members, as given)."""
    role_ids = [i for kind, i in targets if kind == "role"]
    user_ids = [i for kind, i in targets if kind == "user"]
    found_roles = {r.id: r.name for r in ctx.db.scalars(select(Role).where(Role.id.in_(role_ids)))} if role_ids else {}
    users = {u.id: name_of(u) for u in ctx.db.scalars(select(User).where(User.id.in_(user_ids)))} if user_ids else {}
    return [found_roles[i] for i in role_ids if i in found_roles] + [users[i] for i in user_ids if i in users]


def check_policy_name(ctx: ToolContext, name: str, dataset_id: int, current: SecurityPolicy | None) -> None:
    query = select(SecurityPolicy.id).where(
        SecurityPolicy.dataset_id == dataset_id, func.lower(SecurityPolicy.name) == name.lower()
    )
    if current is not None:
        query = query.where(SecurityPolicy.id != current.id)
    if ctx.db.scalar(query.limit(1)) is not None:
        raise ToolError("policy_name_taken", policies.NAME_TAKEN)


@tool(
    "upsert_security_policy",
    group="admin",
    description="Create an access rule (a row or column rule), or update an existing one." + ASKS_FIRST,
    input_model=UpsertPolicyIn,
    risk="asks_first",
    rights=(POLICIES_MANAGE,),
    surfaces=("mcp",),
    step_label=ASKING,
)
def upsert_security_policy(ctx: ToolContext, args: UpsertPolicyIn) -> ToolResult:
    current = policy_for(ctx, args.policy) if args.policy else None
    body = policy_body(ctx, args, current)
    with said_plainly():
        cleaned = policies.clean(ctx.db, body, current)  # the rule editor's checks: columns, grammar, targets
    check_policy_name(ctx, cleaned.name, cleaned.dataset.id, current)
    if not ctx.approved:
        who = (["Everyone"] if cleaned.everyone else []) + target_names(ctx, cleaned.targets)
        title = (f'Add the access rule "{cleaned.name}"' if current is None
                 else f'Change the access rule "{current.name}"')  # fmt: skip
        rule = rule_text(cleaned.policy_type, cleaned.condition, cleaned.hidden_columns)
        return approvals.request(
            ctx,
            arguments_of(args),
            title=title,
            reasons=[POLICY_REASON],
            details=[{"label": "Dataset", "value": cleaned.dataset.name},
                     {"label": "Kind", "value": "Row rule" if cleaned.policy_type == "rls" else "Column rule"},
                     {"label": "Rule", "value": rule},
                     {"label": "Applies to", "items": who or ["nobody yet"]},
                     {"label": "Status", "value": cleaned.status.capitalize()}],
        )  # fmt: skip
    if current is None:
        with said_plainly():
            policy = policies.create(ctx.db, ctx.organization_id, ctx.user_id, body)
        after = changes.policy_state(ctx.db, policy)
        summary = f'Added the access rule "{policy.name}"'
        change = Change("create", "policy", policy.id, policy.name, summary, after=after,
                        after_fingerprint=changes.fingerprint(after))  # fmt: skip
    else:
        before = changes.policy_state(ctx.db, current)
        with said_plainly():
            policy = policies.update(ctx.db, current, ctx.user_id, body)
        after = changes.policy_state(ctx.db, policy)
        summary = f'Changed the access rule "{policy.name}"'
        change = Change("update", "policy", policy.id, policy.name, summary, before, after, changes.fingerprint(after))
    content = {"policy": ctx.code("policy", policy.id), "name": policy.name, "kind": args.kind,
               "rule": rule_text(policy.policy_type, policy.condition, policy.hidden_columns), "status": policy.status,
               "warnings": policies.warnings_for(ctx.db, policy), "url": policies_url(ctx)}  # fmt: skip
    return ToolResult(content=content, changes=[change], summary=summary[:400])


class DeletePolicyIn(BaseModel):
    policy: str = Field(description="The access rule's code (pol_...)")


@tool(
    "delete_security_policy",
    group="admin",
    description="Delete an access rule." + ASKS_FIRST,
    input_model=DeletePolicyIn,
    risk="asks_first",
    rights=(POLICIES_MANAGE,),
    surfaces=("mcp",),
    step_label=ASKING,
)
def delete_security_policy(ctx: ToolContext, args: DeletePolicyIn) -> ToolResult:
    policy = policy_for(ctx, args.policy)
    if not ctx.approved:
        dataset = ctx.db.get(Dataset, policy.dataset_id)
        rule = rule_text(policy.policy_type, policy.condition, policy.hidden_columns)
        return approvals.request(
            ctx,
            arguments_of(args),
            title=f'Delete the access rule "{policy.name}"',
            reasons=[POLICY_REASON],
            summary="People it covered see these rows and columns again." if policy.status == "active" else "",
            details=[{"label": "Dataset", "value": dataset.name if dataset is not None else "-"},
                     {"label": "Rule", "value": rule}],
        )  # fmt: skip
    before = changes.policy_state(ctx.db, policy)
    name, policy_id = policy.name, policy.id
    policies.remove(ctx.db, policy)
    summary = f'Deleted the access rule "{name}"'
    change = Change("delete", "policy", policy_id, name, summary, before=before)
    content = {"policy": ctx.code("policy", policy_id), "name": name, "deleted": True, "url": policies_url(ctx)}
    return ToolResult(content=content, changes=[change], summary=summary[:400])
