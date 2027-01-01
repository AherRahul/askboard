/**
 * Settings > General & regional, /app/settings/general (plan 00, 3.22): the plan card (plan 12, 3.1), the workspace's
 * identity (name and address, read-only; number locale) and its regional standards (timezone, fiscal year start,
 * week start, currency).
 *
 * Changes wait in a draft until "Save changes" in the Unsaved changes bar, which sends only the changed
 * fields with PUT /workspace/preferences. Without Organization Profile (manage) the selects are disabled.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Building2, Copy, Gauge, Globe } from 'lucide-react';
import { ReactElement, ReactNode, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, Schemas, unwrap } from '../../shared/api/client';
import { SUPPORT_EMAIL } from '../../shared/brand';
import { workspaceAddress } from '../../shared/hosts';
import { Select } from '../../shared/ui/controls';
import { FieldLabel } from '../../shared/ui/field';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import PlanCard from '../plans/plan-card';
import { useSession } from '../session/session';
import { usePreferences } from '../shell/app-layout';
import CurrencySelect from './currency-select';
import { FX_KEY } from './fx-api';
import { useUnsavedBar } from './settings-frame';
import { changedFields, hasChanges } from './settings-logic';

type Preferences = Schemas['PreferencesOut'];

/** The fields this page edits. */
interface IRegional {
  locale: string;
  timezone: string;
  fiscal_start: number;
  week_start: number;
  currency: string;
}

function regionalOf(preferences: Preferences): IRegional {
  const { locale, timezone, fiscal_start, week_start, currency } = preferences;
  return { locale, timezone, fiscal_start, week_start, currency };
}

// ── Building blocks ─────────────────────────────────────────────────────────────────────────────

function SettingsCard({ id, icon: Icon, title, subtitle, children }: { id?: string; icon: typeof Gauge; title: ReactNode; subtitle?: ReactNode; children?: ReactNode }): ReactElement {
  return (
    <section id={id} className="rounded-2xl border border-gray-200 bg-white p-5 sm:p-6">
      <header className="flex items-start gap-3">
        <span className="grid h-10 w-10 flex-none place-items-center rounded-full bg-highlight/45 text-blue-800">
          <Icon className="h-5 w-5" aria-hidden />
        </span>
        <div className="min-w-0">
          <h2 className="text-base font-bold text-gray-900">{title}</h2>
          {subtitle && <p className="mt-0.5 text-[0.8125rem] text-gray-500">{subtitle}</p>}
        </div>
      </header>
      {children && <div className="mt-5">{children}</div>}
    </section>
  );
}

// ── The page ────────────────────────────────────────────────────────────────────────────────────

export default function GeneralPage(): ReactElement {
  const { me, can } = useSession();
  const canManage = can('organization.manage');
  const queryClient = useQueryClient();
  const preferences = usePreferences();
  const options = useQuery({ queryKey: ['workspace', 'preferences', 'options'], queryFn: () => unwrap(api.GET('/api/v2/workspace/preferences/options')), staleTime: Infinity });

  const saved = preferences.data ? regionalOf(preferences.data) : null;
  const [draft, setDraft] = useState<IRegional | null>(null);
  // The draft starts from the saved values and follows them until the person changes something.
  useEffect(() => {
    if (saved && (!draft || !hasChanges(saved, draft))) setDraft(saved);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [preferences.data]);

  const save = useMutation({
    mutationFn: (changes: Partial<IRegional>) => unwrap(api.PUT('/api/v2/workspace/preferences', { body: changes })),
    onSuccess: (next) => {
      queryClient.setQueryData(['workspace', 'preferences'], next);
      // The exchange rate pages show the workspace currency and offer it to convert into.
      void queryClient.invalidateQueries({ queryKey: FX_KEY });
      setDraft(regionalOf(next));
      toast.success('Settings saved');
    },
    onError: (error) => toast.error(error)
  });

  const dirty = Boolean(canManage && saved && draft && hasChanges(saved, draft));
  useUnsavedBar({
    dirty,
    saving: save.isPending,
    onSave: () => {
      if (saved && draft) save.mutate(changedFields(saved, draft));
    },
    onDiscard: () => setDraft(saved)
  });

  const set = <K extends keyof IRegional>(key: K, value: IRegional[K]): void => setDraft((current) => (current ? { ...current, [key]: value } : current));

  const slug = me.organization?.slug ?? '';
  const address = workspaceAddress(slug);
  const copyAddress = (): void => {
    navigator.clipboard
      .writeText(address)
      .then(() => toast.success('Copied'))
      .catch((error: unknown) => toast.error(error));
  };

  const ready = draft && options.data;

  return (
    <div className="space-y-4">
      <PlanCard />

      <SettingsCard icon={Building2} title="Workspace details" subtitle="Your workspace's name, sign-in address and number format.">
        {/* three across, but two while the settings list sits beside the card (lg): three cut the address short */}
        <div className="grid gap-5 md:grid-cols-3 lg:grid-cols-2 xl:grid-cols-3">
          <div id="setting-name" className="min-w-0">
            <p className="mb-1.5 text-sm font-medium text-gray-900">Workspace name</p>
            <p className="truncate font-bold text-gray-900">{me.organization?.name}</p>
          </div>
          <div id="setting-address" className="min-w-0">
            <div className="mb-1.5 flex items-center justify-between gap-2">
              <p className="text-sm font-medium text-gray-900">Workspace address</p>
              <button type="button" onClick={copyAddress} className="inline-flex items-center gap-1 text-xs font-semibold text-blue-600 hover:text-blue-700">
                <Copy className="h-3.5 w-3.5" aria-hidden />
                Copy
              </button>
            </div>
            <p className="truncate font-bold text-gray-900">{address}</p>
          </div>
          <div id="setting-locale" className="min-w-0">
            <FieldLabel htmlFor="locale">Number Format Locale</FieldLabel>
            {ready ? (
              <Select id="locale" value={draft.locale} onChange={(value) => set('locale', value)} disabled={!canManage} options={options.data.locales.map((locale) => ({ value: locale.code, label: locale.name }))} />
            ) : (
              <Skeleton className="h-11 w-full" />
            )}
          </div>
        </div>
        <p className="mt-5 text-[0.8125rem] leading-relaxed text-gray-600">
          The name and address are fixed when the workspace is created, and your team signs in at that address. If you need either one changed, email{' '}
          <a href={`mailto:${SUPPORT_EMAIL}`} className="underline hover:text-gray-900">
            {SUPPORT_EMAIL}
          </a>
          .
        </p>
      </SettingsCard>

      <SettingsCard icon={Globe} title="Region, time and money formats" subtitle="The timezone, financial periods and currency every board in this workspace works with.">
        {ready ? (
          <div className="grid gap-5 md:grid-cols-3 lg:grid-cols-2 xl:grid-cols-3">
            <div id="setting-timezone" className="min-w-0">
              <FieldLabel htmlFor="timezone">Primary Timezone</FieldLabel>
              <Select id="timezone" value={draft.timezone} onChange={(value) => set('timezone', value)} disabled={!canManage} options={options.data.timezones.map((zone) => ({ value: zone, label: zone }))} />
            </div>
            <div id="setting-fiscal-start" className="min-w-0">
              <FieldLabel htmlFor="fiscal-start">Fiscal Year Start Month</FieldLabel>
              <Select
                id="fiscal-start"
                value={String(draft.fiscal_start)}
                onChange={(value) => set('fiscal_start', Number(value))}
                disabled={!canManage}
                options={options.data.fiscal_months.map((month) => ({ value: String(month.value), label: month.label }))}
              />
            </div>
            <div id="setting-week-start" className="min-w-0">
              <FieldLabel htmlFor="week-start">First Day of Week</FieldLabel>
              <Select
                id="week-start"
                value={String(draft.week_start)}
                onChange={(value) => set('week_start', Number(value))}
                disabled={!canManage}
                options={options.data.week_days.map((day) => ({ value: String(day.value), label: day.label }))}
              />
            </div>
            <div id="setting-currency" className="min-w-0">
              <FieldLabel htmlFor="currency">Default Currency Format</FieldLabel>
              {/* About 155 currencies: a picker with search (code, symbol or name) */}
              <CurrencySelect id="currency" value={draft.currency} onChange={(value) => set('currency', value)} disabled={!canManage} />
            </div>
          </div>
        ) : (
          <Skeleton className="h-28 w-full" />
        )}
        <div className="mt-5 rounded-lg bg-gray-50 px-4 py-3 text-[0.8125rem] leading-relaxed text-gray-600">
          <strong className="text-gray-900">Time &amp; Currency Policy:</strong> Date filters like &quot;Today&quot; and &quot;Last 7 days&quot; use the primary timezone, so everyone
          sees the same days. Weeks, including &quot;This week&quot;, begin on the day you choose as the week&apos;s start. Quarters and years, including &quot;This quarter&quot; and
          &quot;This year&quot;, count from the start of your fiscal year. Money is shown in the default currency unless a chart chooses another, and numbers follow this workspace&apos;s locale.
          Money columns tagged with a currency are converted with the rates in{' '}
          <Link to="/app/settings/currencies" className="underline hover:text-gray-900">
            Currencies &amp; exchange rates
          </Link>
          .
        </div>
      </SettingsCard>
    </div>
  );
}
