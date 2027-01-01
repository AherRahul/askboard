/**
 * Settings > Security & access, /app/settings/security (plan 07, 3.18), three cards:
 *
 *   1. Require two-step sign-in: the switch (only once you use two-step yourself, in this sign-in), how
 *      many members have it on, and the orange "set it up for yourself first" line.
 *   2. Allowed Invite Domains: chips, the "@" input (Enter or "+ Add Domain"), "Edit as comma-separated
 *      list", and the Enforcement Policy note. Invitations and created users are checked by the server.
 *   3. Sign-in and sessions: email verification, minimum password length, idle timeout.
 *
 * Changes wait in a draft behind the Unsaved changes bar; one Save sends PUT /workspace/settings with what
 * changed, then PUT /workspace/two-step-policy when the switch moved. Without Organization Profile
 * (manage) everything is read-only.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { Globe, Lock, Plus, ShieldCheck, ShieldEllipsis, X } from 'lucide-react';
import { KeyboardEvent, ReactElement, ReactNode, useEffect, useState } from 'react';
import { api, ApiError, unwrap } from '../../shared/api/client';
import { Switch } from '../../shared/ui/controls';
import { FieldError, FieldLabel, TextInput } from '../../shared/ui/field';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { useSession } from '../session/session';
import UserSettingsDialog from '../shell/user-settings-dialog';
import { membersWithTwoStepText, TWO_STEP_QUERY } from '../two-step/two-step-logic';
import {
  cleanDomain,
  domainProblem,
  domainsText,
  fieldsFromServer,
  hasSecurityChanges,
  IDLE_MINUTES,
  ISecurityDraft,
  MIN_PASSWORD,
  parseDomains,
  SecurityField,
  securityChanges,
  securityDraftFrom,
  securityProblems
} from './security-logic';
import { useUnsavedBar } from './settings-frame';

const SETTINGS_QUERY = ['workspace', 'settings'];
const POLICY_QUERY = ['workspace', 'two-step-policy'];

const linkClass = 'font-semibold text-blue-600 hover:text-blue-700 disabled:text-gray-400';

// ── Building blocks ─────────────────────────────────────────────────────────────────────────────

function Card({
  id,
  icon: Icon,
  title,
  subtitle,
  aside,
  children
}: {
  id?: string;
  icon: typeof Lock;
  title: ReactNode;
  subtitle?: ReactNode;
  aside?: ReactNode;
  children?: ReactNode;
}): ReactElement {
  return (
    <section id={id} className="rounded-2xl border border-gray-200 bg-white p-5 sm:p-6">
      <header className="flex items-start gap-3">
        <span className="grid h-10 w-10 flex-none place-items-center rounded-full bg-highlight/45 text-blue-800">
          <Icon className="h-5 w-5" aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="text-base font-bold text-gray-900">{title}</h2>
          {subtitle && <div className="mt-0.5 text-[0.8125rem] text-gray-500">{subtitle}</div>}
        </div>
        {aside}
      </header>
      {children && <div className="mt-5">{children}</div>}
    </section>
  );
}

// ── Card 2: allowed invite domains ──────────────────────────────────────────────────────────────

function InviteDomains({
  domains,
  onChange,
  disabled,
  serverError
}: {
  domains: string[];
  onChange: (domains: string[]) => void;
  disabled: boolean;
  serverError?: string;
}): ReactElement {
  const [typed, setTyped] = useState('');
  const [error, setError] = useState<string>();
  const [asList, setAsList] = useState(false);
  const [listText, setListText] = useState('');

  const add = (): void => {
    const domain = cleanDomain(typed);
    if (!domain) return;
    const problem = domainProblem(domain, domains);
    setError(problem);
    if (problem) return;
    onChange([...domains, domain]);
    setTyped('');
  };
  const onKey = (event: KeyboardEvent<HTMLInputElement>): void => {
    if (event.key === 'Enter') {
      event.preventDefault();
      add();
    }
  };
  const openList = (): void => {
    setListText(domainsText(domains));
    setError(undefined);
    setAsList(true);
  };
  const closeList = (): void => {
    const { domains: parsed, problem } = parseDomains(listText);
    setError(problem);
    if (problem) return;
    onChange(parsed);
    setAsList(false);
  };

  return (
    <div>
      <p className="mb-2 text-xs font-bold tracking-wide text-gray-700 uppercase">Current allowed domains</p>
      {asList ? (
        <div>
          <label htmlFor="invite-domains-list" className="sr-only">
            Allowed domains, separated by commas
          </label>
          <textarea
            id="invite-domains-list"
            value={listText}
            onChange={(event) => setListText(event.target.value)}
            rows={3}
            placeholder="acme-retail.com, partner.com"
            className="w-full rounded-md font-mono text-sm"
            disabled={disabled}
            aria-invalid={Boolean(error) || undefined}
          />
          <FieldError>{error ?? serverError}</FieldError>
          <button type="button" onClick={closeList} className={clsx('mt-2 text-sm', linkClass)}>
            Done
          </button>
        </div>
      ) : (
        <>
          {domains.length === 0 ? (
            <div className="flex items-center gap-2 rounded-lg border border-dashed border-gray-300 px-4 py-3 text-[0.8125rem] text-gray-600">
              <Globe className="h-4 w-4 flex-none text-gray-500" aria-hidden />
              No domains listed, so people with any email address can be invited.
            </div>
          ) : (
            <ul
              className="flex flex-wrap gap-2 rounded-lg border border-dashed border-gray-300 px-3 py-3"
              aria-label="Allowed domains"
            >
              {domains.map((domain) => (
                <li
                  key={domain}
                  className="inline-flex items-center gap-1 rounded-full border border-gray-200 bg-gray-50 py-1 pr-1.5 pl-3 font-mono text-sm text-gray-900"
                >
                  @{domain}
                  {!disabled && (
                    <button
                      type="button"
                      aria-label={`Remove ${domain}`}
                      onClick={() => onChange(domains.filter((item) => item !== domain))}
                      className="grid h-5 w-5 place-items-center rounded-full text-gray-500 hover:bg-gray-200 hover:text-gray-900"
                    >
                      <X className="h-3.5 w-3.5" />
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
          <div className="mt-3 flex items-start gap-2">
            <div className="min-w-0 flex-1">
              <label htmlFor="invite-domain" className="sr-only">
                Domain to allow
              </label>
              <div className="relative">
                <span
                  className="pointer-events-none absolute top-1/2 left-3.5 z-10 -translate-y-1/2 font-mono text-sm text-gray-500"
                  aria-hidden
                >
                  @
                </span>
                <TextInput
                  id="invite-domain"
                  value={typed}
                  onChange={(event) => {
                    setTyped(event.target.value);
                    setError(undefined);
                  }}
                  onKeyDown={onKey}
                  placeholder="company.com (press Enter to add)"
                  className="!pl-8 font-mono text-sm"
                  invalid={Boolean(error)}
                  disabled={disabled}
                  spellCheck={false}
                  autoComplete="off"
                />
              </div>
              <FieldError>{error ?? serverError}</FieldError>
            </div>
            <button
              type="button"
              onClick={add}
              disabled={disabled || !typed.trim()}
              className="inline-flex h-11 flex-none items-center gap-1.5 rounded-md bg-gray-100 px-4 text-sm font-semibold text-gray-800 hover:bg-gray-200 disabled:text-gray-400"
            >
              <Plus className="h-4 w-4" aria-hidden />
              Add Domain
            </button>
          </div>
          {!disabled && (
            <button type="button" onClick={openList} className={clsx('mt-3 text-sm', linkClass)}>
              Edit as comma-separated list
            </button>
          )}
        </>
      )}
      <div className="mt-4 rounded-lg border border-blue-200 bg-highlight/30 px-4 py-3 text-[0.8125rem] leading-relaxed text-gray-700">
        <strong className="block text-blue-800">Enforcement Policy:</strong>
        Once you list allowed domains, inviting an address outside them fails at once with an access policy error.
      </div>
    </div>
  );
}

// ── The page ────────────────────────────────────────────────────────────────────────────────────

export default function SecurityPage(): ReactElement {
  const { can } = useSession();
  const canManage = can('organization.manage');
  const queryClient = useQueryClient();
  const settings = useQuery({ queryKey: SETTINGS_QUERY, queryFn: () => unwrap(api.GET('/api/v2/workspace/settings')) });
  const policy = useQuery({
    queryKey: POLICY_QUERY,
    queryFn: () => unwrap(api.GET('/api/v2/workspace/two-step-policy'))
  });
  const [userSettingsOpen, setUserSettingsOpen] = useState(false);
  const [errors, setErrors] = useState<Partial<Record<SecurityField, string>>>({});

  const saved = settings.data && policy.data ? securityDraftFrom(settings.data, policy.data) : null;
  const [draft, setDraft] = useState<ISecurityDraft | null>(null);
  // The draft starts from the saved values and follows them until the person changes something.
  useEffect(() => {
    if (saved && (!draft || !hasSecurityChanges(saved, draft))) setDraft(saved);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [settings.data, policy.data]);

  const save = useMutation({
    mutationFn: async (changes: ReturnType<typeof securityChanges>) => {
      if (changes.settings.length > 0) {
        const rows = await unwrap(api.PUT('/api/v2/workspace/settings', { body: changes.settings }));
        queryClient.setQueryData(SETTINGS_QUERY, rows);
      }
      if (changes.required !== undefined) {
        const next = await unwrap(
          api.PUT('/api/v2/workspace/two-step-policy', { body: { required: changes.required } })
        );
        queryClient.setQueryData(POLICY_QUERY, next);
      }
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: TWO_STEP_QUERY });
      toast.success('Settings saved');
    },
    onError: (error) => {
      const fields = error instanceof ApiError ? fieldsFromServer(error.fields) : {};
      if (Object.keys(fields).length > 0) setErrors(fields);
      else toast.error(error);
      // A part may have been saved before the failure: show the saved state as it now is.
      void queryClient.invalidateQueries({ queryKey: SETTINGS_QUERY });
      void queryClient.invalidateQueries({ queryKey: POLICY_QUERY });
    }
  });

  const dirty = Boolean(canManage && saved && draft && hasSecurityChanges(saved, draft));
  useUnsavedBar({
    dirty,
    saving: save.isPending,
    onSave: () => {
      if (!saved || !draft) return;
      const problems = securityProblems(draft);
      setErrors(problems);
      if (Object.keys(problems).length === 0) save.mutate(securityChanges(saved, draft));
    },
    onDiscard: () => {
      setErrors({});
      setDraft(saved);
    }
  });

  const set = <K extends keyof ISecurityDraft>(key: K, value: ISecurityDraft[K]): void => {
    setDraft((current) => (current ? { ...current, [key]: value } : current));
    if (key in errors) setErrors((current) => ({ ...current, [key]: undefined }));
  };

  const info = policy.data;
  // Requiring it needs two-step on for yourself and passed in this sign-in (the server checks the same).
  const canRequire = Boolean(info?.you_have_two_step && info.this_session_passed);
  const switchDisabled = !canManage || !draft || (!draft.required && !canRequire);

  return (
    <div className="space-y-4">
      <Card
        id="setting-two-step-required"
        icon={ShieldCheck}
        title="Require two-step sign-in"
        aside={
          draft ? (
            <Switch
              id="two-step-required"
              checked={draft.required}
              onChange={(on) => set('required', on)}
              disabled={switchDisabled}
              label="Require two-step sign-in"
            />
          ) : (
            <Skeleton className="h-6 w-11 rounded-full" />
          )
        }
        subtitle={
          <>
            <p>
              Every member types the code from their authenticator app when they sign in. Anyone who hasn&apos;t set it
              up yet is shown a QR code to scan with the app the next time they sign in.
            </p>
            {info ? (
              <>
                <p className="mt-1.5 text-gray-900" data-testid="two-step-count">
                  {membersWithTwoStepText(info.members_with_two_step, info.members)}
                </p>
                {!info.you_have_two_step ? (
                  <p className="mt-1.5 text-amber-700">
                    Turn on two-step sign-in for your own account first (
                    <button
                      type="button"
                      className="font-semibold underline hover:text-amber-800"
                      onClick={() => setUserSettingsOpen(true)}
                    >
                      your user settings
                    </button>
                    ), then you can require it for everyone.
                  </p>
                ) : (
                  !info.this_session_passed && (
                    <p className="mt-1.5 text-amber-700">
                      Sign out and sign in again with your code, then you can require it for everyone.
                    </p>
                  )
                )}
              </>
            ) : (
              <Skeleton className="mt-1.5 h-4 w-56" />
            )}
          </>
        }
      />

      <Card
        id="setting-invite-domains"
        icon={Lock}
        title="Allowed Invite Domains (Perimeter Security)"
        subtitle="Only allow invitations to email addresses at your company's or your partners' domains."
      >
        {draft ? (
          <InviteDomains
            domains={draft.domains}
            onChange={(domains) => set('domains', domains)}
            disabled={!canManage}
            serverError={errors.domains}
          />
        ) : (
          <Skeleton className="h-40 w-full" />
        )}
      </Card>

      <Card
        icon={ShieldEllipsis}
        title="Sign-in and sessions"
        subtitle="Sign-in rules for this workspace: password strength and how long an idle session lasts."
      >
        {draft ? (
          <div className="grid gap-5 md:grid-cols-3">
            <label
              id="setting-email-verification"
              htmlFor="require-email-verification"
              className="flex min-w-0 items-start justify-between gap-3 rounded-lg border border-gray-200 px-4 py-3.5"
            >
              <span className="text-sm font-semibold text-gray-900">Members must confirm their email</span>
              <Switch
                id="require-email-verification"
                checked={draft.requireEmail}
                onChange={(on) => set('requireEmail', on)}
                disabled={!canManage}
                label="Members must confirm their email"
              />
            </label>
            <div id="setting-min-password" className="min-w-0">
              <FieldLabel htmlFor="min-password-length">Minimum password length</FieldLabel>
              <TextInput
                id="min-password-length"
                type="number"
                inputMode="numeric"
                min={MIN_PASSWORD.low}
                max={MIN_PASSWORD.high}
                value={draft.minPassword}
                onChange={(event) => set('minPassword', event.target.value)}
                disabled={!canManage}
                invalid={Boolean(errors.minPassword)}
              />
              <FieldError>{errors.minPassword}</FieldError>
            </div>
            <div id="setting-idle-timeout" className="min-w-0">
              <FieldLabel htmlFor="idle-timeout">
                Idle session timeout (minutes; can only lower the platform limit)
              </FieldLabel>
              <TextInput
                id="idle-timeout"
                type="number"
                inputMode="numeric"
                min={IDLE_MINUTES.low}
                max={IDLE_MINUTES.high}
                value={draft.idleMinutes}
                onChange={(event) => set('idleMinutes', event.target.value)}
                disabled={!canManage}
                invalid={Boolean(errors.idleMinutes)}
              />
              <FieldError>{errors.idleMinutes}</FieldError>
            </div>
          </div>
        ) : (
          <Skeleton className="h-20 w-full" />
        )}
        <p className="mt-5 text-[0.8125rem] leading-relaxed text-gray-600">
          A member who is inactive for this long is signed out. Someone in several organizations gets the shortest
          timeout among them.
        </p>
      </Card>

      <UserSettingsDialog
        open={userSettingsOpen}
        onOpenChange={(open) => {
          setUserSettingsOpen(open);
          // Two-step may have just been turned on: the switch can come alive.
          if (!open) void queryClient.invalidateQueries({ queryKey: POLICY_QUERY });
        }}
      />
    </div>
  );
}
