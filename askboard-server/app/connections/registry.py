"""The connection type registry (plan 01 section 4.1).

Every type the Connect Database picker offers is declared here once: its label, group, description,
form fields, ports, TLS modes and setup hint. The web app builds the picker and every connector form from
`GET /connections/types`, so nothing about a type is hard-coded in the browser except its icon name.

Texts follow plan 3.17. The upload drop zone's headline ("Choose or drop a CSV file", "an Excel file") is
built in the web app, so it never doubles the word "file" of a type label nor writes "a Excel".

Server-only parts (never sent to the browser): the sqlglot dialect, the version query and how the
read-only probe works, plus the URL builders in `engines.py`.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

# "oauth": a "Sign in to Google / Microsoft" button whose value is an oauth_grants id; "note": an amber caution box
# with no value ("An open link"). Both are phase 13 app connector kinds (plan 13 section 3.13).
FieldKind = Literal["text", "port", "secret", "secret_text", "select", "number", "oauth", "note"]
Width = Literal["half", "full", "third"]
# "document_db": MongoDB. A database server like the relational ones (so the Databases list counts it under Servers),
# but with no SQL, so its collections are copied and queried like an app connection's copy.
Kind = Literal["server", "warehouse", "query_engine", "analytical", "file", "app", "documents", "document_db"]
SYNCED_KINDS = ("app", "document_db")

# Fields stored in their own columns; every other non-secret field goes to `connections.options`.
COLUMN_FIELDS = ("host", "port", "database_name", "username")

STORED_ENCRYPTED = "Stored encrypted"


@dataclass(frozen=True)
class Option:
    value: str
    label: str


@dataclass(frozen=True)
class ShowWhen:
    """Show a field only while another field has one of these values (Snowflake's "Sign in with")."""

    field: str
    equals: tuple[str, ...]


@dataclass(frozen=True)
class FieldSpec:
    name: str
    label: str
    kind: FieldKind = "text"
    required: bool = False
    width: Width = "half"
    placeholder: str | None = None
    help: str | None = None
    options: tuple[Option, ...] = ()
    default: str | None = None
    rows: int | None = None  # textareas
    show_when: ShowWhen | None = None

    @property
    def is_secret(self) -> bool:
        return self.kind in ("secret", "secret_text")

    def public(self) -> dict[str, Any]:
        out: dict[str, Any] = {"name": self.name, "label": self.label, "kind": self.kind, "required": self.required}
        out["width"] = self.width
        for key in ("placeholder", "help", "default", "rows"):
            value = getattr(self, key)
            if value is not None:
                out[key] = value
        if self.options:
            out["options"] = [asdict(o) for o in self.options]
        if self.show_when:
            out["show_when"] = {"field": self.show_when.field, "equals": list(self.show_when.equals)}
        return out


@dataclass(frozen=True)
class TypeSpec:
    db_type: str
    label: str
    category: str
    description: str
    family: str
    kind: Kind
    engine: str
    icon: str
    setup: str | None = None
    fields: tuple[FieldSpec, ...] = ()
    default_port: int | None = None
    tls_port: int | None = None
    tls_modes: tuple[str, ...] = ()
    tls_default: bool = False
    aliases: tuple[str, ...] = ()
    extensions: tuple[str, ...] = ()  # file types
    available: bool = True  # False: shown in the picker, built in phase 13 (4.14)
    # server-only
    dialect: str | None = None
    version_query: str | None = None
    hidden_schemas: tuple[str, ...] = field(default=())

    @property
    def has_host(self) -> bool:
        return any(f.name == "host" for f in self.fields)

    @property
    def is_file(self) -> bool:
        """Stored as Parquet files and queried with DuckDB: uploaded files, and the copies of app connections (plan 13
        section 4.10) and MongoDB, so SQL Lab, datasets, charts and row rules treat them all the same way."""
        return self.kind == "file" or self.kind in SYNCED_KINDS

    @property
    def is_upload(self) -> bool:
        """A file the member uploads (CSV, Excel, ...): its data only changes when a new file is uploaded."""
        return self.kind == "file"

    @property
    def is_app(self) -> bool:
        """A copy kept up to date by syncs: the app connections (Google Sheets, Excel, TallyPrime ..., plan 13) and
        MongoDB. They share the schedule, "Update now", the card's status line and the sync history."""
        return self.kind in SYNCED_KINDS

    @property
    def shows_tls(self) -> bool:
        """The "Encrypt the connection (SSL/TLS)" row: server types with a host only (plan 3.12 item 5); never for
        synced copies (TallyPrime's private-network address is plain HTTP on the office network, and MongoDB asks
        about TLS among its own fields, since a connection string carries its own TLS settings)."""
        return self.has_host and not self.is_app

    def field(self, name: str) -> FieldSpec | None:
        return next((f for f in self.fields if f.name == name), None)

    def secret_fields(self) -> list[FieldSpec]:
        return [f for f in self.fields if f.is_secret]

    def _field_public(self, f: FieldSpec) -> dict[str, Any]:
        out = f.public()
        if f.kind == "select":
            out["options"] = [asdict(o) for o in offered_options(self, f)]
        return out

    def public(self) -> dict[str, Any]:
        return {
            "db_type": self.db_type,
            "label": self.label,
            "category": self.category,
            "description": self.description,
            "family": self.family,
            "kind": self.kind,
            "icon": self.icon,
            "default_port": self.default_port,
            "tls_port": self.tls_port,
            "tls_modes": list(self.tls_modes),
            "tls_default": self.tls_default,
            "shows_tls": self.shows_tls,
            "setup": self.setup,
            "fields": [self._field_public(f) for f in self.fields],
            "extensions": list(self.extensions),
            "aliases": list(self.aliases),
            "offered": True,
            "available": self.available,
        }


# --- Shared field sets --------------------------------------------------------------------------


def _server_fields(
    database_label: str = "Database",
    database_placeholder: str = "analytics",
    host_placeholder: str = "db.example.com",
    database_required: bool = False,
) -> tuple[FieldSpec, ...]:
    """Host, Port, Database, Username, Password: the shape of every relational form (plan 3.17)."""
    return (
        FieldSpec("host", "Host", required=True, placeholder=host_placeholder),
        FieldSpec("port", "Port", kind="port"),
        FieldSpec("database_name", database_label, required=database_required, placeholder=database_placeholder),
        FieldSpec("username", "Username", placeholder="readonly"),
        FieldSpec("password", "Password", kind="secret", width="full", placeholder=STORED_ENCRYPTED),
    )


PG_TLS = ("require", "verify-ca", "verify-full")
SELECT_ONLY = "Connect with a login that holds SELECT and nothing more, on just the databases you want to share."
READ_ONLY_PG = "Connect with a read-only login: GRANT SELECT on the schemas you want to share and no other rights."
PG_HIDDEN = ("information_schema", "pg_catalog", "pg_toast")
MYSQL_HIDDEN = ("information_schema", "mysql", "performance_schema", "sys")

FOR_AI = "For Ask AI"
APPS = "Apps & spreadsheets"
RELATIONAL = "Relational databases"
# MongoDB gets a group of its own: it is a database server, not an app or a spreadsheet, and it isn't relational.
# It sits right after the relational group, so the everyday operational databases are read together.
DOCUMENT_DBS = "Document databases"
WAREHOUSES = "Cloud data warehouses"
QUERY_ENGINES = "Query engines"
ANALYTICAL = "Analytical databases"
FILES = "Files"

# Group order of the picker (plan 3.11). The web groups tiles in the order TYPES lists them, so keep both in step.
CATEGORIES = (FOR_AI, APPS, RELATIONAL, DOCUMENT_DBS, WAREHOUSES, QUERY_ENGINES, ANALYTICAL, FILES)


def _documents_tile(db_type: str, label: str, description: str, icon: str, aliases: tuple[str, ...]) -> TypeSpec:
    """The "Documents" tile: it opens the Documents for Insight AI dialog (plan 13, 3.11), never a connection form,
    so `parse_form` refuses it as a connection type."""
    return TypeSpec(db_type, label, FOR_AI, description, db_type, "documents", db_type, icon, aliases=aliases)


# --- App connectors (plan 13 sections 3.13 and 4.10 to 4.12) --------------------------------------------------------

# "Keep it up to date" (4.11): the value is also stored in `connections.sync_interval` for the every-minute beat.
SYNC_INTERVALS: tuple[Option, ...] = (
    Option("5m", "Every 5 minutes"),
    Option("15m", "Every 15 minutes"),
    Option("30m", "Every 30 minutes"),
    Option("1h", "Every hour"),
    Option("6h", "Every 6 hours"),
    Option("12h", "Every 12 hours"),
    Option("1d", "Every day"),
    Option("manual", "Only when I ask"),
)
OAUTH_OPTION = Option("oauth", "Your own account")
SERVICE_ACCOUNT_OPTION = Option("service_account", "A service account")
OPEN_LINK_OPTION = Option("open_link", "An open link")
TALLY_PROGRAM_OPTION = Option("program", "A helper program on the Tally computer pushes the data (recommended)")
TALLY_DIRECT_OPTION = Option("direct", "Tally's address on a private network")
SOME_ONLY = "To read just some of them, list their names with commas between."
OPEN_LINK_CAUTION = "The file is readable by anyone with the link, so choose this only for data that is public already."
OPEN_LINK_NOTE = FieldSpec(
    "open_link_note", "An open link", kind="note", width="full", help=OPEN_LINK_CAUTION,
    show_when=ShowWhen("auth", ("open_link",)),
)  # fmt: skip
HEADER_ROW = FieldSpec("header_row", "Column names are in row", kind="number", default="1")
# Which OAuth app a type's "Your own account" uses (offered only when that provider is configured, 4.10).
OAUTH_PROVIDER = {"google_sheets": "google", "google_forms": "google", "excel_online": "microsoft"}


def _open_as(options: tuple[Option, ...], default: str) -> FieldSpec:
    return FieldSpec("auth", "Open it as", kind="select", width="full", default=default, options=options)


def _oauth_field(label: str) -> FieldSpec:
    return FieldSpec("oauth_grant_id", label, kind="oauth", required=True, width="full",
                     show_when=ShowWhen("auth", ("oauth",)))  # fmt: skip


def _service_account_field(help_text: str) -> FieldSpec:
    return FieldSpec(
        "service_account_json",
        "Service account key (JSON)",
        kind="secret_text",
        required=True,
        width="full",
        placeholder='{ "type": "service_account", ... }',
        help=help_text,
        rows=6,
        show_when=ShowWhen("auth", ("service_account",)),
    )


def _keep_up_to_date(default: str) -> FieldSpec:
    return FieldSpec("sync_interval", "Keep it up to date", kind="select", default=default, options=SYNC_INTERVALS)


def _app(
    db_type: str,
    label: str,
    description: str,
    aliases: tuple[str, ...],
    *,
    setup: str,
    fields: tuple[FieldSpec, ...],
    default_port: int | None = None,
) -> TypeSpec:
    """An app connector: its data is copied into Parquet files and queried with DuckDB, like an uploaded file."""
    return TypeSpec(
        db_type,
        label,
        APPS,
        description,
        family=db_type,
        kind="app",
        engine=db_type,
        icon="sheet",
        setup=setup,
        fields=fields,
        default_port=default_port,
        aliases=aliases,
        dialect="duckdb",
    )


def offered_options(spec: TypeSpec, field_spec: FieldSpec) -> tuple[Option, ...]:
    """A select's options as this installation offers them (4.10, 4.12): "Your own account" only with the provider's
    OAuth app configured, TallyPrime's private-network address only when private addresses are allowed."""
    from app.config import get_settings

    settings = get_settings()
    options = field_spec.options
    if field_spec.name == "auth" and spec.db_type in OAUTH_PROVIDER:
        provider = OAUTH_PROVIDER[spec.db_type]
        configured = settings.google_oauth_client_id if provider == "google" else settings.microsoft_oauth_client_id
        if not configured:
            options = tuple(o for o in options if o.value != "oauth")
    if spec.db_type == "tallyprime" and field_spec.name == "reach" and not settings.allow_private_networks:
        options = tuple(o for o in options if o.value != "direct")
    return options


def _mongodb() -> TypeSpec:
    """MongoDB (app/connectors/mongodb.py). Its collections are copied into Parquet on the app connectors' schedule
    and queried with DuckDB, one table per collection. People reach it either with the connection string their host
    hands out (Atlas shows one under Connect, so that is the default) or with a host, port and login."""
    by_string = ShowWhen("connect_with", ("uri",))
    by_host = ShowWhen("connect_with", ("host",))
    return TypeSpec(
        "mongodb",
        "MongoDB",
        DOCUMENT_DBS,
        "The popular document database, synced on a schedule with one table per collection.",
        family="mongodb",
        kind="document_db",
        engine="mongodb",
        icon="braces",
        setup="Connect with a login that has the read role on this database and nothing more. Nested fields become "
        "columns of their own (customer.city is read as customer_city), and lists are kept as JSON text.",
        fields=(
            FieldSpec(
                "connect_with",
                "Connect with",
                kind="select",
                width="full",
                default="uri",
                options=(Option("uri", "A connection string"), Option("host", "Host and port")),
            ),
            FieldSpec(
                "connection_string",
                "Connection string",
                kind="secret",
                required=True,
                width="full",
                placeholder="mongodb+srv://reader:password@cluster0.example.mongodb.net",
                help="It starts with mongodb:// or mongodb+srv://. Stored encrypted, password and all.",
                show_when=by_string,
            ),
            FieldSpec("host", "Host", required=True, placeholder="mongo.example.com", show_when=by_host),
            FieldSpec("port", "Port", kind="port", show_when=by_host),
            FieldSpec("username", "Username", placeholder="readonly", show_when=by_host),
            FieldSpec("password", "Password", kind="secret", placeholder=STORED_ENCRYPTED, show_when=by_host),
            FieldSpec(
                "auth_source",
                "Auth database",
                placeholder="admin",
                help="The database the login was created in.",
                show_when=by_host,
            ),
            FieldSpec(
                "tls",
                "Encrypt the connection (TLS)",
                kind="select",
                default="off",
                options=(
                    Option("off", "No"),
                    Option("on", "Yes"),
                    Option("no_verify", "Yes, without checking the certificate"),
                ),
                show_when=by_host,
            ),
            FieldSpec("database", "Database", required=True, placeholder="shop"),
            FieldSpec("collections", "Collections", placeholder="All of them", help=SOME_ONLY),
            FieldSpec(
                "sample_size",
                "Documents read for column types",
                kind="number",
                default="1000",
                help="Each collection's columns and their types come from this many of its newest documents.",
            ),
            _keep_up_to_date("1h"),
        ),
        default_port=27017,
        aliases=("mongo", "atlas", "nosql", "document database"),
        dialect="duckdb",
    )


def _file(
    db_type: str, label: str, description: str, extensions: tuple[str, ...], aliases: tuple[str, ...]
) -> TypeSpec:
    return TypeSpec(
        db_type,
        label,
        FILES,
        description,
        family=db_type,
        kind="file",
        engine=db_type,
        icon="file-spreadsheet",
        extensions=extensions,
        aliases=aliases,
        dialect="duckdb",
    )


TYPES: tuple[TypeSpec, ...] = (
    _documents_tile(
        "documents",
        "Documents",
        "PDF, text or Markdown files for Ask AI to answer questions from (not used in charts or boards)",
        "file-text",
        ("pdf", "markdown"),
    ),
    _app(
        "google_sheets",
        "Google Sheets",
        "Any Google Drive spreadsheet, shared or private, synced on a schedule with one table per tab.",
        ("gsheets", "spreadsheet"),
        setup="Every tab is read as its own table. The spreadsheet itself is only read, never edited.",
        fields=(
            FieldSpec(
                "link",
                "Spreadsheet link",
                required=True,
                width="full",
                placeholder="https://docs.google.com/spreadsheets/d/.../edit",
            ),
            _open_as((OAUTH_OPTION, SERVICE_ACCOUNT_OPTION, OPEN_LINK_OPTION), "service_account"),
            _oauth_field("Google account"),
            _service_account_field(
                "The JSON key of a Google Cloud service account. Give its client_email view access to the "
                "spreadsheet. Stored encrypted."
            ),
            OPEN_LINK_NOTE,
            FieldSpec("tabs", "Tabs", placeholder="All of them", help=SOME_ONLY),
            HEADER_ROW,
            _keep_up_to_date("15m"),
        ),
    ),
    _app(
        "google_forms",
        "Google Forms",
        "Every response to a Google Form as a row, synced on a schedule.",
        ("gforms",),
        setup="Responses land in a single table named responses, one row per response.",
        fields=(
            FieldSpec(
                "link",
                "Form's edit link",
                required=True,
                width="full",
                placeholder="https://docs.google.com/forms/d/.../edit",
                help="The link of the form's editor page, not the link people use to respond.",
            ),
            _open_as((OAUTH_OPTION, SERVICE_ACCOUNT_OPTION), "service_account"),
            _oauth_field("Google account"),
            _service_account_field(
                "The JSON key of a Google Cloud service account. Add its client_email as an editor of the form, "
                "since Google shows responses to editors only. Stored encrypted."
            ),
            _keep_up_to_date("15m"),
        ),
    ),
    _app(
        "excel_online",
        "Microsoft Excel (OneDrive, SharePoint)",
        "An Excel workbook stored in OneDrive or SharePoint (Microsoft Forms responses too), synced on a "
        "schedule with one table per sheet.",
        ("onedrive", "sharepoint", "office 365"),
        setup="Every sheet is read as its own table. For a Microsoft Form, link the workbook that holds its "
        "responses (in Forms: Responses, then Open in Excel).",
        fields=(
            FieldSpec(
                "link",
                "Workbook link",
                required=True,
                width="full",
                placeholder="https://yourcompany.sharepoint.com/:x:/...",
                help="In Excel: Share, then Copy link.",
            ),
            _open_as((Option("app", "Your organization's own app"), OAUTH_OPTION, OPEN_LINK_OPTION), "app"),
            FieldSpec(
                "tenant_id",
                "Directory (tenant) ID",
                required=True,
                placeholder="xxxxxxxx-xxxx-...",
                show_when=ShowWhen("auth", ("app",)),
            ),
            FieldSpec(
                "client_id",
                "Application (client) ID",
                required=True,
                placeholder="xxxxxxxx-xxxx-...",
                show_when=ShowWhen("auth", ("app",)),
            ),
            FieldSpec(
                "client_secret",
                "Client secret",
                kind="secret",
                required=True,
                width="full",
                placeholder=STORED_ENCRYPTED,
                help="From an app registration in Microsoft Entra that has been granted the Files.Read.All "
                "application permission.",
                show_when=ShowWhen("auth", ("app",)),
            ),
            _oauth_field("Microsoft account"),
            OPEN_LINK_NOTE,
            FieldSpec("tabs", "Sheets", placeholder="All of them", help=SOME_ONLY),
            HEADER_ROW,
            _keep_up_to_date("15m"),
        ),
    ),
    _app(
        "tallyprime",
        "TallyPrime",
        "Ledgers, stock items and vouchers from your TallyPrime books, synced on a schedule.",
        ("tally erp",),
        setup="First make TallyPrime answer on port 9000, as Server or Both: press F1, open Settings, then "
        "Connectivity (called Advanced Configuration in some releases). Once connected, get the program from "
        "this connection and start it once on the Tally computer.",
        default_port=9000,
        fields=(
            FieldSpec(
                "reach",
                "How to reach Tally",
                kind="select",
                width="full",
                default="program",
                options=(TALLY_PROGRAM_OPTION, TALLY_DIRECT_OPTION),
            ),
            FieldSpec(
                "host",
                "Host",
                required=True,
                placeholder="192.168.1.20",
                show_when=ShowWhen("reach", ("direct",)),
            ),
            FieldSpec("port", "Port", kind="port", show_when=ShowWhen("reach", ("direct",))),
            FieldSpec(
                "company",
                "Company",
                placeholder="The one open in Tally",
                help="Its name exactly as Tally shows it.",
            ),
            FieldSpec(
                "vouchers_from",
                "Vouchers from",
                placeholder="dd-mm-yyyy",
                help="Leave empty to begin on 1 April of the previous financial year.",
            ),
            _keep_up_to_date("1h"),
        ),
    ),
    _app(
        "tally_forms",
        "Tally forms (tally.so)",
        "Every submission to a tally.so form as a row, synced on a schedule.",
        ("tally.so",),
        setup="Submissions land in a single table named submissions, one row per submission.",
        fields=(
            FieldSpec("link", "Form link", required=True, width="full", placeholder="https://tally.so/r/abc123"),
            FieldSpec(
                "api_key",
                "API key",
                kind="secret",
                required=True,
                width="full",
                placeholder=STORED_ENCRYPTED,
                help="Create one in tally.so under Settings > API keys.",
            ),
            _keep_up_to_date("15m"),
        ),
    ),
    TypeSpec(
        "postgres",
        "PostgreSQL",
        RELATIONAL,
        "The open-source relational database.",
        family="postgres",
        kind="server",
        engine="postgresql",
        icon="server",
        setup=READ_ONLY_PG,
        fields=_server_fields(),
        default_port=5432,
        tls_modes=PG_TLS,
        aliases=("postgresql", "postgres", "psql"),
        dialect="postgres",
        version_query="SHOW server_version",
        hidden_schemas=PG_HIDDEN,
    ),
    TypeSpec(
        "mysql",
        "MySQL",
        RELATIONAL,
        "The popular open-source relational database.",
        family="mysql",
        kind="server",
        engine="mysql",
        icon="server",
        setup=SELECT_ONLY,
        fields=_server_fields(),
        default_port=3306,
        tls_modes=PG_TLS,
        aliases=("mysql",),
        dialect="mysql",
        version_query="SELECT VERSION()",
        hidden_schemas=MYSQL_HIDDEN,
    ),
    TypeSpec(
        "mariadb",
        "MariaDB",
        RELATIONAL,
        "The community fork of MySQL.",
        family="mysql",
        kind="server",
        engine="mariadb",
        icon="server",
        setup=SELECT_ONLY,
        fields=_server_fields(),
        default_port=3306,
        tls_modes=PG_TLS,
        aliases=("mariadb", "maria"),
        dialect="mysql",
        version_query="SELECT VERSION()",
        hidden_schemas=MYSQL_HIDDEN,
    ),
    TypeSpec(
        "mssql",
        "Microsoft SQL Server",
        RELATIONAL,
        "Microsoft's relational database.",
        family="mssql",
        kind="server",
        engine="mssql",
        icon="server",
        setup="Connect with a login whose only role is db_datareader.",
        fields=_server_fields(),
        default_port=1433,
        tls_modes=("require", "verify-full"),
        aliases=("mssql", "sql server", "sqlserver", "azure sql", "tsql"),
        dialect="tsql",
        version_query="SELECT CAST(SERVERPROPERTY('ProductVersion') AS VARCHAR(64))",
        hidden_schemas=(
            "INFORMATION_SCHEMA",
            "sys",
            "guest",
            "db_owner",
            "db_accessadmin",
            "db_securityadmin",
            "db_ddladmin",
            "db_backupoperator",
            "db_datareader",
            "db_datawriter",
            "db_denydatareader",
            "db_denydatawriter",
        ),
    ),
    TypeSpec(
        "oracle",
        "Oracle Database",
        RELATIONAL,
        "Oracle's relational database.",
        family="oracle",
        kind="server",
        engine="oracle",
        icon="server",
        setup="Connect with a login that has CREATE SESSION plus SELECT on the tables you want to share.",
        fields=_server_fields("Service name", "ORCLPDB1", database_required=True),
        default_port=1521,
        tls_port=2484,
        tls_modes=("require", "verify-full"),
        aliases=("oracle", "oracledb"),
        dialect="oracle",
        version_query="SELECT version FROM product_component_version WHERE ROWNUM = 1",
        hidden_schemas=("SYS", "SYSTEM", "XDB", "OUTLN", "DBSNMP", "APPQOSSYS", "AUDSYS", "GSMADMIN_INTERNAL"),
    ),
    _mongodb(),
    TypeSpec(
        "snowflake",
        "Snowflake",
        WAREHOUSES,
        "The cloud data warehouse.",
        family="snowflake",
        kind="warehouse",
        engine="snowflake",
        icon="database",
        setup="Connect with a read-only role: USAGE on the warehouse, the database and its schemas, plus SELECT "
        "on the tables. Prefer a key pair, as Snowflake is retiring sign-in with a password alone.",
        fields=(
            FieldSpec(
                "account",
                "Account identifier",
                required=True,
                placeholder="myorg-myaccount",
                help="Find it in Snowflake: open the menu under your name (bottom left), then Account > View "
                "account details. You can paste the account URL instead.",
            ),
            FieldSpec("database_name", "Database", required=True, placeholder="ANALYTICS"),
            FieldSpec("username", "Username", required=True, placeholder="DATAVIZ_READER"),
            FieldSpec(
                "auth_method",
                "Sign in with",
                kind="select",
                required=True,
                default="key_pair",
                options=(
                    Option("key_pair", "Key pair (recommended)"),
                    Option("password", "Password"),
                    Option("token", "Programmatic access token"),
                ),
            ),
            FieldSpec(
                "private_key",
                "Private key",
                kind="secret_text",
                required=True,
                width="full",
                rows=5,
                placeholder="-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----",
                help="The .p8 private key whose public half is set as this user's RSA_PUBLIC_KEY. Stored encrypted.",
                show_when=ShowWhen("auth_method", ("key_pair",)),
            ),
            FieldSpec(
                "private_key_passphrase",
                "Passphrase (if the key has one)",
                kind="secret",
                width="full",
                placeholder="None",
                show_when=ShowWhen("auth_method", ("key_pair",)),
            ),
            FieldSpec(
                "password",
                "Password",
                kind="secret",
                required=True,
                width="full",
                placeholder=STORED_ENCRYPTED,
                show_when=ShowWhen("auth_method", ("password",)),
            ),
            FieldSpec(
                "token",
                "Programmatic access token",
                kind="secret",
                required=True,
                width="full",
                placeholder=STORED_ENCRYPTED,
                show_when=ShowWhen("auth_method", ("token",)),
            ),
            FieldSpec("warehouse", "Warehouse", width="third", placeholder="COMPUTE_WH"),
            FieldSpec("role", "Role", width="third", placeholder="ANALYST_ROLE"),
            FieldSpec("schema", "Schema", width="third", placeholder="PUBLIC"),
        ),
        aliases=("snowflake", "snowflakecomputing"),
        dialect="snowflake",
        version_query="SELECT CURRENT_VERSION()",
        hidden_schemas=("INFORMATION_SCHEMA",),
    ),
    TypeSpec(
        "bigquery",
        "Google BigQuery",
        WAREHOUSES,
        "Google Cloud's serverless data warehouse.",
        family="bigquery",
        kind="warehouse",
        engine="bigquery",
        icon="database",
        setup="BigQuery charges for every query. Fill in Most a query may bill to refuse any query that would "
        "scan more than that.",
        fields=(
            FieldSpec("project_id", "Project ID", required=True, placeholder="my-project-123"),
            FieldSpec("default_dataset", "Default dataset (optional)", placeholder="sales"),
            FieldSpec(
                "service_account_json",
                "Service account key (JSON)",
                kind="secret_text",
                required=True,
                width="full",
                rows=5,
                placeholder='{\n  "type": "service_account",\n  "project_id": "...",\n  ...\n}',
                help="The JSON key of a service account holding the BigQuery Data Viewer and BigQuery Job User "
                "roles. Stored encrypted.",
            ),
            FieldSpec("location", "Location (optional)", placeholder="US, EU, europe-west2"),
            FieldSpec(
                "maximum_bytes_billed_gb",
                "Most a query may bill (optional) (GB)",
                kind="number",
                placeholder="No limit",
            ),
        ),
        aliases=("bigquery", "bq", "google cloud", "gcp"),
        dialect="bigquery",
        hidden_schemas=("INFORMATION_SCHEMA",),
    ),
    TypeSpec(
        "redshift",
        "Amazon Redshift",
        WAREHOUSES,
        "AWS's data warehouse.",
        family="postgres",
        kind="warehouse",
        engine="redshift",
        icon="server",
        setup=READ_ONLY_PG,
        fields=_server_fields("Database", "dev", "examplecluster.abc123.us-east-1.redshift.amazonaws.com"),
        default_port=5439,
        tls_modes=PG_TLS,
        aliases=("redshift", "aws", "amazon"),
        dialect="redshift",
        version_query="SELECT version()",
        hidden_schemas=(*PG_HIDDEN, "pg_internal", "pg_automv"),
    ),
    TypeSpec(
        "athena",
        "Amazon Athena",
        QUERY_ENGINES,
        "AWS's SQL over data in S3.",
        family="athena",
        kind="query_engine",
        engine="athena",
        icon="database",
        setup="Use a long-term IAM access key (temporary ASIA keys won't work) with rights to query through Athena, "
        "read the Glue catalog and the underlying data, and write query results. Leave Query results location "
        "empty if the workgroup already defines one.",
        fields=(
            FieldSpec("region", "AWS region", required=True, placeholder="us-east-1"),
            FieldSpec("database_name", "Database", placeholder="default"),
            FieldSpec("access_key_id", "Access key ID", required=True, placeholder="AKIA…"),
            FieldSpec(
                "secret_access_key", "Secret access key", kind="secret", required=True, placeholder=STORED_ENCRYPTED
            ),
            FieldSpec("s3_staging_dir", "Query results location", placeholder="s3://my-athena-results/askboard/"),
            FieldSpec("work_group", "Workgroup (optional)", placeholder="primary"),
        ),
        aliases=("athena", "aws", "amazon", "s3", "presto", "trino"),
        dialect="athena",
        hidden_schemas=("information_schema",),
    ),
    TypeSpec(
        "clickhouse",
        "ClickHouse",
        ANALYTICAL,
        "A column-oriented database built for real-time analytics.",
        family="clickhouse",
        kind="analytical",
        engine="clickhouse",
        icon="server",
        setup="Connect as a user whose settings profile has readonly = 1.",
        fields=_server_fields(host_placeholder="clickhouse.example.com"),
        default_port=8123,
        tls_port=8443,
        tls_modes=("require", "verify-full"),
        aliases=("clickhouse", "ch"),
        dialect="clickhouse",
        version_query="SELECT version()",
        hidden_schemas=("system", "INFORMATION_SCHEMA", "information_schema"),
    ),
    _file("sqlite", "SQLite", "A SQLite database file you upload.", (".sqlite", ".sqlite3", ".db"), ("sqlite3", "db")),
    _file("csv", "CSV file", "A CSV file you upload, read as one table.", (".csv",), ("csv", "tsv", "comma")),
    _file(
        "excel",
        "Excel file",
        "An Excel workbook you upload, with one table per sheet.",
        (".xlsx", ".xls"),
        ("excel", "xlsx", "xls", "spreadsheet"),
    ),
    _file(
        "json",
        "JSON file",
        "A JSON file you upload, read as one table.",
        (".json", ".jsonl", ".ndjson"),
        ("json", "jsonl", "ndjson"),
    ),
    _file("parquet", "Parquet file", "A Parquet file you upload, read as one table.", (".parquet",), ("parquet",)),
)

BY_TYPE: dict[str, TypeSpec] = {t.db_type: t for t in TYPES}


def get_type(db_type: str) -> TypeSpec | None:
    return BY_TYPE.get(db_type)


def public_types(later_visible: bool = True) -> list[dict[str, Any]]:
    """What `GET /connections/types` sends, in picker order."""
    return [t.public() for t in TYPES if t.available or later_visible]


# The 14 flags of ADVANCED > SQL Lab and Performance, plus Security's two boxes, with their
# defaults (plan 3.13 to 3.15). `table_name` is added for file connections.
METADATA_DEFAULTS: dict[str, Any] = {
    "expose_in_sqllab": True,
    "allow_ctas": False,
    "allow_cvas": False,
    "allow_ddl_dml": False,
    "enable_query_cost_estimation": True,
    "allow_explore": True,
    "disable_sql_lab_preview_queries": False,
    "enable_schema_row_expansion": False,
    "chart_cache_timeout": None,
    "schema_cache_timeout": None,
    "table_cache_timeout": None,
    "asynchronous_query_execution": False,
    "cancel_query_on_window_unload": False,
    "impersonate_user": False,
    "allow_file_upload": False,
}

EXTRA_DEFAULTS: dict[str, Any] = {"metadata_params": {}, "engine_params": {}, "version": None}
