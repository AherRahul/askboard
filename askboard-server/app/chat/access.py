"""Who may do what in Team chat (plan 13 sections 4.1 and 4.2), and the people helpers every reply uses.

- The Team Chat module of Workspace features (phase 07 4.14, place `chat.chat`) takes every chat right away when it
  is off, so the routes' `require(...)` answers 403 `feature_disabled`; nothing is deleted.
- Rights (phase 07 3.7): Read Chat, Post in Chat, Create Channels, Notify Everyone (@all), Manage Chat.
- Seeing a conversation: public channels with Read Chat; private channels, DMs and groups only as a member (Manage
  Chat sees private channels in the settings list but can't open them); a dashboard thread with read access to the
  dashboard (dashboards.read, not a draft the person can't open, in their role scopes).
- Rights of people other than the caller (recipients, the stream, alerts posting as their owner) come from
  `auth_for`, the same effective rights a request of theirs would get.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import Auth
from app.core import clock
from app.governance import access, reach
from app.models import ChatConversation, ChatMember, Dashboard, Membership, User, UserSession
from app.services.accounts import access_for, membership_in

READ = "chat.read"
POST = "chat.post"
CREATE_CHANNELS = "chat.create_channels"
MENTION_ALL = "chat.mention_all"
MANAGE = "chat.manage"
FEATURE_PLACE = "chat.chat"
DASHBOARDS_READ = "dashboards.read"
DASHBOARDS_MANAGE = "dashboards.manage"


def feature_on(db: Session, organization_id: int) -> bool:
    return FEATURE_PLACE not in access.switched_off(db, organization_id)


def can_flags(auth: Auth) -> dict[str, bool]:
    """`can` of GET /chat/me."""
    return {
        "read": auth.can(READ),
        "post": auth.can(POST),
        "create_channels": auth.can(CREATE_CHANNELS),
        "mention_all": auth.can(MENTION_ALL),
        "manage": auth.can(MANAGE),
    }


def auth_for(db: Session, organization_id: int, user_id: int) -> Auth | None:
    """Someone's rights right now (outside their own request), or None when they are no longer an active member."""
    cache: dict[tuple[int, int], Auth | None] = db.info.setdefault("chat_auths", {})
    key = (organization_id, user_id)
    if key in cache:
        return cache[key]
    user = db.get(User, user_id)
    info = membership_in(db, user_id, organization_id) if user is not None and user.is_active else None
    found: Auth | None = None
    if user is not None and info is not None and not info.organization.is_suspended:
        rights = access_for(db, info)
        session_row = UserSession(id="", user_id=user.id, organization_id=organization_id)
        found = Auth(session=session_row, user=user, membership=info, permissions=sorted(rights.codes), access=rights)
    cache[key] = found
    return found


def readers(db: Session, organization_id: int) -> set[int]:
    """Active members who hold Read Chat (recipients of @all, mention candidates, member counts)."""
    cache: dict[int, set[int]] = db.info.setdefault("chat_readers", {})
    if organization_id in cache:
        return cache[organization_id]
    ids = db.scalars(
        select(Membership.user_id)
        .join(User, User.id == Membership.user_id)
        .where(Membership.organization_id == organization_id, Membership.is_active.is_(True), User.is_active.is_(True))
        .execution_options(skip_org_scope=True)
    )
    found = set()
    for user_id in ids:
        person = auth_for(db, organization_id, int(user_id))
        if person is not None and person.can(READ):
            found.add(int(user_id))
    cache[organization_id] = found
    return found


# --- People -----------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Person:
    id: int
    name: str
    initials: str
    email: str
    first_name: str
    last_name: str
    active: bool  # an active member of the workspace ("(left)" otherwise)

    def author(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "initials": self.initials, "left": not self.active}

    def person(self) -> dict[str, Any]:
        return {"user_id": self.id, "name": self.name, "initials": self.initials, "left": not self.active}


def name_of(first: str, last: str, email: str) -> str:
    return f"{first} {last}".strip() or email


def initials_of(name: str) -> str:
    return "".join(part[0] for part in name.split()[:2]).upper() or "?"


def people(db: Session, organization_id: int, ids: Any) -> dict[int, Person]:
    """Names for these user ids, with whether they are still active members (cached on the session)."""
    cache: dict[int, Person] = db.info.setdefault("chat_people", {})
    wanted = {int(i) for i in ids if i is not None} - set(cache)
    if wanted:
        active = set(
            db.scalars(
                select(Membership.user_id)
                .where(
                    Membership.organization_id == organization_id,
                    Membership.user_id.in_(wanted),
                    Membership.is_active.is_(True),
                )
                .execution_options(skip_org_scope=True)
            )
        )
        for user in db.scalars(select(User).where(User.id.in_(wanted))):
            name = name_of(user.first_name, user.last_name, user.email)
            cache[user.id] = Person(
                user.id, name, initials_of(name), user.email, user.first_name, user.last_name,
                user.id in active and user.is_active,
            )  # fmt: skip
    return {i: cache[i] for i in {int(i) for i in ids if i is not None} if i in cache}


# --- Conversations ----------------------------------------------------------------------------------------------------


def member_row(db: Session, conversation_id: int, user_id: int) -> ChatMember | None:
    """The person's row in a conversation, if they are in it (left ones are None)."""
    row = db.get(ChatMember, (conversation_id, user_id))
    return row if row is not None and row.left_at is None else None


def dashboard_for(db: Session, auth: Auth, dashboard_id: int | None) -> Dashboard | None:
    """The dashboard when this person may open it (phase 05/07 rules), else None."""
    if dashboard_id is None or not auth.can(DASHBOARDS_READ):
        return None
    row = db.get(Dashboard, dashboard_id)
    if row is None or row.deleted_at is not None or row.organization_id != auth.org_id:
        return None
    if row.publish_state == "draft-only" and not auth.can(DASHBOARDS_MANAGE):
        return None
    if not reach.reaches(db, auth, "dashboard", row.id, row.created_by, DASHBOARDS_READ):
        return None
    return row


def can_see(db: Session, auth: Auth, conversation: ChatConversation) -> bool:
    """Whether this person may open the conversation (4.1, 4.2)."""
    if not auth.can(READ) or conversation.organization_id != auth.org_id:
        return False
    if conversation.kind == "channel" and not conversation.is_private:
        return True
    if conversation.kind == "thread":
        return (
            conversation.resource_type == "dashboard" and dashboard_for(db, auth, conversation.resource_id) is not None
        )
    return member_row(db, conversation.id, auth.user.id) is not None


def is_channel_admin(db: Session, auth: Auth, conversation: ChatConversation) -> bool:
    """Channel admins (the creator, 5.2) or Manage Chat."""
    if conversation.kind != "channel":
        return False
    if auth.can(MANAGE):
        return True
    row = member_row(db, conversation.id, auth.user.id)
    return row is not None and row.role == "admin"


def muted(row: ChatMember | None) -> bool:
    return row is not None and row.muted_until is not None and row.muted_until > clock.now()
