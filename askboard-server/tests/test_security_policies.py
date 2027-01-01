"""Row and column security (plan 07 sections 3.10 to 3.13, 4.8, 4.9 and 6.6; tests 7.1 to 7.3).

- the condition grammar on its own: what it accepts, what it refuses and with which message, and how it
  compiles for each database (variables become escaped literals, never pasted text);
- the API: create, list, get, change, duplicate, delete, validate, templates, options, health, Who's covered,
  mine and "Test as a member", with their rights and another workspace's view;
- enforcement on every data path: chart previews and saved charts, dataset previews and columns, dashboards and
  their filter options, CSV downloads, public links, TV screens and a visitor's PDF, plus SQL Lab's raw-access
  guard; a rule that can't be applied lets nothing through.

The datasets read the uploaded "demo sales" file (648 rows: 12 days, 6 regions, 9 categories) through DuckDB.
The member gets rights through a custom role (`grant`), and the rules usually cover that role, so the admin
(not covered) shows what the data looks like without them.
"""

from __future__ import annotations

from typing import Any

import pytest
import sqlglot
from sqlalchemy import delete, select
from sqlglot import exp

from app.db import platform_session
from app.governance.policies import condition, enforce, service
from app.models import AuditEntry, DatasetColumn, Role
from tests import test_exports
from tests.conftest import Api, Org, data, error, grant, signed_in
from tests.test_charts import BAR, new_chart, preview, rows_dataset
from tests.test_dashboards import two_chart_board
from tests.test_datasets import create as create_dataset
from tests.test_datasets import sql_body
from tests.test_exports import PDF_BODY, Chromium, csv_rows, run
from tests.test_sharing import create as create_link
from tests.test_sharing import regions, token_of
from tests.test_sqllab import REGIONS, submit, upload_demo
from tests.test_sqllab import run as run_sql
from tests.test_tv import as_tv, paired

queue = test_exports.queue

COLUMNS = ["id", "sold_on", "region", "category", "revenue", "Owner Email", "région"]
COUNT = {"x": "region", "y": ["id"], "metricAggregations": {"id": "count"}}
POLICY_KEYS = {
    "id", "name", "description", "policy_type", "status", "dataset", "applies_to_everyone", "targets", "condition",
    "hidden_columns", "columns_used", "variables_used", "is_valid", "invalid_reason", "covers_members", "version",
    "created_by", "updated_by", "created_at", "updated_at",
}  # fmt: skip


# --- Helpers --------------------------------------------------------------------------------------------------------


def body(dataset_id: int, **extra: Any) -> dict[str, Any]:
    """A row rule on the dataset: "Europe only", active, covering nobody until targets are given."""
    payload: dict[str, Any] = {
        "name": "Europe only",
        "policy_type": "rls",
        "dataset_id": dataset_id,
        "status": "active",
        "applies_to_everyone": False,
        "targets": [],
        "condition": "region = 'Europe'",
    }
    payload.update(extra)
    return payload


def make(api: Api, dataset_id: int, **extra: Any) -> dict[str, Any]:
    response = api.post("/security-policies", json=body(dataset_id, **extra))
    assert response.status_code == 201, response.text
    return dict(data(response))


def role(role_id: int) -> list[dict[str, Any]]:
    return [{"type": "role", "id": role_id}]


def analyst(org: Org, *codes: str, role_name: str = "Analyst") -> tuple[Api, int]:
    """The member with a custom role to read datasets and build charts (plus `codes`), signed in afresh."""
    role_id = grant(org, org.member.id, "datasets.read", "charts.read", "charts.manage", *codes, role_name=role_name)
    return signed_in(org, "member"), role_id


def chart_regions(api: Api, dataset_id: int, config: dict[str, Any] | None = None) -> list[str]:
    response = preview(api, dataset_id, "bar", config or BAR)
    assert response.status_code == 200, response.text
    return sorted(r["region"] for r in data(response)["rows"])


def board(api: Api) -> tuple[int, int]:
    """The two-chart "Sales overview", published; returns it and the grouped dataset its region tile ("a") reads."""
    board_id, _, grouped, _ = two_chart_board(api)
    data(api.patch(f"/dashboards/{board_id}", json={"version": 2, "publish": True}))
    return board_id, grouped


def tile_regions(reply: dict[str, Any], key: str = "a") -> list[str]:
    return sorted(r["region"] for r in {t["key"]: t for t in reply["tiles"]}[key]["rows"])


# --- The grammar (4.8.2): accepted --------------------------------------------------------------------------------

ACCEPTED = [
    ("region = 'Europe'", ["region"], []),
    ("REGION = 'Europe'", ["region"], []),
    ("\"region\" = 'Europe'", ["region"], []),
    ('"Owner Email" = ${user.email}', ["Owner Email"], ["user.email"]),
    ('LOWER("owner email") = LOWER(${user.email})', ["Owner Email"], ["user.email"]),
    ("region IN (${user.roles})", ["region"], ["user.roles"]),
    ("region IN ('Europe', ${user.roles})", ["region"], ["user.roles"]),
    ("region NOT IN ('Europe', 'Africa')", ["region"], []),
    ("region LIKE 'Eu%'", ["region"], []),
    ("region NOT LIKE 'Eu%'", ["region"], []),
    ("region ILIKE 'eu%'", ["region"], []),
    ("revenue BETWEEN 10 AND 20", ["revenue"], []),
    ("revenue NOT BETWEEN 10 AND 20", ["revenue"], []),
    ("region IS NULL", ["region"], []),
    ("region IS NOT NULL", ["region"], []),
    ("NOT (region = 'Europe')", ["region"], []),
    ("region = 'Europe' AND (category = 'Phones' OR category = 'Audio')", ["region", "category"], []),
    ("TRUE", [], []),
    ("FALSE OR region = 'Europe'", ["region"], []),
    ("id = ${user.id}", ["id"], ["user.id"]),
    ("revenue > -5", ["revenue"], []),
    ("revenue >= 1000.5", ["revenue"], []),
    ("COALESCE(region, 'none') = 'Europe'", ["region"], []),
    ("TRIM(UPPER(region)) = 'EUROPE'", ["region"], []),
    ("region = '${user.email}'", ["region"], []),  # inside quotes it is text, not a variable
    ("id >= 1 AND id <= 10", ["id"], []),
    ("region <> 'Europe'", ["region"], []),
    ("region != 'Europe'", ["region"], []),
    ("${user.name} = region", ["region"], ["user.name"]),
    ("region = ${ user.email }", ["region"], ["user.email"]),
    ("region = 'Europe'\nOR region = 'Africa'", ["region"], []),
    ("sold_on >= '2026-01-05'", ["sold_on"], []),
    ("region = 'it''s'", ["region"], []),
    ("category IN ('Phones') OR region IS NULL AND id < 5", ["category", "region", "id"], []),
    ("région = 'x'", ["région"], []),
]


@pytest.mark.parametrize(("text", "columns", "variables"), ACCEPTED)
def test_the_grammar_accepts(text: str, columns: list[str], variables: list[str]) -> None:
    parsed = condition.parse(text, COLUMNS)
    assert (parsed.columns, parsed.variables) == (columns, variables)


# --- The grammar: refused, with the editor's messages ------------------------------------------------------------


def cant_read(message: str) -> str:
    return condition.CANT_READ.format(message=message)


REFUSED = [
    ("", "invalid_condition", condition.EMPTY),
    ("   ", "invalid_condition", condition.EMPTY),
    ("x" * 4001, "invalid_condition", condition.TOO_LONG),
    ("region = 'Europe'; DROP TABLE x", "invalid_condition",
     cant_read("a condition can't contain ';' (line 1, column 18)")),
    ("region = 'a' OR 1 = 1; --", "invalid_condition", cant_read("a condition can't contain ';' (line 1, column 22)")),
    ("region = 'Europe' -- note", "invalid_condition", cant_read("comments aren't allowed (line 1, column 19)")),
    ("region = 'Europe' /* c */", "invalid_condition", cant_read("comments aren't allowed (line 1, column 19)")),
    ("region = 'Europe", "invalid_condition", cant_read("a quote isn't closed (line 1, column 10)")),
    ('"region = 1', "invalid_condition", cant_read("a column name's quote isn't closed (line 1, column 1)")),
    ("region = ${user.email}'", "invalid_condition", cant_read("a quote isn't closed (line 1, column 23)")),
    ("region = ${user.email", "invalid_condition", cant_read("a variable isn't closed with } (line 1, column 10)")),
    ("region = ${user.mail}", "invalid_condition", cant_read(
        "${user.mail} isn't a variable (use ${user.email}, ${user.id}, ${user.name}, ${user.roles}) "
        "(line 1, column 10)")),
    ("region = ${user.roles}", "invalid_condition", condition.ROLES_IN_ONLY),
    ("${user.roles} = 'x'", "invalid_condition", condition.ROLES_IN_ONLY),
    ("region = 'Europe' AND", "invalid_condition", cant_read("something is missing here (line 1, column 21)")),
    ("(region = 'Europe'", "invalid_condition", cant_read("a bracket isn't closed (line 1, column 18)")),
    ("regoin = 'Europe'", "unknown_column", 'There\'s no column "regoin" in this dataset.'),
    ("nothing_like_it = 1", "unknown_column", 'There\'s no column "nothing_like_it" in this dataset.'),
    ('"$1" = 1', "unknown_column", 'There\'s no column "$1" in this dataset.'),
    ("region IN (SELECT region FROM t)", "invalid_condition", condition.ONLY_ALLOWED),
    ("EXISTS (SELECT 1)", "invalid_condition", condition.ONLY_ALLOWED),
    ("SUBSTR(region, 1, 2) = 'Eu'", "invalid_condition", condition.ONLY_ALLOWED),
    ("CAST(id AS TEXT) = '1'", "invalid_condition", condition.ONLY_ALLOWED),
    ("id + 1 = 2", "invalid_condition", condition.ONLY_ALLOWED),
    ("id = -region", "invalid_condition", condition.ONLY_ALLOWED),
    ("orders.region = 'Europe'", "invalid_condition", condition.ONLY_ALLOWED),
    ("region", "invalid_condition", condition.ONLY_ALLOWED),
    ("*", "invalid_condition", condition.ONLY_ALLOWED),
    ("region IS 'x'", "invalid_condition", condition.ONLY_ALLOWED),
    ("TRIM(BOTH 'x' FROM region) = 'Europe'", "invalid_condition", condition.ONLY_ALLOWED),
    ("region LIKE 'a' ESCAPE '!'", "invalid_condition", condition.ONLY_ALLOWED),
    ("SELECT 1", "invalid_condition", condition.ONLY_ALLOWED),
    ("region = (SELECT 1)", "invalid_condition", condition.ONLY_ALLOWED),
    ("region = 'Europe' UNION SELECT 1", "invalid_condition", condition.ONLY_ALLOWED),
    ("1 = 1 OR pg_sleep(10) IS NULL", "invalid_condition", condition.ONLY_ALLOWED),
    ("region = $1", "invalid_condition", condition.ONLY_ALLOWED),
    ("region = ?", "invalid_condition", condition.ONLY_ALLOWED),
    ("region = :name", "invalid_condition", condition.ONLY_ALLOWED),
    ("region = @name", "invalid_condition", condition.ONLY_ALLOWED),
]  # fmt: skip


@pytest.mark.parametrize(("text", "code", "message"), REFUSED)
def test_the_grammar_refuses(text: str, code: str, message: str) -> None:
    with pytest.raises(condition.ConditionError) as caught:
        condition.parse(text, COLUMNS)
    assert (caught.value.code, caught.value.message) == (code, message)


def test_an_unknown_column_suggests_the_closest_name_and_where_it_is() -> None:
    with pytest.raises(condition.ConditionError) as caught:
        condition.parse("region = 'Europe' AND\n  catgory = 'Phones'", COLUMNS)
    assert caught.value.details == {"name": "catgory", "suggestion": "category", "position": {"line": 2, "col": 3}}
    assert condition.suggest("REVENEU", COLUMNS) == "revenue"
    assert condition.suggest("totally_else", COLUMNS) is None
    assert condition.resolve("OWNER EMAIL", COLUMNS) == "Owner Email" and condition.resolve("nope", COLUMNS) is None


# --- Compiling (4.8.3) ---------------------------------------------------------------------------------------------

VALUES = {"user.email": "o'brien@x.example", "user.id": 7, "user.name": "Ana", "user.roles": ["Europe", "Sales"]}


@pytest.mark.parametrize(
    ("dialect", "expected"),
    [
        ("postgres", "(\"region\" = 'o''brien@x.example' AND \"id\" = 7)"),
        ("duckdb", "(\"region\" = 'o''brien@x.example' AND \"id\" = 7)"),
        ("mysql", "(`region` = 'o''brien@x.example' AND `id` = 7)"),
        ("tsql", "([region] = 'o''brien@x.example' AND [id] = 7)"),
        ("snowflake", '("region" = \'o\\\'brien@x.example\' AND "id" = 7)'),
        ("bigquery", "(`region` = 'o\\'brien@x.example' AND `id` = 7)"),
        ("oracle", "(\"region\" = 'o''brien@x.example' AND \"id\" = 7)"),
    ],
)
def test_variables_compile_to_literals_for_each_database(dialect: str, expected: str) -> None:
    parsed = condition.parse("REGION = ${user.email} AND id = ${user.id}", COLUMNS)
    assert condition.compile_sql(parsed, VALUES, dialect) == expected


@pytest.mark.parametrize(
    "dialect", ["postgres", "duckdb", "mysql", "tsql", "snowflake", "bigquery", "oracle", "redshift", "clickhouse"]
)
def test_a_variable_value_can_never_become_sql(dialect: str) -> None:
    """Whatever a member's name or email holds, it comes back from the database's own parser as one string."""
    parsed = condition.parse("region = ${user.name}", COLUMNS)
    for nasty in ("x' OR '1'='1", "a\\' OR 1=1 --", "back\\slash", "new\nline", 'quote"double', "$$tag$$", "é 中"):
        compiled = condition.compile_sql(parsed, {"user.name": nasty}, dialect)
        assert compiled is not None
        tree = sqlglot.parse_one(compiled, read=dialect)
        compared = tree.this if isinstance(tree, exp.Paren) else tree
        assert isinstance(compared, exp.EQ), compiled
        assert isinstance(compared.expression, exp.Literal) and compared.expression.this == nasty, compiled


def test_roles_ilike_true_and_missing_values() -> None:
    roles = condition.parse("region IN ('Africa', ${user.roles})", COLUMNS)
    assert condition.compile_sql(roles, VALUES, "postgres") == "(\"region\" IN ('Africa', 'Europe', 'Sales'))"
    # A variable with no value lets nothing through (None: the caller blocks every row).
    assert condition.compile_sql(roles, {**VALUES, "user.roles": []}, "postgres") is None
    email = condition.parse("region = ${user.email}", COLUMNS)
    assert condition.compile_sql(email, {**VALUES, "user.email": "  "}, "postgres") is None
    assert condition.compile_sql(email, {}, "postgres") is None
    # ILIKE is written the same way everywhere (SQL Server has none).
    ilike = condition.parse("region NOT ILIKE 'eu%'", COLUMNS)
    assert condition.compile_sql(ilike, {}, "tsql") == "(LOWER([region]) NOT LIKE LOWER('eu%'))"
    assert condition.compile_sql(condition.parse("TRUE", COLUMNS), {}, "tsql") == "((1 = 1))"
    # Text in quotes stays text.
    quoted = condition.parse("region = '${user.email}'", COLUMNS)
    assert condition.compile_sql(quoted, VALUES, "postgres") == "(\"region\" = '${user.email}')"


def test_a_calculated_column_is_written_out_as_its_formula() -> None:
    parsed = condition.parse("revenue_k > 1.5", [*COLUMNS, "revenue_k"])
    compiled = condition.compile_sql(parsed, {}, "duckdb", {"revenue_k": '"revenue" / 1000'})
    assert compiled == '(("revenue" / 1000) > 1.5)'


def test_a_broken_rule_compiles_to_no_rows() -> None:
    columns = [DatasetColumn(column_name=n, is_calculated=False) for n in ("region", "revenue")]
    rule = enforce.Rule(1, "Gone", 1, "rls", "category = 'Phones'", (), True, frozenset(), frozenset())
    shield = enforce.shield_for(columns, [rule])
    assert shield.blocked is True
    assert enforce.where_sql(shield, enforce.link_who(1), "duckdb", {}) == enforce.BLOCKED
    hide = enforce.Rule(2, "Hide", 1, "cls", None, ("salary",), True, frozenset(), frozenset())
    assert enforce.shield_for(columns, [hide]).blocked is True  # a column rule that can't be checked blocks too


# --- Create, list, get, change, duplicate, delete (6.6) -----------------------------------------------------------


def test_create_list_get_change_duplicate_and_delete(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = rows_dataset(api)
    response = api.post("/security-policies", json=body(dataset_id, description="  Europe team  "))
    assert response.status_code == 201, response.text
    created = data(response)
    assert set(created) == POLICY_KEYS
    assert created["dataset"] == {"id": dataset_id, "name": "Demo rows"}
    assert (created["description"], created["condition"], created["hidden_columns"]) == (
        "Europe team", "region = 'Europe'", None
    )  # fmt: skip
    assert (created["columns_used"], created["variables_used"]) == (["region"], [])
    assert (created["is_valid"], created["version"], created["covers_members"]) == (True, 1, 0)
    assert created["created_by"] == org_a.admin.id
    # Active but covering nobody: saved, with a warning.
    assert response.json()["meta"]["warnings"] == [service.COVERS_NOBODY]

    policy_id = created["id"]
    changed = api.patch(f"/security-policies/{policy_id}", json={"targets": [{"type": "user", "id": org_a.member.id}]})
    assert changed.status_code == 200, changed.text
    assert changed.json()["meta"]["warnings"] == []
    got = data(api.get(f"/security-policies/{policy_id}"))
    assert got["targets"] == [{"type": "user", "id": org_a.member.id, "name": "Member Bluebird"}]
    assert (got["version"], got["covers_members"], got["description"]) == (2, 1, "Europe team")
    # A blank description clears it; leaving it out keeps it.
    assert data(api.patch(f"/security-policies/{policy_id}", json={"description": None}))["description"] is None

    listed = data(api.get("/security-policies"))
    assert [p["id"] for p in listed] == [policy_id]
    assert data(api.get("/security-policies?policy_type=cls")) == []
    assert len(data(api.get(f"/security-policies?dataset_id={dataset_id}&status=active"))) == 1
    assert data(api.get("/security-policies?status=draft")) == []
    assert api.get("/security-policies?status=on").status_code == 400

    first = api.post(f"/security-policies/{policy_id}/duplicate", json={})
    assert first.status_code == 201, first.text
    second = data(api.post(f"/security-policies/{policy_id}/duplicate", json={}))
    assert (data(first)["name"], data(first)["status"]) == ("Europe only (copy)", "draft")
    assert second["name"] == "Europe only (copy 2)" and second["targets"] == got["targets"]
    named = data(api.post(f"/security-policies/{policy_id}/duplicate", json={"name": "Africa only"}))
    assert named["name"] == "Africa only"

    gone = api.delete(f"/security-policies/{policy_id}")
    assert data(gone) == {"id": policy_id, "deleted": True}
    assert api.get(f"/security-policies/{policy_id}").status_code == 404
    assert api.delete(f"/security-policies/{policy_id}").status_code == 404


def test_saving_checks_every_field(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = rows_dataset(api)

    def refused(payload: dict[str, Any], status: int = 400) -> dict[str, Any]:
        response = api.post("/security-policies", json=payload)
        assert response.status_code == status, response.text
        return error(response)

    assert refused({})["details"]["fields"] == {"name": service.NAME_REQUIRED, "dataset_id": service.PICK_DATASET}
    assert refused(body(dataset_id, name="x" * 121))["details"]["fields"] == {"name": service.NAME_TOO_LONG}
    assert refused(body(dataset_id, description="x" * 501))["details"]["fields"] == {
        "description": service.DESCRIPTION_TOO_LONG
    }
    assert refused(body(dataset_id, policy_type="row"))["details"]["fields"] == {"policy_type": service.TYPE_REQUIRED}
    assert refused(body(dataset_id, status="on"))["details"]["fields"] == {"status": service.STATUS_REQUIRED}
    assert refused(body(999_999))["details"]["fields"] == {"dataset_id": service.PICK_DATASET}
    assert refused(body(dataset_id, condition=""))["details"]["fields"] == {"condition": condition.EMPTY}
    hidden = refused(body(dataset_id, policy_type="cls", condition=None, hidden_columns=[]))
    assert hidden["details"]["fields"] == {"hidden_columns": service.COLUMNS_REQUIRED}
    targets = refused(body(dataset_id, targets=[{"type": "role", "id": 999_999}]))
    assert targets["details"]["fields"] == {"targets": service.TARGETS_UNKNOWN}
    assert refused(body(dataset_id, targets=[{"type": "team", "id": 1}]))["details"]["fields"] == {
        "targets": service.TARGETS_UNKNOWN
    }

    bad = refused(body(dataset_id, condition="region = 'Europe' AND"))
    assert (bad["code"], bad["message"]) == (
        "invalid_condition",
        cant_read("something is missing here (line 1, column 21)"),
    )
    unknown = refused(body(dataset_id, condition="regoin = 'Europe'"))
    assert unknown["code"] == "unknown_column" and unknown["details"]["suggestion"] == "region"
    no_column = refused(body(dataset_id, policy_type="cls", condition=None, hidden_columns=["revenu"]))
    assert no_column["code"] == "unknown_column" and no_column["details"]["suggestion"] == "revenue"

    make(api, dataset_id)
    taken = refused(body(dataset_id, name="EUROPE ONLY"), status=409)
    assert (taken["code"], taken["message"]) == ("policy_name_taken", service.NAME_TAKEN)
    # The same name on another dataset is fine.
    connection_id = data(api.get(f"/datasets/{dataset_id}"))["database_id"]
    other = int(create_dataset(api, sql_body(connection_id))["id"])
    make(api, other)


def test_validate_templates_and_options(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = rows_dataset(api)
    good = data(api.post("/security-policies/validate", json={"dataset_id": dataset_id,
                                                              "condition": "REGION IN (${user.roles})"}))  # fmt: skip
    assert good == {"valid": True, "error": None, "columns_used": ["region"], "variables_used": ["user.roles"]}
    bad = data(api.post("/security-policies/validate", json={"dataset_id": dataset_id, "condition": "regoin = 1"}))
    assert bad["valid"] is False and bad["columns_used"] == []
    assert bad["error"] == {
        "code": "unknown_column",
        "message": 'There\'s no column "regoin" in this dataset.',
        "suggestion": "region",
        "position": {"line": 1, "col": 1},
    }
    missing = api.post("/security-policies/validate", json={"condition": "region = 'x'"})
    assert missing.status_code == 400 and error(missing)["details"]["fields"] == {"dataset_id": service.PICK_DATASET}

    templates = data(api.get(f"/security-policies/templates?dataset_id={dataset_id}"))
    assert {"label": "Members see the region named like their role", "condition": "region IN (${user.roles})"} in (
        templates
    )
    assert all(condition.parse(t["condition"], ["region", "category"]) for t in templates)
    assert api.get("/security-policies/templates?dataset_id=999999").status_code == 404

    options = data(api.get("/security-policies/options"))
    assert options["datasets"] == [{"id": dataset_id, "name": "Demo rows"}]
    assert [(r["name"], r["is_system"], r["members"]) for r in options["roles"]] == [
        ("admin", True, 1), ("member", True, 1)
    ]  # fmt: skip
    assert {m["email"] for m in options["members"]} == {org_a.admin.email, org_a.member.email}


# --- Rights and workspaces (5.8) ---------------------------------------------------------------------------------


def test_rights_and_other_workspaces(org_a: Org, org_b: Org) -> None:
    api = signed_in(org_a)
    dataset_id = rows_dataset(api)
    policy_id = make(api, dataset_id)["id"]

    # A member with no rights sees no policies, but may ask which rules cover them.
    member = signed_in(org_a, "member")
    for path in ("/security-policies", "/security-policies/health", f"/security-policies/{policy_id}",
                 "/security-policies/options", f"/security-policies/report?dataset_id={dataset_id}"):  # fmt: skip
        assert member.get(path).status_code == 403, path
    assert member.post("/security-policies", json=body(dataset_id, name="Mine")).status_code == 403
    assert data(member.get("/security-policies/mine")) == []

    # Reading only: the list, but no changes.
    grant(org_a, org_a.member.id, "security_policies.read", role_name="Auditor")
    reader = signed_in(org_a, "member")
    assert [p["id"] for p in data(reader.get("/security-policies"))] == [policy_id]
    assert reader.patch(f"/security-policies/{policy_id}", json={"name": "x"}).status_code == 403
    assert reader.post("/security-policies/validate", json={"dataset_id": dataset_id}).status_code == 403
    assert reader.post("/security-policies/preview", json={"user_id": org_a.member.id}).status_code == 403
    assert reader.delete(f"/security-policies/{policy_id}").status_code == 403

    # Managing: changes too.
    grant(org_a, org_a.member.id, "security_policies.manage", role_name="Security admin")
    manager = signed_in(org_a, "member")
    assert data(manager.patch(f"/security-policies/{policy_id}", json={"name": "Europe rows"}))["name"] == "Europe rows"

    # Another workspace finds nothing, and can't point at this one's datasets or people.
    other = signed_in(org_b)
    assert data(other.get("/security-policies")) == []
    assert other.get(f"/security-policies/{policy_id}").status_code == 404
    assert other.patch(f"/security-policies/{policy_id}", json={"name": "x"}).status_code == 404
    assert other.delete(f"/security-policies/{policy_id}").status_code == 404
    refused = other.post("/security-policies", json=body(dataset_id))
    assert error(refused)["details"]["fields"] == {"dataset_id": service.PICK_DATASET}
    other_dataset = rows_dataset(other)
    people = other.post(
        "/security-policies", json=body(other_dataset, targets=[{"type": "user", "id": org_a.member.id}])
    )
    assert error(people)["details"]["fields"] == {"targets": service.TARGETS_UNKNOWN}
    assert other.get(f"/security-policies/report?dataset_id={dataset_id}").status_code == 404
    assert data(api.get(f"/security-policies/{policy_id}"))["name"] == "Europe rows"


# --- Enforcement: charts, datasets and the columns API (4.8.6) ---------------------------------------------------


def test_row_rules_filter_chart_previews_and_saved_charts(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = rows_dataset(api)
    member, role_id = analyst(org_a)
    assert chart_regions(member, dataset_id) == sorted(REGIONS)

    # A draft is not enforced.
    draft = make(api, dataset_id, status="draft", targets=role(role_id))
    assert chart_regions(member, dataset_id) == sorted(REGIONS)
    data(api.patch(f"/security-policies/{draft['id']}", json={"status": "active"}))
    assert chart_regions(member, dataset_id) == ["Europe"]
    sql = data(preview(member, dataset_id, "bar", BAR))["summary"]["generated_sql"]
    assert enforce.SECURED in sql and "'Europe'" in sql
    # The admin isn't covered and sees every region; a saved chart follows the same rule.
    assert chart_regions(api, dataset_id) == sorted(REGIONS)
    chart = new_chart(api, dataset_id)
    reply = data(member.post(f"/charts/{chart['id']}/data", json={"force_refresh": True}))
    assert [r["region"] for r in reply["rows"]] == ["Europe"]
    assert len(data(api.post(f"/charts/{chart['id']}/data", json={"force_refresh": True}))["rows"]) == 6

    # Two rules AND together; "everyone" counts the admin too.
    everyone = make(api, dataset_id, name="Phones or Asia", condition="category = 'Phones' OR region = 'Asia Pacific'",
                    applies_to_everyone=True)  # fmt: skip
    phones = data(preview(member, dataset_id, "bar", COUNT))["rows"]
    assert [(r["region"], r["id"]) for r in phones] == [("Europe", 12)]  # 12 days of Phones in Europe
    assert {r["region"] for r in data(preview(api, dataset_id, "bar", COUNT))["rows"]} == set(REGIONS)
    # "Mine": which rules cover me, never their text.
    assert data(api.get("/security-policies/mine")) == [
        {"id": everyone["id"], "dataset_id": dataset_id, "policy_type": "rls"}
    ]
    assert sorted(p["id"] for p in data(member.get("/security-policies/mine"))) == [draft["id"], everyone["id"]]

    # Deleting the rules gives the rows back.
    for policy in data(api.get("/security-policies")):
        api.delete(f"/security-policies/{policy['id']}")
    assert chart_regions(member, dataset_id) == sorted(REGIONS)


def test_variables_follow_the_person(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = rows_dataset(api)
    member, role_id = analyst(org_a, role_name="Europe")
    # Each person sees the regions named like their roles: the member holds "Europe", the admin "admin".
    make(api, dataset_id, name="By role", condition="region IN (${user.roles})", applies_to_everyone=True)
    assert chart_regions(member, dataset_id) == ["Europe"]
    assert chart_regions(api, dataset_id) == []
    # A value with quotes in it is a value, not SQL.
    with platform_session() as db:
        found = db.get(Role, role_id)
        assert found is not None
        found.name = "Europe' OR '1'='1"
        db.commit()
    assert chart_regions(signed_in(org_a, "member"), dataset_id) == []


def test_a_rule_that_cant_be_applied_lets_nothing_through(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = rows_dataset(api)
    member, role_id = analyst(org_a)
    rule = make(api, dataset_id, name="Phones", condition="category = 'Phones'", targets=role(role_id))
    assert chart_regions(member, dataset_id) == sorted(REGIONS)

    # The column leaves the dataset (a source change); the rule can't be applied any more.
    with platform_session() as db:
        db.execute(
            delete(DatasetColumn).where(DatasetColumn.dataset_id == dataset_id, DatasetColumn.column_name == "category")
        )
        db.commit()
    reply = data(preview(member, dataset_id, "bar", BAR))
    assert reply["rows"] == [] and enforce.BLOCKED in reply["summary"]["generated_sql"]
    assert chart_regions(api, dataset_id) == sorted(REGIONS)  # not covered

    got = data(api.get(f"/security-policies/{rule['id']}"))
    assert (got["is_valid"], got["invalid_reason"]) == (False, 'column "category" isn\'t in the dataset')
    health = data(api.get("/security-policies/health"))
    assert health["rules_broken"] == [
        {"id": rule["id"], "name": "Phones", "dataset_id": dataset_id, "dataset_name": "Demo rows",
         "reason": 'column "category" isn\'t in the dataset'}
    ]  # fmt: skip
    assert health["rules_valid"] == 0 and health["datasets_protected"] == 0
    report = api.get(f"/security-policies/report?dataset_id={dataset_id}")
    assert [(r["user"]["id"], r["sees_nothing"]) for r in data(report)] == [(org_a.member.id, True)]


def test_hidden_columns_leave_every_path(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = rows_dataset(api)
    calc = api.post(f"/datasets/{dataset_id}/columns", json={"label": "Revenue k", "expression": "[revenue] / 1000"})
    assert calc.status_code == 201, calc.text
    calc_name = data(calc)["column_name"]
    member, role_id = analyst(org_a, "charts.export.raw", "charts.export.data")
    chart = new_chart(api, dataset_id, name="Days per region", config=COUNT)

    rule = make(api, dataset_id, name="No revenue", policy_type="cls", condition=None, hidden_columns=["REVENUE"],
                targets=role(role_id))  # fmt: skip
    assert (rule["hidden_columns"], rule["condition"], rule["columns_used"]) == (["revenue"], None, [])

    # The columns API leaves them out (the calculated column built on revenue too) ...
    names = {c["column_name"] for c in data(member.get(f"/datasets/{dataset_id}/columns"))}
    assert names == {"id", "sold_on", "region", "category"}
    # ... and tells those who may read the rules which rule hides what.
    admin_columns = {c["column_name"]: c for c in data(api.get(f"/datasets/{dataset_id}/columns"))}
    assert admin_columns["revenue"]["protected_by"] == [{"id": rule["id"], "name": "No revenue"}]
    assert admin_columns["region"]["protected_by"] == [] and calc_name in admin_columns

    # A query naming a hidden column is refused, however it's spelled; only admins learn which column.
    for config in (BAR, {**COUNT, "filters": [{"column": "revenue", "op": ">", "value": 1}]},
                   {"x": calc_name, "y": ["id"], "metricAggregations": {"id": "count"}}):  # fmt: skip
        refused = preview(member, dataset_id, "bar", config)
        assert refused.status_code == 403, refused.text
        assert (error(refused)["code"], error(refused)["message"]) == ("column_hidden", enforce.COLUMN_HIDDEN)
        assert "columns" not in (error(refused).get("details") or {})
    assert len(data(preview(member, dataset_id, "bar", COUNT))["rows"]) == 6

    # Previews and downloads simply don't have the column.
    shown = data(member.get(f"/datasets/{dataset_id}/preview?limit=5"))
    assert [c["name"] for c in shown["columns"]] == ["id", "sold_on", "region", "category"]
    download = member.post(f"/charts/{chart['id']}/exports/csv", json={"kind": "rows"})
    assert download.status_code == 200, download.text
    assert csv_rows(download.content)[0] == ["id", "sold_on", "region", "category"]
    everything = api.post(f"/charts/{chart['id']}/exports/csv", json={"kind": "rows"})
    assert "revenue" in csv_rows(everything.content)[0]

    # Covering the admin: the same refusal, with the column named.
    data(api.patch(f"/security-policies/{rule['id']}", json={"applies_to_everyone": True}))
    refused = preview(api, dataset_id, "bar", BAR)
    assert refused.status_code == 403 and error(refused)["details"]["columns"] == ["revenue"]


def test_row_rules_on_a_calculated_column(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = rows_dataset(api)
    calc = data(
        api.post(f"/datasets/{dataset_id}/columns", json={"label": "Revenue k", "expression": "[revenue] / 1000"})
    )
    member, role_id = analyst(org_a)
    make(api, dataset_id, name="Big days", condition=f"{calc['column_name']} >= 1.5", targets=role(role_id))
    shown = data(member.get(f"/datasets/{dataset_id}/preview?limit=1000"))
    revenue = [c["name"] for c in shown["columns"]].index("revenue")
    assert shown["rows"] and all(row[revenue] >= 1500 for row in shown["rows"])
    assert len(shown["rows"]) < 648


# --- Dashboards, public links, embeds, TV and PDFs ---------------------------------------------------------------


def test_dashboards_and_their_filter_options(org_a: Org) -> None:
    api = signed_in(org_a)
    board_id, grouped = board(api)
    member, role_id = analyst(org_a, "dashboards.read")
    make(api, grouped, targets=role(role_id))

    assert tile_regions(data(member.post(f"/dashboards/{board_id}/data", json={}))) == ["Europe"]
    assert tile_regions(data(api.post(f"/dashboards/{board_id}/data", json={}))) == sorted(REGIONS)
    options = data(member.post(f"/dashboards/{board_id}/filters/region/options", json={}))
    assert [o["value"] for o in options["options"]] == ["Europe"]
    assert data(api.post(f"/dashboards/{board_id}/filters/region/options", json={}))["total"] == 6


def test_public_links_tvs_and_pdfs_use_the_link_role(
    org_a: Org, root: Api, queue: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = signed_in(org_a)
    board_id, dataset_id = board(api)
    viewers = grant(org_a, org_a.member.id, "dashboards.read", role_name="Link viewers")
    link = create_link(api, board_id, role_id=viewers, allow_download=True)
    token = token_of(link)
    visitor = Api("localhost")
    assert regions(visitor, token) == sorted(REGIONS)

    rule = make(api, dataset_id, targets=role(viewers))
    # The link runs as its role, not as the dashboard's creator (who isn't covered).
    assert regions(visitor, token) == ["Europe"]
    assert tile_regions(data(api.post(f"/dashboards/{board_id}/data", json={}))) == sorted(REGIONS)
    options = data(visitor.post(f"/public/dashboards/{token}/filters/region/options", json={}))
    assert [o["value"] for o in options["options"]] == ["Europe"]
    # The share dialog shows the role's row rules.
    share = data(api.get(f"/dashboards/{board_id}/share-options"))
    shown = {r["name"]: r["row_rules"] for r in share["roles"]}
    assert shown["Link viewers"] == [{"id": rule["id"], "name": "Europe only", "dataset_id": dataset_id,
                                      "dataset_name": "Revenue by region and category",
                                      "condition": "region = 'Europe'"}]  # fmt: skip
    assert shown["admin"] == []

    # A TV seeing as the same role.
    _, tv_token = paired(api, root, [board_id], role_id=viewers)
    played = root.post(f"/public/tv/dashboards/{board_id}/data", json={}, headers=as_tv(tv_token))
    assert tile_regions(data(played)) == ["Europe"]

    # A visitor's PDF prints what the link shows.
    started = visitor.post(f"/public/dashboards/{token}/exports/pdf", json=PDF_BODY)
    assert started.status_code == 202, started.text
    chromium = Chromium()
    run(data(started)["job_id"], monkeypatch, chromium)
    [printed] = chromium.printed
    assert sorted(r["region"] for r in printed.tiles["a"]["rows"]) == ["Europe"]

    # A rule that needs a person's email lets a link see nothing.
    data(api.patch(f"/security-policies/{rule['id']}", json={"condition": "LOWER(region) = LOWER(${user.email})"}))
    assert regions(visitor, token) == []


# --- SQL Lab's raw-access guard (4.8.7) ---------------------------------------------------------------------------


def test_people_a_rule_covers_cant_query_the_connection_directly(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    dataset_id = int(create_dataset(api, sql_body(connection_id, name="Demo rows",
                                                  sql_text="SELECT * FROM demo_sales"))["id"])  # fmt: skip
    member, role_id = analyst(org_a, "sqllab.execute", "datasets.manage")
    # `run` waits for each accepted query, so no job is still writing when the test's tables are emptied.
    assert run_sql(member, connection_id, "SELECT 1")["status"] == "succeeded"

    make(api, dataset_id, status="draft", targets=role(role_id))
    assert run_sql(member, connection_id, "SELECT 1")["status"] == "succeeded"  # a draft doesn't count
    make(api, dataset_id, name="Active", targets=role(role_id))
    refused = submit(member, connection_id, "SELECT * FROM demo_sales")
    assert refused.status_code == 403 and error(refused)["code"] == "security_policy_applies"
    # Nor can they make a new dataset from the same connection to get round the rule.
    copy = member.post("/datasets", json=sql_body(connection_id, name="Copy", sql_text="SELECT * FROM demo_sales"))
    assert copy.status_code == 403 and error(copy)["code"] == "security_policy_applies"
    # The admin isn't covered (and may bypass anyway); the bypass right lets the member through.
    assert run_sql(api, connection_id, "SELECT 1")["status"] == "succeeded"
    grant(org_a, org_a.member.id, "security_policies.bypass", role_name="Bypass")
    assert run_sql(signed_in(org_a, "member"), connection_id, "SELECT 1")["status"] == "succeeded"


# --- Health, Who's covered, dependencies and "Test as a member" (4.9, 3.13, 4.8.9) --------------------------------


def test_security_health(org_a: Org) -> None:
    api = signed_in(org_a)
    empty = data(api.get("/security-policies/health"))
    assert (empty["datasets_total"], empty["coverage_percent"], empty["rules_total"]) == (0, 0, 0)

    connection_id = upload_demo(api)
    rows = int(
        create_dataset(api, sql_body(connection_id, name="Demo rows", sql_text="SELECT * FROM demo_sales"))["id"]
    )
    grouped = int(create_dataset(api, sql_body(connection_id))["id"])
    columns = {c["column_name"]: c for c in data(api.get(f"/datasets/{grouped}/columns"))}
    marked = api.patch(f"/datasets/{grouped}/columns/{columns['region']['id']}", json={"is_pii": True})
    assert marked.status_code == 200, marked.text

    make(api, rows, applies_to_everyone=True)
    make(api, rows, name="Draft", status="draft")
    health = data(api.get("/security-policies/health"))
    assert {k: health[k] for k in ("datasets_total", "datasets_protected", "coverage_percent", "rules_total",
                                   "rules_active", "rules_valid", "rules_row", "rules_column", "rules_draft")} == {
        "datasets_total": 2, "datasets_protected": 1, "coverage_percent": 50, "rules_total": 2, "rules_active": 1,
        "rules_valid": 1, "rules_row": 1, "rules_column": 0, "rules_draft": 1,
    }  # fmt: skip
    assert health["rules_broken"] == []
    assert health["unprotected_sensitive_datasets"] == [
        {"id": grouped, "name": "Revenue by region and category", "columns": ["region"]}
    ]
    # Both datasets read demo_sales: the unprotected one is a way round the rule.
    assert health["unprotected_siblings"] == [
        {"dataset_id": grouped, "dataset_name": "Revenue by region and category", "sibling_of_id": rows,
         "sibling_of_name": "Demo rows"}
    ]  # fmt: skip

    # The dataset's dependencies count the rule, and the dataset can't be deleted while it has one.
    deps = data(api.get(f"/datasets/{rows}/dependencies"))
    assert deps["security_policies"]["count"] == 2 and deps["can_delete"] is False
    assert api.delete(f"/datasets/{rows}").status_code == 409


def test_whos_covered(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = rows_dataset(api)
    _, role_id = analyst(org_a)
    row_rule = make(api, dataset_id, targets=role(role_id))
    hide = make(api, dataset_id, name="No revenue", policy_type="cls", condition=None, hidden_columns=["revenue"],
                applies_to_everyone=True)  # fmt: skip
    make(api, dataset_id, name="Draft", status="draft", applies_to_everyone=True)

    response = api.get(f"/security-policies/report?dataset_id={dataset_id}")
    assert response.json()["meta"] == {"total": 2, "page": 1, "page_size": 50, "members": 2}
    by_email = {r["user"]["email"]: r for r in data(response)}
    member = by_email[org_a.member.email]
    assert member["user"] == {"id": org_a.member.id, "name": "Member Bluebird", "email": org_a.member.email}
    assert sorted(member["roles"]) == ["Analyst", "member"]
    assert member["row_policies"] == [{"id": row_rule["id"], "name": "Europe only"}]
    assert member["column_policies"] == [{"id": hide["id"], "name": "No revenue"}]
    assert (member["hidden_columns"], member["sees_nothing"]) == (["revenue"], False)
    admin = by_email[org_a.admin.email]
    assert (admin["row_policies"], admin["hidden_columns"]) == ([], ["revenue"])

    paged = api.get(f"/security-policies/report?dataset_id={dataset_id}&page=2&page_size=1")
    assert len(data(paged)) == 1 and paged.json()["meta"]["total"] == 2
    assert api.get("/security-policies/report?dataset_id=999999").status_code == 404


def test_test_as_a_member(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = rows_dataset(api)
    _, role_id = analyst(org_a)
    saved = make(api, dataset_id, targets=role(role_id))

    # The saved rule as it stands.
    reply = data(api.post("/security-policies/preview", json={"user_id": org_a.member.id, "policy_id": saved["id"]}))
    assert (reply["visible_rows"], reply["total_rows"], reply["row_count"]) == (108, 648, 50)
    assert reply["applied_policies"] == [{"id": saved["id"], "name": "Europe only"}]
    region = [c["name"] for c in reply["columns"]].index("region")
    assert {row[region] for row in reply["rows"]} == {"Europe"}
    assert reply["user"]["email"] == org_a.member.email and reply["sees_nothing"] is False

    # Unsaved changes in the dialog replace the saved version; the admin isn't covered by it.
    unsaved = {"user_id": org_a.member.id, "policy_id": saved["id"], "limit": 5,
               "policy": {"condition": "region IN ('Europe', 'Africa')"}}  # fmt: skip
    changed = data(api.post("/security-policies/preview", json=unsaved))
    assert (changed["visible_rows"], changed["row_count"]) == (216, 5)
    admin = data(api.post("/security-policies/preview", json={**unsaved, "user_id": org_a.admin.id}))
    assert (admin["visible_rows"], admin["applied_policies"]) == (648, [])

    # A new column rule, before it is saved.
    new_rule = {
        "policy_type": "cls",
        "dataset_id": dataset_id,
        "hidden_columns": ["revenue"],
        "applies_to_everyone": True,
    }
    hide = {"user_id": org_a.member.id, "policy": new_rule}
    hidden = data(api.post("/security-policies/preview", json=hide))
    assert "revenue" not in [c["name"] for c in hidden["columns"]] and hidden["hidden_columns"] == ["revenue"]
    assert hidden["visible_rows"] == 108  # the saved row rule still applies

    # Someone who isn't a member, and a rule that can't be read.
    nobody = api.post("/security-policies/preview", json={"user_id": 999_999, "policy_id": saved["id"]})
    assert error(nobody)["details"]["fields"] == {"user_id": service.PICK_MEMBER}
    broken = api.post("/security-policies/preview", json={**unsaved, "policy": {"condition": "regoin = 1"}})
    assert broken.status_code == 400 and error(broken)["code"] == "unknown_column"

    # Each preview is audited.
    with platform_session() as db:
        db.info["organization_id"] = org_a.id
        entries = list(db.scalars(select(AuditEntry).where(AuditEntry.action == "preview").order_by(AuditEntry.id)))
    assert len(entries) == 4
    assert entries[0].entity_type == "security_policy" and entries[0].after is not None
    assert entries[0].after["as_user_id"] == org_a.member.id
