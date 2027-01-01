"""The outputs of a Python Lab run (plan 11 sections 4.8, 6.10, 6.11 and 6.17).

- `describe(path, kind)`: what the runner stores on an artifact row when it copies a file in: for tables the row
  count, the schema (pandas dtype names: `object`, `float64`), a preview of the first 5 rows and
  whether a column name looks like personal data (phase 03's name rules); for text and JSON the first 2,000
  characters. It also checks the file is what its kind says (a Parquet file, a PNG, JSON, UTF-8 text).
- `out(row)`: the 6.10 item. `data_page(row, offset, limit)`: rows of a table output, read with pyarrow, NaN as null.
- `download(row, format)`: the file to send: CSV made from the Parquet (or the Parquet itself), the PNG, the JSON or
  text, or for a Plotly figure a small HTML page that loads Plotly from its CDN.
- `delete_files(rows)`: removes stored files (job and artifact deletes, the nightly retention task).
"""

from __future__ import annotations

import csv
import io
import json
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.envelope import ApiError
from app.datasets.columns import pii_of
from app.models.python_lab import PythonLabArtifact
from app.pylab import storage
from app.sqllab.values import csv_value, json_value

MIME = {
    "dataframe": "application/vnd.apache.parquet",
    "image": "image/png",
    "plotly": "application/vnd.plotly.v1+json",
    "text": "text/plain",
    "json": "application/json",
}
PREVIEW_ROWS = 5
PREVIEW_CHARS = 2_000
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PARQUET_MAGIC = b"PAR1"
CSV_BATCH = 2_000
# Plotly figures are downloaded as a page that draws them with Plotly's own script.
PLOTLY_CDN = "https://cdn.plot.ly/plotly-3.0.1.min.js"
EXPIRED = "This output has expired. Run the script again."
MISSING = "This output's file is missing. Run the script again."


class Unreadable(Exception):
    """The file isn't what its kind says."""


@dataclass
class Meta:
    row_count: int | None = None
    schema: list[dict[str, str]] | None = None
    preview: dict[str, Any] | None = None
    contains_pii: bool = False


def dtype_name(dtype: Any) -> str:
    """pandas' dtype name in its pandas 2 spelling: text is `object` (pandas 3 says `str`) and times are
    `datetime64[ns]` whatever their unit."""
    name = str(dtype)
    if name in ("str", "string") or name.startswith("string"):
        return "object"
    return re.sub(r"datetime64\[\w+", "datetime64[ns", name)


def _table_schema(path: Path) -> tuple[int, list[dict[str, str]]]:
    import pyarrow.parquet as pq

    handle = pq.ParquetFile(path)
    empty = handle.schema_arrow.empty_table().to_pandas()
    schema = [
        {"name": str(name), "type": dtype_name(empty.iloc[:, index].dtype)}
        for index, name in enumerate(handle.schema_arrow.names)
    ]
    return int(handle.metadata.num_rows), schema


def _rows(columns: list[list[Any]]) -> list[list[Any]]:
    """Column lists from pyarrow as JSON-safe row arrays (NaN to null, times as ISO text)."""
    return [[json_value(value) for value in row] for row in zip(*columns, strict=True)] if columns else []


def describe(path: Path, kind: str) -> Meta:
    """Check the file and work out the row's metadata. Raises Unreadable."""
    try:
        if kind == "dataframe":
            return _describe_table(path)
        if kind == "image":
            with path.open("rb") as handle:
                if handle.read(len(PNG_SIGNATURE)) != PNG_SIGNATURE:
                    raise Unreadable(path.name)
            return Meta()
        text = path.read_text(encoding="utf-8")
        if kind in ("json", "plotly"):
            json.loads(text)
        if kind == "plotly":
            return Meta()
        return Meta(preview={"text": text[:PREVIEW_CHARS]})
    except Unreadable:
        raise
    except Exception as exc:  # pyarrow, JSON and decoding errors alike
        raise Unreadable(path.name) from exc


def _describe_table(path: Path) -> Meta:
    import pyarrow.parquet as pq

    with path.open("rb") as handle:
        head = handle.read(4)
        handle.seek(-4, io.SEEK_END)
        tail = handle.read(4)
    if head != PARQUET_MAGIC or tail != PARQUET_MAGIC:
        raise Unreadable(path.name)
    row_count, schema = _table_schema(path)
    names = [column["name"] for column in schema]
    first = next(pq.ParquetFile(path).iter_batches(batch_size=PREVIEW_ROWS), None)
    rows = _rows([column.to_pylist() for column in first.columns]) if first is not None else []
    return Meta(
        row_count=row_count,
        schema=schema,
        preview={"rows": rows[:PREVIEW_ROWS], "columns": names},
        contains_pii=any(pii_of(name, []) for name in names),
    )


# --- Replies ------------------------------------------------------------------------------------------------------


def iso(value: datetime | None) -> str | None:
    """UTC with microseconds, ending in Z ("2026-12-21T16:56:37.937668Z")."""
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ") if value else None


def out(row: PythonLabArtifact) -> dict[str, Any]:
    """The 6.10 item, keys in the plan's order."""
    return {
        "id": str(row.id),
        "job_id": row.job_id,
        "kind": row.kind,
        "name": row.name,
        "mime_type": row.mime_type,
        "byte_size": row.byte_size,
        "row_count": row.row_count,
        "schema": row.schema,
        "preview": row.preview,
        "contains_pii": row.contains_pii,
        "created_at": iso(row.created_at),
        "expires_at": iso(row.expires_at),
    }


def is_expired(row: PythonLabArtifact, now: datetime) -> bool:
    return row.expires_at is not None and row.expires_at <= now


def file_of(row: PythonLabArtifact, now: datetime) -> Path:
    """The stored file; 410 when the output has expired or its file is gone."""
    if is_expired(row, now):
        raise ApiError(410, "artifact_expired", EXPIRED)
    path = storage.path_of(row.storage_path)
    if not path.is_file():
        raise ApiError(410, "artifact_expired", MISSING)
    return path


def data_page(row: PythonLabArtifact, path: Path, offset: int, limit: int) -> dict[str, Any]:
    """Rows [offset, offset + limit) of a table output (6.11)."""
    import pyarrow.parquet as pq

    if row.kind != "dataframe":
        raise ApiError(400, "not_a_table", "This output isn't a table. Download it instead.")
    row_count, schema = _table_schema(path)
    part = pq.read_table(path).slice(offset, limit) if offset < row_count else None
    rows = _rows([column.to_pylist() for column in part.columns]) if part is not None else []
    return {
        "columns": schema,
        "rows": rows,
        "offset": offset,
        "limit": limit,
        "row_count": row_count,
        "has_more": offset + len(rows) < row_count,
        "masked_columns": [],  # phase 07 fills this when inputs that apply row and column rules exist (4.9)
    }


def safe_name(name: str) -> str:
    """A download's file name from the output's name."""
    cleaned = re.sub(r"[^A-Za-z0-9 ._-]+", "_", name).strip(" ._") or "output"
    return cleaned[:100]


def csv_lines(path: Path) -> Iterator[bytes]:
    """A table output as CSV (UTF-8 with a BOM, as SQL Lab's downloads), batch by batch."""
    import pyarrow.parquet as pq

    handle = pq.ParquetFile(path)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([str(name) for name in handle.schema_arrow.names])
    yield ("\ufeff" + buffer.getvalue()).encode("utf-8")
    for batch in handle.iter_batches(batch_size=CSV_BATCH):
        buffer.seek(0)
        buffer.truncate()
        for values in zip(*[column.to_pylist() for column in batch.columns], strict=True):
            writer.writerow([csv_value(value) for value in values])
        yield buffer.getvalue().encode("utf-8")


def plotly_page(name: str, figure_json: str) -> str:
    """A standalone page drawing the figure. The JSON goes in a data block with `<` escaped, so no text in it can
    end the script element."""
    data = figure_json.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    title = re.sub(r"[<>&\"']", "", name)
    return (
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        f'<title>{title}</title>\n<script src="{PLOTLY_CDN}"></script>\n'
        "<style>html,body{margin:0;height:100%}#chart{width:100%;height:100%}</style>\n</head>\n<body>\n"
        '<div id="chart"></div>\n'
        f'<script type="application/json" id="figure">{data}</script>\n'
        "<script>var f = JSON.parse(document.getElementById('figure').textContent);"
        "Plotly.newPlot('chart', f.data || [], f.layout || {}, {responsive: true});</script>\n"
        "</body>\n</html>\n"
    )


def delete_files(rows: Iterable[PythonLabArtifact]) -> None:
    for row in rows:
        storage.path_of(row.storage_path).unlink(missing_ok=True)
