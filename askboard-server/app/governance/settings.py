"""The workspace settings phase 07 owns (plan 07 sections 4.11, 4.12, 4.15 and 5.12).

Registered in phase 00's settings registry: a missing row means the default. Read them with
`app.services.workspace.get_value(db, organization_id, key)`.
"""

from __future__ import annotations

from app.services.workspace import SettingSpec, register_setting

FRESHNESS_SECONDS = {"realtime": 60, "standard": 300, "hourly": 3600, "daily": 86400, "always_fresh": 0}
THEMES = ("default", "midnight", "social_vr", "cerrado")
ACCENTS = ("default", "cyan", "violet", "rose", "amber", "emerald", "blue", "orange")
DENSITIES = ("compact", "balanced", "spacious")

# Python Lab's platform ceilings (phase 11/12 make them per plan; these are the trial's).
PY_TIMEOUT_MAX = 10
PY_MEMORY_MAX = 512

_G, _S, _A = "governance", "security", "appearance"

for spec in (
    # Governance & guardrails (4.11)
    SettingSpec("query_timeout_seconds", kind="int", default=30, minimum=1, maximum=3600, section=_G),
    SettingSpec("default_freshness", kind="enum", default="standard", choices=tuple(FRESHNESS_SECONDS), section=_G),
    SettingSpec("max_rows_enabled", kind="bool", default=False, section=_G),
    SettingSpec("max_rows", kind="int", default=50000, minimum=1, maximum=1_000_000, section=_G),
    SettingSpec("python_timeout_seconds", kind="int", default=10, minimum=1, maximum=PY_TIMEOUT_MAX, section=_G),
    SettingSpec("python_memory_mb", kind="int", default=512, minimum=128, maximum=PY_MEMORY_MAX, section=_G),
    SettingSpec("python_max_result_rows", kind="int", default=100000, minimum=1, maximum=1_000_000, section=_G),
    SettingSpec("query_history_retention_days", kind="int", default=90, minimum=1, maximum=3650, section=_G),
    SettingSpec("audit_log_retention_days", kind="int", default=365, minimum=30, maximum=3650, section=_G),
    SettingSpec("import_version_retention", kind="int", default=3, minimum=1, maximum=50, section=_G),
    # Security & access (4.12); two_step_required is changed through /workspace/two-step-policy
    SettingSpec("two_step_required", kind="bool", default=False, section=_S, extra={"own_endpoint": True}),
    SettingSpec("allowed_invite_domains", kind="list", default=[], max_length=5000, section=_S),
    SettingSpec("require_email_verification", kind="bool", default=True, section=_S),
    SettingSpec("min_password_length", kind="int", default=12, minimum=12, maximum=128, section=_S),
    SettingSpec("idle_timeout_minutes", kind="int", default=10080, minimum=5, maximum=43200, section=_S),
    # Appearance & branding (4.15); the logo URL lives in workspace preferences (phase 00)
    SettingSpec("ui_theme", kind="enum", default="default", choices=THEMES, section=_A),
    SettingSpec("ui_accent", kind="enum", default="default", choices=ACCENTS, section=_A),
    SettingSpec("ui_density", kind="enum", default="balanced", choices=DENSITIES, section=_A),
    SettingSpec("report_footer_text", kind="text", default="", max_length=200, section=_A),
):
    register_setting(spec)
