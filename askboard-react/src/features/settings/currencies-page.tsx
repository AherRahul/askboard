/**
 * Settings > Currencies & exchange rates, /app/settings/currencies. Money columns tagged with a currency (a dataset's
 * Columns tab) are converted into the currency a chart or board shows, with the rates kept here:
 *
 *   1. Base currency and rate mode: "1 USD = ..." with Change base (re-bases every stored rate), and whether rows
 *      convert at their month's average rate or at the latest one.
 *   2. Exchange rates: each currency with rates (latest rate, its day, how many), Add rate, CSV import and export;
 *      an empty state that explains rates while there are none.
 *   3. The rate history of the currency picked in 2, with edit and delete.
 *   4. The converter (fx-converter.tsx).
 *   5. The daily rate feed: a switch and Run now when the server offers one, else a line saying it is off.
 *
 * Everyone who can open Settings reads it all; changes need Organization Profile (manage), which GET /fx reports as
 * `can_manage`.
 */
import { useMutation, useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import {
  ArrowRightLeft,
  CalendarRange,
  ChevronRight,
  Clock,
  Coins,
  Download,
  History,
  Pencil,
  Plus,
  RefreshCw,
  Rss,
  Search,
  Trash2,
  Upload
} from 'lucide-react';
import { ReactElement, ReactNode, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Switch } from '../../shared/ui/controls';
import { Tooltip } from '../../shared/ui/overlays';
import { Pager } from '../../shared/ui/pager';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { ConfirmDialog } from '../dashboards/editor-dialogs';
import { ChoiceCard } from '../datasets/dataset-visuals';
import { useSession } from '../session/session';
import { usePreferences } from '../shell/app-layout';
import {
  baseOrPending,
  changedBy,
  feedRunText,
  filterCurrencies,
  formatDay,
  formatRate,
  formatWhen,
  HISTORY_PAGE,
  OVERVIEW_SEARCH_FROM,
  RATE_MODES,
  rateSentence,
  shownCurrency,
  SOURCE_LABELS,
  todayIn
} from './currencies-logic';
import { ChangeBaseDialog, ImportRatesDialog, RateDialog } from './currency-dialogs';
import {
  deleteRate,
  exportRates,
  FX_KEY,
  fxKeys,
  IFxOverview,
  IFxRate,
  RateMode,
  runFeed,
  saveFxSettings,
  useFx,
  useFxRates,
  usePreferenceOptions
} from './fx-api';
import ConverterCard from './fx-converter';
import SectionCard, { GroupLabel } from './section-card';

/** The dialog that is open, if any. */
type Open =
  | { kind: 'rate'; editing: IFxRate | null; currency: string | null }
  | { kind: 'import' }
  | { kind: 'base' }
  | { kind: 'delete'; rate: IFxRate };

/** Where each region reads its workspace's number and date formats. */
interface IFormats {
  locale?: string;
  timeZone?: string;
}

// ── 1. Base currency and rate mode ──────────────────────────────────────────────────────────────

function BaseCard({
  fx,
  canManage,
  locale,
  onChangeBase
}: {
  fx: IFxOverview;
  canManage: boolean;
  locale?: string;
  onChangeBase: () => void;
}): ReactElement {
  const queryClient = useQueryClient();
  const options = usePreferenceOptions();
  const nameOf = (code: string): string =>
    options.data?.currencies.find((currency) => currency.code === code)?.name ?? '';
  const base = baseOrPending(fx);

  const mode = useMutation({
    mutationFn: (rateMode: RateMode) => saveFxSettings({ rate_mode: rateMode }),
    onSuccess: (next) => {
      queryClient.setQueryData(fxKeys.overview, next);
      void queryClient.invalidateQueries({ queryKey: FX_KEY });
      toast.success('Rate mode saved');
    },
    onError: (error) => toast.error(error)
  });
  const shownMode = mode.isPending && mode.variables ? mode.variables : fx.rate_mode;
  const sample = fx.currencies[0];

  return (
    <SectionCard
      icon={Coins}
      title="Base currency and rate mode"
      subtitle="The currency every rate is written against, and which rate a row converts at."
    >
      <div id="setting-fx-base" className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 flex-1 basis-72">
          <GroupLabel>Base currency</GroupLabel>
          {fx.base ? (
            <>
              <p className="text-2xl font-extrabold text-gray-900">
                {fx.base}
                <span className="ml-2 text-base font-medium text-gray-500">{nameOf(fx.base)}</span>
              </p>
              <p className="mt-1 text-[0.8125rem] text-gray-600">
                Every rate is written as 1 {fx.base} = so much of another currency
                {sample ? `, for example ${rateSentence(fx.base, sample.code, sample.latest_rate, locale)}` : ''}.
              </p>
            </>
          ) : (
            <p className="text-[0.8125rem] text-gray-600">
              No base yet. The first rate sets it to <strong className="text-gray-900">{base}</strong>
              {nameOf(base) ? ` (${nameOf(base)})` : ''}, the workspace currency.
            </p>
          )}
          <p className="mt-1 text-[0.8125rem] text-gray-600">
            Charts and boards show amounts in {fx.workspace_currency}, the workspace currency, unless they pick another.
          </p>
        </div>
        {canManage && fx.base && (
          <Button variant="outline" onClick={onChangeBase} disabled={fx.currencies.length === 0}>
            <ArrowRightLeft className="h-4 w-4" aria-hidden />
            Change base
          </Button>
        )}
      </div>

      <div id="setting-fx-mode" className="mt-6 border-t border-gray-200 pt-5">
        <GroupLabel>Rate used for each row</GroupLabel>
        <div role="radiogroup" aria-label="Rate used for each row" className="grid gap-3 md:grid-cols-2">
          {RATE_MODES.map((choice) => (
            <ChoiceCard
              key={choice.value}
              icon={choice.value === 'row_date' ? CalendarRange : Clock}
              title={choice.title}
              description={choice.sentence}
              selected={shownMode === choice.value}
              disabled={!canManage || mode.isPending}
              onSelect={() => choice.value !== fx.rate_mode && mode.mutate(choice.value)}
            />
          ))}
        </div>
      </div>
    </SectionCard>
  );
}

// ── 2. The currencies with rates ────────────────────────────────────────────────────────────────

function EmptyRates({
  canManage,
  feedAvailable,
  onAdd,
  onImport
}: {
  canManage: boolean;
  feedAvailable: boolean;
  onAdd: () => void;
  onImport: () => void;
}): ReactElement {
  return (
    <div className="flex flex-col items-center rounded-xl border border-dashed border-gray-300 px-6 py-10 text-center">
      <span className="grid h-12 w-12 place-items-center rounded-full bg-highlight/45 text-blue-800">
        <Coins className="h-6 w-6" aria-hidden />
      </span>
      <h3 className="mt-3 text-base font-bold text-gray-900">No exchange rates yet</h3>
      <p className="mt-1 max-w-[36rem] text-sm leading-relaxed text-gray-600">
        Rates let charts and boards add up money kept in different currencies. Tag a dataset&apos;s money columns with
        their currency (in the dataset&apos;s Columns tab), and their amounts are converted into the currency a chart or
        board shows. Columns without a currency are never converted.
      </p>
      {canManage ? (
        <>
          {/* the Search settings anchor of Import or export rates while the card has no toolbar */}
          <div id="setting-fx-csv" className="mt-5 flex flex-wrap justify-center gap-2">
            <Button onClick={onAdd}>
              <Plus className="h-4 w-4" aria-hidden />
              Add rate
            </Button>
            <Button variant="outline" onClick={onImport}>
              <Upload className="h-4 w-4" aria-hidden />
              Import CSV
            </Button>
          </div>
          {feedAvailable && <p className="mt-3 text-xs text-gray-500">Or switch on the daily rate feed below.</p>}
        </>
      ) : (
        <p id="setting-fx-csv" className="mt-4 text-xs text-gray-500">
          Members who manage the workspace&apos;s settings can add rates.
        </p>
      )}
    </div>
  );
}

function RatesCard({
  fx,
  canManage,
  picked,
  formats,
  onPick,
  onAdd,
  onImport
}: {
  fx: IFxOverview;
  canManage: boolean;
  picked: string | null;
  formats: IFormats;
  onPick: (code: string) => void;
  onAdd: () => void;
  onImport: () => void;
}): ReactElement {
  const [search, setSearch] = useState('');
  const [exporting, setExporting] = useState(false);
  const list = fx.currencies;
  const shown = filterCurrencies(list, search);
  const base = baseOrPending(fx);

  const download = (): void => {
    setExporting(true);
    exportRates()
      .catch((error: unknown) => toast.error(error))
      .finally(() => setExporting(false));
  };

  return (
    <SectionCard
      id="setting-fx-rates"
      icon={ArrowRightLeft}
      title="Exchange rates"
      subtitle={
        list.length
          ? `${list.length} ${list.length === 1 ? 'currency has' : 'currencies have'} rates against ${base}. Pick one to see its history.`
          : 'How much of each currency the base buys, day by day.'
      }
      aside={
        list.length > 0 && (
          <div id="setting-fx-csv" className="flex flex-wrap items-center gap-2">
            {canManage && (
              <>
                <Button size="sm" onClick={onAdd}>
                  <Plus className="h-4 w-4" aria-hidden />
                  Add rate
                </Button>
                <Button size="sm" variant="outline" onClick={onImport}>
                  <Upload className="h-4 w-4" aria-hidden />
                  Import CSV
                </Button>
              </>
            )}
            <Button size="sm" variant="outline" onClick={download} loading={exporting}>
              {!exporting && <Download className="h-4 w-4" aria-hidden />}
              Export CSV
            </Button>
          </div>
        )
      }
    >
      {list.length === 0 ? (
        <EmptyRates canManage={canManage} feedAvailable={fx.feed.available} onAdd={onAdd} onImport={onImport} />
      ) : (
        <>
          {list.length > OVERVIEW_SEARCH_FROM && (
            <div className="relative mb-3 max-w-sm">
              <Search
                className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-gray-500"
                aria-hidden
              />
              <input
                type="search"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Find a currency..."
                aria-label="Find a currency"
                className="h-10 w-full !pl-9 text-sm"
              />
            </div>
          )}
          <div className="overflow-clip rounded-xl border border-gray-200">
            <div className="max-h-[26rem] overflow-auto">
              <table className="min-w-full text-left text-sm">
                <thead className="sticky top-0 z-[1] bg-gray-50 text-xs font-semibold tracking-wide text-gray-600 uppercase">
                  <tr>
                    <th className="px-4 py-3">Currency</th>
                    <th className="px-4 py-3 text-right">Latest rate</th>
                    <th className="px-4 py-3">Since</th>
                    <th className="px-4 py-3 text-right">Rates</th>
                    <th className="w-10 px-2 py-3">
                      <span className="sr-only">History</span>
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100">
                  {shown.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="px-4 py-8 text-center text-gray-500">
                        No currency matches.
                      </td>
                    </tr>
                  ) : (
                    shown.map((currency) => {
                      const selected = currency.code === picked;
                      return (
                        <tr
                          key={currency.code}
                          onClick={() => onPick(currency.code)}
                          className={clsx('cursor-pointer', selected ? 'bg-highlight/30' : 'hover:bg-gray-50')}
                        >
                          <td className="max-w-[20rem] px-4 py-3">
                            <button
                              type="button"
                              aria-pressed={selected}
                              aria-label={`${currency.code} ${currency.name}: show its rate history`}
                              onClick={(event) => {
                                event.stopPropagation();
                                onPick(currency.code);
                              }}
                              className="flex max-w-full min-w-0 items-baseline gap-2.5 text-left"
                            >
                              <span className="font-mono font-bold text-gray-900">{currency.code}</span>
                              <span className="min-w-0 truncate text-gray-600">{currency.name}</span>
                            </button>
                          </td>
                          <td
                            className="px-4 py-3 text-right whitespace-nowrap text-gray-900 tabular-nums"
                            title={rateSentence(base, currency.code, currency.latest_rate, formats.locale)}
                          >
                            {formatRate(currency.latest_rate, formats.locale)}{' '}
                            <span className="text-gray-500">{currency.code}</span>
                          </td>
                          <td className="px-4 py-3 whitespace-nowrap text-gray-700">
                            {formatDay(currency.latest_on, formats.locale)}
                          </td>
                          <td className="px-4 py-3 text-right text-gray-700 tabular-nums">
                            {currency.rate_count.toLocaleString(formats.locale)}
                          </td>
                          <td className="px-2 py-3 text-right">
                            <ChevronRight
                              className={clsx('ml-auto h-4 w-4', selected ? 'text-blue-700' : 'text-gray-400')}
                              aria-hidden
                            />
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </div>
          <p className="mt-2 text-xs text-gray-500">Latest rate: how much of the currency 1 {base} buys.</p>
        </>
      )}
    </SectionCard>
  );
}

// ── 3. One currency's history ───────────────────────────────────────────────────────────────────

const SOURCE_PILL = 'inline-flex rounded-full bg-gray-100 px-2 py-0.5 text-xs font-semibold whitespace-nowrap';

function IconAction({
  tip,
  onClick,
  danger = false,
  children
}: {
  tip: string;
  onClick: () => void;
  danger?: boolean;
  children: ReactNode;
}): ReactElement {
  return (
    <Tooltip label={tip} side="top">
      <button
        type="button"
        aria-label={tip}
        onClick={onClick}
        className={clsx(
          'grid h-8 w-8 place-items-center rounded-md',
          danger ? 'text-red-600 hover:bg-red-100/60' : 'text-gray-500 hover:bg-gray-100 hover:text-gray-900'
        )}
      >
        {children}
      </button>
    </Tooltip>
  );
}

function HistoryCard({
  fx,
  code,
  canManage,
  formats,
  onAdd,
  onEdit,
  onDelete
}: {
  fx: IFxOverview;
  code: string;
  canManage: boolean;
  formats: IFormats;
  onAdd: () => void;
  onEdit: (rate: IFxRate) => void;
  onDelete: (rate: IFxRate) => void;
}): ReactElement {
  // The page keys this card by currency, so a newly picked currency starts at its newest rates.
  const [page, setPage] = useState(1);
  const rates = useFxRates(code, (page - 1) * HISTORY_PAGE, HISTORY_PAGE);
  const currency = fx.currencies.find((item) => item.code === code);
  const base = baseOrPending(fx);
  const total = rates.data?.total ?? currency?.rate_count ?? 0;
  const pages = Math.max(1, Math.ceil(total / HISTORY_PAGE));
  const items = rates.data?.items ?? [];
  const columns = canManage ? 5 : 4;

  return (
    <SectionCard
      icon={History}
      title={`${code} rate history`}
      subtitle={`${currency?.name ?? code}: ${total.toLocaleString(formats.locale)} ${total === 1 ? 'rate' : 'rates'}, newest first. Each reads 1 ${base} = so much ${code}.`}
      aside={
        canManage && (
          <Button size="sm" variant="outline" onClick={onAdd}>
            <Plus className="h-4 w-4" aria-hidden />
            Add {code} rate
          </Button>
        )
      }
    >
      <div className="overflow-clip rounded-xl border border-gray-200">
        <div className="overflow-x-auto">
          <table className="min-w-full text-left text-sm">
            <thead className="bg-gray-50 text-xs font-semibold tracking-wide text-gray-600 uppercase">
              <tr>
                <th className="px-4 py-3">Starts on</th>
                <th className="px-4 py-3 text-right">Rate</th>
                <th className="px-4 py-3">Source</th>
                <th className="px-4 py-3">Changed by</th>
                {canManage && (
                  <th className="px-4 py-3 text-right">
                    <span className="sr-only">Actions</span>
                  </th>
                )}
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {rates.isPending ? (
                [0, 1, 2].map((index) => (
                  <tr key={index}>
                    <td colSpan={columns} className="px-4 py-2.5">
                      <Skeleton className="h-8" />
                    </td>
                  </tr>
                ))
              ) : rates.isError ? (
                <tr>
                  <td colSpan={columns} className="px-4 py-8 text-center">
                    <p role="alert" className="text-sm text-red-600">
                      {rates.error.message}
                    </p>
                    <Button variant="outline" size="sm" className="mt-3" onClick={() => void rates.refetch()}>
                      Try again
                    </Button>
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={columns} className="px-4 py-8 text-center text-gray-500">
                    No {code} rates.
                  </td>
                </tr>
              ) : (
                items.map((rate) => (
                  <tr key={rate.id} className="group">
                    <td className="px-4 py-3 whitespace-nowrap text-gray-900">
                      {formatDay(rate.effective_on, formats.locale)}
                    </td>
                    <td
                      className="px-4 py-3 text-right whitespace-nowrap text-gray-900 tabular-nums"
                      title={rateSentence(base, rate.currency, rate.rate, formats.locale)}
                    >
                      {formatRate(rate.rate, formats.locale)}
                    </td>
                    <td className="px-4 py-3">
                      <span className={clsx(SOURCE_PILL, 'text-gray-700')}>{SOURCE_LABELS[rate.source]}</span>
                    </td>
                    <td className="max-w-[16rem] px-4 py-3">
                      <p className="truncate text-gray-900">{changedBy(rate.updated_by_name, rate.source)}</p>
                      <p className="text-xs whitespace-nowrap text-gray-500">
                        {formatWhen(rate.updated_at, formats.locale, formats.timeZone)}
                      </p>
                    </td>
                    {canManage && (
                      <td className="px-4 py-2 text-right">
                        <div className="inline-flex gap-0.5">
                          <IconAction tip={`Edit the rate of ${rate.effective_on}`} onClick={() => onEdit(rate)}>
                            <Pencil className="h-4 w-4" />
                          </IconAction>
                          <IconAction
                            tip={`Delete the rate of ${rate.effective_on}`}
                            onClick={() => onDelete(rate)}
                            danger
                          >
                            <Trash2 className="h-4 w-4" />
                          </IconAction>
                        </div>
                      </td>
                    )}
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
        {total > HISTORY_PAGE && (
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-gray-200 px-4 py-3">
            <p className="text-sm text-gray-600">
              Showing {((page - 1) * HISTORY_PAGE + 1).toLocaleString(formats.locale)}-
              {Math.min(page * HISTORY_PAGE, total).toLocaleString(formats.locale)} of{' '}
              {total.toLocaleString(formats.locale)}
            </p>
            <Pager page={page} pages={pages} onPage={setPage} mode="compact" />
          </div>
        )}
      </div>
    </SectionCard>
  );
}

// ── 5. The daily rate feed ──────────────────────────────────────────────────────────────────────

function FeedCard({
  fx,
  canManage,
  formats
}: {
  fx: IFxOverview;
  canManage: boolean;
  formats: IFormats;
}): ReactElement {
  const queryClient = useQueryClient();
  const { feed } = fx;

  const toggle = useMutation({
    mutationFn: (on: boolean) => saveFxSettings({ feed_enabled: on }),
    onSuccess: (next) => {
      queryClient.setQueryData(fxKeys.overview, next);
      toast.success(next.feed.enabled ? 'Daily rate feed switched on' : 'Daily rate feed switched off');
    },
    onError: (error) => toast.error(error)
  });

  const run = useMutation({
    mutationFn: runFeed,
    onSuccess: (result) => toast.success(feedRunText(result, formats.locale)),
    onError: (error) => toast.error(error),
    // A failed run is recorded too (last run, last error): read the card again either way.
    onSettled: () => void queryClient.invalidateQueries({ queryKey: FX_KEY })
  });

  const enabled = toggle.isPending && toggle.variables !== undefined ? toggle.variables : feed.enabled;

  return (
    <SectionCard
      id="setting-fx-feed"
      icon={Rss}
      title="Daily rate feed"
      subtitle={
        feed.available
          ? `New rates from ${feed.source}, added once a day.`
          : "Adds the day's rates by itself, when the server is set up for it."
      }
    >
      {!feed.available ? (
        <p className="rounded-lg bg-gray-50 px-4 py-3 text-[0.8125rem] leading-relaxed text-gray-600">
          The daily rate feed is off on this server. Add rates by hand or import a CSV instead.
        </p>
      ) : (
        <div className="space-y-4">
          <div className="flex items-start justify-between gap-4">
            <div className="min-w-0">
              <p className="text-sm font-bold text-gray-900">Add the day&apos;s rates by themselves</p>
              <p className="mt-0.5 text-[0.8125rem] text-gray-600">
                Once a day, Askboard adds the newest rates from {feed.source} for the currencies it publishes.
              </p>
            </div>
            <Switch
              id="fx-feed-enabled"
              checked={enabled}
              onChange={(on) => toggle.mutate(on)}
              disabled={!canManage || toggle.isPending}
              label="Daily rate feed"
            />
          </div>
          <dl className="grid gap-3 text-[0.8125rem] sm:grid-cols-2">
            <div className="min-w-0 rounded-lg bg-gray-50 px-4 py-3">
              <dt className="font-semibold text-gray-500">Last run</dt>
              <dd className="mt-0.5 text-gray-900">
                {feed.last_run_at ? formatWhen(feed.last_run_at, formats.locale, formats.timeZone) : 'Not run yet'}
              </dd>
            </div>
            <div className="min-w-0 rounded-lg bg-gray-50 px-4 py-3">
              <dt className="font-semibold text-gray-500">Last error</dt>
              <dd className={clsx('mt-0.5 break-words', feed.last_error ? 'text-red-600' : 'text-gray-900')}>
                {feed.last_error ?? 'None'}
              </dd>
            </div>
          </dl>
          {canManage && (
            <Button variant="outline" onClick={() => run.mutate()} loading={run.isPending}>
              {!run.isPending && <RefreshCw className="h-4 w-4" aria-hidden />}
              Run now
            </Button>
          )}
        </div>
      )}
    </SectionCard>
  );
}

// ── The page ────────────────────────────────────────────────────────────────────────────────────

export default function CurrenciesPage(): ReactElement {
  const { can } = useSession();
  const queryClient = useQueryClient();
  const fx = useFx();
  const preferences = usePreferences();
  const [picked, setPicked] = useState<string | null>(null);
  const [open, setOpen] = useState<Open | null>(null);

  const formats: IFormats = { locale: preferences.data?.locale, timeZone: preferences.data?.timezone };
  const canManage = fx.data?.can_manage ?? can('organization.manage');

  if (fx.isPending) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-64 w-full rounded-2xl" />
        <Skeleton className="h-72 w-full rounded-2xl" />
      </div>
    );
  }
  if (fx.isError) {
    return (
      <SectionCard icon={Coins} title="Currencies & exchange rates">
        <p role="alert" className="text-sm text-red-600">
          {fx.error.message}
        </p>
        <Button variant="outline" size="sm" className="mt-3" onClick={() => void fx.refetch()}>
          Try again
        </Button>
      </SectionCard>
    );
  }

  const data = fx.data;
  const code = shownCurrency(data.currencies, picked);
  const addRate = (currency: string | null): void => setOpen({ kind: 'rate', editing: null, currency });

  const remove = async (rate: IFxRate): Promise<void> => {
    try {
      await deleteRate(rate.id);
      toast.success('Rate deleted');
      void queryClient.invalidateQueries({ queryKey: FX_KEY });
      setOpen(null);
    } catch (error) {
      toast.error(error);
    }
  };

  return (
    <div className="space-y-4">
      <BaseCard
        fx={data}
        canManage={canManage}
        locale={formats.locale}
        onChangeBase={() => setOpen({ kind: 'base' })}
      />
      <RatesCard
        fx={data}
        canManage={canManage}
        picked={code}
        formats={formats}
        onPick={setPicked}
        onAdd={() => addRate(code)}
        onImport={() => setOpen({ kind: 'import' })}
      />
      {code && (
        <HistoryCard
          key={code}
          fx={data}
          code={code}
          canManage={canManage}
          formats={formats}
          onAdd={() => addRate(code)}
          onEdit={(rate) => setOpen({ kind: 'rate', editing: rate, currency: rate.currency })}
          onDelete={(rate) => setOpen({ kind: 'delete', rate })}
        />
      )}
      {/* Keyed so the first rates give it fresh From and To. */}
      <ConverterCard key={data.currencies.length ? 'rates' : 'none'} fx={data} locale={formats.locale} />
      <FeedCard fx={data} canManage={canManage} formats={formats} />

      {open?.kind === 'rate' && (
        <RateDialog
          fx={data}
          editing={open.editing}
          currency={open.currency}
          today={todayIn(formats.timeZone)}
          locale={formats.locale}
          onClose={() => setOpen(null)}
          onSaved={setPicked}
        />
      )}
      {open?.kind === 'import' && <ImportRatesDialog onClose={() => setOpen(null)} />}
      {open?.kind === 'base' && <ChangeBaseDialog fx={data} locale={formats.locale} onClose={() => setOpen(null)} />}
      {open?.kind === 'delete' && (
        <ConfirmDialog
          title={`Delete this ${open.rate.currency} rate?`}
          body={`The rate ${rateSentence(baseOrPending(data), open.rate.currency, open.rate.rate, formats.locale)}, from ${formatDay(
            open.rate.effective_on,
            formats.locale
          )}, is removed for good.`}
          confirm="Delete rate"
          onConfirm={() => remove(open.rate)}
          onClose={() => setOpen(null)}
        />
      )}
    </div>
  );
}
