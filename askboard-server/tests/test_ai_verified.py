"""Verified answers (plan 08 sections 3.20, 3.21, 4.14, 5.13 and 6.11): the list and its counts, adding and
editing (new SQL clears "Verified"), verify and withdraw, "Run SQL", dataset answers rewritten onto the
dataset's governed rows, connection answers only where Raw SQL access allows, the AI's answers starting
unverified, `run_verified_answer` (contract 1), rights and other workspaces."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import raw_sql, verified
from app.ai.codes import signer_for
from app.ai.tools import registry
from app.ai.tools.base import Caller, ToolContext, ToolError
from app.ai.tools.runner import build_auth, org_session
from app.config import get_settings
from app.db import platform_session
from app.models import QueryHistory
from app.services import workspace as ws
from tests.conftest import Api, Org, data, error, grant, signed_in
from tests.test_charts import rows_dataset
from tests.test_datasets import create as create_dataset
from tests.test_datasets import sql_body
from tests.test_security_policies import make as make_policy
from tests.test_security_policies import role
from tests.test_sqllab import REGIONS, upload_demo

BY_REGION = 'SELECT region, SUM(revenue) AS revenue FROM "Demo rows" GROUP BY region ORDER BY region'
SORTED_REGIONS = sorted(REGIONS)


@pytest.fixture(autouse=True)
def fake_model() -> None:
    get_settings().ai_fake_model = True


def add(api: Api, **body: Any) -> dict[str, Any]:
    response = api.post("/verified-answers", json={"question": "Revenue by region", **body})
    assert response.status_code == 201, response.text
    return dict(data(response))


def run(api: Api, **body: Any) -> Any:
    return api.post("/verified-answers/run", json=body)


def set_raw(org: Org, mode: str) -> None:
    with platform_session() as db:
        ws.put_setting(db, org.id, org.admin.id, raw_sql.SETTING, mode)
        db.commit()


def member_with(org: Org, *codes: str) -> tuple[Api, int]:
    role_id = grant(org, org.member.id, "saved_queries.read", "saved_queries.manage", *codes, role_name="Answers")
    return signed_in(org, "member"), role_id


@contextmanager
def tool_context(org: Org, who: str = "admin", **extra: Any) -> Iterator[ToolContext]:
    """What a tool handler gets, for the member the AI acts for."""
    with org_session(org.id) as db:
        caller = Caller(organization_id=org.id, user_id=getattr(org, who).id, **extra)
        auth, why = build_auth(db, caller)
        assert auth is not None, why
        spec = registry.get("find_data")
        assert spec is not None
        yield ToolContext(
            db=db,
            auth=auth,
            caller=caller,
            signer=signer_for(org.id),
            spec=spec,
            raw_sql=raw_sql.mode(db, org.id),
            write_policy="drafts_direct",
        )


def history_sources(db: Session) -> list[str]:
    return [str(s) for s in db.scalars(select(QueryHistory.source).order_by(QueryHistory.id))]


# --- Adding, listing, editing ---------------------------------------------------------------------------------


def test_add_list_search_and_counts(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = rows_dataset(api)
    first = add(api, sql=BY_REGION + ";", dataset_id=dataset_id, is_verified=True, note="Finance's numbers")
    assert first["applies_to"] == {"type": "dataset", "id": dataset_id, "name": "Demo rows"}
    assert first["sql"] == BY_REGION  # the trailing semicolon goes
    assert first["is_verified"] is True and first["verified_by"] == org_a.admin.id
    assert first["verified_by_name"] == "Admin Bluebird" and first["verified_at"].endswith("Z")
    assert first["created_through"] == "app" and first["note"] == "Finance's numbers"
    second = add(api, question="Rows per category", sql='SELECT category, COUNT(*) AS n FROM "Demo rows" GROUP BY 1',
                 dataset_id=dataset_id)  # fmt: skip
    assert second["is_verified"] is False and second["verified_by"] is None

    listed = api.get("/verified-answers")
    assert [a["id"] for a in data(listed)] == [second["id"], first["id"]]
    assert listed.json()["meta"] == {"page": 1, "page_size": 20, "total": 2, "verified": 1}
    searched = api.get("/verified-answers", params={"q": "CATEGORY"})
    assert [a["id"] for a in data(searched)] == [second["id"]]
    assert searched.json()["meta"]["total"] == 1 and searched.json()["meta"]["verified"] == 0
    assert data(api.get("/verified-answers", params={"q": "100%"})) == []
    assert data(api.get(f"/verified-answers/{first['id']}"))["question"] == "Revenue by region"


def test_the_sql_and_fields_are_checked(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = rows_dataset(api)

    def refused(**body: Any) -> dict[str, Any]:
        response = api.post("/verified-answers", json={"question": "Revenue by region", **body})
        assert response.status_code in (400, 404), response.text
        return error(response)

    assert set(refused(question="x", sql="", dataset_id=dataset_id)["details"]["fields"]) == {"question", "sql"}
    assert refused(sql=BY_REGION)["details"]["fields"] == {"applies_to": verified.CHOOSE_TARGET}
    two = refused(sql=f"{BY_REGION}; SELECT 1", dataset_id=dataset_id)
    assert (two["code"], two["details"]["fields"]["sql"]) == ("sql_multiple_statements", verified.ONE_SELECT)
    assert refused(sql='DELETE FROM "Demo rows"', dataset_id=dataset_id)["code"] == "sql_not_select"
    other = refused(sql="SELECT * FROM some_other_table", dataset_id=dataset_id)
    assert other["code"] == "unknown_table" and '"Demo rows"' in other["message"]
    assert refused(sql=BY_REGION, dataset_id=999_999)["code"] == "not_found"
    # CTEs over the dataset are fine.
    with_cte = add(api, sql='WITH d AS (SELECT * FROM "Demo rows") SELECT COUNT(*) AS n FROM d', dataset_id=dataset_id)
    assert with_cte["id"] > 0


def test_editing_the_sql_clears_verified_and_verify_withdraw(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = rows_dataset(api)
    answer = add(api, sql=BY_REGION, dataset_id=dataset_id, is_verified=True)
    path = f"/verified-answers/{answer['id']}"

    renamed = data(api.patch(path, json={"question": "Revenue for each region", "note": "Checked"}))
    assert renamed["is_verified"] is True and renamed["question"] == "Revenue for each region"

    changed = data(api.patch(path, json={"sql": BY_REGION.replace("ORDER BY region", "ORDER BY revenue DESC")}))
    assert changed["is_verified"] is False and changed["verified_by"] is None and changed["verified_at"] is None

    again = data(api.post(f"{path}/verify"))
    assert again["is_verified"] is True and again["verified_by"] == org_a.admin.id
    # The dialog's "Mark as verified" kept ticked while the SQL changes keeps it verified.
    kept = data(api.patch(path, json={"sql": BY_REGION, "is_verified": True}))
    assert kept["is_verified"] is True
    withdrawn = data(api.post(f"{path}/withdraw"))
    assert withdrawn["is_verified"] is False

    assert data(api.delete(path)) == {"id": answer["id"], "deleted": True}
    assert api.get(path).status_code == 404


# --- Running ------------------------------------------------------------------------------------------------------


def test_run_sql_returns_five_rows(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = rows_dataset(api)
    response = run(api, sql=BY_REGION, dataset_id=dataset_id)
    assert response.status_code == 200, response.text
    ran = data(response)
    assert [c["name"] for c in ran["columns"]] == ["region", "revenue"]
    assert [r[0] for r in ran["rows"]] == SORTED_REGIONS[:5]
    assert ran["row_count"] == 5 and ran["truncated"] is True
    # A qualified column under the dataset's name still resolves after the rewrite.
    qualified = run(api, sql='SELECT "Demo rows".region FROM "Demo rows" GROUP BY 1 ORDER BY 1', dataset_id=dataset_id)
    assert [r[0] for r in data(qualified)["rows"]] == SORTED_REGIONS[:5]
    with platform_session() as db:
        assert "verified_answer" in history_sources(db)

    broken = run(api, sql='SELECT nope FROM "Demo rows"', dataset_id=dataset_id)
    assert broken.status_code == 422 and error(broken)["code"] == "query_failed"


def test_dataset_answers_keep_the_members_row_and_column_rules(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = rows_dataset(api)
    member, role_id = member_with(org_a, "datasets.read")
    make_policy(api, dataset_id, targets=role(role_id))  # Europe only

    ran = data(run(member, sql=BY_REGION, dataset_id=dataset_id))
    assert [r[0] for r in ran["rows"]] == ["Europe"]
    # The admin isn't covered.
    assert len(data(run(api, sql=BY_REGION, dataset_id=dataset_id))["rows"]) == 5

    make_policy(api, dataset_id, name="No revenue", policy_type="cls", condition=None, hidden_columns=["revenue"],
                targets=role(role_id))  # fmt: skip
    hidden = run(member, sql=BY_REGION, dataset_id=dataset_id)
    assert hidden.status_code == 403 and error(hidden)["code"] == "column_hidden"
    star = data(run(member, sql='SELECT * FROM "Demo rows" LIMIT 1', dataset_id=dataset_id))
    assert "revenue" not in [c["name"] for c in star["columns"]]


def test_connection_answers_follow_raw_sql_access(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    count = "SELECT COUNT(*) AS n FROM demo_sales"
    answer = add(api, question="How many sales rows", sql=count, connection_id=connection_id, is_verified=True)
    assert answer["applies_to"] == {"type": "connection", "id": connection_id, "name": "demo sales"}

    off = run(api, sql=count, connection_id=connection_id)  # the default: Off
    assert off.status_code == 403
    assert (error(off)["code"], error(off)["message"]) == ("raw_sql_not_allowed", raw_sql.NOT_IN_WORKSPACE)

    set_raw(org_a, "always")
    assert data(run(api, sql=count, connection_id=connection_id))["rows"] == [[648]]
    refused = run(api, sql="DELETE FROM demo_sales", connection_id=connection_id)
    assert refused.status_code == 400

    # Allowed except where row-level security applies: a covered member is refused, the admin isn't.
    dataset_id = int(
        create_dataset(api, sql_body(connection_id, name="Demo rows", sql_text="SELECT * FROM demo_sales"))["id"]
    )
    member, role_id = member_with(org_a, "datasets.read", "databases.read", "sqllab.execute")
    make_policy(api, dataset_id, targets=role(role_id))
    set_raw(org_a, "policy_gated")
    gated = run(member, sql=count, connection_id=connection_id)
    assert gated.status_code == 403 and error(gated)["message"] == raw_sql.RULES_APPLY
    assert data(run(api, sql=count, connection_id=connection_id))["rows"] == [[648]]
    set_raw(org_a, "always")
    assert data(run(member, sql=count, connection_id=connection_id))["rows"] == [[648]]


# --- run_verified_answer (contract 1) ---------------------------------------------------------------------------


def test_run_verified_answer_for_the_ai(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = rows_dataset(api)
    answer = add(api, sql=BY_REGION, dataset_id=dataset_id, is_verified=True)
    unverified = add(api, question="Unchecked numbers", sql=BY_REGION, dataset_id=dataset_id)

    with tool_context(org_a) as ctx:
        ran = verified.run_verified_answer(ctx, answer["id"], 100)
        assert (ran.source_type, ran.source_id, ran.source_name) == ("dataset", dataset_id, "Demo rows")
        assert ran.row_count == 6 and ran.rls_applied is False and ran.unfiltered is False and ran.sql == BY_REGION
        assert [c["name"] for c in ran.columns] == ["region", "revenue"]

        with pytest.raises(ToolError) as not_verified:
            verified.run_verified_answer(ctx, unverified["id"], 100)
        assert not_verified.value.code == "not_verified"
        with pytest.raises(ToolError) as missing:
            verified.run_verified_answer(ctx, 999_999, 100)
        assert missing.value.code == "not_found"

    # The member's row rule applies and is reported.
    _, role_id = member_with(org_a, "datasets.read", "insight_ai.use")
    make_policy(api, dataset_id, targets=role(role_id))
    with tool_context(org_a, "member") as ctx:
        ran = verified.run_verified_answer(ctx, answer["id"], 100)
        assert [r[0] for r in ran.rows] == ["Europe"] and ran.rls_applied is True  # type: ignore[index]

    # A chat scoped to another database can't use it.
    other = upload_demo(api, "other")
    with tool_context(org_a, scope_connection_id=other) as ctx, pytest.raises(ToolError) as scoped:
        verified.run_verified_answer(ctx, answer["id"], 100)
    assert scoped.value.code == "out_of_scope"


def test_connection_answers_for_the_ai_need_raw_sql_and_the_raw_export_right(org_a: Org) -> None:
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    answer = add(api, question="How many rows", sql="SELECT COUNT(*) AS n FROM demo_sales",
                 connection_id=connection_id, is_verified=True)  # fmt: skip
    with tool_context(org_a) as ctx, pytest.raises(ToolError) as off:
        verified.run_verified_answer(ctx, answer["id"], 100)
    assert off.value.code == "raw_sql_not_allowed"

    set_raw(org_a, "always")
    with tool_context(org_a) as ctx:
        ran = verified.run_verified_answer(ctx, answer["id"], 100)
        assert (ran.source_type, ran.rows, ran.unfiltered, ran.rls_applied) == ("connection", [[648]], True, False)

    member_with(org_a, "databases.read", "sqllab.execute", "insight_ai.use")
    with tool_context(org_a, "member") as ctx, pytest.raises(ToolError) as no_export:
        verified.run_verified_answer(ctx, answer["id"], 100)
    assert no_export.value.code == "forbidden"


# --- Rights and other workspaces ----------------------------------------------------------------------------------


def test_rights(org_a: Org) -> None:
    api = signed_in(org_a)
    dataset_id = rows_dataset(api)
    answer = add(api, sql=BY_REGION, dataset_id=dataset_id)
    grant(org_a, org_a.member.id, "datasets.read", role_name="Reader")
    nobody = signed_in(org_a, "member")
    assert nobody.get("/verified-answers").status_code == 403

    grant(org_a, org_a.member.id, "saved_queries.read", role_name="Answers reader")
    reader = signed_in(org_a, "member")
    assert [a["id"] for a in data(reader.get("/verified-answers"))] == [answer["id"]]
    assert reader.post("/verified-answers", json={"question": "Revenue", "sql": BY_REGION}).status_code == 403
    assert reader.post(f"/verified-answers/{answer['id']}/verify").status_code == 403
    assert run(reader, sql=BY_REGION, dataset_id=dataset_id).status_code == 403


def test_other_workspaces_answers_are_not_found(org_a: Org, org_b: Org) -> None:
    theirs_api = signed_in(org_b)
    theirs = add(theirs_api, sql=BY_REGION, dataset_id=rows_dataset(theirs_api), is_verified=True)
    their_dataset = theirs["applies_to"]["id"]

    api = signed_in(org_a)
    assert data(api.get("/verified-answers")) == []
    path = f"/verified-answers/{theirs['id']}"
    assert api.get(path).status_code == 404
    assert api.patch(path, json={"question": "Mine now"}).status_code == 404
    assert api.post(f"{path}/withdraw").status_code == 404
    assert api.delete(path).status_code == 404
    assert run(api, sql=BY_REGION, dataset_id=their_dataset).status_code == 404
    response = api.post("/verified-answers", json={"question": "Theirs", "sql": BY_REGION, "dataset_id": their_dataset})
    assert response.status_code == 404
    with tool_context(org_a) as ctx, pytest.raises(ToolError) as missing:
        verified.run_verified_answer(ctx, theirs["id"], 100)
    assert missing.value.code == "not_found"
