/**
 * AI log (plan 08, 3.22): /app/ai-activity, the third security tab. A record of what Ask AI and
 * connected AI clients did here: tool calls run or refused, approvals, undos and AI connector setting changes.
 *
 * The header at the left; at the right six filters in two rows (Kind, Result, AI; Member, Tool, Dates), all
 * applied at once. Below, the table (TIME, WHO, ACTIVITY, THROUGH, OUTCOME, DETAILS), 25 a page, newest first;
 * "Arguments" opens a full-width row with the call's arguments as JSON. Readers need `mcp.manage` or
 * `audit_logs.read` (the route checks; the API checks again and leaves out arguments the reader may not see).
 */
import clsx from 'clsx';
import { Check, Copy, Plug, Sparkles, Triangle } from 'lucide-react';
import { Fragment, ReactElement, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Select } from '../../shared/ui/controls';
import { DateRangeFilter } from '../../shared/ui/date-range-filter';
import { LIST_FILL, LIST_PAGE } from '../../shared/page-frame';
import { ListFooter } from '../../shared/ui/list-footer';
import { Pager } from '../../shared/ui/pager';
import { Skeleton } from '../../shared/ui/spinner';
import { pageCount } from '../../shared/utils/paging';
import { formatTime } from '../audit/audit-logic';
import SecurityTabs from '../security/security-tabs';
import { useAiActivity } from './ai-activity-api';
import {
  activityParams,
  activityParts,
  AiActivityRow,
  ANY,
  argumentsText,
  filtersFromSearch,
  fromOption,
  IActivityFilters,
  kindOptions,
  outcomeOf,
  OutcomeTone,
  PAGE_SIZE,
  resultOptions,
  showingText,
  THROUGH_OPTIONS,
  whoOf
} from './ai-activity-logic';

const COLUMNS = ['Time', 'Who', 'Activity', 'Through', 'Outcome', 'Details'];

const TONES: Record<OutcomeTone, string> = {
  good: 'border-green-200 bg-green-100 text-green-800',
  wait: 'border-amber-200 bg-amber-50 text-amber-700',
  refused: 'border-red-500 bg-white text-red-700',
  bad: 'border-red-200 bg-red-100 text-red-800'
};

/** The arguments as pretty JSON with a copy button (the full-width row under a call). */
function ArgumentsBlock({ value }: { value: unknown }): ReactElement {
  const [copied, setCopied] = useState(false);
  const text = argumentsText(value);
  const copy = (): void => {
    void navigator.clipboard?.writeText(text).then(() => {
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    });
  };
  return (
    <div className="relative rounded-lg border border-gray-200 bg-gray-50">
      <button
        type="button"
        onClick={copy}
        aria-label={copied ? 'Copied' : 'Copy the arguments'}
        className="absolute top-2 right-2 grid h-7 w-7 place-items-center rounded-md text-gray-500 hover:bg-white hover:text-gray-900"
      >
        {copied ? <Check className="h-4 w-4 text-green-600" /> : <Copy className="h-4 w-4" />}
      </button>
      <pre className="max-h-[15rem] overflow-auto p-3 pr-10 font-mono text-xs leading-relaxed text-gray-800">
        {text}
      </pre>
    </div>
  );
}

function ActivityRow({
  row,
  open,
  onToggle
}: {
  row: AiActivityRow;
  open: boolean;
  onToggle: () => void;
}): ReactElement {
  const who = whoOf(row);
  const activity = activityParts(row);
  const outcome = outcomeOf(row.result);
  const viaClient = row.through.type === 'mcp';
  const hasArguments = row.arguments !== null && row.arguments !== undefined;
  return (
    <>
      <tr className="border-b border-gray-100 align-top text-sm">
        <td className="px-5 py-4 font-mono text-xs whitespace-nowrap text-gray-600">{formatTime(row.created_at)}</td>
        <td className="min-w-0 px-5 py-4">
          {who ? (
            <>
              <p className="truncate font-semibold text-gray-900">{who.name}</p>
              <p className="truncate text-xs text-gray-500">{who.email}</p>
            </>
          ) : (
            <span className="text-gray-400">-</span>
          )}
        </td>
        <td className="min-w-0 px-5 py-4 text-gray-800">
          {activity.calledTool ? (
            <span className="inline-flex flex-wrap items-center gap-1.5">
              {activity.text}
              <code className="rounded bg-gray-100 px-1.5 py-0.5 font-mono text-xs font-semibold text-gray-900">
                {activity.calledTool}
              </code>
            </span>
          ) : (
            <span className="break-words">{activity.text}</span>
          )}
        </td>
        <td className="min-w-0 px-5 py-4 text-gray-700">
          <span className="inline-flex max-w-full items-center gap-1.5">
            {viaClient ? (
              <Plug className="h-4 w-4 flex-none text-gray-500" aria-hidden />
            ) : (
              <Sparkles className="h-4 w-4 flex-none text-gray-500" aria-hidden />
            )}
            <span className="truncate">{row.through.label}</span>
          </span>
        </td>
        <td className="min-w-0 px-5 py-4">
          <span
            className={clsx(
              'inline-block rounded-full border px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap',
              TONES[outcome.tone]
            )}
          >
            {outcome.label}
          </span>
          {row.reason && (row.result === 'refused' || row.result === 'error') && (
            <p className="mt-1 text-xs break-words text-gray-500">{row.reason}</p>
          )}
        </td>
        <td className="px-5 py-4">
          {hasArguments ? (
            <button
              type="button"
              aria-expanded={open}
              onClick={onToggle}
              className="inline-flex items-center gap-1.5 text-sm text-gray-700 hover:text-gray-900"
            >
              <Triangle
                className={clsx('h-2.5 w-2.5 fill-current transition-transform', open ? 'rotate-180' : 'rotate-90')}
                aria-hidden
              />
              Arguments
            </button>
          ) : (
            <span className="text-gray-400">-</span>
          )}
        </td>
      </tr>
      {open && hasArguments && (
        <tr className="border-b border-gray-100">
          <td colSpan={COLUMNS.length} className="px-5 pb-4">
            <ArgumentsBlock value={row.arguments} />
          </td>
        </tr>
      )}
    </>
  );
}

export default function AiActivityPage(): ReactElement {
  // A link may open the page already filtered (e.g. "?through=mcp" from the AI connectors' Members tab).
  const [search] = useSearchParams();
  const [initial] = useState(() => filtersFromSearch(search));
  const [filters, setFilters] = useState<IActivityFilters>(initial);
  const [page, setPage] = useState(1);
  const [opened, setOpened] = useState<Set<number>>(new Set());

  // Date presets are worked out when the filters change, so a page turn keeps the same window.
  const [params, setParams] = useState(() => activityParams(initial));
  useEffect(() => {
    setParams(activityParams(filters));
    setPage(1);
  }, [filters]);

  const list = useAiActivity(params, page);
  const rows = list.data?.data ?? [];
  const meta = list.data?.meta;
  const total = meta?.total ?? 0;
  const pages = pageCount(PAGE_SIZE, total);

  const set = (patch: Partial<IActivityFilters>): void => setFilters((current) => ({ ...current, ...patch }));
  const toggle = (id: number): void =>
    setOpened((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const memberOptions = [
    { value: ANY, label: 'Every member' },
    ...(meta?.members ?? []).map((member) => ({ value: String(member.id), label: member.name || member.email }))
  ];
  const toolOptions = [
    { value: ANY, label: 'Every tool' },
    ...(meta?.tools ?? []).map((tool) => ({ value: tool, label: tool }))
  ];

  return (
    <>
      <SecurityTabs />
      <div className={`mx-auto max-w-[87.5rem] ${LIST_PAGE}`}>
        <div className="flex flex-wrap items-start justify-between gap-x-8 gap-y-5">
          <div className="max-w-[36rem]">
            <h1 className="text-[1.75rem] leading-tight font-extrabold text-gray-900 sm:text-3xl">AI log</h1>
            <p className="mt-1.5 text-[0.9375rem] text-gray-600">
              A record of everything Ask AI and connected AI clients did here: tool calls that ran or were refused,
              approvals, undos and changes to AI connector settings.
            </p>
          </div>

          <div className="grid min-w-0 flex-1 gap-2 sm:grid-cols-2 lg:max-w-[44rem] lg:grid-cols-3">
            <Select
              aria-label="Kind"
              value={filters.kind ?? ANY}
              options={kindOptions(meta?.kinds)}
              onChange={(value) => set({ kind: fromOption(value) })}
              className="!h-10 text-sm"
            />
            <Select
              aria-label="Result"
              value={filters.result ?? ANY}
              options={resultOptions(meta?.results)}
              onChange={(value) => set({ result: fromOption(value) })}
              className="!h-10 text-sm"
            />
            <Select
              aria-label="AI"
              value={filters.through ?? ANY}
              options={THROUGH_OPTIONS}
              onChange={(value) => set({ through: fromOption(value) })}
              className="!h-10 text-sm"
            />
            <Select
              aria-label="Member"
              value={filters.userId === null ? ANY : String(filters.userId)}
              options={memberOptions}
              onChange={(value) => set({ userId: value === ANY ? null : Number(value) })}
              className="!h-10 text-sm"
            />
            <Select
              aria-label="Tool"
              value={filters.tool ?? ANY}
              options={toolOptions}
              onChange={(value) => set({ tool: fromOption(value) })}
              className="!h-10 text-sm"
            />
            <DateRangeFilter value={filters.dates} onChange={(dates) => set({ dates })} />
          </div>
        </div>

        <div className={`mt-6 overflow-clip rounded-xl border border-gray-200 bg-white shadow-xs ${LIST_FILL}`}>
          <div className="relative overflow-x-auto">
            <table className="w-full min-w-[60rem] table-fixed text-left">
              <colgroup>
                <col className="w-[13rem]" />
                <col className="w-[17rem]" />
                <col />
                <col className="w-[11rem]" />
                <col className="w-[11rem]" />
                <col className="w-[8.5rem]" />
              </colgroup>
              <thead className="border-b border-gray-200 bg-gray-50 text-xs font-semibold tracking-wide text-gray-700 uppercase">
                <tr>
                  {COLUMNS.map((heading) => (
                    <th key={heading} scope="col" className="px-5 py-3.5">
                      {heading}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {list.isPending ? (
                  Array.from({ length: 5 }, (_, index) => (
                    <tr key={index} className="border-b border-gray-100">
                      <td colSpan={COLUMNS.length} className="px-5 py-3">
                        <Skeleton className="h-6 w-full" />
                      </td>
                    </tr>
                  ))
                ) : rows.length === 0 ? (
                  <tr>
                    <td colSpan={COLUMNS.length} className="px-5 py-12 text-center text-sm font-semibold text-gray-700">
                      {list.isError ? list.error.message : 'No AI log entries found.'}
                    </td>
                  </tr>
                ) : (
                  rows.map((row) => (
                    <Fragment key={row.id}>
                      <ActivityRow row={row} open={opened.has(row.id)} onToggle={() => toggle(row.id)} />
                    </Fragment>
                  ))
                )}
              </tbody>
            </table>
          </div>
          <ListFooter
            variant="card"
            className="flex flex-wrap items-center justify-between gap-3 border-t border-gray-200 bg-gray-50 px-5 py-3"
          >
            <p className="text-[0.8125rem] font-semibold text-gray-700">{showingText(page, PAGE_SIZE, total)}</p>
            <Pager page={page} pages={pages} onPage={setPage} />
          </ListFooter>
        </div>
      </div>
    </>
  );
}
