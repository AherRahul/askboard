"""Insight AI settings and status (plan 08 sections 3.2, 4.1, 6.1 and 6.2): what's configured, the field checks with
the plan's texts, keys never returned, the audit and AI Activity rows, and the scripted fake for the dev app."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.ai import ai_models
from app.ai import status as ai_status
from app.config import get_settings
from app.db import platform_session
from app.models import AiActivity, AuditEntry
from tests.conftest import Org, error, grant, signed_in


@pytest.fixture(autouse=True)
def fake_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "ai_fake_model", True)


def test_status_says_why_it_isnt_configured(org_a: Org) -> None:
    api = signed_in(org_a)
    status = api.get("/ai/status").json()["data"]
    assert status["enabled"] is True and status["configured"] is False
    assert status["detail"] == ai_status.ASSISTANT_OFF
    assert status["tools"] == sorted(status["tools"])
    assert {"list_datasets", "query_dataset", "ask_user"} <= set(status["tools"])

    assert api.put("/ai/settings", json={"assistant": {"enabled": True}}).status_code == 200
    status = api.get("/ai/status").json()["data"]
    assert status["detail"] == "Add an API key for Anthropic (Claude) in Settings > Integrations > AI services."

    api.put("/ai/settings", json={"provider_keys": {"anthropic": "sk-ant-test-0000-abcd"}})
    status = api.get("/ai/status").json()["data"]
    assert (status["configured"], status["detail"]) == (True, None)  # no call to the provider to find out

    api.put("/ai/settings", json={"assistant": {"provider": "gemini", "model": "gemini-pro"}})
    assert api.get("/ai/status").json()["data"]["detail"] == ai_status.NO_ADAPTER


def test_members_see_status_without_the_admin_detail(org_a: Org) -> None:
    grant(org_a, org_a.member.id, "insight_ai.use")
    member = signed_in(org_a, "member")
    status = member.get("/ai/status").json()["data"]
    assert status["configured"] is False and status["detail"] is None
    response = member.put("/ai/settings", json={"assistant": {"enabled": True}})
    assert response.status_code == 403


def test_the_scripted_fake_counts_as_configured_without_a_key(org_a: Org, monkeypatch: pytest.MonkeyPatch) -> None:
    api = signed_in(org_a)
    body = {"assistant": {"enabled": True, "model": ai_models.FAKE_MODEL}}
    assert api.put("/ai/settings", json=body).status_code == 200
    assert api.get("/ai/status").json()["data"]["configured"] is True
    monkeypatch.setattr(get_settings(), "ai_fake_model", False)  # a real deployment: just a model name
    assert api.get("/ai/status").json()["data"]["configured"] is False


def test_settings_keep_keys_secret_and_record_the_change(org_a: Org) -> None:
    api = signed_in(org_a)
    response = api.put(
        "/ai/settings",
        json={
            "selected_provider": "anthropic",
            "provider_keys": {"anthropic": "sk-ant-secret-1234"},
            "assistant": {"enabled": True, "answer_mode": "plan_first", "raw_sql": "policy_gated"},
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()["data"]
    assert "sk-ant-secret" not in response.text
    anthropic = next(p for p in body["providers"] if p["provider"] == "anthropic")
    assert (anthropic["key_set"], anthropic["key_last4"]) == (True, "1234")
    assert body["assistant"]["answer_mode"] == "plan_first"
    assert body["default_model"] == ai_models.DEFAULT_CLAUDE_MODEL
    assert api.get("/ai/settings").json()["data"] == body

    with platform_session() as db:
        entry = db.scalar(select(AuditEntry).where(AuditEntry.entity_type == "ai_settings"))
        assert entry is not None and entry.action == "update"
        assert entry.after is not None and entry.after["provider_keys.anthropic"] == "••••••"
        assert "sk-ant" not in str(entry.after) + str(entry.before)
        [row] = db.scalars(select(AiActivity).where(AiActivity.kind == "settings")).all()
        assert (row.result, row.summary, row.organization_id) == ("ok", "Changed the AI settings", org_a.id)

    # Nothing changed: no new rows.
    api.put("/ai/settings", json={"assistant": {"answer_mode": "plan_first"}})
    with platform_session() as db:
        assert len(db.scalars(select(AiActivity).where(AiActivity.kind == "settings")).all()) == 1

    # Removing the key.
    api.put("/ai/settings", json={"provider_keys": {"anthropic": None}})
    anthropic = next(p for p in api.get("/ai/settings").json()["data"]["providers"] if p["provider"] == "anthropic")
    assert anthropic["key_set"] is False


def test_field_errors_use_the_plan_texts(org_a: Org) -> None:
    api = signed_in(org_a)
    response = api.put(
        "/ai/settings",
        json={"assistant": {"enabled": True, "provider": "openai_compatible", "base_url": "http://llm.example.com"}},
    )
    assert response.status_code == 400
    fields = error(response)["details"]["fields"]
    assert fields["assistant.base_url"] == "Enter the service's https address."
    assert fields["assistant.model"] == "Enter a model name."
    assert fields["assistant.api_key_override"] == "Enter the service's key here."

    response = api.put("/ai/settings", json={"assistant": {"provider": "nope"}, "provider_keys": {"mistral": "k"}})
    fields = error(response)["details"]["fields"]
    assert fields["assistant.provider"] == "Pick one of the options."
    assert fields["provider_keys.mistral"] == "Pick one of the options."

    ok = api.put(
        "/ai/settings",
        json={
            "assistant": {
                "enabled": True,
                "provider": "openai_compatible",
                "model": "llama-3.3-70b",
                "base_url": "https://llm.example.com/v1",
                "api_key_override": "sk-override-9999",
            }
        },
    )
    assert ok.status_code == 200, ok.text
    assistant = ok.json()["data"]["assistant"]
    assert assistant["api_key_override_set"] is True and "sk-override" not in ok.text
    # Saved, but only the Anthropic adapter exists in v1.
    assert api.get("/ai/status").json()["data"]["detail"] == ai_status.NO_ADAPTER


def test_status_is_off_when_the_feature_is_switched_off(org_a: Org) -> None:
    api = signed_in(org_a)
    api.put("/ai/settings", json={"assistant": {"enabled": True, "model": ai_models.FAKE_MODEL}})
    switched = api.put("/workspace/features", json={"switches": {"insight_ai.insight_ai": False}})
    assert switched.status_code == 200, switched.text
    status = api.get("/ai/status").json()["data"]
    assert (status["enabled"], status["configured"], status["detail"]) == (False, False, ai_status.FEATURE_OFF)
