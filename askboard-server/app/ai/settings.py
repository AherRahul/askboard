"""The workspace settings Insight AI owns (plan 08 section 5.1).

Registered in the settings registry like phase 07's keys; a missing row means the default. They are readable
through `GET /workspace/settings` and changed only through `PUT /ai/settings` (own_endpoint), which validates
them together, writes the audit log and the AI Activity `settings` row. Read them with
`app.services.workspace.get_value(db, organization_id, key)`; the override key with `read_secret_setting`.
"""

from __future__ import annotations

from app.services.workspace import SettingSpec, register_setting

# Providers whose key the dialog stores ("Select AI Provider", default OpenAI).
KEY_PROVIDERS = ("openai", "anthropic", "gemini", "groq")
# Providers the assistant can talk to. v1 ships the Anthropic adapter only (4.2).
ASSISTANT_PROVIDERS = ("anthropic", "openai", "gemini", "openai_compatible")
RAW_SQL_MODES = ("off", "policy_gated", "always")
ANSWER_MODES = ("explore", "plan_first")

CONFIGURE = "insight_ai.configure"
_AI = "ai"
_OWN = {"own_endpoint": True}

for spec in (
    SettingSpec(
        "ai_selected_provider", CONFIGURE, kind="enum", default="openai", choices=KEY_PROVIDERS, section=_AI, extra=_OWN
    ),
    SettingSpec("insight_ai_enabled", CONFIGURE, kind="bool", default=False, section=_AI, extra=_OWN),
    SettingSpec(
        "insight_ai_provider",
        CONFIGURE,
        kind="enum",
        default="anthropic",
        choices=ASSISTANT_PROVIDERS,
        section=_AI,
        extra=_OWN,
    ),
    SettingSpec("insight_ai_model", CONFIGURE, kind="text", default="", max_length=100, section=_AI, extra=_OWN),
    SettingSpec(
        "insight_ai_anthropic_workspace_id", CONFIGURE, kind="text", default="", max_length=100, section=_AI, extra=_OWN
    ),
    # https:// only; PUT /ai/settings checks the scheme ("Enter the service's https address.").
    SettingSpec("insight_ai_base_url", CONFIGURE, kind="text", default="", max_length=300, section=_AI, extra=_OWN),
    SettingSpec(
        "insight_ai_api_key_override",
        CONFIGURE,
        is_secret=True,
        kind="text",
        default=None,
        max_length=500,
        section=_AI,
        read_permission=CONFIGURE,
        extra=_OWN,
    ),
    SettingSpec(
        "insight_ai_raw_sql", CONFIGURE, kind="enum", default="off", choices=RAW_SQL_MODES, section=_AI, extra=_OWN
    ),
    SettingSpec(
        "insight_ai_answer_mode",
        CONFIGURE,
        kind="enum",
        default="explore",
        choices=ANSWER_MODES,
        section=_AI,
        extra=_OWN,
    ),
    SettingSpec("insight_ai_voice", CONFIGURE, kind="bool", default=True, section=_AI, extra=_OWN),
):
    register_setting(spec)
