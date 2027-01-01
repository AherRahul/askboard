"""Saved Python scripts and their versions (plan 11 sections 3.15, 3.16, 4.11, 6.14 and 6.15).

A script keeps a name (unique in the workspace, ignoring case: "A script with this name already exists."), a
description, its environment, the current code, the staged DataFrames at save time (`inputs`) and its version number.
Version 1 is written when the script is saved the first time; every later save (`POST /scripts/{id}/versions`) keeps
a `python_lab_script_versions` row and bumps `version`, so earlier versions are kept.
Renaming, a new description or another environment (`PATCH`) makes no new version. Deleting a script deletes its
versions (the foreign key cascades); jobs keep its name and version as text.

Everyone with `python_lab.script.view` sees every script of the workspace (the list has no "mine" filter, 4.11).
Saves, renames and deletes are written to the audit log as entity type `python_script` (the code itself isn't: it
can be long, and the versions keep it).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import audit
from app.core.envelope import REQUIRED, ApiError, not_found, validation_error
from app.models import User
from app.models.python_lab import PythonLabEnvironment, PythonLabScript, PythonLabScriptVersion
from app.pylab import checks
from app.pylab import constants as c
from app.pylab.defaults import default_environment
from app.pylab.environments import iso

MAX_NAME = 255
MAX_DESCRIPTION = 5000
NAME_TAKEN = "A script with this name already exists."
NAME_TOO_LONG = f"Use at most {MAX_NAME} characters."
DESCRIPTION_TOO_LONG = f"Use at most {MAX_DESCRIPTION:,} characters."
NO_ENVIRONMENT = "Pick an environment of this workspace."
INPUTS_LIST = "Send the staged DataFrames as a list."
TOO_MANY_INPUTS = f"A script can stage at most {c.MAX_INPUTS} DataFrames."
ALIAS_RULE = "Each staged DataFrame needs a variable name of letters, digits and underscores."
ALIAS_TWICE = "{alias} is staged twice."
NO_VERSION = "This script has no version {version}."

# The fields of a staged DataFrame record (3.5 step 3, and the job's input fields of 6.7) kept with a script.
INPUT_FIELDS = (
    "alias", "type", "connection_id", "connection_name", "schema", "sql", "row_limit", "dataset_id", "columns",
    "saved_query_id", "params", "artifact_id",
)  # fmt: skip


def like(term: str) -> str:
    """A LIKE pattern that matches the text literally."""
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _people(db: Session, ids: set[int | None]) -> dict[int, str]:
    wanted = {i for i in ids if i is not None}
    if not wanted:
        return {}
    rows = db.execute(select(User.id, User.first_name, User.last_name, User.email).where(User.id.in_(wanted)))
    return {int(uid): (f"{first} {last}".strip() or email) for uid, first, last, email in rows}


def _shape(row: PythonLabScript, people: dict[int, str], *, with_code: bool) -> dict[str, Any]:
    body: dict[str, Any] = {
        "id": row.id,
        "name": row.name,
        "description": row.description,
        "environment_id": row.environment_id,
        "version": row.version,
        "inputs": list(row.inputs or []),
        "created_by": row.created_by,
        "created_by_name": people.get(row.created_by or 0, ""),
        "updated_by": row.updated_by,
        "updated_by_name": people.get(row.updated_by or 0, ""),
        "created_at": iso(row.created_at),
        "updated_at": iso(row.updated_at),
    }
    if with_code:
        body["code"] = row.code
        body["latest_version"] = row.version
    return body


def out(db: Session, row: PythonLabScript) -> dict[str, Any]:
    """The script with its current code."""
    return _shape(row, _people(db, {row.created_by, row.updated_by}), with_code=True)


def version_out(db: Session, row: PythonLabScript, version: int) -> dict[str, Any]:
    """`GET /scripts/{id}?version=n`: the script as it was saved at version n (its code, inputs and environment);
    `latest_version` says what the current one is."""
    if version == row.version:
        return out(db, row)
    found = db.scalar(
        select(PythonLabScriptVersion).where(
            PythonLabScriptVersion.script_id == row.id, PythonLabScriptVersion.version == version
        )
    )
    if found is None:
        raise ApiError(404, "not_found", NO_VERSION.format(version=version))
    body = _shape(row, _people(db, {row.created_by, row.updated_by, found.created_by}), with_code=True)
    body.update(
        {
            "version": found.version,
            "code": found.code,
            "inputs": list(found.inputs or []),
            "environment_id": found.environment_id,
            "latest_version": row.version,
        }
    )
    return body


def listing(db: Session, *, q: str, page: int, page_size: int) -> tuple[list[dict[str, Any]], int]:
    """Newest change first; `q` matches the name and the description (3.16). No code in the items (6.14)."""
    query = select(PythonLabScript)
    term = q.strip()
    if term:
        pattern = like(term)
        query = query.where(or_(PythonLabScript.name.ilike(pattern), PythonLabScript.description.ilike(pattern)))
    total = int(db.scalar(select(func.count()).select_from(query.subquery())) or 0)
    rows = list(
        db.scalars(
            query.order_by(PythonLabScript.updated_at.desc(), PythonLabScript.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    people = _people(db, {r.created_by for r in rows} | {r.updated_by for r in rows})
    return [_shape(r, people, with_code=False) for r in rows], total


def get_row(db: Session, script_id: int) -> PythonLabScript:
    row = db.get(PythonLabScript, script_id) if script_id > 0 else None
    if row is None or row.organization_id != db.info.get("organization_id"):
        raise not_found()
    return row


def versions(db: Session, row: PythonLabScript) -> list[dict[str, Any]]:
    """Every kept version, newest first: `{version, environment_id, created_by, created_by_name, created_at}`."""
    rows = list(
        db.scalars(
            select(PythonLabScriptVersion)
            .where(PythonLabScriptVersion.script_id == row.id)
            .order_by(PythonLabScriptVersion.version.desc())
        )
    )
    people = _people(db, {r.created_by for r in rows})
    return [
        {
            "version": r.version,
            "environment_id": r.environment_id,
            "created_by": r.created_by,
            "created_by_name": people.get(r.created_by or 0, ""),
            "created_at": iso(r.created_at),
            "is_current": r.version == row.version,
        }
        for r in rows
    ]


# --- Checking a body ---------------------------------------------------------------------------------------------


def _name_taken(db: Session, name: str, exclude_id: int | None) -> bool:
    stmt = select(PythonLabScript.id).where(func.lower(PythonLabScript.name) == name.lower())
    if exclude_id is not None:
        stmt = stmt.where(PythonLabScript.id != exclude_id)
    return db.scalar(stmt) is not None


def _taken() -> ApiError:
    return ApiError(409, "name_taken", NAME_TAKEN, {"fields": {"name": NAME_TAKEN}})


def _clean_name(db: Session, raw: Any, exclude_id: int | None = None) -> str:
    name = str(raw or "").strip()
    if not name:
        raise validation_error({"name": REQUIRED})
    if len(name) > MAX_NAME:
        raise validation_error({"name": NAME_TOO_LONG})
    if _name_taken(db, name, exclude_id):
        raise _taken()
    return name


def _clean_description(raw: Any) -> str | None:
    text = str(raw or "").strip()
    if len(text) > MAX_DESCRIPTION:
        raise validation_error({"description": DESCRIPTION_TOO_LONG})
    return text or None


def _clean_code(raw: Any) -> str:
    """Any text up to the run limit; a draft with a syntax error may be saved (it just won't run)."""
    code = "" if raw is None else str(raw)
    if checks.too_large(code) is not None:
        raise ApiError(400, "code_too_large", checks.TOO_LARGE)
    return code


def _environment_id(db: Session, organization_id: int, raw: Any) -> int:
    """The environment named, which must be this workspace's; none named means the workspace's default."""
    if raw in (None, ""):
        return default_environment(db, organization_id).id
    try:
        wanted = int(raw)
    except (TypeError, ValueError):
        raise validation_error({"environment_id": NO_ENVIRONMENT}) from None
    row = db.get(PythonLabEnvironment, wanted) if wanted > 0 else None
    if row is None or row.organization_id != organization_id:
        raise validation_error({"environment_id": NO_ENVIRONMENT})
    return row.id


def clean_inputs(raw: Any) -> list[dict[str, Any]]:
    """The staged DataFrame records: a list of at most 20, each with a unique Python name; other keys are dropped."""
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise validation_error({"inputs": INPUTS_LIST})
    if len(raw) > c.MAX_INPUTS:
        raise validation_error({"inputs": TOO_MANY_INPUTS})
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            raise validation_error({"inputs": INPUTS_LIST})
        alias = str(item.get("alias") or "").strip()
        if not alias.isidentifier() or len(alias) > 64:
            raise validation_error({"inputs": ALIAS_RULE})
        if alias in seen:
            raise validation_error({"inputs": ALIAS_TWICE.format(alias=alias)})
        seen.add(alias)
        out.append({key: item.get(key) for key in INPUT_FIELDS if key in item} | {"alias": alias})
    return out


# --- Changes -----------------------------------------------------------------------------------------------------


def _audit(db: Session, row: PythonLabScript, action: str, before: dict[str, Any] | None = None) -> None:
    after = None if action == "delete" else {
        "name": row.name, "description": row.description, "environment_id": row.environment_id,
        "version": row.version, "input_aliases": [i.get("alias") for i in row.inputs or []],
    }  # fmt: skip
    audit.write(db, organization_id=row.organization_id, action=action, entity_type="python_script",
                entity_id=row.id, before=before, after=after)  # fmt: skip


def _before(row: PythonLabScript) -> dict[str, Any]:
    return {"name": row.name, "description": row.description, "environment_id": row.environment_id,
            "version": row.version}  # fmt: skip


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as err:  # the same name saved twice at once
        db.rollback()
        raise _taken() from err


def _keep_version(db: Session, row: PythonLabScript, user_id: int) -> None:
    db.add(
        PythonLabScriptVersion(
            organization_id=row.organization_id,
            script_id=row.id,
            version=row.version,
            code=row.code,
            inputs=list(row.inputs or []),
            environment_id=row.environment_id,
            created_by=user_id,
        )
    )


def create(db: Session, organization_id: int, user_id: int, body: dict[str, Any]) -> PythonLabScript:
    """Save Script (3.15): 201 with the script at version 1."""
    row = PythonLabScript(
        organization_id=organization_id,
        name=_clean_name(db, body.get("name")),
        description=_clean_description(body.get("description")),
        code=_clean_code(body.get("code")),
        inputs=clean_inputs(body.get("inputs")),
        environment_id=_environment_id(db, organization_id, body.get("environment_id")),
        version=1,
        created_by=user_id,
        updated_by=user_id,
    )
    db.add(row)
    db.flush()
    _keep_version(db, row, user_id)
    _audit(db, row, "create")
    _commit(db)
    return row


def patch(db: Session, row: PythonLabScript, user_id: int, body: dict[str, Any]) -> PythonLabScript:
    """Rename, describe or move to another environment; no new version (6.15)."""
    before = _before(row)
    if "name" in body:
        row.name = _clean_name(db, body.get("name"), row.id)
    if "description" in body:
        row.description = _clean_description(body.get("description"))
    if "environment_id" in body:
        row.environment_id = _environment_id(db, row.organization_id, body.get("environment_id"))
    row.updated_by = user_id
    db.flush()
    _audit(db, row, "update", before)
    _commit(db)
    return row


def save_version(db: Session, row: PythonLabScript, user_id: int, body: dict[str, Any]) -> PythonLabScript:
    """Save again (3.15): the new code (and staged inputs, environment when sent) become version n + 1."""
    if "code" not in body:
        raise validation_error({"code": REQUIRED})
    before = _before(row)
    row.code = _clean_code(body.get("code"))
    if "inputs" in body:
        row.inputs = clean_inputs(body.get("inputs"))
    if "environment_id" in body:
        row.environment_id = _environment_id(db, row.organization_id, body.get("environment_id"))
    row.version = row.version + 1
    row.updated_by = user_id
    db.flush()
    _keep_version(db, row, user_id)
    _audit(db, row, "update", before)
    _commit(db)
    return row


def delete(db: Session, row: PythonLabScript) -> None:
    _audit(db, row, "delete", _before(row))
    db.delete(row)
    db.commit()
