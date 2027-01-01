"""Insight AI settings and status (plan 08 sections 3.2, 3.3, 4.1, 6.1 and 6.2).

- `resolve()` decides whether the workspace can answer questions right now, and with what: provider, model, key.
  It is what `GET /ai/status` reports as `configured` and `detail`, and what the asking endpoint uses to build its
  `ChatModel`. The checks run in the plan's order (4.1): the Insight AI feature is on, the assistant is switched
  on, the provider has an adapter in this build (Anthropic only in v1), a key is available, a model is set or
  defaults. With DV_AI_FAKE_MODEL on, the Model field `fake-scripted` selects the scripted stand-in, with no key.
- `settings_out()` and `update_settings()` are the AI services dialog: provider keys (never returned, only
  `key_set`, the last 4 characters and when), the assistant fields stored as the registered workspace settings
  (`app.ai.settings`), field errors with the plan's texts, one audit entry (`update` on `ai_settings`, secrets
  masked) and one AI Activity `settings` row per save that changed something.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.ai import activity, ai_models, provider_keys
from app.ai.settings import KEY_PROVIDERS
from app.ai.tools import registry
from app.ai.tools.runner import offer_context
from app.config import get_settings
from app.core import audit
from app.core.validation import FieldErrors
from app.services import workspace as ws

if TYPE_CHECKING:
    from app.ai.model import ChatModel
    from app.api.deps import Auth

# The catalogue part behind both rights: when a workspace switches it off, `enabled` is false (4.1).
FEATURE_PLACE = "insight_ai.insight_ai"
USE = "insight_ai.use"
CONFIGURE = "insight_ai.configure"

PROVIDER_LABELS = {"openai": "OpenAI", "anthropic": "Claude AI (Anthropic)", "gemini": "Gemini AI", "groq": "Groq AI"}
ASSISTANT_LABELS = {
    "anthropic": "Anthropic (Claude)",
    "openai": "OpenAI",
    "gemini": "Google (Gemini)",
    "openai_compatible": "OpenAI-compatible",
}
# Providers with an adapter in this build (OpenAI, Gemini and OpenAI-compatible come after v1, 7.1 task 29).
ADAPTERS = frozenset({"anthropic"})
# Which stored key each assistant provider uses when no override is set (4.1).
KEY_FAMILY = {"anthropic": "anthropic", "openai": "openai", "gemini": "gemini"}
GROQ_HOST = "api.groq.com"
MAX_KEY_LENGTH = 500

# Field messages (3.2, 6.2).
ENTER_MODEL = "Enter a model name."
ENTER_HTTPS = "Enter the service's https address."
ENTER_KEY = "Enter the service's key here."
PICK_ONE = "Pick one of the options."

# `detail` texts (4.1): the first failing condition, in one sentence.
FEATURE_OFF = "An admin has switched Ask AI off for this workspace."
ASSISTANT_OFF = "Turn on the Ask AI assistant in Settings > Integrations > AI services."
NO_ADAPTER = "This provider isn't available yet."
NO_KEY = "Add an API key for {provider} in Settings > Integrations > AI services."
NO_MODEL = "Enter a model name in Settings > Integrations > AI services."

# The assistant box fields (6.2) and the workspace settings that store them (5.1).
ASSISTANT_KEYS = {
    "enabled": "insight_ai_enabled",
    "provider": "insight_ai_provider",
    "model": "insight_ai_model",
    "anthropic_workspace_id": "insight_ai_anthropic_workspace_id",
    "base_url": "insight_ai_base_url",
    "raw_sql": "insight_ai_raw_sql",
    "answer_mode": "insight_ai_answer_mode",
    "voice": "insight_ai_voice",
}
OVERRIDE_KEY = "insight_ai_api_key_override"


# --- Schemas (unique names across the server: they become the web app's types) ----------------------------------


class AiStatusOut(BaseModel):
    enabled: bool
    configured: bool
    detail: str | None
    tools: list[str]


class AiProviderKeyOut(BaseModel):
    provider: str
    label: str
    key_set: bool
    key_last4: str | None
    set_at: datetime | None


class AiAssistantOut(BaseModel):
    enabled: bool
    provider: str
    model: str
    anthropic_workspace_id: str
    base_url: str
    api_key_override_set: bool
    raw_sql: str
    answer_mode: str
    voice: bool


class AiSettingsOut(BaseModel):
    selected_provider: str
    providers: list[AiProviderKeyOut]
    assistant: AiAssistantOut
    default_model: str


class AiAssistantIn(BaseModel):
    """Any of the assistant fields. `api_key_override`: a string sets it, null (or "") removes it, absent keeps it."""

    enabled: bool | None = None
    provider: str | None = None
    model: str | None = None
    anthropic_workspace_id: str | None = None
    base_url: str | None = None
    api_key_override: str | None = None
    raw_sql: str | None = None
    answer_mode: str | None = None
    voice: bool | None = None


class AiSettingsIn(BaseModel):
    """`provider_keys`: {"anthropic": "sk-ant-..."}; null or "" removes that provider's key."""

    selected_provider: str | None = None
    provider_keys: dict[str, str | None] | None = None
    assistant: AiAssistantIn | None = None


# --- Which model answers ---------------------------------------------------------------------------------------


class NotConfigured(Exception):
    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


@dataclass(frozen=True)
class Resolved:
    """What answers this workspace's questions now."""

    organization_id: int
    provider: str
    model: str
    api_key: str | None
    key_fingerprint: str | None
    workspace_id: str | None
    answer_mode: str
    fake: bool = False


def feature_on(auth: Auth) -> bool:
    """The workspace feature: on unless switched off (phase 07) or left out of the plan (phase 12, `integration.ai`)."""
    return FEATURE_PLACE not in auth.access.off and USE not in auth.access.plan_off


def _key_for(db: Session, organization_id: int, provider: str, base_url: str) -> str | None:
    """The API key override when set; otherwise the stored key of the provider's family (4.1)."""
    override = ws.read_secret_setting(db, organization_id, OVERRIDE_KEY)
    if override:
        return override
    family = KEY_FAMILY.get(provider)
    if family is None and provider == "openai_compatible" and urlsplit(base_url).hostname == GROQ_HOST:
        family = "groq"  # Groq's stored key serves its OpenAI-compatible address
    return provider_keys.read(db, organization_id, family) if family else None


def resolve(db: Session, organization_id: int) -> Resolved:
    """The configured model, or NotConfigured with the first failing condition (feature checks are the caller's:
    they need the member's rights)."""
    if not ws.get_value(db, organization_id, "insight_ai_enabled"):
        raise NotConfigured(ASSISTANT_OFF)
    provider = str(ws.get_value(db, organization_id, "insight_ai_provider"))
    model = str(ws.get_value(db, organization_id, "insight_ai_model") or "").strip()
    mode = str(ws.get_value(db, organization_id, "insight_ai_answer_mode"))
    if get_settings().ai_fake_model and model == ai_models.FAKE_MODEL:
        return Resolved(organization_id, provider, model, None, None, None, mode, fake=True)
    if provider not in ADAPTERS:
        raise NotConfigured(NO_ADAPTER)
    base_url = str(ws.get_value(db, organization_id, "insight_ai_base_url") or "")
    key = _key_for(db, organization_id, provider, base_url)
    if not key:
        raise NotConfigured(NO_KEY.format(provider=ASSISTANT_LABELS.get(provider, provider)))
    if not model:
        if provider != "anthropic":
            raise NotConfigured(NO_MODEL)
        model = ai_models.DEFAULT_CLAUDE_MODEL
    workspace_id = str(ws.get_value(db, organization_id, "insight_ai_anthropic_workspace_id") or "").strip()
    return Resolved(
        organization_id, provider, model, key, provider_keys.fingerprint(key), workspace_id or None, mode, fake=False
    )


def chat_model(resolved: Resolved) -> ChatModel:
    """The ChatModel for a resolved configuration."""
    if resolved.fake:
        from app.ai.model.fake import ScriptedModel

        return ScriptedModel()
    from app.ai.model.claude import ClaudeModel, client_for

    assert resolved.api_key is not None and resolved.key_fingerprint is not None
    client = client_for(resolved.organization_id, resolved.api_key, resolved.key_fingerprint)
    return ClaudeModel(client, resolved.model, resolved.workspace_id)


def status(db: Session, auth: Auth) -> AiStatusOut:
    """GET /ai/status for this member (6.1). `detail` is shown only to members who may configure Insight AI."""
    enabled = feature_on(auth)
    detail: str | None = None
    configured = False
    if not enabled:
        detail = FEATURE_OFF
    else:
        try:
            resolve(db, auth.org_id)
            configured = True
        except NotConfigured as exc:
            detail = exc.detail
    tools = sorted(s.name for s in registry.offerable(offer_context(db, auth, "insight_ai")))
    return AiStatusOut(
        enabled=enabled,
        configured=configured,
        # Everyone may know an admin switched it off; the setup details are for those who can fix them.
        detail=detail if (not enabled or auth.can(CONFIGURE)) else None,
        tools=tools,
    )


# --- The settings dialog ---------------------------------------------------------------------------------------


def settings_out(db: Session, organization_id: int) -> AiSettingsOut:
    stored = {row.provider: row for row in provider_keys.all_rows(db, organization_id)}
    providers = [
        AiProviderKeyOut(
            provider=p,
            label=PROVIDER_LABELS[p],
            key_set=p in stored,
            key_last4=stored[p].key_last4 if p in stored else None,
            set_at=stored[p].set_at if p in stored else None,
        )
        for p in KEY_PROVIDERS
    ]
    values = {field: ws.get_value(db, organization_id, key) for field, key in ASSISTANT_KEYS.items()}
    override = ws.read_secret_setting(db, organization_id, OVERRIDE_KEY)
    return AiSettingsOut(
        selected_provider=str(ws.get_value(db, organization_id, "ai_selected_provider")),
        providers=providers,
        assistant=AiAssistantOut(api_key_override_set=bool(override), **values),
        default_model=ai_models.DEFAULT_CLAUDE_MODEL,
    )


def _https(url: str) -> bool:
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return parts.scheme == "https" and bool(parts.hostname) and " " not in url


def _check_text(errors: FieldErrors, field: str, key: str, text: str | None) -> None:
    message = ws.check_value(ws.SETTINGS[key], text)
    if message:
        errors.add(field, PICK_ONE if ws.SETTINGS[key].kind == "enum" else message)


def update_settings(db: Session, auth: Auth, body: AiSettingsIn) -> None:
    """PUT /ai/settings: check every field, then save, audit and record, all in one transaction."""
    org = auth.org_id
    errors = FieldErrors()
    texts: dict[str, str | None] = {}  # workspace setting key -> new stored text
    if body.selected_provider is not None:
        texts["ai_selected_provider"] = body.selected_provider
        _check_text(errors, "selected_provider", "ai_selected_provider", body.selected_provider)

    keys: dict[str, str | None] = {}  # provider -> new key (None removes)
    for provider, value in (body.provider_keys or {}).items():
        cleaned = (value or "").strip()
        if provider not in KEY_PROVIDERS:
            errors.add(f"provider_keys.{provider}", PICK_ONE)
        elif len(cleaned) > MAX_KEY_LENGTH:
            errors.add(f"provider_keys.{provider}", f"Use {MAX_KEY_LENGTH} characters at most.")
        else:
            keys[provider] = cleaned or None

    override: tuple[bool, str | None] = (False, None)  # (changed, new value)
    if body.assistant is not None:
        sent = body.assistant.model_fields_set
        for field, key in ASSISTANT_KEYS.items():
            if field not in sent:
                continue
            value = getattr(body.assistant, field)
            if value is None:
                errors.add(f"assistant.{field}", "This field can't be empty.")
                continue
            text = ("true" if value else "false") if isinstance(value, bool) else str(value).strip()
            texts[key] = text
            _check_text(errors, f"assistant.{field}", key, text)
        if "base_url" in sent and texts.get("insight_ai_base_url") and not _https(texts["insight_ai_base_url"] or ""):
            errors.add("assistant.base_url", ENTER_HTTPS)
        if "api_key_override" in sent:
            cleaned = (body.assistant.api_key_override or "").strip()
            if len(cleaned) > MAX_KEY_LENGTH:
                errors.add("assistant.api_key_override", f"Use {MAX_KEY_LENGTH} characters at most.")
            override = (True, cleaned or None)

    _check_together(db, org, texts, keys, override, errors)
    errors.raise_if_any()
    _save(db, auth, texts, keys, override)


def _check_together(
    db: Session,
    org: int,
    texts: dict[str, str | None],
    keys: dict[str, str | None],
    override: tuple[bool, str | None],
    errors: FieldErrors,
) -> None:
    """The rules on the saved result (3.2): only when the assistant is on."""

    def after(key: str) -> Any:
        return ws.parse_value(ws.SETTINGS[key], texts[key]) if key in texts else ws.get_value(db, org, key)

    if not after("insight_ai_enabled"):
        return
    provider = str(after("insight_ai_provider"))
    if provider != "anthropic" and not str(after("insight_ai_model") or "").strip():
        errors.add("assistant.model", ENTER_MODEL)
    if provider == "openai_compatible":
        base_url = str(after("insight_ai_base_url") or "")
        if not base_url:
            errors.add("assistant.base_url", ENTER_HTTPS)
        has_override = override[1] is not None if override[0] else bool(ws.read_secret_setting(db, org, OVERRIDE_KEY))
        groq_key = keys["groq"] if "groq" in keys else provider_keys.read(db, org, "groq")
        if not has_override and not (urlsplit(base_url).hostname == GROQ_HOST and groq_key):
            errors.add("assistant.api_key_override", ENTER_KEY)


def _save(
    db: Session,
    auth: Auth,
    texts: dict[str, str | None],
    keys: dict[str, str | None],
    override: tuple[bool, str | None],
) -> None:
    org, user_id = auth.org_id, auth.user.id
    before: dict[str, Any] = {}
    after: dict[str, Any] = {}
    for key, text in texts.items():
        spec = ws.SETTINGS[key]
        old, new = ws.get_value(db, org, key), ws.parse_value(spec, text)
        if old != new:
            before[key], after[key] = old, new
            ws.put_setting(db, org, user_id, key, text)
    if override[0]:
        had = bool(ws.read_secret_setting(db, org, OVERRIDE_KEY))
        if had or override[1] is not None:
            before[OVERRIDE_KEY] = audit.MASK if had else None
            after[OVERRIDE_KEY] = audit.MASK if override[1] is not None else None
            ws.put_setting(db, org, user_id, OVERRIDE_KEY, override[1])
    for provider, secret in keys.items():
        existing = provider_keys.read(db, org, provider)
        if secret == existing:
            continue
        before[f"provider_keys.{provider}"] = audit.MASK if existing else None
        after[f"provider_keys.{provider}"] = audit.MASK if secret else None
        if secret is None:
            provider_keys.remove(db, org, provider)
        else:
            provider_keys.store(db, org, provider, secret, user_id)
    if after:
        audit.write(
            db,
            organization_id=org,
            action="update",
            entity_type="ai_settings",
            entity_id=org,
            before=before,
            after=after,
        )
        activity.record(
            db,
            organization_id=org,
            kind="settings",
            result="ok",
            summary="Changed the AI settings",
            user_id=user_id,
            actor_user_id=user_id,
            arguments={"changed": sorted(after)},
        )
    db.commit()
