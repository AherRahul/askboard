"""MongoDB, the document database. It has no SQL, so it works like the app connectors (sync.py): each chosen
collection is copied into one Parquet table on the "Keep it up to date" schedule or with "Update now", and SQL Lab,
datasets, charts, the data dictionary and Insight AI query that copy with DuckDB like any other synced connection.

Read only. The connector runs `ping`, `buildInfo`, `listCollections`, `connectionStatus` and `find` (with a projection
and a batch size), and nothing that writes.

Reaching the server. The private network guard (connections/guard.py) checks the host, every host a connection string
lists and every host an SRV record (mongodb+srv://) names, before any of them is contacted. The client then talks to
one checked server only (`directConnection`), so a replica set can't steer it to a member the guard never saw; reads
are allowed on a secondary, which suits a copy for analysis. Without TLS it connects to the address the guard checked,
so a second DNS answer can't swap it; with TLS it connects by name, because the certificate is checked against it.

Columns. The newest `sample_size` documents of a collection (1,000 by default) decide its columns and their types:
- nested objects become columns with joined names ({"customer": {"city": ...}} is customer_city), up to MAX_DEPTH
  levels; deeper objects stay as JSON text, and an empty object adds nothing
- lists become JSON text, nothing cleverer
- `_id` is always text (an ObjectId as its 24 hex digits)
- dates become timestamps (UTC, as MongoDB stores them), Decimal128 a double, whole numbers BIGINT, true/false BOOLEAN
- a field holding more than one kind of value falls back to text (whole numbers mixed with decimals become a double)
A field none of the sampled documents has isn't copied. A later value that doesn't fit its column's type widens the
column the same way (to a double, else to text), so no value is lost to a guess made from the sample.

Limits. One update copies at most DV_MONGODB_MAX_DOCUMENTS documents of each collection (1,000,000) and reads for at
most DV_MONGODB_SYNC_MINUTES (20) in all. Collections are copied newest first (by `_id`, which for the usual ObjectId
is the order they were added), so a collection cut short keeps its newest documents; the sync records it and the
connection's card says so. The time is shared out as the update goes: the smaller collections go first and the time
they leave over passes on to the larger ones.
"""

from __future__ import annotations

import base64
import re
import shutil
import time
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
from bson import json_util
from bson.decimal128 import Decimal128
from bson.objectid import ObjectId
from bson.timestamp import Timestamp
from pymongo import MongoClient, ReadPreference
from pymongo.errors import AutoReconnect, ConfigurationError, ConnectionFailure, OperationFailure, PyMongoError
from pymongo.uri_parser import parse_uri

from app.config import get_settings
from app.connections import duck, files
from app.connections.config import ConnConfig
from app.connections.guard import AddressRefused, resolve
from app.connections.tester import (
    BAD_CERT,
    CAN_WRITE,
    SIGN_IN_FAILED,
    Outcome,
    StepFailed,
    StepResult,
    reach_message,
)
from app.connectors.common import SyncFailed, Table, parse_names, pick, table_name, unique_names

DEFAULT_PORT = 27017
SCHEMES = ("mongodb://", "mongodb+srv://")
BATCH = 1000  # documents per round trip
ROW_GROUP = 65_536  # rows per Parquet row group: DuckDB reads a few large groups faster than many small ones
MAX_DEPTH = 5  # levels of nested objects turned into columns; deeper ones stay JSON text
MAX_COLUMNS = 1000  # per collection: documents with ever-new keys (ids as keys) would otherwise grow without end
SAMPLE_DEFAULT, SAMPLE_MIN, SAMPLE_MAX = 1000, 100, 100_000
SAMPLE_SECONDS = 60  # the server stops a sample read that takes longer than this
# Only sign-ins that use the username and password given. MONGODB-AWS, MONGODB-OIDC and GSSAPI would fall back to this
# server's own cloud or Kerberos identity, and X.509 needs a certificate file on this server.
MECHANISMS = {"DEFAULT", "SCRAM-SHA-1", "SCRAM-SHA-256", "PLAIN"}
# Options that name a file on this server: a connection string must not make the app read its files.
FILE_OPTIONS = {
    "tlscafile",
    "tlscertificatekeyfile",
    "tlscertificatekeyfilepassword",
    "tlscrlfile",
    "ssl_ca_certs",
    "ssl_certfile",
    "ssl_keyfile",
    "ssl_crlfile",
    "ssl_pem_passphrase",
}
# Actions that change data; any of them on the database (or on every database) means the login can write.
WRITE_ACTIONS = {
    "insert",
    "update",
    "remove",
    "createCollection",
    "dropCollection",
    "createIndex",
    "dropIndex",
    "renameCollectionSameDB",
    "dropDatabase",
    "convertToCapped",
    "collMod",
    "emptycapped",
    "bypassDocumentValidation",
}

NOT_A_STRING = "Paste a connection string that starts with mongodb:// or mongodb+srv://."
SRV_ONE_HOST = "A mongodb+srv:// connection string names one host, with no port."
FILE_OPTION = "Certificate files can't be used here. Take {name} out of the connection string."
MECHANISM = "{mechanism} sign-in isn't supported here. Sign in with a username and password."
DATABASE_NAME = 'Enter a database name without spaces or the characters / \\ . " $'
SAMPLE_RANGE = "Enter a whole number from 100 to 100,000."
NO_DATABASE = "Enter the database to copy."
CANT_READ = 'Signed in, but this login can\'t read the database "{database}". Give it the read role on that database.'
NO_COLLECTIONS = 'The database "{database}" has no collections to copy. Check its name: it is case-sensitive.'
TLS_FAILED = "The encrypted connection didn't work. Check whether this server uses TLS."
NO_LOGIN = "This server doesn't ask for a login, so anyone who reaches it can change data."
LOST = "The connection to MongoDB dropped while copying {collection}. The next update tries again."

_BAD_DATABASE = re.compile(r'[/\\. "$\x00]')


# --- Flattening and column types (no MongoDB needed; tests/test_mongodb.py) -----------------------------------------


def flatten(document: Mapping[str, Any]) -> dict[tuple[str, ...], Any]:
    """A document as {path: value}: nested objects open into their fields, everything else (lists included) stays one
    value. `_id` is never opened, since it is always one text column."""
    out: dict[tuple[str, ...], Any] = {}

    def walk(value: Mapping[str, Any], prefix: tuple[str, ...]) -> None:
        for key, item in value.items():
            path = (*prefix, str(key))
            if isinstance(item, Mapping) and len(path) < MAX_DEPTH and path != ("_id",):
                walk(item, path)
            else:
                out[path] = item

    walk(document, ())
    return out


def kind_of(value: Any) -> str | None:
    """The column type a single value asks for: bool, int, double, timestamp or text (None for a missing value)."""
    if value is None:
        return None
    if isinstance(value, bool):  # before int: True is an int in Python
        return "bool"
    if isinstance(value, int):  # bson's Int64 is an int too
        return "int"
    if isinstance(value, float | Decimal128):
        return "double"
    if isinstance(value, datetime | Timestamp):
        return "timestamp"
    return "text"  # strings, ObjectIds, lists, objects past MAX_DEPTH, binary, out-of-range dates ...


def column_type(kinds: set[str]) -> str:
    """One column's type from the kinds its sampled values asked for: a single kind keeps it, whole numbers with
    decimals make a double, any other mix is text, and a field that was always empty is text."""
    if len(kinds) == 1:
        return next(iter(kinds))
    if kinds == {"int", "double"}:
        return "double"
    return "text"


def _naive_utc(value: datetime) -> datetime:
    """Timestamps are stored without a zone, in UTC, which is how MongoDB keeps them."""
    return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo else value


def to_text(value: Any) -> str | None:
    """Any value as the text a text column holds. Written the way DuckDB writes the same value, so a column widened
    to text partway through reads the same from start to end."""
    if value is None or isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, datetime):
        return _naive_utc(value).isoformat(sep=" ")
    if isinstance(value, Timestamp):
        return to_text(value.as_datetime())
    if isinstance(value, Decimal128):
        return str(value.to_decimal())
    if isinstance(value, int | float):
        return repr(value)
    if isinstance(value, ObjectId | uuid.UUID):
        return str(value)
    if isinstance(value, bytes):  # bson's Binary is bytes as well
        return base64.b64encode(value).decode("ascii")
    if isinstance(value, Mapping | list | tuple):
        return json_util.dumps(value, json_options=json_util.RELAXED_JSON_OPTIONS, ensure_ascii=False)
    return str(value)  # regular expressions, code, MinKey and MaxKey, dates outside Python's range


class _Misfit:
    """A value that doesn't fit its column's type (a word in a number column)."""


MISFIT = _Misfit()
_INT64 = (-(2**63), 2**63 - 1)


def convert(value: Any, kind: str) -> Any:
    """`value` as a column of type `kind` holds it, or MISFIT."""
    if value is None:
        return None
    if kind == "text":
        return to_text(value)
    if isinstance(value, bool):
        return value if kind == "bool" else MISFIT
    if kind == "int":
        return value if isinstance(value, int) and _INT64[0] <= value <= _INT64[1] else MISFIT
    if kind == "double":
        if isinstance(value, int | float):
            return float(value)
        return float(value.to_decimal()) if isinstance(value, Decimal128) else MISFIT
    if kind == "timestamp":
        if isinstance(value, datetime):
            return _naive_utc(value)
        return _naive_utc(value.as_datetime()) if isinstance(value, Timestamp) else MISFIT
    return MISFIT  # a bool column given anything but true or false


def widen(kind: str, value: Any) -> str:
    """The type a column becomes when `value` doesn't fit it: whole numbers meeting a decimal become doubles, and
    anything else becomes text, which holds every value."""
    if kind == "int" and kind_of(value) == "double":
        return "double"
    return "text"


@dataclass
class Column:
    path: tuple[str, ...]
    name: str
    kind: str


def columns_from(sample: list[Mapping[str, Any]]) -> list[Column]:
    """The columns of a collection, from its sampled documents: `_id` first, then every field path in the order it
    was first seen, named with "_" between the levels ("customer_city"). Names are unique ignoring case, as SQL needs:
    a second "customer_city" (a top-level field of that name, say) becomes "customer_city_2"."""
    kinds: dict[tuple[str, ...], set[str]] = {("_id",): set()}
    for document in sample:
        for path, value in flatten(document).items():
            if path not in kinds:
                if len(kinds) >= MAX_COLUMNS:
                    continue
                kinds[path] = set()
            kind = kind_of(value)
            if kind is not None:
                kinds[path].add(kind)
    paths = list(kinds)
    names = unique_names(["_".join(path) or "field" for path in paths])
    return [
        Column(path, name, "text" if path == ("_id",) else column_type(kinds[path]))
        for path, name in zip(paths, names, strict=True)
    ]


def projection(columns: list[Column]) -> dict[str, int] | None:
    """The top-level fields a full read fetches, or None to fetch whole documents when a field name can't be used in
    a projection (one with a dot in it, or starting with $)."""
    keys = list(dict.fromkeys(column.path[0] for column in columns))
    if any("." in key or key.startswith("$") or not key for key in keys):
        return None
    return {key: 1 for key in keys}


# --- Writing Parquet -----------------------------------------------------------------------------------------------


def _arrow_type(kind: str) -> Any:
    return {
        "bool": pa.bool_(),
        "int": pa.int64(),
        "double": pa.float64(),
        "timestamp": pa.timestamp("us"),
        "text": pa.string(),
    }[kind]


DUCK_TYPES = {"bool": "BOOLEAN", "int": "BIGINT", "double": "DOUBLE", "timestamp": "TIMESTAMP", "text": "VARCHAR"}


class TableWriter:
    """A collection's rows go to Parquet a batch at a time, so a million documents never sit in memory at once.

    A value that doesn't fit its column's type widens the column (see `widen`). Rows already written keep the old
    type in a file of their own; `finish` then casts every file to the final types in one DuckDB pass. Usually there
    is just the one file, and it is simply renamed."""

    def __init__(self, folder: Path, name: str, columns: list[Column]) -> None:
        self.folder, self.name, self.columns = folder, name, columns
        self.parts: list[Path] = []
        self.rows = 0
        self._writer: Any = None
        self._schema: Any = None
        self._pending: list[Any] = []
        self._pending_rows = 0

    def _schema_now(self) -> Any:
        return pa.schema([(column.name, _arrow_type(column.kind)) for column in self.columns])

    def _values(self, column: Column, raw: list[Any]) -> list[Any]:
        while True:
            out: list[Any] = []
            for value in raw:
                converted = convert(value, column.kind)
                if converted is MISFIT:
                    column.kind = widen(column.kind, value)
                    break
                out.append(converted)
            else:
                return out

    def write(self, documents: list[dict[tuple[str, ...], Any]]) -> None:
        """Add flattened documents."""
        if not documents:
            return
        values = [self._values(column, [doc.get(column.path) for doc in documents]) for column in self.columns]
        schema = self._schema_now()
        if self._schema is not None and not schema.equals(self._schema):
            self._flush()
            self._close()
        self._schema = schema
        arrays = [pa.array(column_values, type=schema.field(i).type) for i, column_values in enumerate(values)]
        self._pending.append(pa.RecordBatch.from_arrays(arrays, schema=schema))
        self._pending_rows += len(documents)
        self.rows += len(documents)
        if self._pending_rows >= ROW_GROUP:
            self._flush()

    def _flush(self) -> None:
        if not self._pending:
            return
        if self._writer is None:
            part = self.folder / f"{self.name}.part{len(self.parts)}.parquet"
            self.parts.append(part)
            self._writer = pq.ParquetWriter(part, self._schema)
        self._writer.write_table(pa.Table.from_batches(self._pending, schema=self._schema))
        self._pending, self._pending_rows = [], 0

    def _close(self) -> None:
        if self._writer is not None:
            self._writer.close()
            self._writer = None

    def finish(self) -> Path:
        """The table's one Parquet file, every column in its final type."""
        self._flush()
        self._close()
        out = self.folder / f"{self.name}.parquet"
        if not self.parts:  # an empty collection: its columns, no rows
            pq.write_table(self._schema_now().empty_table(), out)
            return out
        if len(self.parts) == 1:
            self.parts[0].rename(out)
            return out
        casts = ", ".join(
            f"CAST({duck.quote_ident(c.name)} AS {DUCK_TYPES[c.kind]}) AS {duck.quote_ident(c.name)}"
            for c in self.columns
        )
        selects = " UNION ALL ".join(
            f"SELECT {casts} FROM read_parquet({duck.quote_literal(str(part))})"  # noqa: S608 - names and paths go through quote_ident / quote_literal
            for part in self.parts
        )
        con = duckdb.connect(":memory:", config={"memory_limit": "1GB", "threads": 2})
        try:
            con.execute(f"COPY ({selects}) TO {duck.quote_literal(str(out))} (FORMAT parquet)")
        finally:
            con.close()
        for part in self.parts:
            part.unlink(missing_ok=True)
        return out


# --- Reaching the server -------------------------------------------------------------------------------------------


@dataclass
class Target:
    """Where and how to connect: the hosts to try (each checked by the guard) and the client's sign-in and TLS
    settings."""

    hosts: list[tuple[str, int]]
    options: dict[str, Any] = field(default_factory=dict)
    tls: bool = False


def _first_line(exc: BaseException) -> str:
    text = str(exc).strip()
    return (text.splitlines()[0] if text else type(exc).__name__)[:300]


def _query_options(uri: str) -> dict[str, str]:
    """A connection string's options, with lower-case names (MongoDB treats them without regard to case)."""
    query = uri.split("?", 1)[1] if "?" in uri else ""
    return {key.lower(): value for key, value in parse_qsl(query, keep_blank_values=True)}


def _srv_host(uri: str) -> str:
    rest = uri.split("://", 1)[1] if "://" in uri else uri
    rest = rest.split("/", 1)[0].split("?", 1)[0]
    return rest.rsplit("@", 1)[-1]


def uri_problem(uri: str) -> str | None:
    """What's wrong with a connection string, checked without contacting anything (the form's own check)."""
    text = uri.strip()
    if not text.lower().startswith(SCHEMES):
        return NOT_A_STRING
    if text.lower().startswith("mongodb+srv://"):
        host = _srv_host(text)
        if not host or "," in host or ":" in host:
            return SRV_ONE_HOST
    elif not _srv_host(text):
        return NOT_A_STRING
    options = _query_options(text)
    for name in options:
        if name in FILE_OPTIONS:
            original = next(k for k, _ in parse_qsl(text.split("?", 1)[1]) if k.lower() == name)
            return FILE_OPTION.format(name=original)
    mechanism = options.get("authmechanism")
    if mechanism and mechanism.upper() not in MECHANISMS:
        return MECHANISM.format(mechanism=mechanism)
    return None


def _from_string(uri: str) -> Target:
    """Parse a connection string. A mongodb+srv:// one is looked up in DNS here, which gives its hosts (and maybe
    authSource or replicaSet from its TXT record); the guard checks those hosts next."""
    problem = uri_problem(uri)
    if problem:
        raise StepFailed("address", problem)
    try:
        parsed = parse_uri(uri.strip(), default_port=DEFAULT_PORT, connect_timeout=10.0)
    except ConfigurationError as exc:  # InvalidURI is one too
        message = str(exc)
        if "DNS" in message or "does not exist" in message or "resolution lifetime" in message:
            raise StepFailed("address", f"Couldn't find {_srv_host(uri)}. Check the connection string.") from exc
        raise StepFailed("address", f"The connection string can't be used: {_first_line(exc)}") from exc
    options = parsed["options"]
    tls = bool(options.get("tls", uri.strip().lower().startswith("mongodb+srv://")))
    out: dict[str, Any] = {}
    if parsed.get("username"):
        out["username"] = parsed["username"]
        out["password"] = parsed.get("password") or ""
        out["authSource"] = options.get("authSource") or parsed.get("database") or "admin"
        mechanism = options.get("authMechanism")
        if mechanism and str(mechanism).upper() != "DEFAULT":
            out["authMechanism"] = mechanism
    if tls:
        out["tls"] = True
        if options.get("tlsInsecure") or options.get("tlsAllowInvalidCertificates"):
            out["tlsAllowInvalidCertificates"] = True
        if options.get("tlsInsecure") or options.get("tlsAllowInvalidHostnames"):
            out["tlsAllowInvalidHostnames"] = True
    return Target([(str(h), int(p)) for h, p in parsed["nodelist"]], out, tls)


def _from_fields(cfg: ConnConfig) -> Target:
    out: dict[str, Any] = {}
    if cfg.username:
        out["username"] = cfg.username
        out["password"] = str(cfg.secrets.get("password") or "")
        out["authSource"] = str(cfg.options.get("auth_source") or "admin")
    tls_mode = str(cfg.options.get("tls") or "off")
    if tls_mode != "off":
        out["tls"] = True
        if tls_mode == "no_verify":
            out["tlsAllowInvalidCertificates"] = True
            out["tlsAllowInvalidHostnames"] = True
    return Target([(str(cfg.host or ""), int(cfg.port or DEFAULT_PORT))], out, tls_mode != "off")


def target(cfg: ConnConfig) -> Target:
    if (cfg.options.get("connect_with") or "uri") == "uri":
        return _from_string(str(cfg.secrets.get("connection_string") or ""))
    return _from_fields(cfg)


def database_name(cfg: ConnConfig) -> str:
    name = str(cfg.options.get("database") or "").strip()
    if not name:
        raise StepFailed("open", NO_DATABASE)
    return name


def _client(host: str, port: int, target_: Target) -> Any:
    return MongoClient(
        host=host,
        port=port,
        directConnection=True,  # this one checked server, never members it announces (see the module's note)
        connectTimeoutMS=8000,
        serverSelectionTimeoutMS=8000,
        socketTimeoutMS=120_000,
        read_preference=ReadPreference.SECONDARY_PREFERRED,
        retryWrites=False,
        maxPoolSize=2,
        appname="Askboard",
        uuidRepresentation="standard",
        datetime_conversion="DATETIME_AUTO",  # dates outside Python's range arrive as numbers, not errors
        **target_.options,
    )


def _ms(start: float) -> int:
    return max(0, round((time.perf_counter() - start) * 1000))


def classify(exc: BaseException, host: str, port: int) -> StepFailed:
    """A driver error in the test's steps and words."""
    message = str(exc)
    if isinstance(exc, OperationFailure):
        if exc.code == 18 or "Authentication failed" in message:
            return StepFailed("sign_in", SIGN_IN_FAILED)
        return StepFailed("sign_in", f"Couldn't sign in: {_first_line(exc)}")
    if isinstance(exc, ConnectionFailure):
        if "CERTIFICATE_VERIFY_FAILED" in message or "certificate verify failed" in message:
            return StepFailed("encrypt", BAD_CERT)
        if "SSL" in message or "TLS" in message:
            return StepFailed("encrypt", TLS_FAILED)
        return StepFailed("reach", reach_message(host, port))
    return StepFailed("sign_in", f"Couldn't sign in: {_first_line(exc)}")


@dataclass
class Connected:
    client: Any
    version: str | None
    sign_in_ms: int


def connect(cfg: ConnConfig, steps: list[StepResult]) -> Connected:
    """Check every host with the guard, then sign in to the first that answers. Raises StepFailed."""
    step_start = time.perf_counter()
    where = target(cfg)
    checked: list[tuple[str, int, str]] = []
    try:
        for host, port in where.hosts:
            checked.append((host, port, resolve(host, port).address))
    except AddressRefused as refused:
        raise StepFailed("address", refused.message) from refused
    steps.append(StepResult("address", True, _ms(step_start)))

    failure: StepFailed | None = None
    for host, port, address in checked:
        # TLS checks the certificate against the name; without it, the checked address itself is used.
        connect_to = host if where.tls else (f"[{address}]" if ":" in address else address)
        step_start = time.perf_counter()
        client = _client(connect_to, port, where)
        try:
            client.admin.command("ping")  # signs in first when a login was given
        except PyMongoError as exc:
            client.close()
            failure = classify(exc, host, port)
            if failure.step in ("sign_in", "encrypt"):
                break  # the same login or TLS setting fails on the other hosts too
            continue
        sign_in_ms = _ms(step_start)
        steps.append(StepResult("sign_in", True, sign_in_ms))
        try:
            version = str(client.server_info().get("version") or "")[:64] or None
        except PyMongoError:
            version = None
        return Connected(client, version, sign_in_ms)
    assert failure is not None
    raise failure


@contextmanager
def connected(cfg: ConnConfig, steps: list[StepResult] | None = None) -> Iterator[Connected]:
    found = connect(cfg, steps if steps is not None else [])
    try:
        yield found
    finally:
        found.client.close()


def collections(db: Any) -> list[tuple[str, str]]:
    """(name, type) of every collection, view and time-series collection the login may read, by name. System
    collections are left out."""
    try:
        found = list(db.list_collections(authorizedCollections=True, nameOnly=True))
    except OperationFailure as exc:
        raise StepFailed("open", CANT_READ.format(database=db.name)) from exc
    out = [
        (str(item["name"]), str(item.get("type") or "collection"))
        for item in found
        if not str(item["name"]).startswith("system.")
        and str(item.get("type") or "collection") in ("collection", "view", "timeseries")
    ]
    return sorted(out, key=lambda item: item[0])


def chosen(cfg: ConnConfig, available: list[tuple[str, str]], database: str) -> list[tuple[str, str]]:
    """The Collections field: empty is every collection; otherwise the names given (any case), in name order."""
    if not available:
        raise StepFailed("open", NO_COLLECTIONS.format(database=database))
    types = dict(available)
    try:
        names = pick(list(types), parse_names(cfg.options.get("collections")), "collection")
    except SyncFailed as failed:
        raise StepFailed("open", failed.message) from failed
    return [(name, types[name]) for name in names]


def access(client: Any, database: str) -> str:
    """What the login may do on this database, from the privileges the server reports: "read_only", "can_write", or
    "no_login" when access control is off (the reads worked without signing in, and so would writes)."""
    status = client[database].command("connectionStatus", showPrivileges=True)
    info = status.get("authInfo") or {}
    if not info.get("authenticatedUsers"):
        return "no_login"
    for privilege in info.get("authenticatedUserPrivileges") or []:
        resource = privilege.get("resource") or {}
        applies = resource.get("anyResource") or resource.get("db") in (database, "")
        if applies and WRITE_ACTIONS.intersection(privilege.get("actions") or []):
            return "can_write"
    return "read_only"


# --- Test connection -----------------------------------------------------------------------------------------------


def _listed(names: list[str]) -> str:
    shown = names[:5]
    if len(names) > len(shown):
        return f"{', '.join(shown)} and {len(names) - len(shown):,} more"
    return shown[0] if len(shown) == 1 else f"{', '.join(shown[:-1])} and {shown[-1]}"


def _failed_outcome(failed: StepFailed, steps: list[StepResult], start: float) -> Outcome:
    steps.append(StepResult(failed.step, False, _ms(start)))
    return Outcome(False, failed.message, _ms(start), failed_step=failed.step, steps=steps)


def test(cfg: ConnConfig) -> Outcome:
    """Ping and sign in, check the login can read the database, list the collections (what a copy would read)."""
    start = time.perf_counter()
    steps: list[StepResult] = []
    host, port = (cfg.host or "", int(cfg.port or DEFAULT_PORT))
    try:
        database = database_name(cfg)
        with connected(cfg, steps) as found:
            step_start = time.perf_counter()
            db = found.client[database]
            picked = chosen(cfg, collections(db), database)
            try:
                db[picked[0][0]].find_one({}, projection={"_id": 1}, max_time_ms=10_000)
            except OperationFailure as exc:
                raise StepFailed("open", CANT_READ.format(database=database)) from exc
            steps.append(StepResult("open", True, _ms(step_start)))
            try:
                rights: str | None = access(found.client, database)
            except PyMongoError:
                rights = None  # not reported: no warning either way
    except StepFailed as failed:
        return _failed_outcome(failed, steps, start)
    except PyMongoError as exc:
        return _failed_outcome(classify(exc, host, port), steps, start)
    warnings = {"can_write": [CAN_WRITE], "no_login": [NO_LOGIN]}.get(rights or "", [])
    label = f"MongoDB {found.version}" if found.version else "MongoDB"
    names = [name for name, _ in picked]
    noun = "collection" if len(names) == 1 else "collections"
    message = f"Connected ({label}, {found.sign_in_ms} ms). {len(names):,} {noun} to copy: {_listed(names)}."
    if warnings:
        message += " " + " ".join(warnings)
    return Outcome(
        True,
        message,
        _ms(start),
        server_version=found.version,
        warnings=warnings,
        read_only_verified=None if rights is None else rights == "read_only",
        steps=steps,
    )


# --- The copy ------------------------------------------------------------------------------------------------------


def _estimate(collection: Any) -> int | None:
    """The collection's document count from its metadata (no scan); None when the server can't say (some views)."""
    try:
        return int(collection.estimated_document_count(maxTimeMS=10_000))
    except PyMongoError:
        return None


def sample_size(cfg: ConnConfig) -> int:
    try:
        value = int(float(cfg.options.get("sample_size") or SAMPLE_DEFAULT))
    except (TypeError, ValueError):
        value = SAMPLE_DEFAULT
    return min(SAMPLE_MAX, max(SAMPLE_MIN, value))


def copy_collection(
    collection: Any,
    kind: str,
    name: str,
    folder: Path,
    *,
    sample: int,
    cap: int,
    deadline: float,
) -> Table:
    """One collection into one Parquet file: sample, then read everything (newest first) with a projection, in
    batches, until it ends, `cap` documents are in, or `deadline` (time.monotonic()) passes."""
    newest = kind == "collection"  # views and time-series collections have no _id index to sort by
    order = [("_id", -1)] if newest else None

    sampled = collection.find({}, batch_size=min(sample, BATCH), max_time_ms=SAMPLE_SECONDS * 1000).limit(sample)
    if order:
        sampled = sampled.sort(order)
    columns = columns_from(list(sampled))
    writer = TableWriter(folder, name, columns)

    cursor = collection.find({}, projection(columns), batch_size=BATCH).limit(cap + 1)
    if order:
        cursor = cursor.sort(order)
    cut: str | None = None
    batch: list[dict[tuple[str, ...], Any]] = []
    try:
        for document in cursor:
            if writer.rows + len(batch) >= cap:
                cut = "limit"  # the cap+1st document exists, so there were more
                break
            batch.append(flatten(document))
            if len(batch) >= BATCH:
                writer.write(batch)
                batch = []
                if time.monotonic() >= deadline and cursor.alive:
                    cut = "time"
                    break
    finally:
        cursor.close()
    writer.write(batch)
    path = writer.finish()
    table = Table(name, None, collection.name, parquet=path)
    if cut:
        table.cut_short = {"reason": cut, "total": _estimate(collection), "newest": newest}
    return table


def read(cfg: ConnConfig) -> list[Table]:
    """Every chosen collection, copied. Raises SyncFailed with the words the card shows."""
    settings = get_settings()
    cap = max(1, settings.mongodb_max_documents)
    budget = max(60, settings.mongodb_sync_minutes * 60)
    started = time.monotonic()
    folder = files.new_staging()
    current = ""
    try:
        database = database_name(cfg)
        with connected(cfg) as found:
            db = found.client[database]
            picked = chosen(cfg, collections(db), database)
            names = unique_names([table_name(name) for name, _ in picked])
            counts = {name: _estimate(db[name]) or 0 for name, _ in picked}
            # Smallest first: what they leave of the time passes on to the larger ones.
            order = sorted(range(len(picked)), key=lambda i: counts[picked[i][0]])
            tables: dict[int, Table] = {}
            for position, i in enumerate(order):
                current, kind = picked[i]
                share = max(0.0, started + budget - time.monotonic()) / (len(order) - position)
                tables[i] = copy_collection(
                    db[current],
                    kind,
                    names[i],
                    folder,
                    sample=sample_size(cfg),
                    cap=cap,
                    deadline=time.monotonic() + share,
                )
            return [tables[i] for i in range(len(picked))]
    except StepFailed as failed:
        shutil.rmtree(folder, ignore_errors=True)
        raise SyncFailed(failed.message) from failed
    except OperationFailure as exc:
        shutil.rmtree(folder, ignore_errors=True)
        if exc.code == 13:
            raise SyncFailed(f'This login can\'t read the collection "{current}".') from exc
        raise SyncFailed(f"MongoDB refused to read {current or 'the database'}: {_first_line(exc)}") from exc
    except AutoReconnect as exc:
        shutil.rmtree(folder, ignore_errors=True)
        raise SyncFailed(LOST.format(collection=current or "the database")) from exc
    except PyMongoError as exc:
        shutil.rmtree(folder, ignore_errors=True)
        raise SyncFailed(classify(exc, cfg.host or "", int(cfg.port or DEFAULT_PORT)).message) from exc
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise


# --- The form --------------------------------------------------------------------------------------------------------


def check_form(cfg: ConnConfig, fields: dict[str, str]) -> None:
    """MongoDB's own form rules, after the generic ones (connections/config.py)."""
    options = cfg.options
    uri = cfg.secrets.get("connection_string")
    if (options.get("connect_with") or "uri") == "uri" and isinstance(uri, str) and uri.strip():
        problem = uri_problem(uri)
        if problem:
            fields["connection_string"] = problem
    database = options.get("database")
    if isinstance(database, str) and _BAD_DATABASE.search(database):
        fields["database"] = DATABASE_NAME
    if "sample_size" in options:
        number = options["sample_size"]
        if not (float(number).is_integer() and SAMPLE_MIN <= number <= SAMPLE_MAX):
            fields["sample_size"] = SAMPLE_RANGE
        else:
            options["sample_size"] = int(number)
