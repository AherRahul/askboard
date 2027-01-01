"""Where Python Lab artifact files live (plan 11 section 5.7): `{storage_root}/org_{org}/python-lab/artifacts/
{artifact_id}.{ext}`. `storage_path` on the artifact row is relative to the storage root, as for connection files."""

from __future__ import annotations

import uuid
from pathlib import Path

from app.connections import files as connection_files

EXTENSIONS = {"dataframe": "parquet", "image": "png", "plotly": "json", "text": "txt", "json": "json"}


def artifact_relpath(organization_id: int, artifact_id: uuid.UUID, kind: str) -> str:
    return f"org_{organization_id}/python-lab/artifacts/{artifact_id}.{EXTENSIONS[kind]}"


def path_of(storage_path: str) -> Path:
    """The absolute path of a stored artifact file."""
    return connection_files.storage_root() / storage_path
