"""Build out the Thread & Teak workspace through the Askboard API, signed in as the person who would really do each
thing: the admin sets up the workspace, the data engineer connects sources, analysts build datasets and boards,
the business teams set up their alerts and digests. Team chat, board comments and the history of use are
written by history.py.

Every step finds its rows again by name first, so a step can run again without making duplicates.
Usage, from askboard-server (the api container sees this folder at /code/demo/thread_teak):

    docker compose exec -T api python -E demo/thread_teak/build.py <step> [<step> ...]

    people        workspace name and preferences, 10 roles, 19 members and 2 invitations, by the second admin
                  (Prakash). On an empty workspace add --as-owner once: Meera makes the team, then run
                  team_passwords.py and second_admin.py, and never sign in as Meera again
    sources       the Postgres and MongoDB sources and four uploaded files
    documents     the company playbooks collection (docs/*.md)
    datasets      20 datasets with their metrics, by the analysts who built them
    labels        a readable name for every dataset column
    charts        50 charts
    boards        8 boards, with tabs, filters, text, what-if parameters, a Story Deck and comments
    rules         access rules: row rules (category heads, warehouse managers) and column rules (contacts, cost)
    alerts        alerts, digests and morning refreshes (run history.py chat first: chat alerts post to channels)
    sql           saved queries, runs in the SQL editor (some fail), verified answers and the data glossary
    python        Python editor scripts, run once each
    automations   automations with their runs (one fails first, then is fixed)
    sharing       public link, embed link, TV screen and a PDF export
    offboard      sign-in switched off for one person, one person removed
    all           every step in that order (run team_passwords.py after people first)

The files to upload are read from FILES, where generate.py wrote them. `-E` keeps Python from scanning PYTHONPATH
(this script needs only httpx), which avoids a slow bind-mount walk on a busy machine.
"""

from __future__ import annotations

import itertools
import re
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
sys.path.insert(0, str(HERE))

from askboard_api import Api, ApiFailed  # noqa: E402
from boards import BOARDS, CHARTS  # noqa: E402
from content import DATABASES, DATASETS, DOCUMENTS, SHOP, UPLOADS, column_label  # noqa: E402
from team import (  # noqa: E402
    ACCESS_RULES,
    ADMIN,
    INVITES,
    PEOPLE,
    PREFERENCES,
    RETENTION,
    ROLES,
    SECOND_ADMIN,
    SLUG,
    email_of,
)
from work import (  # noqa: E402
    AD_HOC,
    ALERTS,
    BOARD_REFRESH,
    CALL_CODE_FIRST,
    CALL_CODE_FIXED,
    CALL_SQL,
    DAILY_SQL,
    FLOWS,
    GLOSSARY,
    IMPORTED,
    PDF_EXPORT,
    SAVED_QUERIES,
    SAVED_RUNS,
    SCRIPTS,
    SHARE_LINKS,
    STOCK_SQL,
    TV,
    VERIFIED,
)

FILES = Path("/tmp/thread_teak/files")


def _wait_if_limited(problem: ApiFailed, attempt: int) -> bool:
    """Askboard rate-limits sign-ins and busy routes (429): wait as long as it asks, then try again."""
    import json
    import re

    if " 429" not in str(problem) or attempt >= 8:
        return False
    found = re.search(r"\{.*\}", str(problem), re.S)
    try:
        wait = int(json.loads(found.group(0))["error"]["details"]["retry_after"]) if found else 10
    except (ValueError, KeyError, TypeError):
        wait = 10
    time.sleep(wait + 1)
    return True


class Person(Api):
    """Api for one team member that waits out rate limits instead of failing."""

    def __init__(self, slug: str, email: str) -> None:
        for attempt in range(9):
            try:
                super().__init__(slug, email)
                return
            except ApiFailed as problem:
                if not _wait_if_limited(problem, attempt):
                    raise

    def call(self, method: str, path: str, ok: tuple[int, ...] = (200, 201, 202, 204), **kw: Any) -> Any:
        for attempt in range(9):
            try:
                return super().call(method, path, ok, **kw)
            except ApiFailed as problem:
                if not _wait_if_limited(problem, attempt):
                    raise
                for value in kw.get("files") or []:  # a retried upload reads its file again from the start
                    handle = value[1][1] if isinstance(value, tuple) else None
                    if hasattr(handle, "seek"):
                        handle.seek(0)
        raise ApiFailed(f"{method} {path}: still rate limited")


_clients: dict[str, Api] = {}

# The owner admin (Meera) is the account the founder uses in his browser, and Askboard allows one signed-in device
# per person, so the build never signs in as her: her admin work is done by the second admin, Prakash. Only a first
# build of an empty workspace (`people --as-owner`, before Prakash exists) signs in as the owner, once.
AS_OWNER = "--as-owner" in sys.argv


def as_(name: str) -> Api:
    """The API, signed in as this person (one sign-in each, kept for the run). The owner admin maps to Prakash."""
    if name == ADMIN and not AS_OWNER:
        name = SECOND_ADMIN
    if name not in _clients:
        _clients[name] = Person(SLUG, email_of(name))
    return _clients[name]


def admin() -> Api:
    return as_(SECOND_ADMIN if not AS_OWNER else ADMIN)


def by_name(items: list[dict[str, Any]], name: str, key: str = "name") -> dict[str, Any] | None:
    return next((i for i in items if str(i.get(key, "")).lower() == name.lower()), None)


def listed(path: str, api: Api | None = None, **params: Any) -> list[dict[str, Any]]:
    """All of a list route's items: some routes page, so ask page after page until one brings nothing new."""
    api = api or admin()
    out: list[dict[str, Any]] = []
    seen: set[Any] = set()
    for page in range(1, 200):
        reply = api.get(path, params={**params, "page": page})
        items = (
            reply
            if isinstance(reply, list)
            else next((reply[k] for k in ("items", "results", "rows", "data") if isinstance(reply.get(k), list)), [])
        )
        fresh = [i for i in items if i.get("id", id(i)) not in seen]
        if not fresh:
            break
        seen.update(i.get("id", id(i)) for i in fresh)
        out.extend(fresh)
    return out


def user_ids() -> dict[str, int]:
    """Each member's user id, by name."""
    members = listed("/members")
    by_email = {str(m.get("email", "")).lower(): m.get("user_id") or m.get("id") for m in members}
    return {name: by_email[email_of(name)] for name in PEOPLE if email_of(name) in by_email}


# --- People -----------------------------------------------------------------------------------------------------------


def people() -> None:
    api = admin()
    api.put("/workspace/preferences", PREFERENCES)
    api.put("/workspace/settings", RETENTION)
    print("preferences and retention set")
    codes: dict[str, int] = {}
    for module in api.get("/permissions")["modules"]:
        for sub in module["submodules"]:
            for perm in sub["permissions"]:
                codes[perm["code"]] = perm["id"]
    roles = listed("/roles")
    for name, (description, perms) in ROLES.items():
        ids = sorted({codes[c] for c in perms})
        row = by_name(roles, name)
        if row is None:
            api.post("/roles", {"name": name, "description": description, "permission_ids": ids, "is_active": True})
            print("role made", name)
        else:
            api.put(f"/roles/{row['id']}/permissions", {"permission_ids": ids})
            if row.get("description") != description:
                api.patch(f"/roles/{row['id']}", {"description": description})
    roles = listed("/roles")
    members = listed("/members")
    known = {str(m.get("email", "")).lower(): m for m in members}
    me = SECOND_ADMIN if not AS_OWNER else ADMIN
    for name, (_title, _team, role_names, _joined, _state) in PEOPLE.items():
        if name in (ADMIN, me):  # nobody edits their own roles; second_admin.py gives Prakash the admin role
            continue
        email = email_of(name)
        role_ids = [by_name(roles, r)["id"] for r in role_names]
        if email not in known:
            made = api.post("/members", {"full_name": name, "email": email, "role_id": role_ids[0]})
            uid = made["member"].get("user_id") or made["member"].get("id")
            print("member made", name, role_names)
        else:
            uid = known[email].get("user_id") or known[email].get("id")
        if len(role_ids) > 1:
            api.patch(f"/members/{uid}", {"role_ids": role_ids})
    waiting = {str(i.get("email", "")).lower() for i in listed("/invitations")}
    for email, (role, _sent, _why) in INVITES.items():
        if email not in waiting and email not in known:
            api.post("/invitations", {"email": email, "role_id": by_name(roles, role)["id"]})
            print("invitation sent", email, role)


def offboard() -> None:
    """Last: Gautam's agency contract ended (sign-in switched off), Shreya left the company (removed)."""
    api = admin()
    ids = user_ids()
    for name, (*_rest, state) in PEOPLE.items():
        if not state or name not in ids:
            continue
        if state[0] == "signin_off":
            api.patch(f"/members/{ids[name]}", {"is_active": False})
            print("sign-in switched off", name)
        elif state[0] == "removed":
            api.delete(f"/members/{ids[name]}")
            print("removed", name)


# --- Sources and documents --------------------------------------------------------------------------------------------


def wait_for_copy(api: Api, connection_id: int, minutes: int = 20) -> None:
    """A copied source (MongoDB) has no tables until its first copy finishes. Uploads have no copy."""
    for _ in range(minutes * 12):
        sync = api.get(f"/connections/{connection_id}").get("sync") or {}
        if sync.get("status") == "success":
            print("copied", sync.get("table_count"), "tables,", sync.get("row_count"), "rows")
            return
        if sync.get("status") in ("failed", "error"):
            raise ApiFailed(f"the copy failed: {sync}")
        time.sleep(5)
    raise ApiFailed("the copy did not finish in time")


def tables_of(connection_id: int) -> list[str]:
    """A source's table names, across its schemas."""
    api = admin()
    reply = api.get(f"/connections/{connection_id}/schemas")
    schemas = reply if isinstance(reply, list) else reply.get("schemas") or reply.get("items") or []
    out: list[str] = []
    for schema in schemas:
        name = schema if isinstance(schema, str) else schema.get("name")
        tables = api.get(f"/connections/{connection_id}/tables", params={"schema": name})
        items = tables if isinstance(tables, list) else tables.get("tables") or tables.get("items") or []
        out += [t if isinstance(t, str) else t.get("name") or t.get("table_name") for t in items]
    return out


def sources() -> None:
    rows = listed("/connections")
    # Askboard keeps no description on a source; content.py's descriptions go into the README and glossary.
    for name, (who, _when, _description, form) in DATABASES.items():
        if by_name(rows, name):
            continue
        api = as_(who)
        body = {**form, "name": name}
        tested = api.post("/connections/test", body)
        token = tested.get("test_token") if isinstance(tested, dict) else None
        made = api.post("/connections", {**body, "test_token": token})
        print("source made", name, made.get("id"), made.get("status"))
        if form["db_type"] == "mongodb":
            wait_for_copy(api, made["id"])
    for name, (who, _when, _description, db_type, file_name) in UPLOADS.items():
        if by_name(rows, name):
            continue
        api = as_(who)
        with open(FILES / file_name, "rb") as fh:
            made = api.call(
                "POST",
                "/connections/upload",
                files={"file": (file_name, fh)},
                data={"name": name, "db_type": db_type},
            )
        print("upload made", name, made.get("id"), made.get("status"))
    for row in listed("/connections"):
        if row.get("status") != "connected":  # an upload is converted at once; a test marks it connected
            who = (DATABASES.get(row["name"]) or UPLOADS.get(row["name"]) or (SECOND_ADMIN,))[0]
            as_(who).post(f"/connections/{row['id']}/test")
        print(row["id"], row["name"], row["db_type"], "->", tables_of(row["id"])[:20])


def documents() -> None:
    who, _when, name, description, files = DOCUMENTS
    api = as_(who)
    collections = api.get("/documents/collections")
    row = by_name(collections, name)
    if row is None:
        row = api.post("/documents/collections", {"name": name, "description": description})
        print("collection made", name)
    have = {f.get("file_name") or f.get("name") for f in api.get(f"/documents/collections/{row['id']}/files")}
    for file_name in files:
        if file_name in have:
            continue
        with open(HERE / "docs" / file_name, "rb") as fh:
            api.call(
                "POST",
                f"/documents/collections/{row['id']}/files",
                files=[("files", (file_name, fh, "text/markdown"))],
            )
        print("document uploaded", file_name)


# --- Datasets ---------------------------------------------------------------------------------------------------------


def _fill(sql: str, conns: dict[str, dict[str, Any]]) -> str:
    """{table:<source>}, {sheet:<source>:<sheet>} and {coll:<source>:<collection>} become the copy's table names."""
    import re

    def table(match: re.Match[str]) -> str:
        parts = match.group(1).split(":")
        names = tables_of(conns[parts[1]]["id"])
        if parts[0] == "coll":
            if parts[2] not in names:
                raise ApiFailed(f"no collection {parts[2]} in {names}")
            return f'"{parts[2]}"'
        if parts[0] == "table":
            return f'"{names[0]}"'
        wanted = parts[2].lower().replace(" ", "_")
        found = next((n for n in names if n.lower().endswith("_" + wanted)), None)
        if found is None:
            raise ApiFailed(f"no sheet {parts[2]} in {names}")
        return f'"{found}"'

    return re.sub(r"\{((?:table|sheet|coll):[^}]+)\}", table, sql)


def datasets() -> None:
    conns = {c["name"]: c for c in listed("/connections")}
    rows = listed("/datasets")
    for name, (who, _when, conn, description, sql, metrics, extra) in DATASETS.items():
        api = as_(who)
        row = by_name(rows, name)
        if row is None:
            body: dict[str, Any] = {"name": name, "description": description, "connection_id": conns[conn]["id"]}
            if sql.startswith("table:"):
                body.update(source_type="table", schema_name="public", table_name=sql.split(":", 1)[1])
            else:
                body.update(source_type="sql", sql_text=_fill(sql, conns))
            body.update({"query_mode": "direct_query", **extra})
            try:
                row = api.post("/datasets", body)
            except ApiFailed as problem:
                print("FAILED dataset", name, str(problem)[:900])
                continue
            print("dataset made", name, row.get("id"), "by", who)
        elif not sql.startswith("table:"):
            text = _fill(sql, conns)
            stored = row.get("sql_text") or api.get(f"/datasets/{row['id']}").get("sql_text")
            if " ".join(str(stored).split()) != " ".join(text.split()):
                api.patch(f"/datasets/{row['id']}", {"sql_text": text, "description": description,
                                                     "confirm_breaking": True})  # fmt: skip
                print("dataset SQL updated", name)
        have = {m.get("metric_name"): m for m in listed(f"/datasets/{row['id']}/metrics", api)}
        for key, label, formula, pattern in metrics:
            if key in have:
                if have[key].get("format_pattern") != pattern or have[key].get("expression") != formula:
                    api.patch(
                        f"/datasets/{row['id']}/metrics/{have[key]['id']}",
                        {"format_pattern": pattern, "expression": formula, "label": label},
                    )
                continue
            try:
                api.post(
                    f"/datasets/{row['id']}/metrics",
                    {"metric_name": key, "label": label, "expression": formula, "format_pattern": pattern},
                )
            except ApiFailed as problem:
                print("FAILED metric", name, key, str(problem)[:500])
        print("metrics ok", name)


def labels() -> None:
    for dataset in listed("/datasets"):
        if dataset["name"] not in DATASETS:
            continue
        api = as_(DATASETS[dataset["name"]][0])
        columns = api.get(f"/datasets/{dataset['id']}/columns")
        columns = columns if isinstance(columns, list) else columns.get("items", [])
        changed = 0
        for column in columns:
            label = column_label(column["column_name"])
            if column.get("label") != label:
                api.patch(f"/datasets/{dataset['id']}/columns/{column['id']}", {"label": label})
                changed += 1
        print("labels", dataset["name"], changed)


# --- Charts and boards ------------------------------------------------------------------------------------------------


def charts() -> None:
    sets = {d["name"]: d for d in listed("/datasets")}
    have = listed("/charts")
    made, failed = 0, []
    for name, (who, _when, chart_type, dataset, description, config) in CHARTS.items():
        api = as_(who)
        saved = by_name(have, name)
        if saved:
            current = api.get(f"/charts/{saved['id']}")
            changes: dict[str, Any] = {}
            if (current.get("config") or {}) != {**(current.get("config") or {}), **config}:
                changes["config"] = {**(current.get("config") or {}), **config}
            if current.get("description") != description:
                changes["description"] = description
            if changes:
                api.put(f"/charts/{saved['id']}", changes)
                print("chart updated", name, sorted(changes))
            continue
        try:
            check = api.post(
                "/charts/validate", {"chart_type": chart_type, "dataset_id": sets[dataset]["id"], "config": config}
            )
            issues = check.get("issues") if isinstance(check, dict) else None
            if issues:
                failed.append(f"{name}: {issues}")
                continue
            body = {
                "name": name,
                "description": description,
                "chart_type": chart_type,
                "dataset_id": sets[dataset]["id"],
                "config": config,
            }
            row = api.post("/charts", body)
            data = api.post(f"/charts/{row['id']}/data", {})
            rows = len(data.get("rows", [])) if isinstance(data, dict) else "?"
            print("chart made", chart_type, "|", name, "| rows", rows, "| by", who)
            made += 1
        except ApiFailed as problem:
            failed.append(f"{name}: {str(problem)[:600]}")
    print("made", made)
    for line in failed:
        print("FAILED", line)


def _tile(i: int, tile: tuple[Any, ...], charts_by_name: dict[str, dict[str, Any]], first_tab: str | None) -> dict:
    kind, ref, x, y, w, h, tab = tile
    if kind == "chart":
        extra: dict[str, Any] = {"chart_id": charts_by_name[ref]["id"], "config": {}}
    elif kind == "text":
        extra = {"config": {"markdown": ref, "border": False}}  # a short note: no frame, so it reads as a note
    else:
        extra = {"config": {"title": ref[0], "subtitle": ref[1], "size": "large", "align": "left"}}
    # a tile on the first tab is stored with tab null
    return {"item_key": f"t{i:02d}", "kind": kind, "x": x, "y": y, "w": w, "h": h,
            "tab": None if tab == first_tab else tab, **extra}  # fmt: skip


def board_document(name: str, spec: dict[str, Any], doc: dict[str, Any]) -> dict[str, Any]:
    """The whole board as the editor saves it: tabs, tiles, filters, theme, what-if parameters and story."""
    charts_by_name = {c["name"]: c for c in listed("/charts")}
    sets = {d["name"]: d for d in listed("/datasets")}
    chart_sets = {n: spec_[3] for n, spec_ in CHARTS.items()}
    tabs = spec.get("tabs") or []
    first_tab = tabs[0][0] if tabs else None
    items = [_tile(i, tile, charts_by_name, first_tab) for i, tile in enumerate(spec["tiles"])]
    filters = []
    for i, (label, dataset, column) in enumerate(spec.get("filters") or []):
        # a filter reaches the tiles whose chart reads the same dataset
        targets = [it["item_key"] for it, tile in zip(items, spec["tiles"], strict=True)
                   if tile[0] == "chart" and chart_sets[tile[1]] == dataset]  # fmt: skip
        filters.append({"key": f"f{i}", "name": label, "kind": "multi_value", "dataset_id": sets[dataset]["id"],
                        "column": column, "targets": targets})  # fmt: skip
    settings = {**(doc.get("settings") or {}), "theme": spec["theme"]}
    settings.pop("lifecycle", None)
    if spec.get("parameters"):
        settings["parameters"] = spec["parameters"]
    if spec.get("story"):
        story = spec["story"]
        settings["cover"] = story["cover"]
        settings["story"] = {
            "slides": [
                {"id": sid, "title": title, "tab": None if tab == first_tab else tab, "filters": {},
                 "cross_filters": [], "parameters": {}, "narrative": narrative}
                for sid, title, tab, narrative in story["slides"]
            ]
        }  # fmt: skip
    return {
        "base_version": doc["dashboard"]["version"],
        "name": name,
        "description": spec["description"],
        "settings": settings,
        "tabs": [{"key": key, "name": label} for key, label in tabs[1:]],  # the first is the "Board" tab
        "layout_items": items,
        "filters": filters,
        "publish": True,
    }


def boards() -> None:
    have = listed("/dashboards")
    for name, spec in BOARDS.items():
        api = as_(spec["who"])
        row = by_name(have, name)
        if row is None:
            row = api.post("/dashboards", {"name": name, "description": spec["description"],
                                           "settings": {"theme": spec["theme"]}})  # fmt: skip
            print("board made", name, row.get("id"), "by", spec["who"])
        # Who saves the finished board: its builder, or the last person who edited it (the war room's story).
        editor = as_((spec.get("editors") or [(spec["who"], "")])[-1][0])
        doc = editor.get(f"/dashboards/{row['id']}/document")
        try:
            editor.put(f"/dashboards/{row['id']}/document", board_document(name, spec, doc))
            data = editor.post(f"/dashboards/{row['id']}/data", {"values": {}, "cross_filters": [],
                                                                 "force_refresh": True})  # fmt: skip
            tiles = data.get("tiles", []) if isinstance(data, dict) else []
            bad = [f"{t.get('key')}: {(t.get('error') or {}).get('message')}" for t in tiles if t.get("status") != "ok"]
            print("board saved", name, "| tiles", len(tiles), "| not ok", bad)
        except ApiFailed as problem:
            print("FAILED board", name, str(problem)[:900])


# --- Access rules --------------------------------------------------------------------------------------------------


def rules() -> None:
    """Row rules for category heads and warehouse managers, column rules for customer contacts and cost. Then sign
    in as the people they cover and show what each one sees."""
    api = admin()
    sets = {d["name"]: d["id"] for d in listed("/datasets")}
    roles = {r["name"]: r["id"] for r in listed("/roles")}
    have = {p["name"]: p for p in api.get("/security-policies")}
    for title, (kind, role_names, per_dataset, description, _when) in ACCESS_RULES.items():
        for dataset, value in per_dataset.items():
            name = f"{title} - {dataset}"
            body: dict[str, Any] = {
                "name": name,
                "description": description,
                "policy_type": kind,
                "dataset_id": sets[dataset],
                "status": "active",
                "applies_to_everyone": False,
                "targets": [{"type": "role", "id": roles[r]} for r in role_names],
            }
            if kind == "rls":
                check = api.post("/security-policies/validate", {"dataset_id": sets[dataset], "condition": value})
                if not check.get("valid"):
                    print("FAILED rule", name, check.get("error"))
                    continue
                body["condition"] = value
            else:
                body["hidden_columns"] = value
            if name in have:
                api.patch(f"/security-policies/{have[name]['id']}", body)
            else:
                made = api.post("/security-policies", body)
                print("rule made", name, "| covers", made.get("covers_members"))
    prove_rules(sets)
    prove_boards()


def _preview(person: str, dataset_id: int) -> tuple[list[str], list[dict[str, Any]]]:
    reply = as_(person).get(f"/datasets/{dataset_id}/preview", params={"limit": 10000})
    names = [c["name"] if isinstance(c, dict) else str(c) for c in reply["columns"]]
    return names, [dict(zip(names, row, strict=False)) for row in reply["rows"]]


def prove_rules(sets: dict[str, int]) -> None:
    """What the covered people really get back: their own warehouse or categories, and no hidden columns."""
    checks = [
        ("Sunil Patil", "Orders", "warehouse_code"),
        ("Partha Dutta", "Shipments", "warehouse_code"),
        ("Ira Bhattacharya", "Order lines", "category_group"),
        ("Kunal Ahuja", "Returns", "category_group"),
        ("Neeraj Goyal", "Orders", "warehouse_code"),
    ]
    for person, dataset, column in checks:
        names, rows = _preview(person, sets[dataset])
        seen = sorted({str(r.get(column)) for r in rows})
        print(f"proof | {person} | {dataset} | {len(rows)} rows | {column}: {seen}")
    for person in ("Siddharth Rao", "Imran Shaikh", "Neeraj Goyal", "Aniket Deshpande"):
        for dataset, wanted in (("Orders", ["customer_email", "customer_phone"]),
                                ("Order lines", ["line_cost", "gross_margin"])):  # fmt: skip
            names, _rows = _preview(person, sets[dataset])
            print(f"proof | {person} | {dataset} | sees {[w for w in wanted if w in names]} "
                  f"| hidden {[w for w in wanted if w not in names]}")  # fmt: skip


def _tile_key(board: str, chart: str) -> str:
    """The key a chart's tile has on a board: board_document numbers the tiles in the order boards.py lists them."""
    tiles = BOARDS[board]["tiles"]
    return next(f"t{i:02d}" for i, tile in enumerate(tiles) if tile[0] == "chart" and tile[1] == chart)


def _board_values(person: str, board: str, chart: str, column: str) -> list[str]:
    """The values of one column in a board tile, as this person gets the board."""
    boards = {b["name"]: b["id"] for b in listed("/dashboards")}
    key = _tile_key(board, chart)
    data = as_(person).post(f"/dashboards/{boards[board]}/data", {"values": {}, "cross_filters": []})
    tile = next(t for t in data.get("tiles", []) if t.get("key") == key)
    return sorted({str(r.get(column)) for r in (tile.get("data") or tile).get("rows", [])})


def prove_boards() -> None:
    """The same rules seen on the boards themselves."""
    for person, board, chart, column in (
        ("Sunil Patil", "Supply chain & delivery", "On-time rate by warehouse, month by month", "warehouse_code"),
        ("Partha Dutta", "Supply chain & delivery", "On-time rate by warehouse, month by month", "warehouse_code"),
        ("Manoj Yadav", "Supply chain & delivery", "On-time rate by warehouse, month by month", "warehouse_code"),
        ("Ira Bhattacharya", "Category performance", "Category group growth, 2025 to 2026", "category_group"),
        ("Divya Nair", "Category performance", "Category group growth, 2025 to 2026", "category_group"),
    ):
        print(f"proof | {person} | {board} | {chart} | {column}: {_board_values(person, board, chart, column)}")


# --- Alerts, digests and morning refreshes ----------------------------------------------------------------------------


def _wait_for_delivery(api: Api, alert_id: int, count: int, minutes: int = 6) -> list[dict[str, Any]]:
    deadline = time.time() + minutes * 60
    rows: list[dict[str, Any]] = []
    while time.time() < deadline:
        rows = api.get(f"/alerts/{alert_id}/deliveries") or []
        if len(rows) >= count and all(r.get("finished_at") for r in rows):
            return rows
        time.sleep(5)
    return rows


def alerts() -> None:
    charts_by_name = {c["name"]: c["id"] for c in listed("/charts")}
    boards_by_name = {b["name"]: b["id"] for b in listed("/dashboards")}
    channels = {c["name"]: c["id"] for c in admin().get("/chat/channels") or []}
    existing = listed("/alerts")
    for name, spec in ALERTS.items():
        api = as_(spec["owner"])
        body: dict[str, Any] = {
            "name": name,
            "type": spec["type"],
            "description": spec["description"],
            "condition": {"expression": spec["condition"], "mode": "text", "rows": []} if "condition" in spec else {},
            "channel": spec["channel"],
            "recipients": [str(channels[spec["channel_name"]])]
            if spec["channel"] == "chat"
            else [email_of(p) for p in spec["people"]],
            "format": spec["format"],
            "schedule_cron": spec["cron"],
            "timezone": "Asia/Kolkata",
            "active": True,
        }
        if "chart" in spec:
            body["chart_id"] = charts_by_name[spec["chart"]]
        else:
            body["dashboard_id"] = boards_by_name[spec["board"]]
        row = by_name(existing, name)
        if row is None:
            row = api.post("/alerts", body)
            print("alert made", name, "by", spec["owner"])
        sent = api.get(f"/alerts/{row['id']}/deliveries") or []
        for _ in range(len(spec["send"]) - len(sent)):
            api.post(f"/alerts/{row['id']}/send-now", {})
        rows = _wait_for_delivery(api, row["id"], len(spec["send"])) if spec["send"] else []
        print("   ", name, "| deliveries:", [(r.get("status"), r.get("fired")) for r in rows])
        if spec.get("paused"):
            api.patch(f"/alerts/{row['id']}", {"active": False})
    refresh()


def refresh() -> None:
    """Morning refreshes: boards refresh before people come in; the two busiest datasets are copied daily."""
    boards_by_name = {b["name"]: b["id"] for b in listed("/dashboards")}
    for name, (who, cron, _when) in BOARD_REFRESH.items():
        as_(who).put(f"/dashboards/{boards_by_name[name]}/refresh-schedule",
                     {"enabled": True, "cron": cron, "timezone": "Asia/Kolkata"})  # fmt: skip
        print("board refresh", name, cron)
    sets = {d["name"]: d["id"] for d in listed("/datasets")}
    for name, (who, at, _when) in IMPORTED.items():
        api = as_(who)
        row = api.get(f"/datasets/{sets[name]}")
        if row.get("query_mode") != "import":
            api.patch(f"/datasets/{row['id']}", {
                "query_mode": "import", "refresh_schedule": "daily",
                "schedule": {"type": "daily", "time": at, "timezone": "Asia/Kolkata"},
            })  # fmt: skip
            print("dataset copied daily at", at, name)


# --- SQL editor, verified answers and the Data glossary ---------------------------------------------------------------


def _conn_ids() -> dict[str, int]:
    return {c["name"]: c["id"] for c in listed("/connections")}


def _run_sql(api: Api, conns: dict[str, int], where: tuple[str, str], sql: str) -> str:
    """One run in the SQL editor, kept in Run history. Returns ok or the database's error."""
    source, schema = where
    try:
        api.post("/sql/run", {"connection_id": conns[source], "sql": sql, "schema": schema, "inline": True,
                              "record_history": True, "fetch_size": 500})  # fmt: skip
        return "ok"
    except ApiFailed as problem:
        return "failed: " + str(problem).split('"message":"')[-1][:140]


def sql() -> None:
    conns = _conn_ids()
    for name, (owner, _when, where, text) in SAVED_QUERIES.items():
        api = as_(owner)
        if by_name(listed("/saved-queries", api), name) is None:
            api.post("/saved-queries", {"name": name, "connection_id": conns[where[0]], "schema_name": where[1],
                                        "sql_text": text})  # fmt: skip
            print("saved query made", name, "by", owner)
    # Run history only grows, so the runs happen once: Shreya's misspelt column marks that they did.
    if admin().get("/query-history", params={"search": "retrun_id"}):
        print("Run history already has the runs; not running again")
    else:
        runs = [(who, SAVED_QUERIES[name][2], SAVED_QUERIES[name][3]) for name, people in SAVED_RUNS.items()
                for who in people]  # fmt: skip
        runs += [(who, where, text) for who, _when, where, text in AD_HOC]
        outcomes: dict[str, int] = {}
        for who, where, text in runs:
            outcome = _run_sql(as_(who), conns, where, text)
            outcomes[outcome[:6]] = outcomes.get(outcome[:6], 0) + 1
            if outcome != "ok":
                print("   ", who, "->", outcome)
        print("SQL runs:", outcomes)
    verified()
    glossary()


def verified() -> None:
    sets = {d["name"]: d["id"] for d in listed("/datasets")}
    answers = listed("/verified-answers")
    for question, who, _when, dataset, text, note in VERIFIED:
        if by_name(answers, question, key="question") is not None:
            continue
        api = as_(who)
        text = text.replace("FROM dataset", f'FROM "{dataset}"')
        result = api.post("/verified-answers/run", {"sql": text, "dataset_id": sets[dataset]})
        made = api.post("/verified-answers", {"question": question, "sql": text, "note": note,
                                              "dataset_id": sets[dataset], "is_verified": False})  # fmt: skip
        admin().post(f"/verified-answers/{made['id']}/verify")  # Prakash checks the number and verifies it
        print("verified answer", question, "by", who, "->", str(result.get("rows", result))[:200])


def glossary() -> None:
    conns = _conn_ids()
    for source, (who, _when, schema, tables) in GLOSSARY.items():
        api = as_(who)
        for table, (description, columns) in tables.items():
            api.post(f"/connections/{conns[source]}/context/tables/{table}/sync", params={"schema": schema})
            api.put(f"/connections/{conns[source]}/context/tables/{table}", {
                "schema": schema, "description": description,
                "columns": [{"name": n, "label": label, "description": d} for n, label, d in columns],
            })  # fmt: skip
            print("glossary", source, table, "by", who)


# --- Python editor ----------------------------------------------------------------------------------------------------


def python() -> None:
    conns = _conn_ids()
    for name, (who, _when, description, alias, (source, schema), text, code) in SCRIPTS.items():
        api = as_(who)
        envs = api.get("/python-lab/environments")
        envs = envs if isinstance(envs, list) else envs.get("items", [])
        env_id = envs[0]["id"] if envs else None
        inputs = [{"alias": alias, "type": "sql", "connection_id": conns[source], "schema": schema, "sql": text,
                   "row_limit": 100000}]  # fmt: skip
        script = by_name(listed("/python-lab/scripts", api), name)
        if script is None:
            script = api.post("/python-lab/scripts", {"name": name, "description": description, "code": code,
                                                      "environment_id": env_id, "inputs": inputs})  # fmt: skip
            print("script saved", name, "by", who)
        jobs = api.get("/python-lab/jobs", params={"script_id": script["id"]})
        jobs = jobs if isinstance(jobs, list) else jobs.get("items", [])
        if any(j.get("status") == "succeeded" and j.get("script_id") == script["id"] for j in jobs):
            print("already ran", name)
            continue
        job = api.post("/python-lab/run", {"code": code, "environment_id": env_id, "inputs": inputs,
                                           "script_id": script["id"], "script_name": name})  # fmt: skip
        state: dict[str, Any] = {}
        for _ in range(75):
            state = api.get(f"/python-lab/jobs/{job['job_id']}")
            if state.get("status") in ("succeeded", "failed", "cancelled"):
                break
            time.sleep(4)
        print("ran", name, "->", state.get("status"), str(state.get("error") or "")[:300])
        logs = api.get(f"/python-lab/jobs/{job['job_id']}/logs")
        print("    output:", str(logs)[-700:])


# --- Automations ------------------------------------------------------------------------------------------------------


def _node(node_id: str, kind: str, x: int, catalog: dict[str, Any], **config: Any) -> dict[str, Any]:
    step = catalog[kind]
    return {"id": node_id, "type": kind, "name": config.pop("label", None) or step.get("name") or kind,
            "position": {"x": x, "y": 0}, "config": {**(step.get("defaults") or {}), **config}}  # fmt: skip


def _chain(*ids: str) -> list[dict[str, str]]:
    return [{"id": f"e{i}", "source": a, "target": b} for i, (a, b) in enumerate(itertools.pairwise(ids))]


def _run_flow(api: Api, flow_id: int) -> dict[str, Any]:
    started = api.post(f"/workflows/{flow_id}/run", {"dry_run": False})
    for _ in range(75):
        run = api.get(f"/workflows/{flow_id}/runs/{started['run_id']}")
        if run.get("status") not in ("queued", "running", "pending"):
            return run
        time.sleep(4)
    return {"status": "still running"}


def automations() -> None:
    conns = _conn_ids()
    shop = conns[SHOP]
    cat = as_("Prakash Iyengar").get("/workflows/catalog")
    steps = cat if isinstance(cat, list) else cat.get("steps") or cat.get("items")
    catalog = {s.get("type") or s.get("key"): s for s in steps}
    mails = {
        "call": ", ".join(email_of(p) for p in ("Imran Shaikh", "Rekha Venkatesh", "Manoj Yadav")),
        "stock": ", ".join(email_of(p) for p in ("Manoj Yadav", "Sunil Patil", "Partha Dutta")),
    }

    def call_list(code: str) -> list[dict[str, Any]]:
        return [
            _node("read", "database", 0, catalog, label="New COD orders with their pincode's RTO", connection_id=shop,
                  schema="public", sql=CALL_SQL, read_mode="full"),
            _node("score", "python", 320, catalog, label="Score and keep the risky ones", script=code,
                  timeout_seconds=120),
            _node("mail", "email", 640, catalog, label="Mail care and supply chain", recipients=mails["call"],
                  trigger="success", subject="COD orders to call today: {{status}}", attachment="csv"),
        ]  # fmt: skip

    flows = {
        "Daily sales by category, every morning": [
            _node("read", "database", 0, catalog, label="Orders by day and category group", connection_id=shop,
                  schema="public", sql=DAILY_SQL, read_mode="full"),
            _node("store", "store_database", 320, catalog, label="Keep as a dataset", target="dataset",
                  dataset_id=None, table="Daily sales by category", write_mode="replace"),
        ],
        "COD orders to call before dispatch": call_list(CALL_CODE_FIRST),
        "Low stock cover to warehouse managers, Mondays": [
            _node("read", "database", 0, catalog, label="Latest count, under 45 days of cover", connection_id=shop,
                  schema="public", sql=STOCK_SQL, read_mode="full"),
            _node("order", "sort", 320, catalog, label="Lowest cover first",
                  keys=[{"column": "days_of_cover", "direction": "asc"}]),
            _node("mail", "email", 640, catalog, label="Mail supply chain", recipients=mails["stock"],
                  trigger="success", subject="Low stock cover this week: {{status}}", attachment="csv"),
        ],
    }  # fmt: skip
    have = listed("/workflows", as_("Prakash Iyengar"))
    for name, nodes in flows.items():
        owner, _when, description, cron, run_dates = FLOWS[name]
        api = as_(owner)
        if by_name(have, name) is not None:
            print("automation already made", name)
            continue
        edges = _chain(*[n["id"] for n in nodes])
        row = api.post("/workflows", {"name": name, "description": description, "nodes": nodes, "edges": edges,
                                      "max_retries": 0, "settings": {"default_node_retries": 0},
                                      "timezone": "Asia/Kolkata"})  # fmt: skip
        api.post(f"/workflows/{row['id']}/publish", {})
        api.put(f"/workflows/{row['id']}/schedule", {"enabled": True, "schedule": cron, "timezone": "Asia/Kolkata"})
        for i in range(len(run_dates)):
            run = _run_flow(api, row["id"])
            print("automation", name, "| run", i + 1, run.get("status"), str(run.get("error") or "")[:200])
            if name == "COD orders to call before dispatch" and i == 0:
                # The Python step read pin_rto; the query calls it pincode_rto. Fix, publish again, run again.
                current = api.get(f"/workflows/{row['id']}")
                api.put(f"/workflows/{row['id']}", {"version": current["version"], "nodes": call_list(CALL_CODE_FIXED),
                                                    "edges": edges})  # fmt: skip
                api.post(f"/workflows/{row['id']}/publish", {})
                print("    fixed the column name and published again")


# --- Sharing ----------------------------------------------------------------------------------------------------------


def sharing() -> None:
    boards_by_name = {b["name"]: b["id"] for b in listed("/dashboards")}
    roles = {r["name"]: r["id"] for r in listed("/roles")}
    for board, kind, name, who, _when, role, origins in SHARE_LINKS:
        api = as_(who)
        have = api.get(f"/dashboards/{boards_by_name[board]}/share-links") or []
        if by_name(have, name) is None:
            api.post(f"/dashboards/{boards_by_name[board]}/share-links", {
                "kind": kind, "name": name, "role_id": roles[role], "filters_mode": "editable",
                "expires_in": "never", "allow_download": False, "trusted_origins": origins,
            })  # fmt: skip
            print("share link made", kind, name, "by", who)
    screen, board, who, _when, role = TV
    api = as_(who)
    if by_name(api.get("/tv-screens") or [], screen) is None:
        code = api.call("POST", "/public/tv/code")["code"]
        api.post("/tv-screens", {"code": code, "name": screen, "dashboard_ids": [boards_by_name[board]],
                                 "page_seconds": 60, "refresh_minutes": 5, "role_id": roles[role]})  # fmt: skip
        print("TV screen added", screen)
    board, who, _when = PDF_EXPORT
    api = as_(who)
    job = api.post(f"/dashboards/{boards_by_name[board]}/exports/pdf",
                   {"paper": "a4", "orientation": "landscape", "colors": "theme", "cover": False,
                    "filters_in_words": True})  # fmt: skip
    state: dict[str, Any] = {}
    for _ in range(60):
        state = api.get(f"/exports/{job.get('job_id') or job.get('id')}")
        if state.get("status") in ("succeeded", "done", "failed", "error", "ready"):
            break
        time.sleep(4)
    print("PDF export", board, "->", state.get("status"), state.get("error") or "")


STEPS = [
    "people", "sources", "documents", "datasets", "labels", "charts", "boards", "rules", "alerts", "sql",
    "python", "automations", "sharing", "offboard",
]  # fmt: skip

if __name__ == "__main__":
    wanted = [a for a in sys.argv[1:] if not a.startswith("--")] or ["all"]
    for step in STEPS:
        if step in wanted or ("all" in wanted and step != "offboard") or (step == "offboard" and "offboard" in wanted):
            globals()[step]()
