"""Workspace numbers, settings registry and the plan card stub (plan 4.12, 5.11 and 6.2)."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.crypto import get_keyring
from app.core.redis import get_redis
from app.models import Membership, Role, WorkspaceSetting
from app.schemas import ActivityDay, SettingOut, StatsCounts, StatsOut

STATS_CACHE_SECONDS = 60


# --- Stats ------------------------------------------------------------------------------------
# Later phases plug in their counts and the query activity (phase 02's query history).

CountSource = Callable[[Session], int]
COUNT_SOURCES: dict[str, CountSource] = {}
ActivitySource = Callable[[Session, int], list[ActivityDay]]
_activity_source: ActivitySource | None = None
AverageSource = Callable[[Session], int]
_average_source: AverageSource | None = None


def register_count(name: str, source: CountSource) -> None:
    COUNT_SOURCES[name] = source


def register_activity(source: ActivitySource) -> None:
    global _activity_source
    _activity_source = source


def register_average(source: AverageSource) -> None:
    """Home's AVERAGE RUN TIME (phase 02: the mean duration of the last 30 days' runs)."""
    global _average_source
    _average_source = source


def _count_members(db: Session) -> int:
    return int(db.scalar(select(func.count()).select_from(Membership).where(Membership.is_active.is_(True))) or 0)


def _count_roles(db: Session) -> int:
    return int(db.scalar(select(func.count()).select_from(Role).where(Role.is_active.is_(True))) or 0)


def compute_stats(db: Session, organization_id: int) -> StatsOut:
    """Counts for Home. The session is already scoped to the organization."""
    counts = {"dashboards": 0, "charts": 0, "datasets": 0, "databases": 0, "saved_queries": 0}
    for name, source in COUNT_SOURCES.items():
        counts[name] = source(db)
    activity = _activity_source(db, organization_id) if _activity_source else []
    total = sum(day.count for day in activity)
    succeeded = sum(day.success for day in activity)
    # 100 when nothing ran (a new workspace); otherwise one decimal, e.g. 50.0 or 66.7.
    success_rate: int | float = 100 if total == 0 else round(succeeded / total * 100, 1)
    return StatsOut(
        stats=StatsCounts(members=_count_members(db), roles=_count_roles(db), **counts),
        activity=activity,
        success_rate=success_rate,
        average_response_time_ms=_average_source(db) if _average_source else 0,
    )


def cached_stats(db: Session, organization_id: int) -> dict[str, object]:
    r = get_redis()
    key = f"stats:{organization_id}"
    cached = r.get(key)
    if cached:
        return dict(json.loads(cached))
    data = compute_stats(db, organization_id).model_dump(mode="json")
    r.setex(key, STATS_CACHE_SECONDS, json.dumps(data))
    return data


def forget_stats(organization_id: int) -> None:
    get_redis().delete(f"stats:{organization_id}")


# --- Settings registry ------------------------------------------------------------------------


@dataclass(frozen=True)
class SettingSpec:
    """A workspace setting (plan 00 5.11, typed by phase 07 5.12). Values are stored as text; `kind` says how
    to read them: int, bool, enum, text or list (a JSON list of strings)."""

    key: str
    write_permission: str = "organization.manage"
    is_secret: bool = False
    kind: str = "text"
    default: Any = None
    minimum: int | None = None
    maximum: int | None = None
    choices: tuple[str, ...] = ()
    max_length: int | None = None
    section: str | None = None  # the Settings section that shows it ("governance", "security"...)
    read_permission: str | None = None  # None: any member may read it
    extra: dict[str, Any] = field(default_factory=dict)


# Each phase registers the keys it owns; phase 00 also holds the two Team chat keys (phase 13).
SETTINGS: dict[str, SettingSpec] = {}


def register_setting(spec: SettingSpec) -> None:
    SETTINGS[spec.key] = spec


register_setting(SettingSpec("chat_default_channels", write_permission="chat.manage"))
register_setting(SettingSpec("chat_setup_done", write_permission="chat.manage"))


def _aad(organization_id: int, key: str) -> str:
    return f"workspace_settings:{organization_id}:{key}"


def _text(spec: SettingSpec, value: Any) -> str | None:
    """A typed value as stored text."""
    if value is None:
        return None
    if spec.kind == "bool":
        return "true" if value else "false"
    if spec.kind == "list":
        return json.dumps(list(value))
    return str(value)


def parse_value(spec: SettingSpec, text: str | None) -> Any:
    """Stored text as the typed value; unreadable or missing text gives the default."""
    if text is None:
        return spec.default
    try:
        if spec.kind == "int":
            return int(text)
        if spec.kind == "bool":
            return text.strip().lower() == "true"
        if spec.kind == "list":
            found = json.loads(text)
            return [str(v) for v in found] if isinstance(found, list) else spec.default
    except ValueError:
        return spec.default
    return text


def check_value(spec: SettingSpec, text: str | None) -> str | None:
    """None when the text is a valid value for this key, otherwise the message shown under the field."""
    if text is None:
        return None  # back to the default
    if spec.kind == "int":
        try:
            number = int(text)
        except ValueError:
            return "Enter a whole number."
        low = spec.minimum if spec.minimum is not None else number
        high = spec.maximum if spec.maximum is not None else number
        if not low <= number <= high:
            return f"Use a value from {low:,} to {high:,}."
    elif spec.kind == "bool":
        if text.strip().lower() not in {"true", "false"}:
            return "Use true or false."
    elif spec.kind == "enum":
        if text not in spec.choices:
            return "Pick one of the options."
    elif spec.kind == "list":
        try:
            found = json.loads(text)
        except ValueError:
            return "Use a JSON list."
        if not isinstance(found, list) or not all(isinstance(v, str) for v in found):
            return "Use a JSON list."
    if spec.max_length is not None and len(text) > spec.max_length:
        return f"Use {spec.max_length:,} characters at most."
    return None


def stored(db: Session, organization_id: int) -> dict[str, WorkspaceSetting]:
    rows = db.scalars(select(WorkspaceSetting).where(WorkspaceSetting.organization_id == organization_id))
    return {row.key: row for row in rows}


def get_value(db: Session, organization_id: int, key: str) -> Any:
    """A registered setting's typed value, or its default (secret settings: read_secret_setting)."""
    spec = SETTINGS[key]
    row = db.get(WorkspaceSetting, (organization_id, key))
    return parse_value(spec, row.value if row is not None else None)


def settings_out(db: Session, can: Callable[[str], bool] | None = None) -> list[SettingOut]:
    """Every registered key, the stored value or the default (is_default), then stored keys nobody registers.
    With `can` (the reader's permission check), keys whose `read_permission` the reader lacks are left out."""
    org_id = db.info.get("organization_id")
    rows = stored(db, org_id) if org_id is not None else {}
    out: list[SettingOut] = []
    for key in sorted(set(SETTINGS) | set(rows)):
        spec, row = SETTINGS.get(key), rows.get(key)
        if can is not None and spec is not None and spec.read_permission and not can(spec.read_permission):
            continue
        if row is not None and row.is_secret:
            # Secret values never leave the server; the UI only learns whether one is set.
            is_set = row.value_encrypted is not None  # a cleared secret keeps its row, as the default again
            out.append(SettingOut(key=key, value=None, is_secret=True, is_set=is_set, is_default=not is_set))
            continue
        if spec is not None and spec.is_secret:
            out.append(SettingOut(key=key, value=None, is_secret=True, is_set=False, is_default=True))
            continue
        value = row.value if row is not None else (_text(spec, spec.default) if spec else None)
        out.append(
            SettingOut(
                key=key,
                value=value,
                is_secret=False,
                is_set=row is not None and row.value is not None,
                is_default=row is None or row.value is None,
            )
        )
    return out


def put_setting(db: Session, organization_id: int, user_id: int, key: str, value: str | None) -> None:
    spec = SETTINGS[key]
    row = db.get(WorkspaceSetting, (organization_id, key))
    if row is None:
        row = WorkspaceSetting(organization_id=organization_id, key=key, is_secret=spec.is_secret)
        db.add(row)
    row.updated_by = user_id
    if spec.is_secret:
        row.value = None
        if value is None:
            row.value_encrypted, row.key_version, row.data_key_version = None, None, None
        else:
            reseal_secret_row(db, row, value)
    else:
        row.value = value


def read_secret_setting(db: Session, organization_id: int, key: str) -> str | None:
    """For later phases (SMTP password, Slack token...)."""
    row = db.get(WorkspaceSetting, (organization_id, key))
    if row is None or row.value_encrypted is None or row.key_version is None:
        return None
    return read_secret_row(db, row)


def read_secret_row(db: Session, row: WorkspaceSetting) -> str:
    """A secret setting's value, whichever key sealed it (phase 07: the workspace data key; earlier rows: the key
    ring directly, until the first key rotation)."""
    assert row.value_encrypted is not None and row.key_version is not None
    aad = _aad(row.organization_id, row.key)
    if row.data_key_version is None:
        return get_keyring().decrypt(row.value_encrypted, row.key_version, aad)
    from app.governance import keys

    return keys.open_sealed(db, row.organization_id, row.value_encrypted, row.data_key_version, aad)


def reseal_secret_row(db: Session, row: WorkspaceSetting, value: str) -> None:
    """Seal a secret setting with the workspace's active data key (writes and key rotation)."""
    from app.governance import keys

    row.value_encrypted, version = keys.seal(db, row.organization_id, value, _aad(row.organization_id, row.key))
    row.key_version = row.data_key_version = version


def rotate_setting_keys(db: Session) -> int:
    """Re-encrypt secret settings still on an older key version. Returns how many rows changed."""
    keyring = get_keyring()
    changed = 0
    rows = db.scalars(
        select(WorkspaceSetting)
        .where(
            WorkspaceSetting.value_encrypted.is_not(None),
            WorkspaceSetting.data_key_version.is_(None),  # rows sealed by a data key: rotate-keys re-wraps the key
            WorkspaceSetting.key_version != keyring.current_version,
        )
        .execution_options(skip_org_scope=True)
    )
    for row in rows:
        assert row.value_encrypted is not None and row.key_version is not None
        aad = _aad(row.organization_id, row.key)
        plain = keyring.decrypt(row.value_encrypted, row.key_version, aad)
        row.value_encrypted, row.key_version = keyring.encrypt(plain, aad)
        changed += 1
    return changed


# Phases 07 and 08 register their keys (kept last: those modules import the names above).
import app.ai.settings  # noqa: E402
import app.chat.settings  # noqa: E402 - phase 13 Team chat keys (plan 13 5.7)
import app.governance.settings  # noqa: E402, F401
