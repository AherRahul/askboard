/**
 * Workspace policy (plan 09, 3.11 to 3.14), for Manage AI Connectors only. One card:
 *
 *   header      shield icon, "Workspace MCP policy", Discard and Save (pale until something changes)
 *   switches    Allow AI connectors (the kill switch), Let CLI and desktop apps sign in, Allow admin tools
 *   selects     Let AI clients run their own SQL (Off, Allowed where no access rule applies); How AI edits are handled
 *   grids       Toolsets AI clients can use, Access levels AI clients can have, Toolsets a new connection starts
 *               with (Core and Read locked; Workspace admin and Admin faded while admin tools are off; a default
 *               that isn't allowed above is unticked and disabled)
 *   limits      client hosts, report domains and turned-off tools typed comma-separated (sent as lists), the daily
 *               call cap and the three lifetimes (whole numbers within their ranges)
 *
 * Save sends only what changed plus `version` to PUT /mcp/settings. Field errors from a 422 show under their
 * fields; a 409 (someone else saved) offers "Reload". The page asks before a section change drops unsaved edits,
 * and the settings frame guards leaving the page.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { RotateCw, ShieldCheck } from 'lucide-react';
import { ReactElement, ReactNode, useEffect, useMemo, useState } from 'react';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Select, Switch } from '../../shared/ui/controls';
import { FieldError, FieldHelp, FieldLabel } from '../../shared/ui/field';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { useUnsavedBar } from '../settings/settings-frame';
import { getPolicy, MCP_QUERY, POLICY_QUERY, putPolicy } from './mcp-api';
import {
  allowedScopeCard,
  allowedToolsetCard,
  defaultToolsetCard,
  IPolicyDraft,
  LEVELS,
  ListField,
  NumberField,
  policyChanges,
  policyDirty,
  policyDraftFrom,
  policyProblems,
  RAW_SQL_OPTIONS,
  scopeOf,
  setAllowedToolset,
  toggled,
  WRITE_POLICY_OPTIONS
} from './mcp-logic';
import { CardGrid, HeaderIcon } from './mcp-ui';
import type { IMcpOverview, IMcpPolicy, RawSqlMode, WritePolicy } from './mcp-types';

const SCOPE_ORDER = ['aidv:read', 'aidv:write', 'aidv:admin'];

function SwitchCard({
  id,
  title,
  text,
  checked,
  onChange
}: {
  id: string;
  title: string;
  text: string;
  checked: boolean;
  onChange: (on: boolean) => void;
}): ReactElement {
  return (
    <div id={id} className="flex min-w-0 items-start justify-between gap-3 rounded-xl border border-gray-200 p-4">
      <div className="min-w-0">
        <p className="text-sm font-semibold text-gray-900">{title}</p>
        <p className="mt-0.5 text-xs leading-snug text-gray-500">{text}</p>
      </div>
      <Switch label={title} checked={checked} onChange={onChange} />
    </div>
  );
}

function TextSetting({
  id,
  label,
  value,
  placeholder,
  help,
  error,
  numeric = false,
  onChange
}: {
  id: string;
  label: string;
  value: string;
  placeholder?: string;
  help?: ReactNode;
  error?: string;
  numeric?: boolean;
  onChange: (value: string) => void;
}): ReactElement {
  const inputId = `${id}-input`;
  return (
    <div id={id} className="min-w-0">
      <FieldLabel htmlFor={inputId}>{label}</FieldLabel>
      <input
        id={inputId}
        value={value}
        placeholder={placeholder}
        inputMode={numeric ? 'numeric' : undefined}
        aria-invalid={Boolean(error) || undefined}
        onChange={(event) => onChange(event.target.value)}
        className={`h-11 w-full text-[0.9375rem] ${error ? '!border-red-500' : ''}`}
      />
      {error ? <FieldError>{error}</FieldError> : help ? <FieldHelp>{help}</FieldHelp> : null}
    </div>
  );
}

function PolicySkeleton(): ReactElement {
  return (
    <div className="mt-5 flex flex-col gap-4">
      <div className="grid gap-3 lg:grid-cols-3">
        {Array.from({ length: 3 }, (_, index) => (
          <Skeleton key={index} className="h-20 w-full rounded-xl" />
        ))}
      </div>
      <Skeleton className="h-16 w-full" />
      <Skeleton className="h-60 w-full rounded-xl" />
    </div>
  );
}

export default function PolicySection({
  overview,
  onDirty
}: {
  overview: IMcpOverview;
  /** The page asks before a section change drops unsaved edits (3.3). */
  onDirty: (dirty: boolean) => void;
}): ReactElement {
  const queryClient = useQueryClient();
  const policy = useQuery({ queryKey: POLICY_QUERY, queryFn: getPolicy });
  const saved = policy.data ?? null;
  const [draft, setDraft] = useState<IPolicyDraft | null>(null);
  const [serverFields, setServerFields] = useState<Record<string, string>>({});
  const [stale, setStale] = useState<string | null>(null);

  // The draft starts from the saved policy and follows it until the person changes something.
  useEffect(() => {
    if (saved && (!draft || !policyDirty(saved, draft))) setDraft(policyDraftFrom(saved));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [saved]);

  const save = useMutation({
    mutationFn: (body: Partial<IMcpPolicy>) => putPolicy(body),
    onSuccess: (reply) => {
      queryClient.setQueryData(POLICY_QUERY, reply);
      setDraft(policyDraftFrom(reply));
      setServerFields({});
      setStale(null);
      toast.success('Saved the AI connectors policy.');
      // The banner, the dialogs' choices and every list follow the new policy.
      void queryClient.invalidateQueries({ queryKey: MCP_QUERY });
    },
    onError: (error) => {
      if (error instanceof ApiError && error.code === 'stale_settings') {
        setStale(error.message);
        return;
      }
      if (error instanceof ApiError) setServerFields(error.fields);
      toast.error(error);
    }
  });

  const problems = useMemo(() => (draft ? policyProblems(draft) : {}), [draft]);
  const dirty = Boolean(saved && draft && policyDirty(saved, draft));
  const valid = Object.keys(problems).length === 0;

  const onSave = (): void => {
    if (!saved || !draft || !valid) return;
    save.mutate({ ...policyChanges(saved, draft), version: saved.version });
  };
  const onDiscard = (): void => {
    if (saved) setDraft(policyDraftFrom(saved));
    setServerFields({});
  };
  const reload = async (): Promise<void> => {
    const fresh = await policy.refetch();
    if (fresh.data) setDraft(policyDraftFrom(fresh.data));
    setServerFields({});
    setStale(null);
  };

  useUnsavedBar({ dirty, saving: save.isPending, canSave: valid, ownButtons: true, onSave, onDiscard });
  useEffect(() => onDirty(dirty), [dirty, onDirty]);
  useEffect(() => () => onDirty(false), [onDirty]);

  const change = (patch: Partial<IPolicyDraft>): void => {
    setDraft((current) => (current ? { ...current, ...patch } : current));
    const keys = Object.keys(patch);
    if (keys.some((key) => serverFields[key])) {
      setServerFields((current) => Object.fromEntries(Object.entries(current).filter(([key]) => !keys.includes(key))));
    }
  };
  const fieldError = (field: string): string | undefined =>
    problems[field as NumberField] ?? serverFields[field] ?? undefined;

  const catalogue = overview.toolsets;
  const order = catalogue.map((toolset) => toolset.key);
  const levels = LEVELS.map((level) => ({
    ...level,
    description: overview.member?.levels.find((item) => item.key === level.key)?.description ?? level.description
  }));

  return (
    <section className="rounded-2xl border border-gray-200 bg-white p-5 sm:p-6">
      <header className="flex flex-wrap items-start gap-3">
        <HeaderIcon>
          <ShieldCheck className="h-5 w-5" aria-hidden />
        </HeaderIcon>
        <div className="min-w-0 flex-1 basis-[15rem]">
          <h2 className="text-base font-bold text-gray-900">Workspace MCP policy</h2>
          <p className="mt-0.5 text-[0.8125rem] text-gray-500">
            Applies to every member&apos;s keys and connections. AI clients never get more than the member&apos;s own
            rights.
          </p>
        </div>
        <div className="flex flex-none items-center gap-2">
          <Button variant="outline" size="sm" onClick={onDiscard} disabled={!dirty || save.isPending}>
            Discard
          </Button>
          <Button size="sm" onClick={onSave} disabled={!dirty || !valid} loading={save.isPending}>
            Save
          </Button>
        </div>
      </header>

      {stale && (
        <div
          role="alert"
          className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-amber-600/40 bg-amber-50 px-4 py-3"
        >
          <p className="min-w-0 text-sm text-amber-800">{stale}</p>
          <Button size="sm" variant="outline" onClick={() => void reload()}>
            <RotateCw className="h-3.5 w-3.5" aria-hidden />
            Reload
          </Button>
        </div>
      )}

      {policy.isError ? (
        <p role="alert" className="mt-5 text-sm text-gray-600">
          {policy.error.message}
        </p>
      ) : !draft ? (
        <PolicySkeleton />
      ) : (
        <div className="mt-5 flex flex-col gap-6">
          <div className="grid gap-3 lg:grid-cols-3">
            <SwitchCard
              id="setting-mcp-enabled"
              title="Allow AI connectors"
              text="Turns the MCP server on or off for this whole workspace."
              checked={draft.enabled}
              onChange={(on) => change({ enabled: on })}
            />
            <SwitchCard
              id="setting-mcp-loopback"
              title="Let CLI and desktop apps sign in"
              text="OAuth clients that sign in through localhost (Claude Code, Gemini CLI)."
              checked={draft.allow_loopback_clients}
              onChange={(on) => change({ allow_loopback_clients: on })}
            />
            <SwitchCard
              id="setting-mcp-admin-tools"
              title="Allow admin tools"
              text="Members, roles and access rule tools - still only for members who hold those rights."
              checked={draft.admin_tools_enabled}
              onChange={(on) => change({ admin_tools_enabled: on })}
            />
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <div id="setting-mcp-raw-sql" className="min-w-0">
              <FieldLabel htmlFor="mcp-raw-sql">Let AI clients run their own SQL</FieldLabel>
              <Select
                id="mcp-raw-sql"
                value={draft.raw_sql_mode}
                options={RAW_SQL_OPTIONS}
                onChange={(value) => change({ raw_sql_mode: value as RawSqlMode })}
              />
              {fieldError('raw_sql_mode') ? (
                <FieldError>{fieldError('raw_sql_mode')}</FieldError>
              ) : (
                <FieldHelp>Refused on any connection where an access rule applies to the member.</FieldHelp>
              )}
            </div>
            <div id="setting-mcp-write-policy" className="min-w-0">
              <FieldLabel htmlFor="mcp-write-policy">How AI edits are handled</FieldLabel>
              <Select
                id="mcp-write-policy"
                value={draft.write_policy}
                options={WRITE_POLICY_OPTIONS}
                onChange={(value) => change({ write_policy: value as WritePolicy })}
              />
              {fieldError('write_policy') ? (
                <FieldError>{fieldError('write_policy')}</FieldError>
              ) : (
                <FieldHelp>Sharing, deleting and sending to other people need approval whichever you pick.</FieldHelp>
              )}
            </div>
          </div>

          <CardGrid
            id="setting-mcp-allowed-toolsets"
            label="Toolsets AI clients can use"
            help="A ceiling for every key and connected app, however much its owner asks for or their role allows. Switching a toolset off takes it from all connections straight away. Nothing is deleted: switch it back on and they have it again."
            layout="three"
            cards={catalogue.map((toolset) => allowedToolsetCard(toolset, draft))}
            error={fieldError('allowed_toolsets')}
            onChange={(key, on) => {
              setDraft((current) => (current ? setAllowedToolset(current, key, on, order) : current));
            }}
          />

          <CardGrid
            id="setting-mcp-allowed-scopes"
            label="Access levels AI clients can have"
            layout="three"
            cards={levels.map((level) => allowedScopeCard(level, draft))}
            error={fieldError('allowed_scopes')}
            onChange={(key, on) =>
              change({ allowed_scopes: toggled(draft.allowed_scopes, scopeOf(key), on, SCOPE_ORDER) })
            }
          />

          <CardGrid
            id="setting-mcp-default-toolsets"
            label="Toolsets a new connection starts with"
            layout="three"
            cards={catalogue.map((toolset) => defaultToolsetCard(toolset, draft))}
            error={fieldError('default_toolsets')}
            onChange={(key, on) => change({ default_toolsets: toggled(draft.default_toolsets, key, on, order) })}
          />

          <div className="grid gap-x-4 gap-y-5 md:grid-cols-2">
            {(
              [
                {
                  field: 'allowed_client_hosts',
                  id: 'setting-mcp-client-hosts',
                  label: 'Extra allowed client hosts',
                  placeholder: 'ai.example.com',
                  help: 'Redirect hosts allowed besides Claude, ChatGPT and Gemini. Comma-separated.'
                },
                {
                  field: 'report_allowed_domains',
                  id: 'setting-mcp-report-domains',
                  label: 'Email domains for AI-made digests',
                  placeholder: 'partner.example',
                  help: 'Your own domain is always allowed. Sending outside it still needs approval.'
                },
                {
                  field: 'disabled_tools',
                  id: 'setting-mcp-disabled-tools',
                  label: 'Turned-off tools',
                  placeholder: 'run_sql, delete_dashboard',
                  help: 'Names of tools AI clients are blocked from calling here, separated by commas.'
                }
              ] as { field: ListField; id: string; label: string; placeholder: string; help: string }[]
            ).map((item) => (
              <TextSetting
                key={item.field}
                id={item.id}
                label={item.label}
                value={draft[item.field]}
                placeholder={item.placeholder}
                help={item.help}
                error={fieldError(item.field)}
                onChange={(value) => change({ [item.field]: value } as Partial<IPolicyDraft>)}
              />
            ))}
            <TextSetting
              id="setting-mcp-daily-cap"
              label="Daily tool call limit per connection"
              value={draft.daily_tool_call_cap}
              help="0 means no cap."
              error={fieldError('daily_tool_call_cap')}
              numeric
              onChange={(value) => change({ daily_tool_call_cap: value })}
            />
          </div>

          <div className="grid gap-x-4 gap-y-5 md:grid-cols-3">
            {(
              [
                { field: 'pat_max_days', id: 'setting-mcp-pat-days', label: 'Personal key lifetime (days, max)' },
                {
                  field: 'access_token_minutes',
                  id: 'setting-mcp-token-minutes',
                  label: 'Sign-in token lifetime (minutes)'
                },
                { field: 'refresh_token_days', id: 'setting-mcp-refresh-days', label: 'Stay signed in for (days)' }
              ] as { field: NumberField; id: string; label: string }[]
            ).map((item) => (
              <TextSetting
                key={item.field}
                id={item.id}
                label={item.label}
                value={draft[item.field]}
                error={fieldError(item.field)}
                numeric
                onChange={(value) => change({ [item.field]: value } as Partial<IPolicyDraft>)}
              />
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
