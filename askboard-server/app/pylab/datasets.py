"""Save a table output as a dataset (plan 11 sections 3.17, 4.10 and 6.12): `POST /python-lab/artifacts/{id}/dataset`.

Checks, in this order:

1. rights: `python_lab.artifact.save_dataset` (the route) and `datasets.manage` (here), 403 otherwise;
2. the artifact is this workspace's and from the caller's own run, or the caller holds `python_lab.run.view_all`
   (404 otherwise, as for a missing one);
3. it is a table (`dataframe`): 400 `not_a_table` "Only table results can be saved as a dataset.";
4. it hasn't expired and its file is still there: 410 `artifact_expired`;
5. the name is free in the workspace (Phase 03's rule): 409 `name_taken`.

Then Phase 03's `create_from_artifact` copies the Parquet file into the dataset's own import storage (so the dataset
outlives the artifact), and the reply is 201 with the Phase 03 dataset detail. Datasets have no plan limit in this
build. Saving the same output again under the same name is refused (409); the plan's section 9 leaves updating to a
new save or a workflow.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy.orm import Session

from app.core import audit, clock
from app.core.envelope import ApiError, not_found
from app.datasets import service as datasets
from app.models import Dataset
from app.models.python_lab import PythonLabArtifact, PythonLabJob
from app.pylab import storage

if TYPE_CHECKING:
    from app.api.deps import Auth

VIEW_ALL = "python_lab.run.view_all"
DATASETS_MANAGE = "datasets.manage"
NOT_A_TABLE = "Only table results can be saved as a dataset."
EXPIRED = "This output has expired. Run the script again to make it again."


def visible_artifact(db: Session, auth: Auth, artifact_id: str) -> tuple[PythonLabArtifact, PythonLabJob]:
    """The artifact and its job, when this person may see it: their own run's, or anyone's with view_all."""
    try:
        key = uuid.UUID(str(artifact_id))
    except ValueError:
        raise not_found() from None
    artifact = db.get(PythonLabArtifact, key)
    if artifact is None or artifact.organization_id != auth.org_id:
        raise not_found()
    job = db.get(PythonLabJob, artifact.job_id)
    if job is None or job.organization_id != auth.org_id:
        raise not_found()
    if job.user_id != auth.user.id and not auth.can(VIEW_ALL):
        raise not_found()
    return artifact, job


def _first_connection(job: PythonLabJob) -> int | None:
    for item in job.inputs or []:
        if isinstance(item, dict) and item.get("connection_id") not in (None, ""):
            try:
                return int(item["connection_id"])
            except (TypeError, ValueError):
                return None
    return None


def save_as_dataset(db: Session, auth: Auth, artifact_id: str, body: dict[str, Any]) -> Dataset:
    """Steps 2 to 5 above (the route checked the rights)."""
    artifact, job = visible_artifact(db, auth, artifact_id)
    if artifact.kind != "dataframe":
        raise ApiError(400, "not_a_table", NOT_A_TABLE)
    path = storage.path_of(artifact.storage_path)
    if (artifact.expires_at is not None and artifact.expires_at <= clock.now()) or not path.is_file():
        raise ApiError(410, "artifact_expired", EXPIRED)
    dataset = datasets.create_from_artifact(
        db,
        auth.org_id,
        auth.user.id,
        name=body.get("name"),
        description=body.get("description"),
        parquet=path,
        schema=artifact.schema,
        artifact_id=str(artifact.id),
        script_id=job.script_id,
        job_id=job.id,
        connection_id=_first_connection(job),
    )
    # The dataset's own create entry is automatic (Phase 07's flush hook); this one says where it came from.
    audit.write(db, organization_id=auth.org_id, action="save_dataset", entity_type="python_artifact",
                entity_id=artifact.id, after={"dataset_id": dataset.id, "dataset_name": dataset.name,
                                              "job_id": job.id, "output": artifact.name})  # fmt: skip
    db.commit()
    return dataset
