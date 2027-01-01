"""SQLAlchemy engines for server connections (plan 01 sections 4.1, 4.7 and 4.9).

`build_engine` turns a ConnConfig into an engine: the driver URL, TLS settings (unticked box = use TLS when
the server offers it; ticked = require it, optionally verifying the certificate), the checked IP from the
private network guard, pool settings and the allowed ENGINE PARAMETERS. Every new database session is put
in read-only mode where the engine supports it, unless "Allow DDL and DML" is ticked.

`engine_for` keeps one engine per connection and config version, per process: at most 50, least recently
used first out, and engines idle for 15 minutes are disposed. Editing or deleting a connection bumps its
config version or calls `forget`, so old pools are closed.
"""

from __future__ import annotations

import json
import ssl
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import URL
from sqlalchemy.pool import NullPool

from app.config import get_settings
from app.connections.config import CONNECT_ARGS_ALLOWED, ConnConfig, fingerprint
from app.connections.guard import resolve

CONNECT_TIMEOUT = 10
STATEMENT_TIMEOUT_MS = 60_000  # until phase 07's workspace guardrails
MAX_ENGINES = 50
IDLE_SECONDS = 15 * 60
POOL_DEFAULTS = {"pool_size": 5, "max_overflow": 5, "pool_recycle": 1800, "pool_timeout": 30}

# Vendor services reached over HTTPS: no host to check (plan 4.5).
VENDOR_TYPES = {"snowflake", "bigquery", "athena"}


@dataclass
class EngineParts:
    url: URL
    connect_args: dict[str, Any] = field(default_factory=dict)
    kwargs: dict[str, Any] = field(default_factory=dict)
    session_sql: list[str] = field(default_factory=list)


def _ssl_context(mode: str | None, enabled: bool) -> ssl.SSLContext:
    """Unticked or "require": encrypt without checking the certificate; "verify-ca": check it was issued by a
    trusted authority; "verify-full": also that it names the host."""
    context = ssl.create_default_context()
    if not enabled or mode in (None, "require"):
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    elif mode == "verify-ca":
        context.check_hostname = False
    return context


def _extra_connect_args(cfg: ConnConfig) -> dict[str, Any]:
    """Allowed connect_args from ENGINE PARAMETERS, then from SECURE EXTRA (which wins)."""
    merged: dict[str, Any] = {}
    for source in (cfg.extra_json.get("engine_params") or {}, cfg.secure_extra):
        args = source.get("connect_args") if isinstance(source, dict) else None
        if isinstance(args, dict):
            merged.update({k: v for k, v in args.items() if k in CONNECT_ARGS_ALLOWED})
    return merged


def _pin(cfg: ConnConfig, address: str | None, verify_name: bool) -> str | None:
    """Connect to the checked address, except where TLS must verify the host name on the socket itself."""
    if address is None or verify_name:
        return cfg.host
    return address


def build_parts(cfg: ConnConfig, address: str | None) -> EngineParts:
    db_type = cfg.db_type
    port = cfg.port_or_default
    password = cfg.secrets.get("password") or None
    brand = get_settings().brand_name
    read_only = not cfg.allow_writes

    if db_type == "postgres":
        sslmode = cfg.tls_mode if cfg.tls_enabled and cfg.tls_mode else ("require" if cfg.tls_enabled else "prefer")
        args: dict[str, Any] = {"connect_timeout": CONNECT_TIMEOUT, "sslmode": sslmode, "application_name": brand}
        if address and address != cfg.host:
            args["hostaddr"] = address  # libpq connects here and still verifies `host` for TLS
        if sslmode.startswith("verify"):
            args["sslrootcert"] = "system"
        url = URL.create("postgresql+psycopg", cfg.username, password, cfg.host, port, cfg.database_name or None)
        sql = [f"SET statement_timeout = {STATEMENT_TIMEOUT_MS}"]
        if read_only:
            sql.append("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
        return EngineParts(url, args, session_sql=sql)

    if db_type == "redshift":
        mode = cfg.tls_mode if cfg.tls_enabled else None
        args = {"timeout": CONNECT_TIMEOUT, "ssl": cfg.tls_enabled, "application_name": brand}
        if mode:
            args["sslmode"] = "verify-full" if mode == "verify-full" else "verify-ca"
        host = _pin(cfg, address, verify_name=mode == "verify-full")
        url = URL.create("redshift+redshift_connector", cfg.username, password, host, port, cfg.database_name or "dev")
        return EngineParts(url, args, session_sql=[f"SET statement_timeout TO {STATEMENT_TIMEOUT_MS}"])

    if db_type in ("mysql", "mariadb"):
        verify_full = cfg.tls_enabled and cfg.tls_mode == "verify-full"
        # PyMySQL encrypts when given a context and the server offers TLS, and carries on in plain text when
        # it doesn't: the "preferred" mode, used while the box is unticked (plan 4.7).
        args = {
            "connect_timeout": CONNECT_TIMEOUT,
            "read_timeout": 60,
            "ssl": _ssl_context(cfg.tls_mode, cfg.tls_enabled),
            "charset": "utf8mb4",
        }
        url = URL.create(
            "mysql+pymysql", cfg.username, password, _pin(cfg, address, verify_full), port, cfg.database_name or None
        )
        sql = []
        if db_type == "mysql":
            sql.append(f"SET SESSION MAX_EXECUTION_TIME = {STATEMENT_TIMEOUT_MS}")
        if read_only:
            sql.append("SET SESSION TRANSACTION READ ONLY")
        return EngineParts(url, args, session_sql=sql)

    if db_type == "mssql":
        args = {
            "login_timeout": CONNECT_TIMEOUT,
            "timeout": 60,
            "encryption": "require" if cfg.tls_enabled else "request",
            "appname": brand,
        }
        url = URL.create("mssql+pymssql", cfg.username, password, _pin(cfg, address, False), port, cfg.database_name)
        return EngineParts(url, args)

    if db_type == "oracle":
        args = {"tcp_connect_timeout": CONNECT_TIMEOUT}
        if cfg.tls_enabled:
            args["protocol"] = "tcps"
            args["ssl_server_dn_match"] = cfg.tls_mode == "verify-full"
        url = URL.create(
            "oracle+oracledb",
            cfg.username,
            password,
            _pin(cfg, address, cfg.tls_enabled and cfg.tls_mode == "verify-full"),
            port,
            query={"service_name": cfg.database_name or ""},
        )
        return EngineParts(url, args)

    if db_type == "clickhouse":
        verify = cfg.tls_enabled and cfg.tls_mode == "verify-full"
        query = {"secure": "true" if cfg.tls_enabled else "false", "connect_timeout": str(CONNECT_TIMEOUT)}
        if cfg.tls_enabled and not verify:
            query["verify"] = "false"
        url = URL.create(
            "clickhousedb", cfg.username, password, _pin(cfg, address, verify), port, cfg.database_name, query=query
        )
        return EngineParts(url)

    if db_type == "snowflake":
        options = cfg.options
        database = cfg.database_name or ""
        if options.get("schema"):
            database = f"{database}/{options['schema']}"
        query = {k: options[k] for k in ("warehouse", "role") if options.get(k)}
        method = options.get("auth_method", "key_pair")
        args = {"login_timeout": 20, "network_timeout": 60, "application": "Askboard"}
        sf_password = None
        if method == "key_pair":
            args["private_key"] = _private_key_der(
                cfg.secrets.get("private_key", ""), cfg.secrets.get("private_key_passphrase")
            )
        elif method == "token":
            args["authenticator"] = "PROGRAMMATIC_ACCESS_TOKEN"
            args["token"] = cfg.secrets.get("token", "")
        else:
            sf_password = password
        url = URL.create(
            "snowflake", cfg.username, sf_password, options.get("account"), None, database or None, query=query
        )
        return EngineParts(url, args)

    if db_type == "bigquery":
        options = cfg.options
        path = options.get("project_id", "")
        if options.get("default_dataset"):
            path = f"{path}/{options['default_dataset']}"
        kwargs: dict[str, Any] = {"credentials_info": json.loads(cfg.secrets.get("service_account_json") or "{}")}
        if options.get("location"):
            kwargs["location"] = options["location"]
        # The billing cap (maximum_bytes_billed) is set on every query job by phase 02's runner.
        return EngineParts(URL.create("bigquery", host=path), kwargs=kwargs)

    if db_type == "athena":
        options = cfg.options
        query = {k: options[k] for k in ("s3_staging_dir", "work_group") if options.get(k)}
        url = URL.create(
            "awsathena+rest",
            options.get("access_key_id"),
            cfg.secrets.get("secret_access_key"),
            f"athena.{options.get('region', 'us-east-1')}.amazonaws.com",
            443,
            cfg.database_name or "default",
            query=query,
        )
        return EngineParts(url)

    raise ValueError(f"no engine for {db_type}")


def _private_key_der(pem: str, passphrase: str | None) -> bytes:
    from cryptography.hazmat.primitives import serialization

    key = serialization.load_pem_private_key(pem.encode(), password=passphrase.encode() if passphrase else None)
    return key.private_bytes(
        serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )


def address_of(cfg: ConnConfig) -> str | None:
    """Resolve and check the host (raises AddressRefused); None for vendor services and files."""
    if cfg.db_type in VENDOR_TYPES or not cfg.spec.has_host or not cfg.host:
        return None
    return resolve(cfg.host, cfg.port_or_default).address


def build_engine(cfg: ConnConfig, address: str | None, pooled: bool = True) -> Engine:
    parts = build_parts(cfg, address)
    connect_args = {**parts.connect_args, **_extra_connect_args(cfg)}
    engine_params = {k: v for k, v in (cfg.extra_json.get("engine_params") or {}).items() if k != "connect_args"}
    options: dict[str, Any] = {"pool_pre_ping": True, **parts.kwargs}
    if pooled:
        options.update({**POOL_DEFAULTS, **engine_params})
    else:
        options["poolclass"] = NullPool
    if connect_args:
        options["connect_args"] = connect_args
    engine = create_engine(parts.url, **options)
    if parts.session_sql:
        statements = list(parts.session_sql)

        @event.listens_for(engine, "connect")
        def _session_setup(dbapi_connection: Any, _record: Any) -> None:
            cursor = dbapi_connection.cursor()
            try:
                for statement in statements:
                    cursor.execute(statement)
            finally:
                cursor.close()
            # psycopg opens a transaction for SET; end it so the session settings apply to what follows.
            if hasattr(dbapi_connection, "commit"):
                dbapi_connection.commit()

    return engine


# --- The per-process cache -------------------------------------------------------------------------

_lock = threading.Lock()
_engines: OrderedDict[tuple[int, str, bool], tuple[Engine, float]] = OrderedDict()


def engine_for(cfg: ConnConfig) -> Engine:
    """The pooled engine of a saved connection (raises AddressRefused like `address_of`)."""
    assert cfg.connection_id is not None
    # Keyed on everything the engine is built from: changed settings, secrets or the "Allow DML" switch
    # always get a new engine (with its read-only session), never a pooled one made for the old values.
    key = (cfg.connection_id, fingerprint(cfg), cfg.allow_writes)
    now = time.monotonic()
    with _lock:
        _sweep(now)
        cached = _engines.get(key)
        if cached is not None:
            _engines.move_to_end(key)
            _engines[key] = (cached[0], now)
            return cached[0]
    engine = build_engine(cfg, address_of(cfg))
    with _lock:
        for old_key in [k for k in _engines if k[0] == cfg.connection_id]:
            _engines.pop(old_key)[0].dispose()
        _engines[key] = (engine, now)
        while len(_engines) > MAX_ENGINES:
            _engines.popitem(last=False)[1][0].dispose()
    return engine


def _sweep(now: float) -> None:
    for key in [k for k, (_, used) in _engines.items() if now - used > IDLE_SECONDS]:
        _engines.pop(key)[0].dispose()


def forget(connection_id: int) -> None:
    with _lock:
        for key in [k for k in _engines if k[0] == connection_id]:
            _engines.pop(key)[0].dispose()
