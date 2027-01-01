/**
 * The AI services card and its dialog (plan 08, 3.1 and 3.2), kept apart from the components so they can be
 * tested: the option lists and their exact labels, the draft the dialog edits, what Save sends to PUT /ai/settings
 * (6.2), and the three field rules.
 *
 * A stored key is never sent back by the server, so its field starts as eight dots. Leaving the dots means "keep it",
 * typing replaces it, and clearing the field removes the key when the page is saved (3.2, item 3).
 */
import type { ISelectOption } from '../../shared/ui/controls';
import type { IAiSettings } from '../insight-ai/insight-ai-types';

/** What a stored key or override shows instead of its value. */
export const STORED_MASK = '••••••••';

// ── Option lists ────────────────────────────────────────────────────────────────────────────────

export interface IKeyProvider {
  value: string;
  /** The "Select AI Provider" option and the card's footer name. */
  label: string;
  /** The key field's label, "OpenAI API Key", "Gemini API Key" and so on. */
  keyLabel: string;
  placeholder: string;
}

/** "Select AI Provider" (item 2); OpenAI is first and the default. */
export const KEY_PROVIDERS: IKeyProvider[] = [
  { value: 'openai', label: 'OpenAI', keyLabel: 'OpenAI API Key', placeholder: 'sk-proj-...' },
  { value: 'anthropic', label: 'Claude AI (Anthropic)', keyLabel: 'Claude AI API Key', placeholder: 'sk-ant-...' },
  { value: 'gemini', label: 'Gemini AI', keyLabel: 'Gemini API Key', placeholder: 'AIza...' },
  { value: 'groq', label: 'Groq AI', keyLabel: 'Groq AI API Key', placeholder: 'gsk_...' }
];

/** The assistant's "Provider" (item 5). */
export const ASSISTANT_PROVIDERS: ISelectOption[] = [
  { value: 'anthropic', label: 'Anthropic (Claude)' },
  { value: 'openai', label: 'OpenAI' },
  { value: 'gemini', label: 'Google (Gemini)' },
  { value: 'openai_compatible', label: 'OpenAI-compatible' }
];

/** "Raw SQL access" (item 10), from strictest to most open; a hyphen joins "Off" to what is still allowed. */
export const RAW_SQL_OPTIONS: ISelectOption[] = [
  { value: 'off', label: 'Off - datasets only' },
  { value: 'policy_gated', label: 'Allowed where no row or column rule applies' },
  { value: 'always', label: 'Always allow' }
];

export const RAW_SQL_HELP =
  'Raw SQL skips access rules, exactly as the SQL editor does. The default refuses it on connections where an ' +
  'access rule applies to the asking user.';

/** "How answers are produced" (item 11). */
export const ANSWER_MODE_OPTIONS: ISelectOption[] = [
  { value: 'explore', label: 'Explore - the assistant picks its own tools' },
  { value: 'plan_first', label: 'Plan first - far fewer requests' }
];

export const GROQ_BASE_URL = 'https://api.groq.com/openai/v1';

export function keyProvider(value: string): IKeyProvider {
  return KEY_PROVIDERS.find((provider) => provider.value === value) ?? KEY_PROVIDERS[0];
}

/** The Model field's placeholder: Anthropic may leave it empty (the default Claude model). */
export function modelPlaceholder(provider: string): string {
  return provider === 'anthropic' ? 'Blank uses the standard Claude model' : 'Model name, e.g. gemini-2.5-flash';
}

// ── The card (3.1) ──────────────────────────────────────────────────────────────────────────────

/** The card is connected once a provider key is stored. */
export function isConnected(settings: IAiSettings | undefined): boolean {
  return Boolean(settings?.providers.some((provider) => provider.key_set));
}

/** The footer's left line: the stored providers' names joined with ", ", or "No services configured". */
export function cardFooter(settings: IAiSettings | undefined): string {
  const names = (settings?.providers ?? [])
    .filter((provider) => provider.key_set)
    .map((provider) => keyProvider(provider.provider).label);
  return names.length > 0 ? names.join(', ') : 'No services configured';
}

// ── The draft ───────────────────────────────────────────────────────────────────────────────────

export interface IAiDraft {
  selected_provider: string;
  /** One field per key provider: STORED_MASK keeps the stored key, '' has none, anything else is a new key. */
  keys: Record<string, string>;
  enabled: boolean;
  provider: string;
  model: string;
  anthropic_workspace_id: string;
  base_url: string;
  /** As a key field: STORED_MASK keeps the stored override. */
  api_key_override: string;
  raw_sql: string;
  answer_mode: string;
}

export function aiDraftFrom(settings: IAiSettings): IAiDraft {
  const keys: Record<string, string> = {};
  for (const provider of KEY_PROVIDERS) {
    const stored = settings.providers.find((row) => row.provider === provider.value);
    keys[provider.value] = stored?.key_set ? STORED_MASK : '';
  }
  const assistant = settings.assistant;
  return {
    selected_provider: settings.selected_provider,
    keys,
    enabled: assistant.enabled,
    provider: assistant.provider,
    model: assistant.model,
    anthropic_workspace_id: assistant.anthropic_workspace_id,
    base_url: assistant.base_url,
    api_key_override: assistant.api_key_override_set ? STORED_MASK : '',
    raw_sql: assistant.raw_sql,
    answer_mode: assistant.answer_mode
  };
}

/**
 * The new value of a key field. Typing into the dots starts a new key (the dots go), so a stored key is never
 * mixed with what is typed; a key never holds a "•".
 */
export function typedKey(previous: string, next: string): string {
  if (previous === STORED_MASK && next !== STORED_MASK) return next.split('•').join('');
  return next;
}

/** The assistant provider that matches a key provider, for the first time the switch goes on. */
export function assistantProviderFor(keyProviderValue: string): { provider: string; base_url?: string } {
  if (keyProviderValue === 'groq') return { provider: 'openai_compatible', base_url: GROQ_BASE_URL };
  return { provider: keyProviderValue };
}

/** The draft after the assistant switch moves. The first time it goes on, Provider follows item 2's choice. */
export function switchAssistant(draft: IAiDraft, saved: IAiSettings, on: boolean): IAiDraft {
  const assistant = saved.assistant;
  const neverSet = !assistant.enabled && !assistant.model && !assistant.base_url && !assistant.api_key_override_set;
  if (!on || !neverSet) return { ...draft, enabled: on };
  const match = assistantProviderFor(draft.selected_provider);
  return { ...draft, enabled: true, provider: match.provider, base_url: match.base_url ?? draft.base_url };
}

function sameDraft(a: IAiDraft, b: IAiDraft): boolean {
  return JSON.stringify(a) === JSON.stringify(b);
}

export function aiDraftChanged(saved: IAiDraft, draft: IAiDraft): boolean {
  return !sameDraft(saved, draft);
}

// ── Rules ───────────────────────────────────────────────────────────────────────────────────────

export type AiField = 'model' | 'base_url' | 'api_key_override';

/** The three field rules of 3.2 (items 6, 8, 9); checked only while the assistant is on. */
export function aiProblems(draft: IAiDraft): Partial<Record<AiField, string>> {
  const problems: Partial<Record<AiField, string>> = {};
  if (!draft.enabled) return problems;
  if (draft.provider !== 'anthropic' && !draft.model.trim()) problems.model = 'Enter a model name.';
  if (draft.provider === 'openai_compatible') {
    if (!/^https:\/\/\S+$/i.test(draft.base_url.trim())) problems.base_url = "Enter the service's https address.";
    if (!draft.api_key_override.trim()) problems.api_key_override = "Enter the service's key here.";
  }
  return problems;
}

/** A field's message from a 422's `details.fields`, whichever way the server spells the name. */
export function serverProblem(fields: Record<string, string>, name: string): string | undefined {
  for (const [key, message] of Object.entries(fields)) {
    if (key === name || key.endsWith(`.${name}`)) return message;
  }
  return undefined;
}

// ── What Save sends ─────────────────────────────────────────────────────────────────────────────

export interface IAiSettingsBody {
  selected_provider?: string;
  /** A new key, or null to remove the stored one. */
  provider_keys?: Record<string, string | null>;
  assistant?: Record<string, string | boolean | null>;
}

/** Only what changed: PUT /ai/settings keeps every field it isn't sent (6.2). */
export function aiChanges(saved: IAiDraft, draft: IAiDraft): IAiSettingsBody {
  const body: IAiSettingsBody = {};
  if (draft.selected_provider !== saved.selected_provider) body.selected_provider = draft.selected_provider;

  const keys: Record<string, string | null> = {};
  for (const [provider, value] of Object.entries(draft.keys)) {
    const before = saved.keys[provider] ?? '';
    if (value === before || value === STORED_MASK) continue;
    if (value.trim()) keys[provider] = value.trim();
    else if (before === STORED_MASK) keys[provider] = null;
  }
  if (Object.keys(keys).length > 0) body.provider_keys = keys;

  const assistant: Record<string, string | boolean | null> = {};
  const plain = [
    'enabled',
    'provider',
    'model',
    'anthropic_workspace_id',
    'base_url',
    'raw_sql',
    'answer_mode'
  ] as const;
  for (const field of plain) {
    if (draft[field] !== saved[field]) {
      const value = draft[field];
      assistant[field] = typeof value === 'string' ? value.trim() : value;
    }
  }
  if (draft.api_key_override !== saved.api_key_override && draft.api_key_override !== STORED_MASK) {
    assistant.api_key_override = draft.api_key_override.trim() || null;
  }
  if (Object.keys(assistant).length > 0) body.assistant = assistant;
  return body;
}

/** What the dialog starts from when GET /ai/settings can't be read (a member without either right). */
export function defaultAiSettings(): IAiSettings {
  return {
    selected_provider: 'openai',
    providers: KEY_PROVIDERS.map(({ value, label }) => ({
      provider: value,
      label,
      key_set: false,
      key_last4: null,
      set_at: null
    })),
    assistant: {
      enabled: false,
      provider: 'anthropic',
      model: '',
      anthropic_workspace_id: '',
      base_url: '',
      api_key_override_set: false,
      raw_sql: 'off',
      answer_mode: 'explore',
      voice: true
    },
    default_model: ''
  };
}
