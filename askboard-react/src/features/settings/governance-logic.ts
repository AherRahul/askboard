/**
 * Settings > Governance & guardrails (plan 07, 3.17 and 4.11): the keys, their ranges and the rules the page
 * applies before PUT /workspace/settings, kept apart from the page so they can be tested.
 *
 * GET /workspace/settings sends every registered key with its default filled in, so nothing here repeats a
 * default; the ranges mirror the server's registry (app/governance/settings.py), which checks them again.
 */

/** GET /workspace/settings' cache; the Security & access section reads the same one. */
export const SETTINGS_QUERY = ['workspace', 'settings'];

/** A setting row as the server sends it. */
export interface ISettingRow {
  key: string;
  value?: string | null;
}

export type NumberKey =
  | 'query_timeout_seconds'
  | 'max_rows'
  | 'python_timeout_seconds'
  | 'python_memory_mb'
  | 'python_max_result_rows'
  | 'query_history_retention_days'
  | 'audit_log_retention_days'
  | 'import_version_retention';

export type GovernanceKey = NumberKey | 'default_freshness' | 'max_rows_enabled';

export interface INumberField {
  key: NumberKey;
  label: string;
  min: number;
  max: number;
  /** The field's id on the page, for Search settings. */
  anchor: string;
}

/** The Python editor's platform ceilings (phase 11/12 make them per plan; the trial plan's are 10 s and 512 MB). */
export const PYTHON_TIMEOUT_MAX = 10;
export const PYTHON_MEMORY_MAX = 512;

export const NUMBER_FIELDS: Record<NumberKey, INumberField> = {
  query_timeout_seconds: {
    key: 'query_timeout_seconds',
    label: 'Timeout (seconds)',
    min: 1,
    max: 3600,
    anchor: 'setting-query-timeout'
  },
  max_rows: { key: 'max_rows', label: 'Row limit', min: 1, max: 1_000_000, anchor: 'setting-max-rows' },
  python_timeout_seconds: {
    key: 'python_timeout_seconds',
    label: 'Execution Timeout (seconds)',
    min: 1,
    max: PYTHON_TIMEOUT_MAX,
    anchor: 'setting-python-timeout'
  },
  python_memory_mb: {
    key: 'python_memory_mb',
    label: 'Memory Ceiling (MB)',
    min: 128,
    max: PYTHON_MEMORY_MAX,
    anchor: 'setting-python-memory'
  },
  python_max_result_rows: {
    key: 'python_max_result_rows',
    label: 'Max Result Rows',
    min: 1,
    max: 1_000_000,
    anchor: 'setting-python-rows'
  },
  query_history_retention_days: {
    key: 'query_history_retention_days',
    label: 'Run History Retention (days)',
    min: 1,
    max: 3650,
    anchor: 'setting-query-history-retention'
  },
  audit_log_retention_days: {
    key: 'audit_log_retention_days',
    label: 'Audit Trail Retention (days)',
    min: 30,
    max: 3650,
    anchor: 'setting-audit-retention'
  },
  import_version_retention: {
    key: 'import_version_retention',
    label: 'Import Version Retention',
    min: 1,
    max: 50,
    anchor: 'setting-import-versions'
  }
};

export const PYTHON_FIELDS: NumberKey[] = ['python_timeout_seconds', 'python_memory_mb', 'python_max_result_rows'];
export const RETENTION_FIELDS: NumberKey[] = [
  'query_history_retention_days',
  'audit_log_retention_days',
  'import_version_retention'
];

/** Default Data Freshness (4.11); "standard" is the product default and carries " · default" in the select. */
export const FRESHNESS_OPTIONS = [
  { value: 'realtime', label: 'Real-time (1 min)', help: 'Updates every minute. For data that changes by the minute.' },
  { value: 'standard', label: 'Standard (5 min)', help: 'Updates every 5 minutes. Suits most boards.' },
  { value: 'hourly', label: 'Hourly (1 hour)', help: 'Updates every hour.' },
  { value: 'daily', label: 'Daily (24 hours)', help: 'Updates once a day.' },
  { value: 'always_fresh', label: 'Always fresh', help: 'Runs every time. Slowest.' }
] as const;

export const DEFAULT_FRESHNESS = 'standard';

export function freshnessOptions(): { value: string; label: string }[] {
  return FRESHNESS_OPTIONS.map(({ value, label }) => ({
    value,
    label: value === DEFAULT_FRESHNESS ? `${label} · default` : label
  }));
}

export const freshnessHelp = (value: string): string =>
  FRESHNESS_OPTIONS.find((option) => option.value === value)?.help ?? '';

// ── The draft ───────────────────────────────────────────────────────────────────────────────────

/** The page's values as typed: numbers stay text until saved, so a half-typed value can be shown and checked. */
export type GovernanceDraft = Record<GovernanceKey, string>;

export const GOVERNANCE_KEYS: GovernanceKey[] = [
  'query_timeout_seconds',
  'default_freshness',
  'max_rows_enabled',
  'max_rows',
  ...PYTHON_FIELDS,
  ...RETENTION_FIELDS
];

export function governanceDraftFrom(rows: ISettingRow[]): GovernanceDraft {
  const values = new Map(rows.map((row) => [row.key, row.value ?? '']));
  return Object.fromEntries(GOVERNANCE_KEYS.map((key) => [key, values.get(key) ?? ''])) as GovernanceDraft;
}

const formatNumber = (value: number): string => value.toLocaleString('en-US');

/** The red line under a number field: not a whole number, or out of its range (the server's wording). */
export function numberProblem(field: INumberField, text: string): string | undefined {
  const trimmed = text.trim();
  if (!/^\d+$/.test(trimmed)) return 'Enter a whole number.';
  const value = Number(trimmed);
  if (value < field.min || value > field.max)
    return `Use a value from ${formatNumber(field.min)} to ${formatNumber(field.max)}.`;
  return undefined;
}

/** Every field's problem; the row limit counts only while the ceiling is switched on. */
export function governanceProblems(draft: GovernanceDraft): Partial<Record<NumberKey, string>> {
  const problems: Partial<Record<NumberKey, string>> = {};
  (Object.keys(NUMBER_FIELDS) as NumberKey[]).forEach((key) => {
    if (key === 'max_rows' && draft.max_rows_enabled !== 'true') return;
    const problem = numberProblem(NUMBER_FIELDS[key], draft[key]);
    if (problem) problems[key] = problem;
  });
  return problems;
}

/** What Save sends: the changed keys, numbers without stray spaces or leading zeros. */
export function governanceChanges(
  saved: GovernanceDraft,
  draft: GovernanceDraft
): { key: GovernanceKey; value: string }[] {
  const clean = (key: GovernanceKey, value: string): string =>
    key in NUMBER_FIELDS && /^\s*\d+\s*$/.test(value) ? String(Number(value)) : value;
  return GOVERNANCE_KEYS.filter((key) => clean(key, saved[key]) !== clean(key, draft[key])).map((key) => ({
    key,
    value: clean(key, draft[key])
  }));
}

/**
 * Shortening a day-based retention deletes older entries for good at the next clean-up (3.17), so Save asks first.
 * The shortest new value, or null when no retention got shorter.
 */
export function shortenedRetention(saved: GovernanceDraft, draft: GovernanceDraft): number | null {
  const shorter = (['query_history_retention_days', 'audit_log_retention_days'] as const)
    .filter((key) => Number(draft[key]) < Number(saved[key]))
    .map((key) => Number(draft[key]));
  return shorter.length ? Math.min(...shorter) : null;
}
