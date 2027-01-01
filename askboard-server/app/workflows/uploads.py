"""Upload step files (plan 10 sections 3.25 and 5.9): `POST /workflows/{id}/files` and how a run reads them.

Files are kept under the import storage volume at `workflows/{organization_id}/{workflow_id}/{file_id}.{ext}`,
up to 100 MB each. CSV and TSV files are read by DuckDB (`read_csv` with the step's header and delimiter
choices), Parquet by `read_parquet`, JSON by `read_json_auto`, and Excel by pandas (openpyxl).
"""

from __future__ import annotations

import hashlib
import shutil
import tempfile
from pathlib import Path
from typing import IO, Any

import duckdb
import pandas as pd
from sqlalchemy.orm import Session

from app.connections import duck
from app.connections import files as connection_files
from app.core.envelope import ApiError, validation_error
from app.models import Workflow, WorkflowFile
from app.workflows import service

MAX_MB = 100
MAX_BYTES = MAX_MB * 1024 * 1024
CHUNK = 1024 * 1024
KINDS = {".csv": "csv", ".tsv": "csv", ".txt": "csv", ".parquet": "parquet", ".json": "json", ".jsonl": "json",
         ".ndjson": "json", ".xlsx": "excel", ".xls": "excel"}  # fmt: skip

TOO_LARGE = "This file is {size} MB. The most you can upload is 100 MB."
TOO_LARGE_UNKNOWN = "This file is too large. The most you can upload is 100 MB."
WRONG_TYPE = "Upload a CSV, Excel, Parquet or JSON file."
EMPTY = "This file is empty."
UNREADABLE = "We couldn't read this file: {detail}"
NO_NODE = "Pick the Upload step this file is for."
FILE_GONE = "The uploaded file is gone. Upload it again."


def kind_of(name: str) -> str | None:
    return KINDS.get(Path(name or "").suffix.lower())


def _mb(size: int) -> str:
    return f"{size / (1024 * 1024):.1f}".rstrip("0").rstrip(".")


def too_large(size: int | None) -> ApiError:
    text = TOO_LARGE.format(size=_mb(size)) if size else TOO_LARGE_UNKNOWN
    return ApiError(413, "file_too_large", text)


def receive(stream: IO[bytes], file_name: str, declared: int | None) -> tuple[Path, int, str]:
    """Copy the upload to a temp file within the limit: (path, size, sha256)."""
    if declared is not None and declared > MAX_BYTES:
        raise too_large(declared)
    digest = hashlib.sha256()
    size = 0
    handle = tempfile.NamedTemporaryFile(prefix="wf-upload-", suffix=Path(file_name).suffix.lower(), delete=False)  # noqa: SIM115
    try:
        with handle:
            while chunk := stream.read(CHUNK):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise too_large(None)
                digest.update(chunk)
                handle.write(chunk)
    except BaseException:
        Path(handle.name).unlink(missing_ok=True)
        raise
    if size == 0:
        Path(handle.name).unlink(missing_ok=True)
        raise validation_error({"file": EMPTY})
    return Path(handle.name), size, digest.hexdigest()


# --- Reading -----------------------------------------------------------------------------------------------------


def _csv_reader(path: Path, config: dict[str, Any]) -> str:
    options = [duck.quote_literal(str(path)), "auto_detect = true"]
    options.append(f"header = {'true' if config.get('header_row', True) is not False else 'false'}")
    delimiter = config.get("delimiter") or "auto"
    if delimiter in (",", ";", "\t", "|"):
        options.append(f"delim = {duck.quote_literal(delimiter)}")
    elif path.suffix.lower() == ".tsv":
        options.append("delim = '\\t'")
    return f"read_csv({', '.join(options)})"


def _excel_frame(path: Path, config: dict[str, Any], rows: int | None = None) -> pd.DataFrame:
    sheet = str(config.get("sheet") or "").strip() or 0
    header = 0 if config.get("header_row", True) is not False else None
    frame = pd.read_excel(path, sheet_name=sheet, header=header, nrows=rows, engine="openpyxl" if
                          path.suffix.lower() == ".xlsx" else None)  # fmt: skip
    frame.columns = [str(c) if header is not None else f"column{i + 1}" for i, c in enumerate(frame.columns)]
    return frame


def reader_sql(path: Path, config: dict[str, Any]) -> str | None:
    """The DuckDB table function that reads this file, or None for Excel (read with pandas)."""
    kind = kind_of(path.name)
    quoted = duck.quote_literal(str(path))
    if kind == "csv":
        return _csv_reader(path, config)
    if kind == "parquet":
        return f"read_parquet({quoted})"
    if kind == "json":
        return f"read_json_auto({quoted})"
    return None


def load(con: duckdb.DuckDBPyConnection, path: Path, config: dict[str, Any], table: str, limit: int | None) -> None:
    """Read the file into the run's table `table` (a quoted name)."""
    sql = reader_sql(path, config)
    suffix = f" LIMIT {int(limit)}" if limit else ""
    if sql is not None:
        con.execute(f"CREATE TABLE {table} AS SELECT * FROM {sql}{suffix}")  # noqa: S608 - quoted path, fixed options
        return
    frame = _excel_frame(path, config, limit)
    con.register("__wf_excel", frame)
    try:
        con.execute(f"CREATE TABLE {table} AS SELECT * FROM __wf_excel")  # noqa: S608
    finally:
        con.unregister("__wf_excel")


def columns_of(path: Path, config: dict[str, Any]) -> list[dict[str, str]]:
    """The file's columns (name, DuckDB type), read from its first rows."""
    con = duckdb.connect(":memory:")
    try:
        sql = reader_sql(path, config)
        if sql is None:
            frame = _excel_frame(path, config, 200)
            con.register("__wf_excel", frame)
            sql = "__wf_excel"
        found = con.execute(f"DESCRIBE SELECT * FROM {sql}").fetchall()  # noqa: S608
        return [{"name": str(r[0]), "type": str(r[1])} for r in found]
    finally:
        con.close()


def path_of(row: WorkflowFile) -> Path:
    return connection_files.storage_root() / row.storage_path


def get_file(db: Session, workflow: Workflow, file_id: Any) -> WorkflowFile | None:
    try:
        found = db.get(WorkflowFile, int(file_id))
    except (TypeError, ValueError):
        return None
    if found is None or found.workflow_id != workflow.id or found.organization_id != workflow.organization_id:
        return None
    return found


# --- Upload ------------------------------------------------------------------------------------------------------


def upload(db: Session, workflow: Workflow, user_id: int, *, node_id: str, file_name: str, content_type: str | None,
           stream: IO[bytes], declared: int | None) -> dict[str, Any]:  # fmt: skip
    name = Path(file_name or "").name
    if not node_id or not node_id.strip():
        raise validation_error({"node_id": NO_NODE})
    if kind_of(name) is None:
        raise validation_error({"file": WRONG_TYPE})
    temp, size, digest = receive(stream, name, declared)
    try:
        try:
            columns = columns_of(temp, {"header_row": True, "delimiter": "auto"})
        except Exception as error:  # the file's own problem: say what the reader said
            detail = str(error).split("\n")[0][:200]
            raise validation_error({"file": UNREADABLE.format(detail=detail)}) from error
        row = WorkflowFile(organization_id=workflow.organization_id, workflow_id=workflow.id, node_id=node_id[:32],
                           file_name=name[:255], content_type=(content_type or None), size_bytes=size, sha256=digest,
                           storage_path="", uploaded_by=user_id)  # fmt: skip
        db.add(row)
        db.flush()
        folder = service.files_dir(workflow.organization_id, workflow.id)
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"{row.id}{Path(name).suffix.lower()}"
        shutil.move(str(temp), str(target))
        row.storage_path = target.relative_to(connection_files.storage_root()).as_posix()
        db.commit()
    finally:
        temp.unlink(missing_ok=True)
    return {"file_id": row.id, "file_name": row.file_name, "size_bytes": row.size_bytes, "columns": columns}
