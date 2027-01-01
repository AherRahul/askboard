"""Workspace admin, the MCP-only toolset `admin`: the read tools (plan 09 sections 4.2 and 4.4.2 rows 23 to 26;
task 14) and the lookups the admin changes share (`admin_changes.py`).

"Members, roles and security policies, plus the audit log (needs admin tools on)." Every tool of this toolset needs the
Admin access level on the connection, the "AI may use admin tools" right and the workspace's "admin tools" switch
(`app/mcp/gate.py`); each one also needs the phase 07 right of its page (`members.read`, `roles.read`,
`security_policies.read`, `audit_logs.read`). Members, roles and policies go out as `mem_`, `role_` and `pol_` codes,
which only this workspace can read back.

- `list_members`: phase 07's member list (active and sign-in off; removed members are gone), by text and role.
- `list_roles`: every role with its holder count and scope; with `rights`, its rights as catalogue keys.
- `list_security_policies`: the row and column rules, optionally of one dataset.
- `query_audit_log`: the audit log, newest first, by time, actor, action and kind of item.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app.ai.tools.base import ToolContext, ToolError, ToolResult, not_found
from app.ai.tools.core import app_url
from app.ai.tools.registry import tool
from app.core.envelope import ApiError
from app.core.permissions import ADMIN_ROLE
from app.governance import audit_log, catalogue, members, roles
from app.governance.policies import service as policies
from app.models import Dataset, Role, SecurityPolicy

MEMBERS_READ = "members.read"
MEMBERS_MANAGE = "members.manage"
ROLES_READ = "roles.read"
ROLES_MANAGE = "roles.manage"
POLICIES_READ = "security_policies.read"
POLICIES_MANAGE = "security_policies.manage"
AUDIT_READ = "audit_logs.read"
MCP_MANAGE = "mcp.manage"

UNKNOWN_ROLE = 'No role is called "{name}". list_roles lists them.'
KIND_WORDS = {"rls": "row", "cls": "column"}
# Audit entity types whose ids go out as codes (the rest keep the stored id).
AUDIT_KINDS = {"dataset": "dataset", "chart": "chart", "dashboard": "dashboard", "member": "member",
               "role": "role", "security_policy": "policy", "policy": "policy", "connection": "connection"}  # fmt: skip


# --- Lookups the admin tools share -------------------------------------------------------------------------------


def person_name(first: str | None, last: str | None, email: str) -> str:
    return roles.full_name(first, last) or email


def member_for(ctx: ToolContext, code: object) -> members.Row:
    """A member of this workspace (active or sign-in off) behind a `mem_` code."""
    user_id = ctx.id_of("member", code)
    try:
        return members.get_row(ctx.db, user_id)
    except ApiError:
        raise not_found("member", code) from None


def role_for(ctx: ToolContext, ref: str) -> Role:
    """A role by its `role_` code or its name (case does not matter)."""
    text = ref.strip()
    if text.startswith("role_"):
        role = ctx.db.get(Role, ctx.id_of("role", text))
        if role is None:
            raise not_found("role", text)
        return role
    found = ctx.db.scalar(select(Role).where(func.lower(Role.name) == text.lower()).limit(1))
    if found is None:
        raise ToolError("not_found", UNKNOWN_ROLE.format(name=text))
    return found


def policy_for(ctx: ToolContext, code: object) -> SecurityPolicy:
    policy = ctx.db.get(SecurityPolicy, ctx.id_of("policy", code))
    if policy is None:
        raise not_found("policy", code)
    return policy


def dataset_by_code(ctx: ToolContext, code: object) -> Dataset:
    """A dataset of this workspace for the admin tools: security policy admins work on every dataset, as the
    policies page does (role scopes limit what people open, not what admins put rules on)."""
    dataset = ctx.db.get(Dataset, ctx.id_of("dataset", code))
    if dataset is None:
        raise not_found("dataset", code)
    return dataset


def role_ref(ctx: ToolContext, role: Role) -> dict[str, Any]:
    return {"role": ctx.code("role", role.id), "name": role.name}


def users_url(ctx: ToolContext) -> str:
    return app_url(ctx, "/app/users")


def role_url(ctx: ToolContext, role: Role) -> str:
    return app_url(ctx, f"/app/users/roles/{role.id}")


def policies_url(ctx: ToolContext) -> str:
    return app_url(ctx, "/app/security-policies")


# --- list_members -----------------------------------------------------------------------------------------------


class ListMembersIn(BaseModel):
    q: str | None = Field(None, max_length=200, description="Text in the name or email")
    role: str | None = Field(None, max_length=200, description="Only holders of this role (a role_ code or name)")
    limit: int = Field(50, ge=1, le=100)


def member_out(ctx: ToolContext, row: members.Row) -> dict[str, Any]:
    return {
        "member": ctx.code("member", row.user.id),
        "name": person_name(row.user.first_name, row.user.last_name, row.user.email),
        "email": row.user.email,
        "roles": [role_ref(ctx, r) for r in row.roles],
        "is_active": row.membership.is_active,
        "is_owner": row.membership.is_owner,
        "last_active_at": row.membership.last_seen_at,
    }


@tool(
    "list_members",
    group="admin",
    description="List members.",
    input_model=ListMembersIn,
    rights=(MEMBERS_READ,),
    surfaces=("mcp",),
)
def list_members(ctx: ToolContext, args: ListMembersIn) -> ToolResult:
    found = members.search(ctx.db, q=args.q or "", status=None, sort="name")
    if args.role:
        role = role_for(ctx, args.role)
        found = [r for r in found if any(held.id == role.id for held in r.roles)]
    content = {"members": [member_out(ctx, r) for r in found[: args.limit]], "total": len(found),
               "url": users_url(ctx)}  # fmt: skip
    return ToolResult(content=content)


# --- list_roles -------------------------------------------------------------------------------------------------


class ListRolesIn(BaseModel):
    rights: bool = Field(False, description="Also list each role's rights (catalogue keys)")


def rights_of(ctx: ToolContext, role_ids: list[int]) -> dict[int, list[str]]:
    by_role = roles.permission_ids_of(ctx.db, role_ids)
    return {i: [p.key for pid in ids if (p := catalogue.by_id(pid)) is not None] for i, ids in by_role.items()}


@tool(
    "list_roles",
    group="admin",
    description="List roles.",
    input_model=ListRolesIn,
    rights=(ROLES_READ,),
    surfaces=("mcp",),
)
def list_roles(ctx: ToolContext, args: ListRolesIn) -> ToolResult:
    items = roles.list_roles(ctx.db, ctx.auth, q="", is_active=None)
    keys = rights_of(ctx, [r.id for r in items]) if args.rights else {}
    out = []
    for item in items:
        entry: dict[str, Any] = {
            "role": ctx.code("role", item.id),
            "name": item.name,
            "description": item.description,
            "members": item.user_count,
            "is_system": item.is_system,
            "is_active": item.is_active,
            # "all", or how many items of each kind the role is limited to (phase 07 scopes)
            "scope": item.scope_summary or "all",
        }
        if args.rights:
            entry["rights"] = "everything" if item.is_system and item.name == ADMIN_ROLE else keys.get(item.id, [])
        out.append(entry)
    return ToolResult(content={"roles": out, "url": users_url(ctx)})


# --- list_security_policies -------------------------------------------------------------------------------------


class ListPoliciesIn(BaseModel):
    dataset: str | None = Field(None, description="Only rules on this dataset (ds_...)")


def policy_out(ctx: ToolContext, item: dict[str, Any]) -> dict[str, Any]:
    """Phase 07's list item in the tool's words: kind row or column, who it applies to as codes, and the rule."""
    targets = item.get("targets") or []
    kind = KIND_WORDS.get(item["policy_type"], item["policy_type"])
    return {
        "policy": ctx.code("policy", item["id"]),
        "name": item["name"],
        "description": item.get("description"),
        "dataset": {"dataset": ctx.code("dataset", item["dataset"]["id"]), "name": item["dataset"]["name"]},
        "kind": kind,
        "rule": item.get("condition") if kind == "row" else item.get("hidden_columns"),
        "applies_to": {
            "everyone": item["applies_to_everyone"],
            "roles": [{"role": ctx.code("role", t["id"]), "name": t["name"]} for t in targets if t["type"] == "role"],
            "members": [
                {"member": ctx.code("member", t["id"]), "name": t["name"]} for t in targets if t["type"] == "user"
            ],
        },
        "is_active": item["status"] == "active",
        "is_valid": item.get("is_valid", True),
        "covers_members": item.get("covers_members"),
    }


@tool(
    "list_security_policies",
    group="admin",
    description="List row and column rules.",
    input_model=ListPoliciesIn,
    rights=(POLICIES_READ,),
    surfaces=("mcp",),
)
def list_security_policies(ctx: ToolContext, args: ListPoliciesIn) -> ToolResult:
    dataset_id = dataset_by_code(ctx, args.dataset).id if args.dataset else None
    items = policies.list_policies(ctx.db, dataset_id=dataset_id)
    return ToolResult(content={"policies": [policy_out(ctx, i) for i in items], "url": policies_url(ctx)})


# --- query_audit_log --------------------------------------------------------------------------------------------


class AuditLogIn(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    from_: datetime | None = Field(
        None, alias="from", description="From this time (ISO 8601; a date means midnight UTC)"
    )
    to: datetime | None = Field(None, description="Before this time (ISO 8601)")
    actor: str | None = Field(None, description="Only what this member did (mem_...)")
    action: str | None = Field(None, max_length=100, description="Such as create, update, delete, invite, ai.tool_call")
    entity_type: str | None = Field(
        None, max_length=100, description="Such as dashboard (a board), chart, member, role"
    )
    q: str | None = Field(None, max_length=200, description="Text anywhere in the entry")
    limit: int = Field(50, ge=1, le=100)


def utc(moment: datetime | None) -> datetime | None:
    if moment is None or moment.tzinfo is not None:
        return moment
    return moment.replace(tzinfo=UTC)


def entity_out(ctx: ToolContext, entity_type: str, entity_id: str | None, state: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"type": entity_type, "id": entity_id}
    kind = AUDIT_KINDS.get(entity_type)
    if kind is not None and entity_id is not None and entity_id.isdigit():
        out["id"] = ctx.code(kind, int(entity_id))
    name = state.get("name") or state.get("email")
    if isinstance(name, str):
        out["name"] = name
    return out


def event_summary(who: str, action: str, entity: dict[str, Any]) -> str:
    """'Asha Rao: update role "Analyst"'."""
    what = entity["type"] + (f' "{entity["name"]}"' if entity.get("name") else "")
    return f"{who}: {action} {what}"


@tool(
    "query_audit_log",
    group="admin",
    description="Search the Audit trail.",
    input_model=AuditLogIn,
    rights=(AUDIT_READ,),
    surfaces=("mcp",),
)
def query_audit_log(ctx: ToolContext, args: AuditLogIn) -> ToolResult:
    actor_id = ctx.id_of("member", args.actor) if args.actor else None
    filters = audit_log.Filters(q=args.q or "", action=args.action or None, entity_type=args.entity_type or None,
                                actor_user_id=actor_id, start=utc(args.from_), end=utc(args.to))  # fmt: skip
    found, total = audit_log.search(ctx.db, filters, 1, args.limit)
    events = []
    for event in found:
        state = event.after or event.before or {}
        entity = entity_out(ctx, event.entity_type, event.entity_id, state)
        who = event.actor_name or event.actor_email or ("System" if event.actor_type == "system" else "Someone")
        events.append(
            {
                "at": event.created_at,
                "actor": {
                    "member": ctx.code("member", event.actor_user_id) if event.actor_user_id else None,
                    "name": event.actor_name,
                    "email": event.actor_email,
                    "type": event.actor_type,
                },
                "action": event.action,
                "entity": entity,
                "summary": event_summary(who, event.action, entity),
            }
        )
    content = {"events": events, "total": total, "url": app_url(ctx, "/app/audit-logs")}
    return ToolResult(content=content)
