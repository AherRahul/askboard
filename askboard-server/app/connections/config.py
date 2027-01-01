"""How to reach a connection, as one object (plan 01 sections 4.1, 4.3 and 6.3).

`ConnConfig` is built either from a form (create, edit and "Test connection" before saving) or from a saved
row plus its decrypted secrets. The engine builders and the test routine only ever see a ConnConfig.

`parse_form` checks the form against the type registry and answers with the plan's messages per field.
`fingerprint` hashes everything that decides how to connect (secrets included), so a form test can be
matched to the Connect or Save that follows it (plan 4.6, "Tested before saving").
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.connections import registry
from app.connections.guard import clean_host
from app.connections.registry import COLUMN_FIELDS, EXTRA_DEFAULTS, METADATA_DEFAULTS, TypeSpec
from app.connections.secrets import SECURE_EXTRA
from app.core.envelope import REQUIRED, ApiError

# ENGINE PARAMETERS a member may set (plan 3.16): pool sizes and a few known-safe driver arguments.
# Anything else is refused, so nobody can, say, point `creator` at code or switch read-only mode off.
ENGINE_PARAMS_ALLOWED = {"pool_size", "max_overflow", "pool_recycle", "pool_timeout", "connect_args"}
CONNECT_ARGS_ALLOWED = {
    "connect_timeout",
    "application_name",
    "sslrootcert",
    "sslcert",
    "sslkey",
    "options",
    "charset",
    "login_timeout",
    "timeout",
    "tds_version",
    "query_timeout",
    "client_session_keep_alive",
}

NAME_TAKEN = "A source with this name already exists."
WHOLE_SECONDS = "Enter a whole number of seconds."
VALID_JSON = "Enter valid JSON."


@dataclass
class StoredTable:
    table_name: str
    path: Path
    columns: list[dict[str, str]] = field(default_factory=list)
    row_count: int = 0


@dataclass
class ConnConfig:
    spec: TypeSpec
    host: str | None = None
    port: int | None = None
    database_name: str | None = None
    username: str | None = None
    options: dict[str, Any] = field(default_factory=dict)
    secrets: dict[str, Any] = field(default_factory=dict)
    tls_enabled: bool = False
    tls_mode: str | None = None
    metadata_json: dict[str, Any] = field(default_factory=dict)
    extra_json: dict[str, Any] = field(default_factory=dict)
    # Saved connections only.
    connection_id: int | None = None
    organization_id: int | None = None
    config_version: int = 1
    file_name: str | None = None
    tables: list[StoredTable] = field(default_factory=list)

    @property
    def db_type(self) -> str:
        return self.spec.db_type

    @property
    def port_or_default(self) -> int | None:
        if self.port:
            return self.port
        if self.tls_enabled and self.spec.tls_port:
            return self.spec.tls_port
        return self.spec.default_port

    @property
    def secure_extra(self) -> dict[str, Any]:
        value = self.secrets.get(SECURE_EXTRA) or {}
        return dict(value) if isinstance(value, dict) else {}

    @property
    def allow_writes(self) -> bool:
        return bool(self.metadata_json.get("allow_ddl_dml"))

    def value(self, name: str) -> Any:
        """A form field's value, wherever it is stored."""
        if name in COLUMN_FIELDS:
            return getattr(self, name)
        spec = self.spec.field(name)
        if spec is not None and spec.is_secret:
            return self.secrets.get(name)
        return self.options.get(name)


def fingerprint(cfg: ConnConfig) -> str:
    """SHA-256 of everything that decides how to connect, secrets included (never stored in clear)."""
    body = {
        "db_type": cfg.db_type,
        "host": cfg.host,
        "port": cfg.port,
        "database_name": cfg.database_name,
        "username": cfg.username,
        "options": cfg.options,
        "secrets": cfg.secrets,
        "tls_enabled": cfg.tls_enabled,
        "tls_mode": cfg.tls_mode,
        "engine_params": cfg.extra_json.get("engine_params") or {},
    }
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()


# --- Form parsing ---------------------------------------------------------------------------------


class FormErrors(Exception):
    def __init__(self, fields: dict[str, str]) -> None:
        super().__init__("form errors")
        self.fields = fields

    def as_api_error(self) -> ApiError:
        return ApiError(400, "validation_error", "Check the highlighted fields.", {"fields": self.fields})


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _visible(spec: TypeSpec, name: str, values: dict[str, Any]) -> bool:
    field_spec = spec.field(name)
    if field_spec is None or field_spec.show_when is None:
        return True
    controller = spec.field(field_spec.show_when.field)
    current = values.get(field_spec.show_when.field) or (controller.default if controller else None)
    return current in field_spec.show_when.equals


def normalise_snowflake_account(value: str) -> str:
    """ "https://myorg-myaccount.snowflakecomputing.com/" -> "myorg-myaccount" (a pasted account URL works too)."""
    value = clean_host(value)
    return re.sub(r"\.snowflakecomputing\.com$", "", value, flags=re.IGNORECASE)


def check_private_key(pem: str, passphrase: str | None) -> str | None:
    """None when `pem` is a PKCS#8 key that the passphrase opens; otherwise the message to show."""
    from cryptography.hazmat.primitives.serialization import load_pem_private_key

    text = pem.strip()
    if "PRIVATE KEY-----" not in text or "BEGIN RSA PRIVATE KEY" in text:
        return "This isn't a PKCS#8 private key (.p8)."
    try:
        load_pem_private_key(text.encode(), password=passphrase.encode() if passphrase else None)
    except TypeError:
        return "This key has a passphrase. Enter it below." if not passphrase else "This key has no passphrase."
    except ValueError:
        if "ENCRYPTED" in text and passphrase:
            return "The passphrase doesn't open this key."
        return "This isn't a PKCS#8 private key (.p8)."
    return None


def json_object(value: Any, fields: dict[str, str], key: str) -> dict[str, Any]:
    if value in (None, ""):
        return {}
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            fields[key] = VALID_JSON
            return {}
    if not isinstance(value, dict):
        fields[key] = VALID_JSON
        return {}
    return value


def _seconds(value: Any, minimum: int) -> tuple[int | None, bool]:
    if value in (None, ""):
        return None, True
    if isinstance(value, bool):
        return None, False
    try:
        number = int(str(value).strip())
    except ValueError:
        return None, False
    if str(number) != str(value).strip() or number < minimum:
        return None, False
    return number, True


def parse_metadata(raw: Any, fields: dict[str, str]) -> dict[str, Any]:
    """ADVANCED > SQL Lab, Performance and Security's boxes, with defaults for anything not sent."""
    given = raw if isinstance(raw, dict) else {}
    out = dict(METADATA_DEFAULTS)
    for key, default in METADATA_DEFAULTS.items():
        if key not in given:
            continue
        if key.endswith("_cache_timeout"):
            number, good = _seconds(given[key], -1 if key == "chart_cache_timeout" else 0)
            if not good:
                fields[f"metadata_json.{key}"] = WHOLE_SECONDS
            out[key] = number
        elif isinstance(default, bool):
            out[key] = bool(given[key])
    if not out["expose_in_sqllab"]:
        # The three child options only apply while the database is shown in SQL Lab (plan 3.13).
        out["allow_ctas"] = out["allow_cvas"] = out["allow_ddl_dml"] = False
    return out


def check_engine_params(params: dict[str, Any]) -> None:
    for key, value in params.items():
        if key not in ENGINE_PARAMS_ALLOWED:
            raise ApiError(400, "engine_param_not_allowed", f"This engine parameter isn't allowed: {key}")
        if key == "connect_args":
            if not isinstance(value, dict):
                raise ApiError(400, "engine_param_not_allowed", "This engine parameter isn't allowed: connect_args")
            for arg in value:
                if arg not in CONNECT_ARGS_ALLOWED:
                    raise ApiError(400, "engine_param_not_allowed", f"This engine parameter isn't allowed: {arg}")
        elif not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ApiError(400, "validation_error", "Check the highlighted fields.",
                           {"fields": {"extra_json.engine_params": f"{key} must be a whole number."}})  # fmt: skip


def parse_extra(raw: Any, fields: dict[str, str]) -> dict[str, Any]:
    given = raw if isinstance(raw, dict) else {}
    out = dict(EXTRA_DEFAULTS)
    out["metadata_params"] = json_object(given.get("metadata_params"), fields, "extra_json.metadata_params")
    out["engine_params"] = json_object(given.get("engine_params"), fields, "extra_json.engine_params")
    version = _text(given.get("version"))
    out["version"] = version or None
    return out


def parse_form(body: dict[str, Any], *, require_name: bool, partial: bool = False) -> tuple[str | None, ConnConfig]:
    """Check a create, edit or test form. Returns (name, config); raises FormErrors or ApiError.

    `partial` (edit): secrets may be blank (kept from the saved ones by the caller), and the metadata and
    extra objects keep their saved values when absent (also the caller's job).
    """
    fields: dict[str, str] = {}
    spec = registry.get_type(_text(body.get("db_type")))
    if spec is None:
        raise FormErrors({"db_type": "Choose what to connect to."})
    if not spec.available:
        raise ApiError(400, "connector_not_available", "This connector is coming in a later phase.")
    if spec.kind == "documents":  # plan 13, 3.11: a collection, not a connection
        raise ApiError(400, "not_a_connection_type", "Documents are added on the Documents tab, not as a source.")

    name = _text(body.get("name")) or None
    if require_name and not name:
        fields["name"] = REQUIRED
    elif name and len(name) > 255:
        fields["name"] = "Use at most 255 characters."

    raw_options, raw_secrets = body.get("options"), body.get("secrets")
    options_in: dict[str, Any] = raw_options if isinstance(raw_options, dict) else {}
    secrets_in: dict[str, Any] = dict(raw_secrets) if isinstance(raw_secrets, dict) else {}
    if "password" in body and "password" not in secrets_in:
        secrets_in["password"] = body.get("password")

    # Flatten every value the type declares, wherever the form put it.
    values: dict[str, Any] = {}
    for f in spec.fields:
        if f.name in COLUMN_FIELDS:
            raw = body.get(f.name)
        elif f.is_secret:
            raw = secrets_in.get(f.name)
        else:
            raw = options_in.get(f.name)
        if raw is None and f.default is not None:
            raw = f.default
        values[f.name] = raw

    cfg = ConnConfig(spec=spec)
    for f in spec.fields:
        raw = values[f.name]
        visible = _visible(spec, f.name, values)
        if not visible or f.kind == "note":
            continue
        if f.kind == "port":
            if raw in (None, ""):
                cfg.port = None
                continue
            try:
                port = int(str(raw).strip())
            except ValueError:
                port = 0
            if not 1 <= port <= 65535:
                fields[f.name] = "Enter a port between 1 and 65535."
            cfg.port = port
            continue
        if f.kind == "number":
            text = _text(raw) if not isinstance(raw, int | float) else str(raw)
            if text:
                try:
                    number = float(text)
                    if number < 0:
                        raise ValueError
                    cfg.options[f.name] = number
                except ValueError:
                    fields[f.name] = "Enter a number of GB." if f.name.endswith("_gb") else "Enter a number."
            continue
        text = raw if f.is_secret and isinstance(raw, str) else _text(raw)
        if f.required and not (text.strip() if isinstance(text, str) else text):
            if not (partial and f.is_secret):
                fields[f.name] = REQUIRED
            continue
        if f.kind == "select" and text and text not in {o.value for o in registry.offered_options(spec, f)}:
            fields[f.name] = "Choose one of the options."
            continue
        if not text:
            continue
        if f.name == "host":
            cfg.host = clean_host(text)
        elif f.name in COLUMN_FIELDS:
            setattr(cfg, f.name, text)
        elif f.is_secret:
            cfg.secrets[f.name] = text
        else:
            cfg.options[f.name] = text

    # Type rules (plan 3.17).
    if spec.db_type == "snowflake" and cfg.options.get("account"):
        cfg.options["account"] = normalise_snowflake_account(cfg.options["account"])
        if cfg.options.get("auth_method", "key_pair") == "key_pair" and cfg.secrets.get("private_key"):
            problem = check_private_key(cfg.secrets["private_key"], cfg.secrets.get("private_key_passphrase"))
            if problem:
                fields["private_key"] = problem
    if spec.db_type == "bigquery" and cfg.secrets.get("service_account_json"):
        try:
            key = json.loads(cfg.secrets["service_account_json"])
        except ValueError:
            fields["service_account_json"] = VALID_JSON
        else:
            if not isinstance(key, dict) or key.get("type") != "service_account":
                fields["service_account_json"] = "Only service account keys are accepted."
    if spec.db_type == "athena":
        if (cfg.options.get("access_key_id") or "").upper().startswith("ASIA"):
            fields["access_key_id"] = "Temporary keys (ASIA…) expire. Use an IAM user's long-term key (AKIA…)."
        staging = cfg.options.get("s3_staging_dir")
        if staging and not staging.startswith("s3://"):
            fields["s3_staging_dir"] = "The results location must start with s3://."
    if spec.is_app:  # plan 13 sections 3.13 and 4.10: links, keys, header row, dates
        from app.connectors.forms import check_form

        check_form(cfg, fields)

    # SSL row.
    if spec.shows_tls:
        cfg.tls_enabled = bool(body.get("tls_enabled"))
        if cfg.tls_enabled:
            mode = _text(body.get("tls_mode")) or (spec.tls_modes[0] if spec.tls_modes else None)
            if spec.tls_modes and mode not in spec.tls_modes:
                fields["tls_mode"] = "Choose one of the options."
            cfg.tls_mode = mode

    # ADVANCED.
    cfg.metadata_json = parse_metadata(body.get("metadata_json"), fields)
    cfg.extra_json = parse_extra(body.get("extra_json"), fields)
    secure_extra = json_object(body.get(SECURE_EXTRA), fields, SECURE_EXTRA)
    if secure_extra:
        cfg.secrets[SECURE_EXTRA] = secure_extra

    if fields:
        raise FormErrors(fields)
    check_engine_params(cfg.extra_json["engine_params"])
    return name, cfg


def table_name_for(name: str) -> str:
    """The table a file connection's data is queried as: every character outside [A-Za-z0-9_] becomes "_"
    ("demo sales" -> "demo_sales", "Sales Data" -> "Sales_Data"; plan 4.10)."""
    cleaned = re.sub(r"[^A-Za-z0-9_]", "_", name.strip())
    return cleaned or "data"
