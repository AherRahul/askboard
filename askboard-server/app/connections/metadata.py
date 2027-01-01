"""Schemas, tables and columns of a connection (plan 01 section 4.11, API 6.13 to 6.15).

SQL Lab's schema browser (phase 02), the dataset picker (phase 03) and Insight AI (phase 08) read these.
Replies are cached in Redis per connection and config version: schema lists for the connection's
SCHEMA CACHE TIMEOUT, tables and columns for its TABLE CACHE TIMEOUT. Empty timeouts (the default) never
expire, so the cache is cleared only by `?refresh=true`, an edit (a new config version) or a file
replacement.

A file connection reports one schema named after its table, holding its tables (for example schemas
["demo_sales"], default_schema "demo_sales").
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import inspect

from app.connections import duck
from app.connections.config import ConnConfig
from app.connections.engines import engine_for
from app.connections.guard import AddressRefused
from app.connections.tester import classify
from app.core.envelope import ApiError
from app.core.redis import get_redis


def _key(cfg: ConnConfig, *parts: str) -> str:
    return ":".join(["meta", str(cfg.organization_id), str(cfg.connection_id), str(cfg.config_version), *parts])


def forget(organization_id: int, connection_id: int) -> None:
    r = get_redis()
    keys = list(r.scan_iter(match=f"meta:{organization_id}:{connection_id}:*"))
    if keys:
        r.delete(*keys)


def _cached(cfg: ConnConfig, key: str, ttl: int | None, refresh: bool, load: Any) -> Any:
    r = get_redis()
    if not refresh:
        hit = r.get(key)
        if hit is not None:
            return json.loads(hit)
    value = load()
    body = json.dumps(value)
    if ttl:
        r.setex(key, ttl, body)
    else:
        r.set(key, body)
    return value


def _failed(cfg: ConnConfig, exc: Exception) -> ApiError:
    if isinstance(exc, AddressRefused):
        return ApiError(502, "connection_failed", exc.message)
    if isinstance(exc, ApiError):
        return exc
    return ApiError(502, "connection_failed", classify(cfg, exc).message)


def _visible(cfg: ConnConfig, names: list[str]) -> list[str]:
    hidden = {h.lower() for h in cfg.spec.hidden_schemas}
    return sorted((n for n in names if n.lower() not in hidden), key=str.lower)


def _type_name(value: Any) -> str:
    try:
        return str(value)
    except Exception:
        return type(value).__name__.upper()


# --- Files ---------------------------------------------------------------------------------------------


def _file_schema(cfg: ConnConfig) -> str:
    return duck.file_schema(cfg)


# --- Public ----------------------------------------------------------------------------------------------


def schemas(cfg: ConnConfig, refresh: bool = False) -> tuple[list[str], str | None]:
    if cfg.spec.is_file:
        name = _file_schema(cfg)
        return [name], name

    def load() -> dict[str, Any]:
        try:
            with engine_for(cfg).connect() as conn:
                inspector = inspect(conn)
                names = _visible(cfg, list(inspector.get_schema_names()))
                default = inspector.default_schema_name
        except Exception as exc:
            raise _failed(cfg, exc) from exc
        if cfg.db_type == "snowflake" and cfg.options.get("schema"):
            default = str(cfg.options["schema"])
        if cfg.db_type == "bigquery" and cfg.options.get("default_dataset"):
            default = str(cfg.options["default_dataset"])
        if cfg.db_type in ("mysql", "mariadb") and cfg.database_name:
            default = cfg.database_name
        return {"names": names, "default": default}

    value = _cached(cfg, _key(cfg, "schemas"), cfg.metadata_json.get("schema_cache_timeout"), refresh, load)
    return list(value["names"]), value["default"]


def tables(cfg: ConnConfig, schema: str, refresh: bool = False) -> list[dict[str, str]]:
    if cfg.spec.is_file:
        if schema != _file_schema(cfg):
            return []
        return [{"name": t.table_name, "type": "table"} for t in cfg.tables]

    def load() -> list[dict[str, str]]:
        try:
            with engine_for(cfg).connect() as conn:
                inspector = inspect(conn)
                table_names = inspector.get_table_names(schema=schema)
                view_names = inspector.get_view_names(schema=schema)
        except Exception as exc:
            raise _failed(cfg, exc) from exc
        rows = [{"name": n, "type": "table"} for n in table_names] + [{"name": n, "type": "view"} for n in view_names]
        return sorted(rows, key=lambda r: r["name"].lower())

    ttl = cfg.metadata_json.get("table_cache_timeout")
    return list(_cached(cfg, _key(cfg, "tables", schema), ttl, refresh, load))


def columns(cfg: ConnConfig, schema: str, table: str, refresh: bool = False) -> list[dict[str, Any]]:
    if cfg.spec.is_file:
        stored = next((t for t in cfg.tables if t.table_name == table), None)
        if stored is None or schema != _file_schema(cfg):
            raise ApiError(404, "not_found", "Not found.")
        return [
            {"name": c["name"], "type": c["type"], "nullable": True, "primary_key": False, "foreign_key": False,
             "default": None}
            for c in stored.columns
        ]  # fmt: skip

    def load() -> list[dict[str, Any]]:
        try:
            with engine_for(cfg).connect() as conn:
                inspector = inspect(conn)
                raw = inspector.get_columns(table, schema=schema)
                try:
                    primary = set(inspector.get_pk_constraint(table, schema=schema).get("constrained_columns") or [])
                except Exception:
                    primary = set()
                try:
                    foreign = {
                        c for fk in inspector.get_foreign_keys(table, schema=schema) for c in fk["constrained_columns"]
                    }
                except Exception:
                    foreign = set()
        except Exception as exc:
            raise _failed(cfg, exc) from exc
        return [
            {
                "name": c["name"],
                "type": _type_name(c["type"]),
                "nullable": bool(c.get("nullable", True)),
                "primary_key": c["name"] in primary,
                "foreign_key": c["name"] in foreign,
                "default": None if c.get("default") is None else str(c.get("default")),
            }
            for c in raw
        ]

    ttl = cfg.metadata_json.get("table_cache_timeout")
    return list(_cached(cfg, _key(cfg, "columns", schema, table), ttl, refresh, load))
