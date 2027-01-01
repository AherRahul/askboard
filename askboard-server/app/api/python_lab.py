"""Python Lab, everything but runs (plan 11 sections 4.6, 4.7, 4.10 to 4.13 and 6.1 to 6.5, 6.12, 6.14, 6.15):
the limits line, runtime environments, live checks, Black formatting, saved scripts and their versions, and saving
a table output as a dataset.

| Route | Needs (`python_lab.` dropped) |
|---|---|
| `GET /python-lab/limits[?environment_id=]` | run.execute |
| `GET /python-lab/environments`, `GET /python-lab/environments/{id}` | run.execute or environment.view |
| `POST /python-lab/environments` | environment.create |
| `PATCH /python-lab/environments/{id}` | environment.edit |
| `DELETE /python-lab/environments/{id}` | environment.delete |
| `POST /python-lab/environments/{id}/set-default` | environment.set_default |
| `POST /python-lab/validate`, `POST /python-lab/format` | run.execute |
| `GET /python-lab/scripts`, `GET .../scripts/{id}[?version=]`, `GET .../scripts/{id}/versions` | script.view |
| `POST /python-lab/scripts` | script.create |
| `PATCH /python-lab/scripts/{id}`, `POST /python-lab/scripts/{id}/versions` | script.edit |
| `DELETE /python-lab/scripts/{id}` | script.delete |
| `POST /python-lab/artifacts/{artifact_id}/dataset` | artifact.save_dataset and `datasets.manage` |

Each right also needs its part of the workspace's "Python Lab" feature switched on (403 `feature_disabled`, phase 07).
Another workspace's environment, script or artifact is 404. Runs, jobs, logs and artifacts are in
app/api/python_lab_runs.py.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import Auth, check_permission, get_db, require, require_any
from app.core.envelope import ERROR_RESPONSES, Envelope, PagedEnvelope, ok
from app.datasets import service as dataset_service
from app.datasets.schemas import DatasetDetail
from app.pylab import checks, datasets, environments, formatting, limits, scripts
from app.pylab.defaults import default_environment
from app.pylab.schemas import (
    PyLabCodeIn,
    PyLabEnvironmentIn,
    PyLabEnvironmentOut,
    PyLabFormatOut,
    PyLabLimitsOut,
    PyLabRecordDeleted,
    PyLabSaveDatasetIn,
    PyLabScriptIn,
    PyLabScriptItem,
    PyLabScriptOut,
    PyLabScriptVersionIn,
    PyLabScriptVersionOut,
    PyLabValidateOut,
)

router = APIRouter(prefix="/python-lab", tags=["python editor"], responses=ERROR_RESPONSES)

RUN = "python_lab.run.execute"
ENV_VIEW = "python_lab.environment.view"
ENV_CREATE = "python_lab.environment.create"
ENV_EDIT = "python_lab.environment.edit"
ENV_DELETE = "python_lab.environment.delete"
ENV_DEFAULT = "python_lab.environment.set_default"
SCRIPT_VIEW = "python_lab.script.view"
SCRIPT_CREATE = "python_lab.script.create"
SCRIPT_EDIT = "python_lab.script.edit"
SCRIPT_DELETE = "python_lab.script.delete"
SAVE_DATASET = "python_lab.artifact.save_dataset"


# --- Limits (6.1) ------------------------------------------------------------------------------------------------


@router.get("/limits", name="python_lab_limits", response_model=Envelope[PyLabLimitsOut])
def python_lab_limits(
    environment_id: int | None = Query(None, description="The tab's environment; the default when left out"),
    auth: Auth = Depends(require(RUN)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """The effective limits of a run (4.12), which the run row lists: time, memory, code size, runs at once."""
    if environment_id is not None:
        env = environments.get_row(db, environment_id)
    else:
        env = default_environment(db, auth.org_id)
        db.commit()
    manage = auth.can(ENV_CREATE) or auth.can(ENV_EDIT)
    return ok(limits.effective(db, auth.org_id, env, can_manage_environments=manage).out())


# --- Environments (6.2, 6.3) -------------------------------------------------------------------------------------


@router.get("/environments", name="python_lab_environments", response_model=PagedEnvelope[PyLabEnvironmentOut])
def python_lab_environments(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    auth: Auth = Depends(require_any(RUN, ENV_VIEW)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """The default first, then by name, with `script_count` (6.2)."""
    items, total = environments.listing(db, auth.org_id, page=page, page_size=page_size)
    return ok(items, meta={"page": page, "page_size": page_size, "total": total})


@router.post(
    "/environments", name="python_lab_environments_create", response_model=Envelope[PyLabEnvironmentOut],
    status_code=201,
)  # fmt: skip
def python_lab_environments_create(
    body: PyLabEnvironmentIn, auth: Auth = Depends(require(ENV_CREATE)), db: Session = Depends(get_db)
) -> JSONResponse:
    """Ready at once: packages must be ones the base image has, at its versions (no per-environment image build)."""
    row = environments.create(db, auth.org_id, auth.user.id, body.model_dump())
    return ok(environments.detail(db, row), status_code=201)


@router.get(
    "/environments/{environment_id}", name="python_lab_environments_get", response_model=Envelope[PyLabEnvironmentOut]
)
def python_lab_environments_get(
    environment_id: int, _: Auth = Depends(require_any(RUN, ENV_VIEW)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(environments.detail(db, environments.get_row(db, environment_id)))


@router.patch(
    "/environments/{environment_id}", name="python_lab_environments_update",
    response_model=Envelope[PyLabEnvironmentOut],
)  # fmt: skip
def python_lab_environments_update(
    environment_id: int,
    body: PyLabEnvironmentIn,
    _: Auth = Depends(require(ENV_EDIT)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    row = environments.patch(db, environments.get_row(db, environment_id), body.model_dump(exclude_unset=True))
    return ok(environments.detail(db, row))


@router.delete(
    "/environments/{environment_id}", name="python_lab_environments_delete", response_model=Envelope[PyLabRecordDeleted]
)
def python_lab_environments_delete(
    environment_id: int, _: Auth = Depends(require(ENV_DELETE)), db: Session = Depends(get_db)
) -> JSONResponse:
    """409 `environment_in_use` for the default and for one saved scripts use."""
    environments.delete(db, environments.get_row(db, environment_id))
    return ok({"id": environment_id, "deleted": True})


@router.post(
    "/environments/{environment_id}/set-default", name="python_lab_environments_set_default",
    response_model=Envelope[PyLabEnvironmentOut],
)  # fmt: skip
def python_lab_environments_set_default(
    environment_id: int, _: Auth = Depends(require(ENV_DEFAULT)), db: Session = Depends(get_db)
) -> JSONResponse:
    row = environments.set_default(db, environments.get_row(db, environment_id))
    return ok(environments.detail(db, row))


# --- Validate and Format (6.4, 6.5) ------------------------------------------------------------------------------


@router.post("/validate", name="python_lab_validate", response_model=Envelope[PyLabValidateOut])
def python_lab_validate(body: PyLabCodeIn, _: Auth = Depends(require(RUN))) -> JSONResponse:
    """Live checks (4.6). Every environment runs the base image here, so `environment_id` changes nothing."""
    return ok(checks.validate(body.code))


@router.post("/format", name="python_lab_format", response_model=Envelope[PyLabFormatOut])
def python_lab_format(body: PyLabCodeIn, _: Auth = Depends(require(RUN))) -> JSONResponse:
    """Black with its defaults; 400 `invalid_code` "Format needs valid Python: {message} (line {n})."."""
    return ok({"code": formatting.format_code(body.code)})


# --- Scripts and versions (6.14, 6.15) ---------------------------------------------------------------------------


@router.get("/scripts", name="python_lab_scripts", response_model=PagedEnvelope[PyLabScriptItem])
def python_lab_scripts(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    q: str = Query("", max_length=255, description="Matches the name and the description"),
    _: Auth = Depends(require(SCRIPT_VIEW)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    items, total = scripts.listing(db, q=q, page=page, page_size=page_size)
    return ok(items, meta={"page": page, "page_size": page_size, "total": total})


@router.post("/scripts", name="python_lab_scripts_create", response_model=Envelope[PyLabScriptOut], status_code=201)
def python_lab_scripts_create(
    body: PyLabScriptIn, auth: Auth = Depends(require(SCRIPT_CREATE)), db: Session = Depends(get_db)
) -> JSONResponse:
    """Save Script (3.15): version 1. 409 `name_taken` "A script with this name already exists."."""
    row = scripts.create(db, auth.org_id, auth.user.id, body.model_dump())
    return ok(scripts.out(db, row), status_code=201)


@router.get("/scripts/{script_id}", name="python_lab_scripts_get", response_model=Envelope[PyLabScriptOut])
def python_lab_scripts_get(
    script_id: int,
    version: int | None = Query(None, ge=1, description="Open this version's code instead of the current one"),
    _: Auth = Depends(require(SCRIPT_VIEW)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    row = scripts.get_row(db, script_id)
    return ok(scripts.version_out(db, row, version) if version is not None else scripts.out(db, row))


@router.patch("/scripts/{script_id}", name="python_lab_scripts_update", response_model=Envelope[PyLabScriptOut])
def python_lab_scripts_update(
    script_id: int, body: PyLabScriptIn, auth: Auth = Depends(require(SCRIPT_EDIT)), db: Session = Depends(get_db)
) -> JSONResponse:
    """Name, description and environment; no new version (code changes go through POST .../versions)."""
    sent = body.model_dump(exclude_unset=True)
    fields: dict[str, Any] = {key: sent[key] for key in ("name", "description", "environment_id") if key in sent}
    row = scripts.patch(db, scripts.get_row(db, script_id), auth.user.id, fields)
    return ok(scripts.out(db, row))


@router.delete("/scripts/{script_id}", name="python_lab_scripts_delete", response_model=Envelope[PyLabRecordDeleted])
def python_lab_scripts_delete(
    script_id: int, _: Auth = Depends(require(SCRIPT_DELETE)), db: Session = Depends(get_db)
) -> JSONResponse:
    """Its versions are deleted too."""
    scripts.delete(db, scripts.get_row(db, script_id))
    return ok({"id": script_id, "deleted": True})


@router.get(
    "/scripts/{script_id}/versions", name="python_lab_scripts_versions",
    response_model=Envelope[list[PyLabScriptVersionOut]],
)  # fmt: skip
def python_lab_scripts_versions(
    script_id: int, _: Auth = Depends(require(SCRIPT_VIEW)), db: Session = Depends(get_db)
) -> JSONResponse:
    return ok(scripts.versions(db, scripts.get_row(db, script_id)))


@router.post(
    "/scripts/{script_id}/versions", name="python_lab_scripts_save_version", response_model=Envelope[PyLabScriptOut],
    status_code=201,
)  # fmt: skip
def python_lab_scripts_save_version(
    script_id: int,
    body: PyLabScriptVersionIn,
    auth: Auth = Depends(require(SCRIPT_EDIT)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Save again: the code becomes the next version (the earlier ones are kept)."""
    row = scripts.save_version(db, scripts.get_row(db, script_id), auth.user.id, body.model_dump(exclude_unset=True))
    return ok(scripts.out(db, row), status_code=201)


# --- Save an output as a dataset (6.12) --------------------------------------------------------------------------


@router.post(
    "/artifacts/{artifact_id}/dataset", name="python_lab_artifacts_save_dataset",
    response_model=Envelope[DatasetDetail], status_code=201,
)  # fmt: skip
def python_lab_artifacts_save_dataset(
    artifact_id: str,
    body: PyLabSaveDatasetIn,
    auth: Auth = Depends(require(SAVE_DATASET)),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """201 with the Phase 03 dataset; 400 `not_a_table`, 410 `artifact_expired`, 409 `name_taken`."""
    check_permission(auth, datasets.DATASETS_MANAGE)
    dataset = datasets.save_as_dataset(db, auth, artifact_id, body.model_dump())
    return ok(dataset_service.detail_out(db, dataset), status_code=201)
