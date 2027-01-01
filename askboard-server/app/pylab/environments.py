"""Runtime environments (plan 11 sections 3.22, 4.7, 6.2 and 6.3).

An environment names a Python version, a package list and resource limits. Each workspace has one default ("Default",
made with the workspace); a run that names no environment uses it.

**This build doesn't build an image per environment** (the lead's design decision; section 9 of the plan leaves builds
open): the Docker socket proxy refuses image builds, and runs have no network to install packages from. So:

- every environment runs the base sandbox image (`settings.pylab_image`), and is `ready` the moment it is saved;
- `packages` may pin only packages the base image already has, at the image's own versions (`name==version`, checked
  against pylab-runtime/requirements.txt by app.pylab.packages); anything else is refused with a 400 that names it;
- the Python version is the image's, 3.12;
- `network_policy` other than "none" and any `allowed_hosts` are refused: "Python editor runs have no network." (4.7);
- resource limits are capped at the platform ceilings of the guardrails (python_timeout_seconds at most 10,
  python_memory_mb at most 512, app/governance/settings.py); the workspace's own guardrails cap them again per run
  (app.pylab.limits).

The default can't be deleted, nor can an environment saved scripts use ("Move its scripts to another environment
first."). Every change is written to the audit log as entity type `python_environment`.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core import audit, clock
from app.core.envelope import REQUIRED, ApiError, not_found, validation_error
from app.governance.settings import PY_MEMORY_MAX, PY_TIMEOUT_MAX
from app.models.python_lab import DEFAULT_RESOURCE_LIMITS, PythonLabEnvironment, PythonLabScript
from app.pylab import packages
from app.pylab.defaults import default_environment

PYTHON_VERSIONS = ("3.12",)
MAX_NAME = 100
MAX_DESCRIPTION = 2000
MAX_PACKAGES = 100
# Resource ceilings: timeout and memory are the guardrails' own maximums; CPU and output size are the platform's.
LIMIT_RANGES: dict[str, tuple[float, float]] = {
    "cpu": (0.1, 2.0),
    "memory_mb": (128, PY_MEMORY_MAX),
    "timeout_seconds": (1, PY_TIMEOUT_MAX),
    "max_output_mb": (1, int(DEFAULT_RESOURCE_LIMITS["max_output_mb"])),
}

NAME_TAKEN = "An environment with this name already exists."
NAME_TOO_LONG = f"Use at most {MAX_NAME} characters."
DESCRIPTION_TOO_LONG = f"Use at most {MAX_DESCRIPTION:,} characters."
WRONG_PYTHON = "The Python editor runs Python 3.12."
NO_NETWORK = "Python editor runs have no network."
PACKAGE_FORM = "Write each package as name==version, for example {example}."
PACKAGE_UNKNOWN = "{name} isn't in the Python editor image. Environments can pin only the packages it already has."
PACKAGE_VERSION = "{name} is available only at version {version} in the Python editor."
PACKAGE_TWICE = "{name} is listed twice."
TOO_MANY_PACKAGES = f"Pin at most {MAX_PACKAGES} packages."
NO_PACKAGE_LIST = "The Python editor image's package list isn't available, so packages can't be pinned yet."
LIMIT_NUMBER = "Enter a number."
IN_USE_DEFAULT = "This is the workspace's default environment. Make another environment the default first."
IN_USE_SCRIPTS = "Move its scripts to another environment first."
BUILD_LOG = (
    "No build needed: this environment runs the Python editor image {image}"
    " ({count} package(s) pinned at the image's own versions)."
)

_PIN = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*==\s*([A-Za-z0-9.+!_-]+)\s*$")


def iso(value: datetime | None) -> str | None:
    """UTC with microseconds, ending in Z (plan 11 4.14)."""
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ") if value else None


# --- Reading -----------------------------------------------------------------------------------------------------


def get_row(db: Session, environment_id: int) -> PythonLabEnvironment:
    """One environment of the current workspace; anything else is 404."""
    row = db.get(PythonLabEnvironment, environment_id) if environment_id > 0 else None
    if row is None or row.organization_id != db.info.get("organization_id"):
        raise not_found()
    return row


def script_counts(db: Session, ids: list[int]) -> dict[int, int]:
    if not ids:
        return {}
    rows = db.execute(
        select(PythonLabScript.environment_id, func.count())
        .where(PythonLabScript.environment_id.in_(ids))
        .group_by(PythonLabScript.environment_id)
    )
    return {int(env_id): int(count) for env_id, count in rows if env_id is not None}


def resource_limits(row: PythonLabEnvironment) -> dict[str, Any]:
    stored = {**DEFAULT_RESOURCE_LIMITS, **(row.resource_limits or {})}
    return {key: stored[key] for key in ("cpu", "memory_mb", "timeout_seconds", "max_output_mb")}


def out(row: PythonLabEnvironment, script_count: int, *, detail: bool = False) -> dict[str, Any]:
    """The 6.2 item, keys in the plan's order; the detail (GET one, create, edit) adds the image and build log."""
    body: dict[str, Any] = {
        "name": row.name,
        "description": row.description,
        "python_version": row.python_version,
        "packages": list(row.packages or []),
        "resource_limits": resource_limits(row),
        "network_policy": row.network_policy,
        "allowed_hosts": list(row.allowed_hosts or []),
        "id": row.id,
        "status": row.status,
        "is_default": row.is_default,
        "is_system": row.is_system,
        "built_at": iso(row.built_at),
        "script_count": script_count,
        "created_at": iso(row.created_at),
        "updated_at": iso(row.updated_at),
    }
    if detail:
        body["image_tag"] = row.image_tag
        body["build_log"] = row.build_log
        body["created_by"] = row.created_by
    return body


def detail(db: Session, row: PythonLabEnvironment) -> dict[str, Any]:
    return out(row, script_counts(db, [row.id]).get(row.id, 0), detail=True)


def listing(db: Session, organization_id: int, *, page: int, page_size: int) -> tuple[list[dict[str, Any]], int]:
    """The default first, then by name (6.2). A workspace that somehow lacks a default gets one here."""
    default_environment(db, organization_id)
    db.commit()
    total = int(db.scalar(select(func.count()).select_from(PythonLabEnvironment)) or 0)
    rows = list(
        db.scalars(
            select(PythonLabEnvironment)
            .order_by(
                PythonLabEnvironment.is_default.desc(), func.lower(PythonLabEnvironment.name), PythonLabEnvironment.id
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    counts = script_counts(db, [r.id for r in rows])
    return [out(r, counts.get(r.id, 0)) for r in rows], total


# --- Checking a body ---------------------------------------------------------------------------------------------


def _name_taken(db: Session, name: str, exclude_id: int | None) -> bool:
    stmt = select(PythonLabEnvironment.id).where(func.lower(PythonLabEnvironment.name) == name.lower())
    if exclude_id is not None:
        stmt = stmt.where(PythonLabEnvironment.id != exclude_id)
    return db.scalar(stmt) is not None


def _clean_name(db: Session, raw: Any, exclude_id: int | None = None) -> str:
    name = str(raw or "").strip()
    if not name:
        raise validation_error({"name": REQUIRED})
    if len(name) > MAX_NAME:
        raise validation_error({"name": NAME_TOO_LONG})
    if _name_taken(db, name, exclude_id):
        raise ApiError(409, "name_taken", NAME_TAKEN, {"fields": {"name": NAME_TAKEN}})
    return name


def _clean_description(raw: Any) -> str | None:
    text = str(raw or "").strip()
    if len(text) > MAX_DESCRIPTION:
        raise validation_error({"description": DESCRIPTION_TOO_LONG})
    return text or None


def _package_refused(message: str, name: str | None = None) -> ApiError:
    details: dict[str, Any] = {"fields": {"packages": message}}
    if name is not None:
        details["package"] = name
    return ApiError(400, "package_not_available", message, details)


def clean_packages(raw: Any) -> list[str]:
    """`name==version` pins of packages the base image has, at its versions; stored as `canonical==version`."""
    if raw is None:
        return []
    items = raw.splitlines() if isinstance(raw, str) else raw
    if not isinstance(items, list):
        raise validation_error({"packages": "Send a list of name==version strings."})
    wanted = [str(item).strip() for item in items if str(item or "").strip()]
    if len(wanted) > MAX_PACKAGES:
        raise validation_error({"packages": TOO_MANY_PACKAGES})
    if not wanted:
        return []
    base = packages.base_packages()
    if not base:
        raise _package_refused(NO_PACKAGE_LIST)
    example = f"pandas=={base['pandas']}" if "pandas" in base else "pandas==2.2.3"
    out: list[str] = []
    seen: set[str] = set()
    for item in wanted:
        match = _PIN.match(item)
        if match is None:
            raise _package_refused(PACKAGE_FORM.format(example=example))
        name, version = packages.canonical(match.group(1)), match.group(2)
        if name in seen:
            raise _package_refused(PACKAGE_TWICE.format(name=name), name)
        if name not in base:
            raise _package_refused(PACKAGE_UNKNOWN.format(name=name), name)
        if version != base[name]:
            raise _package_refused(PACKAGE_VERSION.format(name=name, version=base[name]), name)
        seen.add(name)
        out.append(f"{name}=={version}")
    return out


def clean_limits(raw: Any, current: dict[str, Any] | None = None) -> dict[str, Any]:
    """CPU, memory, time and output limits, merged over the current ones and capped at the ceilings (not refused:
    the form's values may come from an environment saved under a higher ceiling, as the Default's 600 s)."""
    merged: dict[str, Any] = {**DEFAULT_RESOURCE_LIMITS, **(current or {})}
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise validation_error({"resource_limits": "Send cpu, memory_mb, timeout_seconds and max_output_mb."})
    errors: dict[str, str] = {}
    for key, (low, high) in LIMIT_RANGES.items():
        value = raw.get(key, merged.get(key))
        if value is None or isinstance(value, bool):
            errors[f"resource_limits.{key}"] = LIMIT_NUMBER
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            errors[f"resource_limits.{key}"] = LIMIT_NUMBER
            continue
        if number != number:  # NaN
            errors[f"resource_limits.{key}"] = LIMIT_NUMBER
            continue
        number = max(low, min(high, number))
        merged[key] = round(number, 2) if key == "cpu" else int(number)
    if errors:
        raise validation_error(errors)
    return {key: merged[key] for key in LIMIT_RANGES}


def _check_network(body: dict[str, Any]) -> None:
    policy = body.get("network_policy")
    hosts = body.get("allowed_hosts")
    if (policy not in (None, "", "none")) or (hosts not in (None, "") and hosts != []):
        raise ApiError(400, "not_supported", NO_NETWORK)


def _check_python(raw: Any) -> str:
    version = str(raw or "3.12").strip()
    if version not in PYTHON_VERSIONS:
        raise validation_error({"python_version": WRONG_PYTHON})
    return version


def _mark_ready(row: PythonLabEnvironment) -> None:
    """Saved means ready: the base image already has every package an environment may pin."""
    image = get_settings().pylab_image
    row.status = "ready"
    row.image_tag = image
    row.built_at = clock.now()
    row.build_log = BUILD_LOG.format(image=image, count=len(row.packages or []))


# --- Changes -----------------------------------------------------------------------------------------------------


def _audit_view(row: PythonLabEnvironment) -> dict[str, Any]:
    return {"name": row.name, "python_version": row.python_version, "packages": list(row.packages or []),
            "resource_limits": resource_limits(row), "is_default": row.is_default}  # fmt: skip


def _audit(db: Session, row: PythonLabEnvironment, action: str, before: dict[str, Any] | None) -> None:
    audit.write(db, organization_id=row.organization_id, action=action, entity_type="python_environment",
                entity_id=row.id, before=before, after=None if action == "delete" else _audit_view(row))  # fmt: skip


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as err:  # two saves with the same name at once
        db.rollback()
        raise ApiError(409, "name_taken", NAME_TAKEN, {"fields": {"name": NAME_TAKEN}}) from err


def create(db: Session, organization_id: int, user_id: int, body: dict[str, Any]) -> PythonLabEnvironment:
    """201 with the environment, ready at once (6.3; no image build in this build)."""
    _check_network(body)
    default_environment(db, organization_id)  # so the workspace's first environment isn't made the default by mistake
    row = PythonLabEnvironment(
        organization_id=organization_id,
        name=_clean_name(db, body.get("name")),
        description=_clean_description(body.get("description")),
        python_version=_check_python(body.get("python_version")),
        packages=clean_packages(body.get("packages")),
        resource_limits=clean_limits(body.get("resource_limits")),
        network_policy="none",
        allowed_hosts=[],
        is_default=False,
        is_system=False,
        created_by=user_id,
    )
    _mark_ready(row)
    db.add(row)
    db.flush()
    _audit(db, row, "create", None)
    _commit(db)
    return row


def patch(db: Session, row: PythonLabEnvironment, body: dict[str, Any]) -> PythonLabEnvironment:
    """Change the fields sent. A new package list or Python version would rebuild; here it is checked and ready."""
    _check_network(body)
    before = _audit_view(row)
    if "name" in body:
        row.name = _clean_name(db, body.get("name"), row.id)
    if "description" in body:
        row.description = _clean_description(body.get("description"))
    rebuild = False
    if "python_version" in body:
        version = _check_python(body.get("python_version"))
        rebuild = rebuild or version != row.python_version
        row.python_version = version
    if "packages" in body:
        pins = clean_packages(body.get("packages"))
        rebuild = rebuild or pins != list(row.packages or [])
        row.packages = pins
    if "resource_limits" in body:
        row.resource_limits = clean_limits(body.get("resource_limits"), row.resource_limits)
    if rebuild or row.status != "ready":
        _mark_ready(row)
    db.flush()
    _audit(db, row, "update", before)
    _commit(db)
    return row


def delete(db: Session, row: PythonLabEnvironment) -> None:
    """409 `environment_in_use` for the default and for one saved scripts use."""
    if row.is_default:
        raise ApiError(409, "environment_in_use", IN_USE_DEFAULT)
    used = script_counts(db, [row.id]).get(row.id, 0)
    if used:
        raise ApiError(409, "environment_in_use", IN_USE_SCRIPTS, {"script_count": used})
    before = _audit_view(row)
    _audit(db, row, "delete", before)
    db.delete(row)
    db.commit()


def set_default(db: Session, row: PythonLabEnvironment) -> PythonLabEnvironment:
    """Move the default flag to this environment (one default per workspace: the old flag goes first)."""
    if row.is_default:
        return row
    if row.status != "ready":
        raise ApiError(409, "environment_not_ready", f"The {row.name} environment is still being built.")
    db.execute(
        update(PythonLabEnvironment)
        .where(PythonLabEnvironment.is_default.is_(True), PythonLabEnvironment.id != row.id)
        .values(is_default=False)
        .execution_options(synchronize_session="fetch")
    )
    db.flush()
    row.is_default = True
    db.flush()
    audit.write(db, organization_id=row.organization_id, action="set_default", entity_type="python_environment",
                entity_id=row.id, after=_audit_view(row))  # fmt: skip
    db.commit()
    return row
