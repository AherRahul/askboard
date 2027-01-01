"""Build out the Paylark Finance workspace through the API, signed in as the people themselves, like a real team.

Every step finds its rows again by name first, so a step can run again without making duplicates.
Usage, from askboard-server (the api container sees this folder at /code/demo/paylark):
    docker compose exec -T api python -E demo/paylark/build.py <step> [<step> ...]
    docker compose exec -T api python -E demo/paylark/build.py people --first-run   (a brand-new workspace only)

    people       workspace preferences and settings, 10 roles, 20 people, 2 pending invites
    sources      the Postgres, MySQL and MongoDB sample databases and three uploaded files
    documents    three company documents (credit policy, collections code, an incident review)
    datasets     the datasets with their metrics, each made by the analyst who owns it
    labels       a readable name for every dataset column
    charts       the charts, made by the people who use them
    boards       eight boards: tiles, text, filters, tabs, a what-if slider and a Story Deck
    policies     access rules: zone row rules, the personal-data column rule, and the boards zonal roles reach
    channels     the Team chat channels and their members (history.py writes the messages)
    alerts       alerts, digests and morning refreshes
    send_now     the firing alerts and two digests sent once (Mailpit and the alert channel)
    sharing      a TV screen, a public link and an embed
    pdf_export   Nandita Sen downloads the Credit risk board as a PDF
    automations  three automations, each run once
    sqlwork      saved queries, verified answers and SQL editor runs by different people
    glossary     the Data glossary (tables, columns, business terms)
    python       Python editor scripts, each run once
    all          every step above, in that order
    phones       (not in all) each person adds their work mobile number; needs team_passwords.py first
    workbook     (not in all) Omkar uploads a newer finance plan workbook to the same source

Rhea Dsouza leaving and Tejas Patil being switched off are done by usage.py `leavers`, at the right moments.

Data files come from /tmp/paylark/files, where generate.py wrote them. `-E` keeps Python from scanning PYTHONPATH
(this script needs only httpx), which avoids a slow bind-mount walk on a busy machine. Nothing here calls Ask AI or
any AI model.
"""

from __future__ import annotations

import sys
import time
from itertools import pairwise
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
sys.path.insert(0, str(HERE))

from askboard_api import Api, ApiFailed  # noqa: E402
from boards import BOARDS, CHARTS  # noqa: E402
from catalog import DATASETS, column_label, metric_pattern  # noqa: E402
from queries import AD_HOC, SAVED_QUERIES, VERIFIED  # noqa: E402
from talk import CHANNELS, EVERYONE  # noqa: E402
from team import ADMIN, DOMAIN, INVITES, PASSWORD, READER_PASSWORD, ROLES, SLUG, TEAM, email_of  # noqa: E402
from workbench import GLOSSARY, SCRIPTS  # noqa: E402

FILES = Path("/tmp/paylark/files")
DOCS = HERE / "docs"
_clients: dict[str, Api] = {}


# Kabir Malhotra owns the workspace and the founder signs in as Kabir in the browser. Askboard keeps one signed-in
# device per person, so this script never signs in as Kabir: work Kabir would do runs as Omkar Deshpande, the
# second admin (second_admin.py gives Omkar the admin role).
# On a brand-new workspace Omkar doesn't exist yet, so the very first run, `build.py people --first-run`, signs in as
# the owner. Use it only on a fresh rebuild, before anyone has Kabir's account open in a browser.
FIRST_RUN = "--first-run" in sys.argv
OPERATOR = ADMIN if FIRST_RUN else "Omkar Deshpande"


def as_(name: str) -> Api:
    """The person, signed in once per run. Sign-ins are limited per address, so a 429 waits and tries again."""
    email = email_of(OPERATOR if name == ADMIN else name)
    if email not in _clients:
        for _ in range(12):
            try:
                _clients[email] = Api(SLUG, email)
                break
            except ApiFailed as problem:
                if " 429 " not in str(problem):
                    raise
                time.sleep(10)
        else:
            raise ApiFailed(f"could not sign in as {email}")
    return _clients[email]


def admin() -> Api:
    """The second admin (never the owner, see OPERATOR)."""
    return as_(OPERATOR)


def by_name(items: list[dict[str, Any]], name: str, key: str = "name") -> dict[str, Any] | None:
    return next((i for i in items if str(i.get(key, "")).lower() == name.lower()), None)


def listed(path: str, who: str = OPERATOR, **params: Any) -> list[dict[str, Any]]:
    """All of a list route's items: some routes page, so ask page after page until one brings nothing new."""
    api = as_(who)
    out: list[dict[str, Any]] = []
    seen: set[Any] = set()
    for page in range(1, 200):
        reply = api.get(path, params={**params, "page": page, "page_size": 100})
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
        if isinstance(reply, list):
            break
    return out


# --- People ----------------------------------------------------------------------------------------------------------

PREFERENCES = {
    "timezone": "Asia/Kolkata",
    "week_start": 1,
    "fiscal_start": 4,  # the Indian financial year starts in April
    "currency": "INR",
    "locale": "en-IN",
    "default_dataset_mode": "direct_query",
}
# Workspace settings travel as text, as the settings page sends them.
SETTINGS = [
    {"key": "allowed_invite_domains", "value": f'["{DOMAIN}"]'},
    {"key": "report_footer_text", "value": "Paylark Finance - internal and confidential"},
    {"key": "query_history_retention_days", "value": "1095"},  # three years: Run history goes back to April 2025
    {"key": "audit_log_retention_days", "value": "2555"},  # seven years, as lenders keep records
    {"key": "idle_timeout_minutes", "value": "480"},
    {"key": "query_timeout_seconds", "value": "120"},
    {"key": "default_freshness", "value": "hourly"},
    {"key": "ui_accent", "value": "emerald"},
]


def phone_of(name: str) -> str:
    """A number in the fictional +91 90000 0xxxx range, the same for a person on every run."""
    index = [p[0] for p in TEAM].index(name)
    return f"+9190000{1101 + index * 7:05d}"


def people() -> None:
    api = admin()
    api.put("/workspace/preferences", PREFERENCES)
    for setting in SETTINGS:
        try:
            api.put("/workspace/settings", [setting])
        except ApiFailed as problem:
            print("setting refused", setting["key"], str(problem)[:300])
    print("preferences and settings set")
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
            api.patch(f"/roles/{row['id']}", {"description": description})
            api.put(f"/roles/{row['id']}/permissions", {"permission_ids": ids})
    roles = listed("/roles")
    known = {str(m.get("email", "")).lower() for m in listed("/members")}
    for name, _title, _team, role, _joined, _fate in TEAM:
        email = email_of(name)
        if email in known or role == "admin":
            continue
        made = api.post("/members", {"full_name": name, "email": email, "role_id": by_name(roles, role)["id"]})
        print("member made", name, role, bool(made))
    pending = {str(i.get("email", "")).lower() for i in listed("/invitations")}
    for name, _title, role, _when in INVITES:
        if email_of(name) not in pending and email_of(name) not in known:
            api.post("/invitations", {"email": email_of(name), "role_id": by_name(roles, role)["id"]})
            print("invited", name)


def phones() -> None:
    """Each person adds their work mobile number in their own settings (needs the sample passwords first)."""
    for name, *_ in TEAM:
        api = as_(name)
        if api.me.get("user", {}).get("mobile_number") != phone_of(name):
            api.patch("/me", {"mobile_number": phone_of(name)})
    print("phone numbers set")


# --- Sources ---------------------------------------------------------------------------------------------------------

LENDING, PAYMENTS, APP = "Paylark Lending", "Paylark Payments", "Paylark App"
PARTNERS, PLAN, RULES = "BNPL partner shops", "Finance plan FY", "Fraud rules"
DATABASES = [
    (
        ADMIN,
        {
            "name": LENDING,
            "db_type": "postgres",
            "host": "host.docker.internal",
            "port": 5434,
            "database_name": "paylark_lending",
            "username": "paylark_reader",
            "password": READER_PASSWORD,
            "tls_enabled": False,
        },
    ),
    (
        "Omkar Deshpande",
        {
            "name": PAYMENTS,
            "db_type": "mysql",
            "host": "host.docker.internal",
            "port": 3307,
            "database_name": "paylark_payments",
            "username": "paylark_reader",
            "password": READER_PASSWORD,
            "tls_enabled": False,
        },
    ),
    (
        # A document database: Askboard copies each collection into a table and queries the copy.
        "Omkar Deshpande",
        {
            "name": APP,
            "db_type": "mongodb",
            "host": "host.docker.internal",
            "port": 27018,
            "username": "paylark_reader",
            "password": READER_PASSWORD,
            "options": {"connect_with": "host", "auth_source": "paylark_app", "database": "paylark_app"},
        },
    ),
]
UPLOADS = [
    ("Ayesha Khan", PARTNERS, "csv", "bnpl_partner_merchants.csv"),
    ("Deepa Venkatesh", PLAN, "excel", "paylark_plan_fy.xlsx"),
    ("Ayesha Khan", RULES, "json", "fraud_rules.json"),
]


def sources() -> None:
    rows = listed("/connections")
    for who, form in DATABASES:
        if by_name(rows, form["name"]):
            continue
        api = as_(who)
        tested = api.post("/connections/test", form)
        token = tested.get("test_token") if isinstance(tested, dict) else None
        made = api.post("/connections", {**form, "test_token": token})
        print("source made", form["name"], made.get("id"), made.get("status"))
        if form["db_type"] == "mongodb":
            wait_for_copy(made["id"])
    for who, name, db_type, file_name in UPLOADS:
        if by_name(rows, name):
            continue
        # Uploading needs databases.manage: the owner hands the file to Omkar, who adds it as a source.
        api = as_("Omkar Deshpande") if who not in ("Omkar Deshpande", ADMIN) else as_(who)
        with open(FILES / file_name, "rb") as fh:
            made = api.call(
                "POST", "/connections/upload", files={"file": (file_name, fh)}, data={"name": name, "db_type": db_type}
            )
        print("upload made", name, made.get("id"), made.get("status"))
    for row in listed("/connections"):
        if row.get("status") != "connected":
            admin().post(f"/connections/{row['id']}/test")  # an upload reads as untested until its first test
        print(row["id"], row["name"], row["db_type"], "->", schemas_and_tables(row["id"]))


def wait_for_copy(connection_id: int, minutes: int = 20) -> None:
    """A copied source (MongoDB) has no tables until its first copy finishes."""
    for _ in range(minutes * 12):
        sync = admin().get(f"/connections/{connection_id}").get("sync") or {}
        if sync.get("status") == "success":
            print("copied", sync.get("table_count"), "tables,", sync.get("row_count"), "rows")
            return
        if sync.get("status") in ("failed", "error"):
            raise ApiFailed(f"the copy failed: {sync}")
        time.sleep(5)
    raise ApiFailed("the copy did not finish in time")


def schemas_and_tables(connection_id: int) -> dict[str, list[str]]:
    """Each schema of a source and its table names."""
    api = admin()
    reply = api.get(f"/connections/{connection_id}/schemas")
    schemas = reply if isinstance(reply, list) else reply.get("schemas") or reply.get("items") or []
    out: dict[str, list[str]] = {}
    for schema in schemas:
        name = schema if isinstance(schema, str) else schema.get("name")
        tables = api.get(f"/connections/{connection_id}/tables", params={"schema": name})
        items = tables if isinstance(tables, list) else tables.get("tables") or tables.get("items") or []
        out[name] = [t if isinstance(t, str) else t.get("name") or t.get("table_name") for t in items]
    return out


def workbook() -> None:
    """After each month-end close finance sends a new workbook; Omkar replaces the file behind the source, and
    every dataset on it reads the new numbers (the source keeps the earlier files as versions)."""
    plan = by_name(listed("/connections"), PLAN)
    with open(FILES / "paylark_plan_fy.xlsx", "rb") as fh:
        reply = as_("Omkar Deshpande").call(
            "POST", f"/connections/{plan['id']}/upload", files={"file": ("paylark_plan_fy.xlsx", fh)}
        )
    print("workbook replaced", (reply or {}).get("column_changes"))


# --- Documents -------------------------------------------------------------------------------------------------------

COLLECTION = "Policies and playbooks"
COLLECTION_NOTE = "Credit policy, the collections code of conduct and incident reviews, for the whole company."
PLAYBOOKS = ["credit-policy-fy-2026-27.md", "collections-code-of-conduct.md", "upi-outage-review-2026-06-14.md"]


def documents() -> None:
    api = as_("Omkar Deshpande")
    collections = api.get("/documents/collections")
    collections = collections if isinstance(collections, list) else collections.get("items", [])
    row = by_name(collections, COLLECTION)
    if row is None:
        row = api.post("/documents/collections", {"name": COLLECTION, "description": COLLECTION_NOTE})
        print("collection made", row.get("id"))
    have = api.get(f"/documents/collections/{row['id']}/files")
    have = have if isinstance(have, list) else have.get("items") or have.get("files") or []
    names = {f.get("name") or f.get("file_name") for f in have}
    for file_name in PLAYBOOKS:
        if file_name in names:
            continue
        with open(DOCS / file_name, "rb") as fh:
            reply = api.call(
                "POST", f"/documents/collections/{row['id']}/files", files=[("files", (file_name, fh, "text/markdown"))]
            )
        print("document uploaded", file_name, reply.get("rejected") if isinstance(reply, dict) else reply)


# --- Datasets and their column labels --------------------------------------------------------------------------------


def _fill(sql: str, conns: dict[str, dict[str, Any]]) -> str:
    """Write the table name Askboard gave each uploaded file, sheet or copied collection into the SQL."""
    import re

    def table(match: re.Match[str]) -> str:
        parts = match.group(1).split(":")
        names = [t for tables in schemas_and_tables(conns[parts[1]]["id"]).values() for t in tables]
        if parts[0] == "coll":
            if parts[2] not in names:
                raise ApiFailed(f"no collection {parts[2]} in {names}")
            return f'"{parts[2]}"'
        if parts[0] == "table":
            return f'"{names[0]}"'
        wanted = "_" + parts[2].lower().replace(" ", "_")
        found = next((n for n in names if n.lower().endswith(wanted)), None)
        if found is None:
            raise ApiFailed(f"no sheet {parts[2]} in {names}")
        return f'"{found}"'

    return re.sub(r"\{((?:table|sheet|coll):[^}]+)\}", table, sql)


def datasets() -> None:
    conns = {c["name"]: c for c in listed("/connections")}
    rows = listed("/datasets")
    for name, (who, conn, description, sql, metrics) in DATASETS.items():
        api = as_(who)
        text = _fill(sql, conns)
        row = by_name(rows, name)
        if row is None:
            row = api.post(
                "/datasets",
                {
                    "name": name,
                    "description": description,
                    "connection_id": conns[conn]["id"],
                    "source_type": "sql",
                    "sql_text": text,
                    "query_mode": "direct_query",
                },
            )
            print("dataset made", name, row.get("id"))
        else:
            current = admin().get(f"/datasets/{row['id']}")
            if " ".join(str(current.get("sql_text")).split()) != " ".join(text.split()) or (
                current.get("description") != description
            ):
                api.patch(
                    f"/datasets/{row['id']}", {"sql_text": text, "description": description, "confirm_breaking": True}
                )
                print("dataset updated", name)
        have = {m.get("metric_name"): m for m in listed(f"/datasets/{row['id']}/metrics")}
        for key, label, formula, fmt in metrics:
            pattern = metric_pattern(fmt)
            body = {"metric_name": key, "label": label, "expression": formula, "format_pattern": pattern}
            if key in have:
                old = have[key]
                if (old.get("format_pattern"), old.get("label"), old.get("expression")) != (pattern, label, formula):
                    api.patch(f"/datasets/{row['id']}/metrics/{old['id']}", body)
                continue
            api.post(f"/datasets/{row['id']}/metrics", body)
        print("metrics ok", name, len(metrics))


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
        print("labels", dataset["name"], len(columns), "columns,", changed, "changed")


# --- Charts and boards -----------------------------------------------------------------------------------------------


def charts() -> None:
    sets = {d["name"]: d for d in listed("/datasets")}
    have = listed("/charts")
    made, failed = 0, []
    for name, (who, chart_type, dataset, description, config) in CHARTS.items():
        api = as_(who)
        saved = by_name(have, name)
        if saved:
            current = admin().get(f"/charts/{saved['id']}")
            changes: dict[str, Any] = {}
            stored = current.get("config") or {}
            # the server fills in keys of its own, so only the keys set here are compared
            if any(stored.get(key) != value for key, value in config.items()):
                changes["config"] = {**stored, **config}

            if current.get("description") != description:
                changes["description"] = description
            if current.get("chart_type") != chart_type:
                changes["chart_type"] = chart_type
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
            print("chart made", chart_type, "|", name, "| rows", rows)
            made += 1
        except ApiFailed as problem:
            failed.append(f"{name}: {str(problem)[:500]}")
    print("made", made)
    for line in failed:
        print("FAILED", line)


def boards() -> None:
    charts_by_name = {c["name"]: c for c in listed("/charts")}
    sets = {d["name"]: d for d in listed("/datasets")}
    have = listed("/dashboards")
    for name, (who, theme, description, tabs, tiles, filters, extra) in BOARDS.items():
        api = as_(who)
        row = by_name(have, name)
        if row is None:
            row = api.post("/dashboards", {"name": name, "description": description, "settings": {"theme": theme}})
            print("board made", name, row.get("id"))
        doc = api.get(f"/dashboards/{row['id']}/document")
        items = []
        for i, tile in enumerate(tiles):
            item = {
                "item_key": f"t{i:02d}",
                "kind": tile["kind"],
                "tab": tile["tab"],
                "x": tile["x"],
                "y": tile["y"],
                "w": tile["w"],
                "h": tile["h"],
                "config": tile.get("config", {}),
            }
            if tile["kind"] == "chart":
                item["chart_id"] = charts_by_name[tile["chart"]]["id"]
            items.append(item)
        keys = [i["item_key"] for i in items if i["kind"] == "chart"]
        board_filters = [
            {
                "key": f"f{i}",
                "name": label,
                "kind": "multi_value",
                "dataset_id": sets[dataset]["id"],
                "column": column,
                "targets": keys,
            }
            for i, (label, dataset, column) in enumerate(filters)
        ]
        settings = {**(doc.get("settings") or {}), "theme": theme, **extra}
        settings.pop("lifecycle", None)
        body = {
            "base_version": doc["dashboard"]["version"],
            "name": name,
            "description": description,
            "settings": settings,
            "tabs": [{"key": k, "name": n} for k, n in tabs],
            "layout_items": items,
            "filters": board_filters,
            "publish": True,
        }
        try:
            api.put(f"/dashboards/{row['id']}/document", body)
            data = api.post(
                f"/dashboards/{row['id']}/data", {"filters": {}, "cross_filters": [], "force_refresh": True}
            )
            out = data.get("tiles", []) if isinstance(data, dict) else []
            bad = [f"{t.get('key')}: {(t.get('error') or {}).get('message')}" for t in out if t.get("status") != "ok"]
            print("board saved", name, "| tiles", len(out), "| not ok", bad)
        except ApiFailed as problem:
            print("FAILED", name, str(problem)[:800])


# --- Access rules and role scopes ------------------------------------------------------------------------------------

ZONAL = [
    "Loan book",
    "Loan applications",
    "EMI collections",
    "Collections actions",
    "Loan book by DPD bucket",
    "Vintage curves",
    "Roll rates",
    "Borrower loans",
    "Disbursals by city",
    "BNPL partner shops",
    "Disbursal targets",
    "Collections targets",
]
OWN_ZONE = "LOWER(zone_head_email) = LOWER(${user.email}) OR LOWER(collections_manager_email) = LOWER(${user.email})"
PERSONAL = ["pan_masked", "borrower_phone", "monthly_income"]
NO_PERSONAL_DATA = [
    "Leadership",
    "Risk Analytics",
    "Zonal Business Head",
    "Payments Operations",
    "Fraud & Disputes",
    "Compliance",
    "Finance Controller",
    "Data Engineering",
]
# The boards each zonal role reaches; everything else stays out of their lists.
SCOPES = {
    "Zonal Business Head": ["Lending portfolio overview", "Credit risk", "Underwriting funnel"],
    "Collections Manager": ["Collections", "Credit risk", "Lending portfolio overview"],
}


def _role_targets(*names: str) -> list[dict[str, Any]]:
    roles = listed("/roles")
    return [{"type": "role", "id": by_name(roles, n)["id"]} for n in names]


def _save_policy(existing: list[dict[str, Any]], body: dict[str, Any]) -> None:
    api = as_("Kabir Malhotra")
    row = by_name(existing, body["name"])
    if row is None:
        api.post("/security-policies", body)
        print("access rule made", body["name"])
    else:
        api.patch(f"/security-policies/{row['id']}", body)
        print("access rule kept", body["name"])


def policies() -> None:
    api = admin()
    sets = listed("/datasets")
    existing = listed("/security-policies")
    zonal = _role_targets("Zonal Business Head", "Collections Manager")
    for name in ZONAL:
        dataset = by_name(sets, name)
        api.post("/security-policies/validate", {"dataset_id": dataset["id"], "condition": OWN_ZONE})
        _save_policy(
            existing,
            {
                "name": f"{name}: own zone only",
                "description": "Zone heads and collections managers see the rows of the zones they run and nothing "
                "else.",
                "policy_type": "rls",
                "dataset_id": dataset["id"],
                "status": "active",
                "applies_to_everyone": False,
                "targets": zonal,
                "condition": OWN_ZONE,
                "hidden_columns": [],
            },
        )
    _save_policy(
        existing,
        {
            "name": "Borrower loans: personal data",
            "description": "Borrower phone, masked PAN and monthly income stay with Credit Underwriting and "
            "Collections, who need them to decide and to call. Set with Lalitha Srinivasan (Compliance).",
            "policy_type": "cls",
            "dataset_id": by_name(sets, "Borrower loans")["id"],
            "status": "active",
            "applies_to_everyone": False,
            "targets": _role_targets(*NO_PERSONAL_DATA),
            "condition": None,
            "hidden_columns": PERSONAL,
        },
    )
    boards = listed("/dashboards")
    roles = listed("/roles")
    for role, names in SCOPES.items():
        items = [{"resource_type": "dashboard", "resource_id": by_name(boards, n)["id"]} for n in names]
        api.put(f"/roles/{by_name(roles, role)['id']}/scopes", {"mode": "only", "items": items})
        print("scope set", role, names)


# --- Team chat channels ----------------------------------------------------------------------------------------------


def user_ids() -> dict[str, int]:
    """Each person's user id, by name."""
    return {f"{m['first_name']} {m['last_name']}": m["id"] for m in listed("/members")}


def channels() -> None:
    ids = user_ids()
    have = {c["name"]: c for c in as_(ADMIN).get("/chat/channels")}
    for name, (who, topic, private, members, _when) in CHANNELS.items():
        people_in = [p[0] for p in TEAM] if members == EVERYONE else members
        if name not in have and not private:
            made = as_(who).post(
                "/chat/channels",
                {"name": name, "topic": topic, "is_private": False, "member_ids": [ids[p] for p in people_in]},
            )
            print("channel made", name, made.get("id"))
        elif name == "general":
            for person in people_in:
                as_(person).post(f"/chat/channels/{have[name]['id']}/join")
            print("everyone joined #general")
        elif private and not _private_channel(name, who):
            made = as_(who).post(
                "/chat/channels",
                {"name": name, "topic": topic, "is_private": True, "member_ids": [ids[p] for p in people_in]},
            )
            print("private channel made", name, made.get("id"))


def _private_channel(name: str, who: str) -> dict[str, Any] | None:
    """A private channel isn't in the browse list; its members find it among their conversations."""
    for conversation in as_(who).get("/chat/conversations"):
        if conversation.get("name") == name:
            return conversation
    return None


def channel_id(name: str) -> int:
    """A channel's id, public or private (private ones are found through a member)."""
    found = next((c for c in as_(ADMIN).get("/chat/channels") if c["name"] == name), None)
    if found is None:
        found = _private_channel(name, CHANNELS[name][0])
    return int(found["id"])


# --- Alerts, digests and morning refreshes ---------------------------------------------------------------------------


def _alert_jobs() -> list[tuple[str, dict[str, Any]]]:
    charts = {c["name"]: c["id"] for c in listed("/charts")}
    boards = {b["name"]: b["id"] for b in listed("/dashboards")}
    leaders = [email_of(n) for n in ("Raghav Menon", "Mohit Khanna", "Nandita Sen")]
    return [
        (
            "Nikhil Fernandes",
            {
                "name": "UPI success rate below 96%",
                "type": "alert",
                "description": "Checks every 15 minutes since the 14 June outage and posts in #paylark-pay-ops when "
                "the 30-day success rate slips under 96%.",
                "chart_id": charts["Payment success rate, last 30 days"],
                "condition": {"expression": "success_rate < 0.96", "mode": "text", "rows": []},
                "channel": "chat",
                "recipients": [str(channel_id("paylark-pay-ops"))],
                "format": "none",
                "schedule_cron": "*/15 * * * *",
            },
        ),
        (
            "Zoya Sheikh",
            {
                "name": "30+ DPD above 0.9% of the book",
                "type": "alert",
                "description": "Warns Risk and the CRO each morning when more than 0.9% of the loan book is 30+ days "
                "past due.",
                "chart_id": charts["30+ DPD today"],
                "condition": {"expression": "par30 > 0.009", "mode": "text", "rows": []},
                "channel": "email",
                "recipients": [email_of("Zoya Sheikh"), email_of("Varun Bhatia"), email_of("Nandita Sen")],
                "format": "image",
                "schedule_cron": "0 8 * * 1-6",
            },
        ),
        (
            "Ayesha Khan",
            {
                "name": "Open disputes above 15",
                "type": "alert",
                "description": "Posts in #fraud-and-disputes when more than 15 disputes are open, so nothing breaches "
                "the 30-day turnaround.",
                "chart_id": charts["Open disputes"],
                "condition": {"expression": "open_disputes > 15", "mode": "text", "rows": []},
                "channel": "chat",
                "recipients": [str(channel_id("fraud-and-disputes"))],
                "format": "none",
                "schedule_cron": "0 10 * * 1-5",
            },
        ),
        (
            "Zoya Sheikh",  # Risk owns it: collections managers see boards, not charts on their own
            {
                "name": "Collection efficiency below 96%",
                "type": "alert",
                "description": "Set up by Risk for the three collections managers: fires when collections on EMIs due "
                "in the last 30 days fall under 96%.",
                "chart_id": charts["Collection efficiency, last 30 days"],
                "condition": {"expression": "collection_efficiency < 0.96", "mode": "text", "rows": []},
                "channel": "email",
                "recipients": [email_of(n) for n in ("Debjani Ghosh", "Manoj Pandey", "Sreeja Nair")],
                "format": "image",
                "schedule_cron": "30 8 * * 1-6",
            },
        ),
        (
            "Varun Bhatia",
            {
                "name": "Loan book passes 100 crore",
                "type": "alert",
                "description": "A milestone: tells leadership the day the loan book first passes 100 crore.",
                "chart_id": charts["Loan book today"],
                "condition": {"expression": "loan_book > 1000000000", "mode": "text", "rows": []},
                "channel": "email",
                "recipients": [*leaders, email_of("Varun Bhatia")],
                "format": "image",
                "schedule_cron": "0 9 * * *",
            },
        ),
        (
            "Zoya Sheikh",
            {
                "name": "Monday credit risk pack",
                "type": "report",
                "description": "The Credit risk board as a PDF before the Monday risk review.",
                "dashboard_id": boards["Credit risk"],
                "condition": {},
                "channel": "email",
                "recipients": [email_of(n) for n in ("Nandita Sen", "Varun Bhatia", "Prakash Hegde", "Zoya Sheikh")],
                "format": "pdf",
                "schedule_cron": "30 8 * * 1",
            },
        ),
        (
            "Debjani Ghosh",
            {
                "name": "Collections huddle pack",
                "type": "report",
                "description": "The Collections board as a PDF for the 9 am huddle, Monday to Saturday.",
                "dashboard_id": boards["Collections"],
                "condition": {},
                "channel": "email",
                "recipients": [email_of(n) for n in ("Debjani Ghosh", "Manoj Pandey", "Sreeja Nair")],
                "format": "pdf",
                "schedule_cron": "45 8 * * 1-6",
            },
        ),
        (
            "Deepa Venkatesh",
            {
                "name": "Month-end finance pack",
                "type": "report",
                "description": "Finance & treasury as a PDF on the third of each month, after the close.",
                "dashboard_id": boards["Finance & treasury"],
                "condition": {},
                "channel": "email",
                "recipients": [email_of(n) for n in ("Mohit Khanna", "Raghav Menon", "Deepa Venkatesh")],
                "format": "pdf",
                "schedule_cron": "0 9 3 * *",
            },
        ),
        (
            "Nikhil Fernandes",
            {
                "name": "Weekly failed payments by bank",
                "type": "report",
                "description": "Failed UPI payments by bank and reason as a CSV every Monday, for the calls with "
                "partner banks.",
                "chart_id": charts["Failed payments by bank and reason"],
                "condition": {},
                "channel": "email",
                "recipients": [email_of(n) for n in ("Nikhil Fernandes", "Ayesha Khan", "Kabir Malhotra")],
                "format": "csv",
                "schedule_cron": "30 9 * * 1",
            },
        ),
    ]


SEND_NOW = ["30+ DPD above 0.9% of the book", "Open disputes above 15", "Loan book passes 100 crore",
            "Monday credit risk pack", "Month-end finance pack"]  # fmt: skip
REFRESHES = [  # board, cron (India time): the morning refreshes, so the first person in sees today's numbers
    ("Lending portfolio overview", "0 7 * * *"),
    ("Credit risk", "30 7 * * 1-6"),
    ("Collections", "15 8 * * 1-6"),
    ("Paylark Pay payments", "0 * * * *"),
    ("Finance & treasury", "0 8 * * 1-5"),
]
IMPORTS = [  # datasets copied into Askboard and refreshed every morning: small and read on every board open
    ("Loan book", "06:30"),
    ("Loan book by DPD bucket", "06:30"),
    ("Vintage curves", "06:45"),
    ("Merchants", "07:00"),
]


def alerts() -> None:
    existing = listed("/alerts")
    for who, job in _alert_jobs():
        body = {"timezone": "Asia/Kolkata", "active": True, **job}
        if job["type"] == "alert":  # read the data now: does it fire today?
            test = as_(who).post("/alerts/test", {"mode": "check", "alert": body})
            print("  check", job["name"], test.get("issues") or (test.get("check") or {}).get("fires"))
        row = by_name(existing, job["name"])
        if row is None:
            as_(who).post("/alerts", body)
            print("alert made", job["name"])
        else:
            as_(who).patch(f"/alerts/{row['id']}", body)
            print("alert kept", job["name"])
    boards = listed("/dashboards")
    for name, cron in REFRESHES:
        board = by_name(boards, name)
        owner = BOARDS[name][0]
        as_(owner).put(
            f"/dashboards/{board['id']}/refresh-schedule", {"enabled": True, "cron": cron, "timezone": "Asia/Kolkata"}
        )
        print("refresh schedule", name, cron)
    sets = listed("/datasets")
    for name, at in IMPORTS:
        dataset = by_name(sets, name)
        detail = admin().get(f"/datasets/{dataset['id']}")
        if detail.get("query_mode") == "import":
            continue
        as_(DATASETS[name][0]).patch(
            f"/datasets/{dataset['id']}",
            {
                "query_mode": "import",
                "refresh_schedule": "daily",
                "schedule": {"type": "daily", "time": at, "timezone": "Asia/Kolkata"},
            },
        )
        print("imported, refreshed daily at", at, name)


def send_now() -> None:
    """Send the firing alerts and two digests now: the emails land in Mailpit, the chat alert in its channel."""
    rows = listed("/alerts")
    owners = {job["name"]: who for who, job in _alert_jobs()}
    for name in SEND_NOW:
        row = by_name(rows, name)
        started = as_(owners[name]).post(f"/alerts/{row['id']}/send-now")
        print("sent now", name, started)


# --- Sharing: a TV, a public link and an embed, saved views, favourites and a PDF ------------------------------------

TV_NAME = "Pay ops floor TV"
SAVED_VIEWS = [  # who, board, view name, state (filter keys as the board's filters: f0, f1...)
    ("Zoya Sheikh", "Credit risk", "East floods watch",
     {"tab": None, "filters": {"f1": ["East"]}, "cross_filters": []}),
    ("Varun Bhatia", "Lending portfolio overview", "Personal loans only",
     {"tab": None, "filters": {"f1": ["Personal loan"]}, "cross_filters": []}),
    ("Nikhil Fernandes", "Paylark Pay payments", "West merchants",
     {"tab": None, "filters": {"f0": ["West"]}, "cross_filters": []}),
]  # fmt: skip
FAVOURITES = {  # who stars which boards, so their home page opens on them
    "Raghav Menon": ["Lending portfolio overview", "Finance & treasury"],
    "Mohit Khanna": ["Finance & treasury", "Lending portfolio overview"],
    "Nandita Sen": ["Credit risk", "Collections"],
    "Varun Bhatia": ["Credit risk", "Lending portfolio overview"],
    "Zoya Sheikh": ["Credit risk", "Collections"],
    "Nikhil Fernandes": ["Paylark Pay payments"],
    "Ayesha Khan": ["Fraud & disputes"],
    "Debjani Ghosh": ["Collections"],
    "Deepa Venkatesh": ["Finance & treasury"],
    "Lalitha Srinivasan": ["Compliance"],
}


def sharing() -> None:
    boards = listed("/dashboards")
    board = {b["name"]: b for b in boards}
    roles = {r["name"]: r["id"] for r in listed("/roles")}

    # The TV on the payments floor: Nikhil adds it with the code the TV shows, then the TV fetches its playlist once.
    nikhil = as_("Nikhil Fernandes")
    if not any(s["name"] == TV_NAME for s in nikhil.get("/tv-screens")):
        code = nikhil.post("/public/tv/code")
        nikhil.post(
            "/tv-screens",
            {
                "code": code["code"],
                "name": TV_NAME,
                "dashboard_ids": [board["Paylark Pay payments"]["id"], board["Fraud & disputes"]["id"]],
                "page_seconds": 45,
                "refresh_minutes": 5,
                "role_id": roles["Payments Operations"],
            },
        )
        token = nikhil.post("/public/tv/claim", {"claim": code["claim"]})["token"]
        nikhil.get("/public/tv/playlist", headers={"Authorization": f"TV {token}"})
        print("TV screen added", TV_NAME)

    # A password-protected public link for the investor update, and an embed for the intranet home page.
    lending = board["Lending portfolio overview"]
    kabir = admin()
    have = {link.get("name") for link in kabir.get(f"/dashboards/{lending['id']}/share-links")}
    if "Investor update, December" not in have:
        kabir.post(
            f"/dashboards/{lending['id']}/share-links",
            {
                "kind": "public",
                "name": "Investor update, December",
                "role_id": roles["Leadership"],
                "filters_mode": "editable",
                "password": PASSWORD,  # sample data for local development only
                "expires_in": "1m",
                "allow_download": False,
            },
        )
        print("public link made")
    if "Intranet home page" not in have:
        kabir.post(
            f"/dashboards/{lending['id']}/share-links",
            {
                "kind": "embed",
                "name": "Intranet home page",
                "role_id": roles["Leadership"],
                "filters_mode": "fixed",
                "expires_in": "never",
                "trusted_origins": ["https://intranet.paylark.example"],
            },
        )
        print("embed made")

    for who, name, view, state in SAVED_VIEWS:
        api = as_(who)
        target = board[name]["id"]
        if not any(v["name"] == view for v in api.get(f"/dashboards/{target}/saved-views")):
            api.post(f"/dashboards/{target}/saved-views", {"name": view, "state": state})
            print("saved view", view)

    for who, names in FAVOURITES.items():
        for name in names:
            as_(who).put(f"/dashboards/{board[name]['id']}/favorite")
    print("favourites starred")


def pdf_export() -> None:
    """Nandita downloads the Credit risk board as a PDF for the board meeting (shown in the export history)."""
    api = as_("Nandita Sen")
    target = by_name(listed("/dashboards"), "Credit risk")
    started = api.post(
        f"/dashboards/{target['id']}/exports/pdf",
        {"paper": "a4", "orientation": "landscape", "colors": "light", "state": {"tz": "Asia/Kolkata"}},
    )
    job = started.get("job_id") or started.get("id")
    for _ in range(40):
        time.sleep(5)
        status = api.get(f"/exports/{job}")
        if status.get("status") in ("succeeded", "failed"):
            print("PDF export", status.get("status"), status.get("error") or status.get("file_name"))
            return
    print("PDF export still running", job)


# --- Automations ------------------------------------------------------------------------------------------------------

BANK_SQL = """SELECT payer_bank, COUNT(*) AS payments, SUM(status = 'Success') AS succeeded,
       SUM(status = 'Failed') AS failed, SUM(CASE WHEN status = 'Success' THEN amount ELSE 0 END) AS value_inr
FROM upi_transactions
WHERE {day} = CURDATE() - INTERVAL 1 DAY
GROUP BY payer_bank"""
BANK_PYTHON = '''import pandas as pd


def transform(df: pd.DataFrame) -> pd.DataFrame:
    """Yesterday's success rate per payer bank; banks under 95% are flagged for the morning call."""
    out = df.copy()
    out["success_rate"] = (out["succeeded"] / out["payments"].where(out["payments"] > 0)).round(4)
    out["flag"] = out["success_rate"].lt(0.95).map({True: "Below 95%", False: ""})
    return out.sort_values("success_rate")
'''
OVERDUE_SQL = """SELECT l.zone_name, l.product, COUNT(*) AS overdue_loans,
       SUM(CASE WHEN l.current_dpd > 30 THEN 1 ELSE 0 END) AS over_30_dpd,
       ROUND(SUM(l.principal_outstanding)) AS outstanding_inr
FROM loans l
WHERE l.status = 'Active' AND l.current_dpd > 0
GROUP BY l.zone_name, l.product"""
REFUNDS_SQL = """SELECT m.merchant_code, m.merchant_name, m.city, m.zone_name, m.onboarded_on,
       COUNT(d.dispute_id) AS disputes, ROUND(SUM(d.amount)) AS disputed_inr
FROM merchants m
JOIN disputes d ON d.merchant_id = m.merchant_id
WHERE m.onboarded_on >= CURDATE() - INTERVAL 60 DAY
GROUP BY m.merchant_code, m.merchant_name, m.city, m.zone_name, m.onboarded_on"""


def _node(node_id: str, kind: str, x: int, catalog: dict[str, Any], **config: Any) -> dict[str, Any]:
    step = catalog[kind]
    return {
        "id": node_id,
        "type": kind,
        "name": config.pop("label", None) or step.get("name") or kind,
        "position": {"x": x, "y": 0},
        "config": {**(step.get("defaults") or {}), **config},
    }


def _chain(*ids: str) -> list[dict[str, str]]:
    return [{"id": f"e{i}", "source": a, "target": b} for i, (a, b) in enumerate(pairwise(ids))]


def _wait_for_run(api: Api, workflow_id: int, run_id: int, minutes: int = 5) -> dict[str, Any]:
    deadline = time.time() + minutes * 60
    while time.time() < deadline:
        run = api.get(f"/workflows/{workflow_id}/runs/{run_id}")
        if run.get("status") not in ("queued", "running", "pending"):
            return run
        time.sleep(4)
    return {"status": "still running"}


def automations() -> None:
    conns = {c["name"]: c["id"] for c in listed("/connections")}
    api = as_("Omkar Deshpande")  # Data Engineering runs the automations
    cat = api.get("/workflows/catalog")
    steps = cat if isinstance(cat, list) else cat.get("steps") or cat.get("items")
    catalog = {s.get("type") or s.get("key"): s for s in steps}

    def bank_flow(day_column: str) -> list[dict[str, Any]]:
        return [
            _node("read", "database", 0, catalog, label="Yesterday's UPI payments by bank",
                  connection_id=conns[PAYMENTS], schema="paylark_payments", sql=BANK_SQL.format(day=day_column),
                  read_mode="full"),
            _node("py", "python", 320, catalog, label="Success rate and flags", script=BANK_PYTHON,
                  timeout_seconds=120),
            _node("mail", "email", 640, catalog, label="Mail payments operations",
                  recipients=", ".join(email_of(p) for p in ("Nikhil Fernandes", "Ayesha Khan")), trigger="success",
                  subject="UPI bank scorecard: {{status}}", attachment="csv"),
        ]  # fmt: skip

    flows = {
        "Nightly UPI bank scorecard": (
            "Yesterday's UPI payments by payer bank: success rate, failures and value, with banks under 95% "
            "flagged. Mailed to payments operations before the 9 am call with the sponsor bank.",
            bank_flow("txn_day"),  # the first version named a column that isn't there; fixed below
            _chain("read", "py", "mail"),
            "30 6 * * *",
        ),
        "Collections overdue summary, every morning": (
            "Overdue active loans by zone and product, with the count over 30 DPD, mailed to the three "
            "collections managers before the 9 am huddle. No personal data in the file.",
            [
                _node(
                    "read",
                    "database",
                    0,
                    catalog,
                    label="Overdue loans by zone and product",
                    connection_id=conns[LENDING],
                    schema="public",
                    sql=OVERDUE_SQL,
                    read_mode="full",
                ),
                _node(
                    "order",
                    "sort",
                    320,
                    catalog,
                    label="Zone, then most overdue",
                    keys=[{"column": "zone_name", "direction": "asc"}, {"column": "over_30_dpd", "direction": "desc"}],
                ),
                _node(
                    "mail",
                    "email",
                    640,
                    catalog,
                    label="Mail collections managers",
                    recipients=", ".join(email_of(p) for p in ("Debjani Ghosh", "Manoj Pandey", "Sreeja Nair")),
                    trigger="success",
                    subject="Overdue summary: {{status}}",
                    attachment="csv",
                ),
            ],
            _chain("read", "order", "mail"),
            "30 7 * * 1-6",
        ),
        "New merchants with heavy disputes": (
            "Every Monday: merchants onboarded in the last 60 days with three or more disputes, for the fraud "
            "team to check. Set up after the September 2026 fraud ring.",
            [
                _node(
                    "read",
                    "database",
                    0,
                    catalog,
                    label="New merchants and their disputes",
                    connection_id=conns[PAYMENTS],
                    schema="paylark_payments",
                    sql=REFUNDS_SQL,
                    read_mode="full",
                ),
                _node(
                    "keep",
                    "filter",
                    320,
                    catalog,
                    label="Three or more disputes",
                    conditions=[{"field": "disputes", "op": ">=", "value": "3"}],
                    match="all",
                ),
                _node(
                    "mail",
                    "email",
                    640,
                    catalog,
                    label="Mail the fraud team",
                    recipients=", ".join(email_of(p) for p in ("Ayesha Khan", "Nikhil Fernandes")),
                    trigger="always",
                    subject="New merchants with heavy disputes: {{status}}",
                    attachment="csv",
                ),
            ],
            _chain("read", "keep", "mail"),
            "0 9 * * 1",
        ),
    }
    have = listed("/workflows")
    for name, (description, nodes, edges, cron) in flows.items():
        row = by_name(have, name)
        if row is not None and row.get("is_published"):
            print("automation already made", name)
            continue
        if row is None:
            row = api.post(
                "/workflows",
                {"name": name, "description": description, "nodes": nodes, "edges": edges, "max_retries": 0,
                 "settings": {"default_node_retries": 0}, "timezone": "Asia/Kolkata"},
            )  # fmt: skip
        else:  # saved as a draft by an earlier run that stopped: bring its steps up to date first
            api.put(f"/workflows/{row['id']}", {"version": row["version"], "nodes": nodes, "edges": edges})

        api.post(f"/workflows/{row['id']}/publish", {})
        api.put(f"/workflows/{row['id']}/schedule", {"enabled": True, "schedule": cron, "timezone": "Asia/Kolkata"})
        started = api.post(f"/workflows/{row['id']}/run", {"dry_run": False})
        run = _wait_for_run(api, row["id"], started["run_id"])
        print("automation made", name, "| first run:", run.get("status"), (run.get("error") or "")[:200])
        if "txn_day" in str(nodes):
            # The column is txn_date: fix the step, publish again and run it again.
            current = api.get(f"/workflows/{row['id']}")
            api.put(f"/workflows/{row['id']}", {"version": current["version"], "nodes": bank_flow("txn_date"),
                                                "edges": edges})  # fmt: skip
            api.post(f"/workflows/{row['id']}/publish", {})
            started = api.post(f"/workflows/{row['id']}/run", {"dry_run": False})
            run = _wait_for_run(api, row["id"], started["run_id"])
            print("    fixed the column name; second run:", run.get("status"), (run.get("error") or "")[:200])


# --- SQL editor: the Query library, Run history and verified answers -------------------------------------------------


def _run_sql(api: Api, conns: dict[str, int], where: tuple[str, str], sql: str) -> str:
    """One run in the SQL editor, kept in Run history. Returns ok or the error."""
    source, schema = where
    try:
        api.post(
            "/sql/run",
            {"connection_id": conns[source], "sql": sql, "schema": schema, "inline": True, "record_history": True,
             "fetch_size": 500},
        )  # fmt: skip
        return "ok"
    except ApiFailed as problem:
        return "failed: " + str(problem).split('"message":"')[-1][:160]


def sqlwork() -> None:
    conns = {c["name"]: c["id"] for c in listed("/connections")}
    for name, (owner, where, sql) in SAVED_QUERIES.items():
        api = as_(owner)
        row = by_name(listed("/saved-queries", who=owner), name)
        if row is None:
            api.post(
                "/saved-queries",
                {"name": name, "connection_id": conns[where[0]], "schema_name": where[1], "sql_text": sql},
            )
            print("saved query made", name, "by", owner)
        elif str(row.get("sql_text", sql)).strip() != sql.strip():  # the list may leave the SQL out
            api.patch(f"/saved-queries/{row['id']}", {"sql_text": sql})
            print("saved query fixed", name, "by", owner, "|", _run_sql(api, conns, where, sql))

    # Run history only grows, so the runs happen once: Varun's misspelt column marks that they did.
    if admin().get("/query-history", params={"search": "disbursal_on"}):
        print("Run history already has this step's runs; not running again")
    else:
        results: dict[str, int] = {}
        runs = [(owner, where, sql) for owner, where, sql in SAVED_QUERIES.values()] + AD_HOC
        for who, where, sql in runs:
            outcome = _run_sql(as_(who), conns, where, sql)
            results[outcome[:6]] = results.get(outcome[:6], 0) + 1
            if outcome != "ok":
                print("  ", who, "->", outcome)
        print("SQL runs:", results)
    sets = {d["name"]: d["id"] for d in listed("/datasets")}
    answers = listed("/verified-answers")
    for question, who, dataset, sql, note in VERIFIED:
        if by_name(answers, question, key="question") is not None:
            continue
        api = as_(who)
        sql = sql.replace("FROM dataset", f'FROM "{dataset}"')
        api.post("/verified-answers/run", {"sql": sql, "dataset_id": sets[dataset]})
        made = api.post(
            "/verified-answers",
            {"question": question, "sql": sql, "note": note, "dataset_id": sets[dataset], "is_verified": False},
        )
        checker = "Zoya Sheikh" if who == "Varun Bhatia" else "Varun Bhatia"
        as_(checker).post(f"/verified-answers/{made['id']}/verify")
        print("verified answer", question, "by", who, "checked by", checker)


# --- Data glossary and the Python editor -----------------------------------------------------------------------------


def glossary() -> None:
    conns = {c["name"]: c["id"] for c in listed("/connections")}
    api = as_("Omkar Deshpande")
    for source, (schema, tables) in GLOSSARY.items():
        cid = conns[source]
        for table, (description, columns) in tables.items():
            api.post(f"/connections/{cid}/context/tables/{table}/sync", params={"schema": schema})
            api.put(
                f"/connections/{cid}/context/tables/{table}",
                {
                    "schema": schema,
                    "description": description,
                    "columns": [{"name": n, "label": label, "description": d} for n, label, d in columns],
                },
            )
            print("glossary", source, table)


def python() -> None:
    conns = {c["name"]: c["id"] for c in listed("/connections")}
    for name, (who, description, alias, (source, schema), sql, code) in SCRIPTS.items():
        api = as_(who)
        envs = api.get("/python-lab/environments")
        envs = envs if isinstance(envs, list) else envs.get("items", [])
        env_id = envs[0]["id"] if envs else None
        inputs = [
            {"alias": alias, "type": "sql", "connection_id": conns[source], "schema": schema, "sql": sql,
             "row_limit": 100000}
        ]  # fmt: skip
        script = by_name(listed("/python-lab/scripts", who=who), name)
        if script is None:
            script = api.post(
                "/python-lab/scripts",
                {"name": name, "description": description, "code": code, "environment_id": env_id, "inputs": inputs},
            )
            print("script saved", name, "by", who)
        jobs = api.get("/python-lab/jobs", params={"script_id": script["id"]})
        jobs = jobs if isinstance(jobs, list) else jobs.get("items", [])
        if any(j.get("status") == "succeeded" and j.get("script_id") == script["id"] for j in jobs):
            print("already ran", name)
            continue
        job = api.post(
            "/python-lab/run",
            {"code": code, "environment_id": env_id, "inputs": inputs, "script_id": script["id"], "script_name": name},
        )
        deadline = time.time() + 300
        state: dict[str, Any] = {}
        while time.time() < deadline:
            state = api.get(f"/python-lab/jobs/{job['job_id']}")
            if state.get("status") in ("succeeded", "failed", "cancelled"):
                break
            time.sleep(4)
        print("ran", name, "->", state.get("status"), str(state.get("error") or "")[:300])
        if state.get("status") != "succeeded":
            print("    logs:", str(api.get(f"/python-lab/jobs/{job['job_id']}/logs"))[-800:])


STEPS = [
    "people",
    "sources",
    "documents",
    "datasets",
    "labels",
    "charts",
    "boards",
    "policies",
    "channels",
    "alerts",
    "send_now",
    "sharing",
    "pdf_export",
    "automations",
    "sqlwork",
    "glossary",
    "python",
]


if __name__ == "__main__":
    wanted = sys.argv[1:] or ["all"]
    for step in [*STEPS, "phones", "workbook"]:
        if step in wanted or ("all" in wanted and step in STEPS):
            print(f"== {step}")
            globals()[step]()
