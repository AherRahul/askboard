/**
 * Settings > Governance & guardrails, /app/settings/governance (plan 07, 3.17 and 4.11), two cards:
 *
 *   1. Query limits: statement timeout, default data freshness, and the row limit ceiling (a switch;
 *      the number shows once it is on).
 *   2. Python editor and history limits: the sandbox's timeout, memory and result rows, then how long run history,
 *      audit entries and import versions are kept.
 *
 * Changes wait in a draft behind the Unsaved changes bar; Save stays disabled while a value is out of range and
 * sends PUT /workspace/settings with the changed keys. Shortening a retention asks first, because the next clean-up
 * deletes the older entries for good. Without Organization Profile (manage) everything is read-only.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Clock, Server, SlidersHorizontal } from 'lucide-react';
import { ReactElement, ReactNode, useEffect, useState } from 'react';
import { api, unwrap } from '../../shared/api/client';
import { Select, Switch } from '../../shared/ui/controls';
import { FieldError, FieldLabel, TextInput } from '../../shared/ui/field';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { ConfirmDialog } from '../dashboards/editor-dialogs';
import { useSession } from '../session/session';
import {
  freshnessHelp,
  freshnessOptions,
  GovernanceDraft,
  governanceChanges,
  governanceDraftFrom,
  governanceProblems,
  NUMBER_FIELDS,
  NumberKey,
  PYTHON_FIELDS,
  RETENTION_FIELDS,
  SETTINGS_QUERY,
  shortenedRetention
} from './governance-logic';
import SectionCard, { GroupLabel } from './section-card';
import { useUnsavedBar } from './settings-frame';
import { hasChanges } from './settings-logic';

// ── Building blocks ─────────────────────────────────────────────────────────────────────────────

/** A bordered sub-card inside card 1: title, description, an icon or switch at the right, then its body. */
function Guardrail({
  id,
  title,
  description,
  aside,
  children
}: {
  id: string;
  title: string;
  description: string;
  aside: ReactNode;
  children: ReactNode;
}): ReactElement {
  return (
    <div id={id} className="min-w-0 rounded-xl border border-gray-200 p-4 sm:p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="text-sm font-bold text-gray-900">{title}</h3>
          <p className="mt-0.5 text-[0.8125rem] text-gray-500">{description}</p>
        </div>
        <div className="flex-none text-gray-500">{aside}</div>
      </div>
      <div className="mt-4">{children}</div>
    </div>
  );
}

function NumberField({
  name,
  value,
  error,
  disabled,
  onChange,
  bare = false
}: {
  name: NumberKey;
  value: string;
  error?: string;
  disabled: boolean;
  onChange: (value: string) => void;
  /** No wrapping id: the caller's box carries the Search settings anchor. */
  bare?: boolean;
}): ReactElement {
  const field = NUMBER_FIELDS[name];
  const inputId = `governance-${name}`;
  return (
    <div id={bare ? undefined : field.anchor} className="min-w-0">
      <FieldLabel htmlFor={inputId}>{field.label}</FieldLabel>
      <TextInput
        id={inputId}
        inputMode="numeric"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        disabled={disabled}
        invalid={Boolean(error)}
        aria-describedby={error ? `${inputId}-error` : undefined}
      />
      <FieldError id={`${inputId}-error`}>{error}</FieldError>
    </div>
  );
}

// ── The page ────────────────────────────────────────────────────────────────────────────────────

export default function GovernancePage(): ReactElement {
  const { can } = useSession();
  const canManage = can('organization.manage');
  const queryClient = useQueryClient();
  const settings = useQuery({ queryKey: SETTINGS_QUERY, queryFn: () => unwrap(api.GET('/api/v2/workspace/settings')) });

  const saved = settings.data ? governanceDraftFrom(settings.data) : null;
  const [draft, setDraft] = useState<GovernanceDraft | null>(null);
  const [confirmDays, setConfirmDays] = useState<number | null>(null);
  // The draft starts from the saved values and follows them until the person changes something.
  useEffect(() => {
    if (saved && (!draft || !hasChanges(saved, draft))) setDraft(saved);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [settings.data]);

  const save = useMutation({
    mutationFn: (changes: { key: string; value: string }[]) =>
      unwrap(api.PUT('/api/v2/workspace/settings', { body: changes })),
    onSuccess: (rows) => {
      queryClient.setQueryData(SETTINGS_QUERY, rows);
      setDraft(governanceDraftFrom(rows));
      toast.success('Settings saved');
    },
    onError: (error) => toast.error(error)
  });

  const problems = draft ? governanceProblems(draft) : {};
  const valid = Object.keys(problems).length === 0;
  const dirty = Boolean(canManage && saved && draft && hasChanges(saved, draft));

  const send = (): void => {
    if (saved && draft) save.mutate(governanceChanges(saved, draft));
  };

  useUnsavedBar({
    dirty,
    saving: save.isPending,
    canSave: valid,
    onSave: () => {
      if (!saved || !draft || !valid) return;
      const days = shortenedRetention(saved, draft);
      if (days !== null) setConfirmDays(days);
      else send();
    },
    onDiscard: () => setDraft(saved)
  });

  if (!draft) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-80 w-full rounded-2xl" />
        <Skeleton className="h-64 w-full rounded-2xl" />
      </div>
    );
  }

  const set = (key: keyof GovernanceDraft, value: string): void =>
    setDraft((current) => (current ? { ...current, [key]: value } : current));
  const disabled = !canManage;
  const rowsOn = draft.max_rows_enabled === 'true';

  return (
    <div className="space-y-4">
      <SectionCard
        icon={SlidersHorizontal}
        title="Query limits"
        subtitle="Firm limits for the SQL editor, direct queries and board tiles, so no single query can tie up the server."
      >
        <div className="grid items-start gap-4 lg:grid-cols-2">
          <Guardrail
            id="setting-query-timeout"
            title="Statement Timeout Limit"
            description="The longest a query may run before the server stops it."
            aside={<Clock className="h-5 w-5" aria-hidden />}
          >
            <NumberField
              bare
              name="query_timeout_seconds"
              value={draft.query_timeout_seconds}
              error={problems.query_timeout_seconds}
              disabled={disabled}
              onChange={(value) => set('query_timeout_seconds', value)}
            />
            <p className="mt-3 text-xs leading-relaxed text-gray-500">
              Applied to each database session (for example Postgres{' '}
              <code className="font-mono text-gray-900">statement_timeout</code>, MySQL{' '}
              <code className="font-mono text-gray-900">MAX_EXECUTION_TIME</code>). Range: 1s to 3,600s.
            </p>
          </Guardrail>

          <Guardrail
            id="setting-default-freshness"
            title="Default Data Freshness"
            description="How long a live chart's result is cached for everyone before its query runs again. A dataset or chart can override it."
            aside={<Clock className="h-4 w-4" aria-hidden />}
          >
            <Select
              aria-label="Default Data Freshness"
              value={draft.default_freshness}
              options={freshnessOptions()}
              onChange={(value) => set('default_freshness', value)}
              disabled={disabled}
            />
            <p className="mt-2 text-xs text-gray-500">{freshnessHelp(draft.default_freshness)}</p>
            <p className="mt-3 text-xs leading-relaxed text-gray-500">
              This doesn&apos;t apply to imported datasets. Their charts show the latest import and update when it is
              refreshed.
            </p>
          </Guardrail>

          <Guardrail
            id="setting-max-rows"
            title="Maximum Row Return Limit"
            description="The most rows one query may return, so neither the browser nor the server runs out of memory."
            aside={
              <Switch
                label="Maximum Row Return Limit"
                checked={rowsOn}
                onChange={(on) => set('max_rows_enabled', on ? 'true' : 'false')}
                disabled={disabled}
              />
            }
          >
            {rowsOn ? (
              <>
                <NumberField
                  bare
                  name="max_rows"
                  value={draft.max_rows}
                  error={problems.max_rows}
                  disabled={disabled}
                  onChange={(value) => set('max_rows', value)}
                />
                <p className="mt-2 text-xs text-gray-500">
                  Queries return at most this many rows. The SQL editor notes when pages are limited.
                </p>
              </>
            ) : (
              <p className="rounded-lg border border-gray-200 bg-gray-50 px-3.5 py-3 text-[0.8125rem] text-gray-600">
                <strong className="font-bold text-gray-900">No row limit</strong> is set for the workspace. Queries
                return as many rows as the dataset&apos;s own limit or the database&apos;s default allows.
              </p>
            )}
          </Guardrail>
        </div>
      </SectionCard>

      <SectionCard
        icon={Server}
        title="Python editor and history limits"
        subtitle="Limits for the Python editor's sandboxed runs, and how long history is kept."
      >
        <GroupLabel>Python editor sandbox</GroupLabel>
        <div className="grid items-start gap-4 md:grid-cols-3">
          {PYTHON_FIELDS.map((key) => (
            <NumberField
              key={key}
              name={key}
              value={draft[key]}
              error={problems[key]}
              disabled={disabled}
              onChange={(value) => set(key, value)}
            />
          ))}
        </div>
        <div className="my-5 border-t border-gray-200" />
        <GroupLabel>How long history is kept</GroupLabel>
        <div className="grid items-start gap-4 md:grid-cols-3">
          {RETENTION_FIELDS.map((key) => (
            <NumberField
              key={key}
              name={key}
              value={draft[key]}
              error={problems[key]}
              disabled={disabled}
              onChange={(value) => set(key, value)}
            />
          ))}
        </div>
      </SectionCard>

      {confirmDays !== null && (
        <ConfirmDialog
          title="Shorten retention?"
          body={`Entries older than ${confirmDays.toLocaleString('en-US')} days are deleted for good at the next clean-up. Export them first if you need them.`}
          confirm="Shorten"
          onConfirm={() => {
            setConfirmDays(null);
            send();
          }}
          onClose={() => setConfirmDays(null)}
        />
      )}
    </div>
  );
}
