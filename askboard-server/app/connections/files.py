"""File uploads: checked, converted to Parquet, stored per connection (plan 01 section 4.10).

    upload -> temp file (size limit enforced while streaming) -> content check (is it really a CSV?)
           -> Parquet, one file per table -> {storage_root}/org_{org}/connections/{id}/{table}.parquet

CSV: UTF-8 (with or without BOM), Windows cp1252 and UTF-16 (BOM) are accepted; comma or tab separated,
first row the header; DuckDB reads it and writes Parquet. JSON: an array of objects or JSON Lines, also
through DuckDB. Excel: every non-empty sheet becomes a table (the app's "one table per sheet"), named
`{table}_{sheet}` when the workbook has several (`sheet_tables`). SQLite: every table becomes a table; views
are skipped. Parquet: checked and stored as is.
The uploaded original is not kept.
"""

from __future__ import annotations

import codecs
import hashlib
import re
import shutil
import sqlite3
import tempfile
import zipfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any

import duckdb

from app.config import get_settings
from app.connections.duck import describe_parquet, quote_literal
from app.connections.registry import TypeSpec
from app.core.envelope import ApiError

CHUNK = 1024 * 1024


@dataclass
class Converted:
    table_name: str
    source_sheet: str | None
    path: Path  # in the staging folder until moved into place
    row_count: int
    size_bytes: int
    columns: list[dict[str, str]]


@dataclass
class Received:
    path: Path
    name: str
    size: int
    sha256: str


# --- Errors with the plan's wording (6.4) --------------------------------------------------------


def _mb(size: int) -> str:
    return f"{max(1, round(size / (1024 * 1024)))} MB"


def too_large(size: int | None) -> ApiError:
    limit = get_settings().upload_max_mb
    first = f"This file is {_mb(size)}. " if size else "This file is too large. "
    return ApiError(413, "file_too_large", f"{first}The most you can upload is {limit} MB.")


def file_label(spec: TypeSpec) -> str:
    """ "CSV file", "Excel file"; "SQLite" becomes "SQLite file"."""
    return spec.label if spec.label.endswith(" file") else f"{spec.label} file"


def mismatch(spec: TypeSpec) -> ApiError:
    return ApiError(400, "file_type_mismatch", f"This file isn't a valid {file_label(spec)}.")


def wrong_extension(spec: TypeSpec) -> ApiError:
    *rest, last = spec.extensions
    listed = f"{', '.join(rest)} or {last}" if rest else last  # ".sqlite, .sqlite3 or .db"
    return ApiError(400, "wrong_extension", f"Choose a {listed} file.")


def unreadable(detail: str) -> ApiError:
    return ApiError(400, "file_unreadable", f"This file couldn't be read: {detail}")


def empty() -> ApiError:
    return ApiError(400, "file_empty", "This file has no rows.")


# --- Receiving ----------------------------------------------------------------------------------


def receive(stream: IO[bytes], file_name: str, spec: TypeSpec, declared_size: int | None) -> Received:
    """Copy the upload to a temp file, enforcing the size limit, and check its extension."""
    name = Path(file_name or "").name
    if not name.lower().endswith(spec.extensions):
        raise wrong_extension(spec)
    limit = get_settings().upload_max_mb * 1024 * 1024
    if declared_size is not None and declared_size > limit:
        raise too_large(declared_size)
    digest = hashlib.sha256()
    size = 0
    handle = tempfile.NamedTemporaryFile(prefix="upload-", suffix=Path(name).suffix.lower(), delete=False)  # noqa: SIM115
    try:
        with handle:
            while chunk := stream.read(CHUNK):
                size += len(chunk)
                if size > limit:
                    raise too_large(None)
                digest.update(chunk)
                handle.write(chunk)
    except BaseException:
        Path(handle.name).unlink(missing_ok=True)
        raise
    if size == 0:
        Path(handle.name).unlink(missing_ok=True)
        raise empty()
    return Received(Path(handle.name), name, size, digest.hexdigest())


# --- Content checks ------------------------------------------------------------------------------


def _head(path: Path, count: int = 8) -> bytes:
    with path.open("rb") as f:
        return f.read(count)


def check_content(spec: TypeSpec, path: Path) -> None:
    """The content must really be the chosen type before anything is stored (plan 4.10)."""
    head = _head(path, 16)
    kind = spec.db_type
    if kind == "parquet":
        # "PAR1" at both ends; a file too short to hold both can't be Parquet (and can't seek back 4 bytes).
        if path.stat().st_size < 8:
            raise mismatch(spec)
        with path.open("rb") as f:
            f.seek(-4, 2)
            tail = f.read(4)
        if head[:4] != b"PAR1" or tail != b"PAR1":
            raise mismatch(spec)
    elif kind == "sqlite":
        if not head.startswith(b"SQLite format 3\x00"):
            raise mismatch(spec)
    elif kind == "excel":
        if head.startswith(b"PK\x03\x04"):
            try:
                with zipfile.ZipFile(path) as z:
                    if "xl/workbook.xml" not in z.namelist():
                        raise mismatch(spec)
            except zipfile.BadZipFile as exc:
                raise mismatch(spec) from exc
        elif not head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):  # the old .xls (OLE) header
            raise mismatch(spec)
    elif kind in ("csv", "json") and head.startswith(
        (b"PK\x03\x04", b"PAR1", b"SQLite format", b"\xd0\xcf\x11\xe0", b"%PDF")
    ):
        raise mismatch(spec)


# --- Text encodings (CSV and JSON) ---------------------------------------------------------------


def _is_utf8(path: Path) -> bool:
    decoder = codecs.getincrementaldecoder("utf-8")()
    try:
        with path.open("rb") as f:
            while chunk := f.read(CHUNK):
                decoder.decode(chunk)
            decoder.decode(b"", final=True)
    except UnicodeDecodeError:
        return False
    return True


def _recode(path: Path, encoding: str) -> Path:
    out = Path(tempfile.mkstemp(prefix="recoded-", suffix=path.suffix)[1])
    with path.open("r", encoding=encoding, newline="") as src, out.open("w", encoding="utf-8", newline="") as dst:
        shutil.copyfileobj(src, dst, CHUNK)
    return out


def as_utf8(path: Path) -> Path:
    """UTF-8 as is (DuckDB skips a BOM); UTF-16 by its BOM and Windows cp1252 are re-encoded."""
    head = _head(path, 4)
    if head.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return _recode(path, "utf-16")
    if _is_utf8(path):
        return path
    return _recode(path, "cp1252")


def _has_nul(path: Path) -> bool:
    with path.open("rb") as f:
        while chunk := f.read(CHUNK):
            if b"\x00" in chunk:
                return True
    return False


# --- Conversion -----------------------------------------------------------------------------------


def clean_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", value.strip()) or "data"


def _finish(table_name: str, sheet: str | None, out: Path) -> Converted:
    columns, rows = describe_parquet(out)
    return Converted(table_name, sheet, out, rows, out.stat().st_size, columns)


def _duck_copy(select_sql: str, out: Path) -> None:
    con = duckdb.connect(":memory:")
    try:
        con.execute(f"COPY ({select_sql}) TO {quote_literal(str(out))} (FORMAT parquet)")
    finally:
        con.close()


def _driver_message(exc: Exception) -> str:
    text = str(exc).strip().splitlines()[0] if str(exc).strip() else type(exc).__name__
    return text[:300]


def _convert_csv(spec: TypeSpec, path: Path, table: str, staging: Path) -> list[Converted]:
    if _has_nul(path) and not _head(path, 2).startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        raise mismatch(spec)
    text_path = as_utf8(path)
    out = staging / f"{table}.parquet"
    try:
        _duck_copy(f"SELECT * FROM read_csv({quote_literal(str(text_path))}, header = true, auto_detect = true)", out)  # noqa: S608 - names and paths go through quote_ident / quote_literal
    except duckdb.Error as exc:
        raise unreadable(_driver_message(exc)) from exc
    finally:
        if text_path != path:
            text_path.unlink(missing_ok=True)
    return [_finish(table, None, out)]


def _convert_json(spec: TypeSpec, path: Path, table: str, staging: Path) -> list[Converted]:
    text_path = as_utf8(path)
    try:
        with text_path.open("rb") as f:
            start = f.read(4096).lstrip(codecs.BOM_UTF8).lstrip()
        if not start.startswith((b"[", b"{")):
            raise mismatch(spec)
        out = staging / f"{table}.parquet"
        try:
            _duck_copy(f"SELECT * FROM read_json({quote_literal(str(text_path))}, format = 'auto')", out)  # noqa: S608 - names and paths go through quote_ident / quote_literal
        except duckdb.Error as exc:
            raise unreadable(_driver_message(exc)) from exc
    finally:
        if text_path != path:
            text_path.unlink(missing_ok=True)
    return [_finish(table, None, out)]


def _convert_parquet(spec: TypeSpec, path: Path, table: str, staging: Path) -> list[Converted]:
    import pyarrow.parquet as pq

    try:
        pq.ParquetFile(path).metadata  # noqa: B018 - reading the footer is the check
    except Exception as exc:
        raise mismatch(spec) from exc
    out = staging / f"{table}.parquet"
    shutil.copyfile(path, out)
    return [_finish(table, None, out)]


def _frame_to_parquet(frame: Any, out: Path) -> None:
    """pandas -> Parquet. Columns that mix types (numbers and text in one Excel column) become text."""
    import pandas as pd

    frame = frame.copy()
    frame.columns = [str(c) for c in frame.columns]
    for column in frame.columns:
        series = frame[column]
        if series.dtype == object:
            kinds = {type(v) for v in series.dropna()}
            if len(kinds) > 1 or (kinds and not kinds <= {str}):
                frame[column] = series.map(lambda v: None if pd.isna(v) else str(v))
    frame.to_parquet(out, index=False)


def sheet_tables(table: str, sheets: list[str], keep: Mapping[str, str]) -> dict[str, str]:
    """The table each non-empty sheet becomes, in workbook order.

    A sheet the connection already has a table for (`keep`, sheet -> table, from the file being replaced)
    keeps that table's name, because datasets and saved SQL name it. Any other sheet is
    `{table}_{sheet}`, so every table of a workbook says which sheet it holds; a workbook with one
    non-empty sheet gives the plain `{table}`, like a CSV file. Names are unique ignoring case (each is
    a file name and a DuckDB view), the later one getting `_2`.
    """
    names: dict[str, str] = {}
    used: set[str] = set()
    # Kept names first, so a new sheet can never take a name a dataset already reads.
    for sheet in sheets:
        kept = keep.get(sheet)
        if kept is not None and kept.lower() not in used:
            names[sheet] = kept
            used.add(kept.lower())
    for sheet in sheets:
        if sheet in names:
            continue
        name = table if len(sheets) == 1 else f"{table}_{clean_name(sheet)}"
        while name.lower() in used:
            name += "_2"
        used.add(name.lower())
        names[sheet] = name
    return {sheet: names[sheet] for sheet in sheets}


def _convert_excel(
    spec: TypeSpec, path: Path, table: str, staging: Path, keep: Mapping[str, str] | None = None
) -> list[Converted]:
    import pandas as pd

    engine = "openpyxl" if _head(path, 4) == b"PK\x03\x04" else "xlrd"
    try:
        sheets: dict[str, Any] = pd.read_excel(path, sheet_name=None, engine=engine)
    except Exception as exc:
        raise unreadable(_driver_message(exc)) from exc
    # Empty sheets (and empty rows and columns around the data) are left out before naming: whether the
    # workbook has one sheet or several is decided by the sheets that hold data.
    frames = {str(sheet): frame.dropna(how="all").dropna(axis=1, how="all") for sheet, frame in sheets.items()}
    frames = {sheet: frame for sheet, frame in frames.items() if not frame.empty}
    names = sheet_tables(table, list(frames), keep or {})
    results: list[Converted] = []
    for sheet, frame in frames.items():
        out = staging / f"{names[sheet]}.parquet"
        _frame_to_parquet(frame, out)
        results.append(_finish(names[sheet], sheet, out))
    return results


def _convert_sqlite(spec: TypeSpec, path: Path, table: str, staging: Path) -> list[Converted]:
    import pandas as pd

    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except sqlite3.Error as exc:
        raise mismatch(spec) from exc
    results: list[Converted] = []
    try:
        names = [
            str(r[0])
            for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        used: set[str] = set()
        for source in names:
            name = clean_name(source)
            while name.lower() in used:
                name += "_2"
            used.add(name.lower())
            quoted = '"' + source.replace('"', '""') + '"'
            frame = pd.read_sql_query(f"SELECT * FROM {quoted}", con)  # noqa: S608 - a name read from the file
            out = staging / f"{name}.parquet"
            _frame_to_parquet(frame, out)
            results.append(_finish(name, source, out))
    except sqlite3.DatabaseError as exc:
        raise unreadable(_driver_message(exc)) from exc
    finally:
        con.close()
    return results


CONVERTERS: dict[str, Callable[[TypeSpec, Path, str, Path], list[Converted]]] = {
    "csv": _convert_csv,
    "json": _convert_json,
    "parquet": _convert_parquet,
    "excel": _convert_excel,
    "sqlite": _convert_sqlite,
}


def convert(
    spec: TypeSpec, received: Received, table_name: str, staging: Path, keep: Mapping[str, str] | None = None
) -> list[Converted]:
    """Turn the upload into Parquet files in `staging`. Raises ApiError with the plan's messages.

    `keep` maps a sheet to the table it already has, when an Excel file replaces the connection's file:
    those sheets keep their table names (see `sheet_tables`). The other types name their tables the same
    way every time, so they don't need it.
    """
    check_content(spec, received.path)
    staging.mkdir(parents=True, exist_ok=True)
    if spec.db_type == "excel":
        tables = _convert_excel(spec, received.path, table_name, staging, keep)
    else:
        tables = CONVERTERS[spec.db_type](spec, received.path, table_name, staging)
    if not tables or all(t.row_count == 0 for t in tables):
        raise empty()
    return tables


# --- Storage --------------------------------------------------------------------------------------


def storage_root() -> Path:
    return Path(get_settings().storage_root)


def connection_dir(organization_id: int, connection_id: int) -> Path:
    return storage_root() / f"org_{organization_id}" / "connections" / str(connection_id)


def storage_key(organization_id: int, connection_id: int, table_name: str) -> str:
    return f"org_{organization_id}/connections/{connection_id}/{table_name}.parquet"


def path_of(key: str) -> Path:
    return storage_root() / key


def new_staging() -> Path:
    root = storage_root() / "_staging"
    root.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(dir=root))


def move_into_place(staging: Path, organization_id: int, connection_id: int) -> None:
    """Replace the connection's folder with the staging folder."""
    target = connection_dir(organization_id, connection_id)
    target.parent.mkdir(parents=True, exist_ok=True)
    old = None
    if target.exists():
        old = target.with_name(f"{target.name}.old")
        shutil.rmtree(old, ignore_errors=True)
        target.rename(old)
    staging.rename(target)
    if old is not None:
        shutil.rmtree(old, ignore_errors=True)


def copy_connection_files(organization_id: int, from_id: int, to_id: int) -> None:
    source = connection_dir(organization_id, from_id)
    if source.exists():
        target = connection_dir(organization_id, to_id)
        shutil.rmtree(target, ignore_errors=True)  # leftovers of an attempt that never finished
        shutil.copytree(source, target)


def remove_connection_files(organization_id: int, connection_id: int) -> None:
    shutil.rmtree(connection_dir(organization_id, connection_id), ignore_errors=True)


def column_changes(old: list[dict[str, str]], new: list[dict[str, str]]) -> dict[str, Any]:
    """What a replaced file changed, in the dataset column-sync shape (plan 3.20 and 6.7)."""
    before = {c["name"]: c["type"] for c in old}
    after = {c["name"]: c["type"] for c in new}
    added = [name for name in after if name not in before]
    removed = [name for name in before if name not in after]
    changed = [
        {"name": name, "from": before[name], "to": after[name]}
        for name in after
        if name in before and before[name] != after[name]
    ]
    return {"added": added, "removed": removed, "type_changed": changed, "breaking": bool(removed or changed)}
