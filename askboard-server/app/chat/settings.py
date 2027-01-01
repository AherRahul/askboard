"""Team chat settings (plan 13 sections 3.8, 4.1, 5.7 and 6.9).

The values live in `workspace_settings` under `chat_*` keys, registered here in phase 00's settings registry (so
phase 07's `unknown_setting` check accepts them); a missing row means the default. `chat_default_channels` and
`chat_setup_done` were registered by phase 00.

`effective()` applies the plan (phase 12 4.4 and 4.5): the three caps clamp Group size, @all per day and Keep
messages for, and the `chat.email` / `chat.push` plan features switch email and push off.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.core import audit
from app.core.envelope import ApiError
from app.plans import service as plans
from app.services.workspace import SettingSpec, get_value, put_setting, register_setting

MANAGE = "chat.manage"
SECTION = "chat"

# The API's setting names (6.9) and their ranges (3.8). Ints carry (minimum, maximum).
RANGES: dict[str, tuple[int, int]] = {
    "group_dm_max_members": (3, 50),
    "edit_window_minutes": (0, 1440),
    "mention_all_per_hour": (1, 100),
    "mention_all_per_day": (1, 1000),
    "email_delay_minutes": (1, 1440),
    "retention_days": (0, 3650),
}
DEFAULTS: dict[str, Any] = {
    "allow_dms": True,
    "allow_group_dms": True,
    "group_dm_max_members": 8,
    "allow_mention_all": True,
    "mention_all_per_hour": 3,
    "mention_all_per_day": 10,
    "retention_days": 0,
    "default_channels": [],
    "edit_window_minutes": 15,
    "allow_delete_own": True,
    "email_default": "immediate",
    "email_delay_minutes": 5,
    "push_default": True,
    "push_show_text": True,
    "chart_cards_enabled": True,
}
EMAIL_CHOICES = ("immediate", "off")
# Which plan cap clamps which setting (phase 12 4.4), and the cap's unit for the refusal.
CAPS = {
    "group_dm_max_members": ("chat_group_dm_max_members", "people"),
    "mention_all_per_day": ("chat_all_mentions_per_day", "per day"),
    "retention_days": ("chat_history_days", "days"),
}

RANGE_ERROR = "Enter a number from {min} to {max}."
CAP_ERROR = "Your plan allows at most {max} {unit}."
DEFAULT_PRIVATE = "Default channels must be public channels."
UNKNOWN = "Unknown setting."

for _key, _default in DEFAULTS.items():
    if _key == "default_channels":
        continue  # `chat_default_channels` is phase 00's (comma-separated ids, such as "11")
    if isinstance(_default, bool):
        _spec = SettingSpec(f"chat_{_key}", write_permission=MANAGE, kind="bool", default=_default, section=SECTION)
    elif _key == "email_default":
        _spec = SettingSpec(
            f"chat_{_key}", write_permission=MANAGE, kind="enum", default=_default, choices=EMAIL_CHOICES,
            section=SECTION,
        )  # fmt: skip
    else:
        low, high = RANGES[_key]
        _spec = SettingSpec(
            f"chat_{_key}", write_permission=MANAGE, kind="int", default=_default, minimum=low, maximum=high,
            section=SECTION,
        )  # fmt: skip
    register_setting(_spec)


# --- Reading ----------------------------------------------------------------------------------------------------------


def channel_ids(text: Any) -> list[int]:
    """`chat_default_channels` as ids ("11,12" -> [11, 12])."""
    out: list[int] = []
    for part in str(text or "").split(","):
        part = part.strip()
        if part.isdigit() and int(part) not in out:
            out.append(int(part))
    return out


def stored(db: Session, organization_id: int) -> dict[str, Any]:
    """The workspace's own values (the `settings` block of 6.9)."""
    values: dict[str, Any] = {}
    for key in DEFAULTS:
        if key == "default_channels":
            values[key] = channel_ids(get_value(db, organization_id, "chat_default_channels"))
        else:
            values[key] = get_value(db, organization_id, f"chat_{key}")
    return values


def plan_block(db: Session, organization_id: int) -> dict[str, Any]:
    """The `plan` block of 6.9: the three caps and the two chat features."""
    caps = plans.effective_caps(db, organization_id)
    return {
        "history_days": caps.get("chat_history_days"),
        "all_mentions_per_day": caps.get("chat_all_mentions_per_day"),
        "group_dm_max_members": caps.get("chat_group_dm_max_members"),
        "email": plans.feature_enabled(db, organization_id, "chat.email"),
        "push": plans.feature_enabled(db, organization_id, "chat.push"),
    }


def effective(values: dict[str, Any], plan: dict[str, Any]) -> dict[str, Any]:
    """The same keys after the plan's caps and features (phase 12 4.4: min(setting, cap); "Keep messages for" 0 =
    for ever is only allowed without a cap, so it becomes the cap)."""
    out = dict(values)
    if plan["group_dm_max_members"] is not None:
        out["group_dm_max_members"] = min(int(values["group_dm_max_members"]), int(plan["group_dm_max_members"]))
    if plan["all_mentions_per_day"] is not None:
        out["mention_all_per_day"] = min(int(values["mention_all_per_day"]), int(plan["all_mentions_per_day"]))
    if plan["history_days"] is not None:
        cap = int(plan["history_days"])
        days = int(values["retention_days"])
        out["retention_days"] = cap if days == 0 else min(days, cap)
    if not plan["email"]:
        out["email_default"] = "off"
    if not plan["push"]:
        out["push_default"] = False
    return out


@dataclass(frozen=True)
class ChatConfig:
    """What the chat service needs on every call: the effective settings and the plan block."""

    values: dict[str, Any]
    plan: dict[str, Any]

    def __getitem__(self, key: str) -> Any:
        return self.values[key]


def config(db: Session, organization_id: int) -> ChatConfig:
    """The effective settings, read once per session (requests are short; workers make a session per job)."""
    cache: dict[int, ChatConfig] = db.info.setdefault("chat_config", {})
    found = cache.get(organization_id)
    if found is None:
        plan = plan_block(db, organization_id)
        found = cache[organization_id] = ChatConfig(effective(stored(db, organization_id), plan), plan)
    return found


def forget(db: Session) -> None:
    db.info.pop("chat_config", None)


# --- Saving (PUT /chat/settings) --------------------------------------------------------------------------------------


def _invalid(key: str, message: str, **extra: Any) -> ApiError:
    return ApiError(
        400, "validation_error", "Check the highlighted fields.", {"field": key, "fields": {key: message}, **extra}
    )


def _check_int(key: str, value: Any, plan: dict[str, Any]) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        low, high = RANGES[key]
        raise _invalid(key, RANGE_ERROR.format(min=low, max=f"{high:,}"))
    low, high = RANGES[key]
    cap_key, unit = CAPS.get(key, (None, ""))
    cap = None
    if cap_key == "chat_history_days":
        cap = plan["history_days"]
        if cap is not None:
            low = 1  # 0 (for ever) only without a cap (phase 12 4.4)
    elif cap_key == "chat_all_mentions_per_day":
        cap = plan["all_mentions_per_day"]
    elif cap_key == "chat_group_dm_max_members":
        cap = plan["group_dm_max_members"]
    if cap is not None and value > int(cap) and value <= high:
        raise _invalid(key, CAP_ERROR.format(max=f"{int(cap):,}", unit=unit), max=int(cap))
    if not low <= value <= high:
        raise _invalid(key, RANGE_ERROR.format(min=low, max=f"{high:,}"))
    return value


def update(db: Session, organization_id: int, user_id: int, body: dict[str, Any], public_channel_ids: set[int]) -> None:
    """Check every given key (400 at the first bad one), store the changed ones and audit `chat_settings.update` with
    the changed keys' before and after (4.14). `public_channel_ids`: the channels that may be default."""
    plan = plan_block(db, organization_id)
    current = stored(db, organization_id)
    wanted: dict[str, Any] = {}
    for key, value in body.items():
        if key not in DEFAULTS:
            raise _invalid(key, UNKNOWN)
        if value is None:
            continue
        if key in RANGES:
            wanted[key] = _check_int(key, value, plan)
        elif key == "email_default":
            if value not in EMAIL_CHOICES:
                raise _invalid(key, "Pick one of the options.")
            wanted[key] = value
        elif key == "default_channels":
            ids = [int(v) for v in value] if isinstance(value, list) else None
            if ids is None or any(i not in public_channel_ids for i in ids):
                raise _invalid(key, DEFAULT_PRIVATE)
            wanted[key] = list(dict.fromkeys(ids))
        else:
            if not isinstance(value, bool):
                raise _invalid(key, "Use true or false.")
            wanted[key] = value
    before: dict[str, Any] = {}
    after: dict[str, Any] = {}
    for key, value in wanted.items():
        if current[key] == value:
            continue
        before[key], after[key] = current[key], value
        if key == "default_channels":
            put_setting(db, organization_id, user_id, "chat_default_channels", ",".join(str(i) for i in value))
        elif isinstance(value, bool):
            put_setting(db, organization_id, user_id, f"chat_{key}", "true" if value else "false")
        else:
            put_setting(db, organization_id, user_id, f"chat_{key}", str(value))
    if after:
        audit.write(db, organization_id=organization_id, action="update", entity_type="chat_settings",
                    entity_id=organization_id, before=before, after=after)  # fmt: skip
    forget(db)


def set_default_channels(db: Session, organization_id: int, user_id: int, ids: list[int]) -> None:
    """Store the default channel list (setup, archiving a default channel)."""
    put_setting(db, organization_id, user_id, "chat_default_channels", ",".join(str(i) for i in ids))
    forget(db)
