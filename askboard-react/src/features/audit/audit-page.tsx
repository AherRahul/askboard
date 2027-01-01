/**
 * Audit trail (plan 07, 3.14): /app/audit-logs, the second security tab.
 *
 * The header at the left; at the right two rows of controls: the search pill, the Action, Entity and Actor selects
 * (filled from GET /audit/facets), then the Dates button (presets or a custom range), Search and Export CSV. The
 * selects and dates apply at once; the text applies on Search or Enter. Below, the table (TIME, ACTOR, ACTION,
 * ENTITY, IP, USER AGENT), 25 a page, newest first; a row opens the entry's drawer with its Before and After.
 *
 * Readers need the audit read right or the roles read right (the route checks; the API checks again).
 */
import { useQuery } from '@tanstack/react-query';
import clsx from 'clsx';
import { CalendarDays, ChevronDown, Download, Search } from 'lucide-react';
import { KeyboardEvent, ReactElement, useEffect, useState } from 'react';
import { api, unwrap, unwrapPage } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Select } from '../../shared/ui/controls';
import { FieldError } from '../../shared/ui/field';
import { Popover, PopoverContent, PopoverTrigger } from '../../shared/ui/overlays';
import { LIST_FILL, LIST_PAGE } from '../../shared/page-frame';
import { ListFooter } from '../../shared/ui/list-footer';
import { Pager } from '../../shared/ui/pager';
import { Skeleton } from '../../shared/ui/spinner';
import { pageCount } from '../../shared/utils/paging';
import SecurityTabs from '../security/security-tabs';
import AuditDrawer from './audit-drawer';
import {
  actorLabel,
  actorOptionLabel,
  AUDIT_KEY,
  AuditEvent,
  auditParams,
  customRangeProblem,
  DATE_PRESETS,
  dateLabel,
  entityLabel,
  entityTypeLabel,
  exportUrl,
  formatTime,
  IAuditFilters,
  IDateFilter,
  NO_FILTERS,
  PAGE_SIZE,
  showingText
} from './audit-logic';

const ALL = '__all__';

/** The Dates button and its popover: presets apply at once; a custom range applies on Apply. */
function DatesFilter({
  value,
  onChange
}: {
  value: IDateFilter;
  onChange: (dates: IDateFilter) => void;
}): ReactElement {
  const [open, setOpen] = useState(false);
  const [start, setStart] = useState(value.start ?? '');
  const [end, setEnd] = useState(value.end ?? '');
  const [problem, setProblem] = useState<string>();

  const pick = (dates: IDateFilter): void => {
    onChange(dates);
    setOpen(false);
  };
  const apply = (): void => {
    const found = customRangeProblem(start || undefined, end || undefined);
    setProblem(found);
    if (!found) pick({ preset: 'custom', start: start || undefined, end: end || undefined });
  };

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <button
          type="button"
          aria-label={`Dates: ${dateLabel(value)}`}
          className="flex h-10 min-w-[13rem] flex-1 items-center gap-2 rounded-lg border border-gray-300 bg-white px-3 text-left text-sm text-gray-900 shadow-xs hover:bg-gray-50 sm:flex-none"
        >
          <CalendarDays className="h-4 w-4 flex-none text-gray-500" aria-hidden />
          <span className="min-w-0 flex-1 truncate">{dateLabel(value)}</span>
          <ChevronDown className="h-4 w-4 flex-none text-gray-500" aria-hidden />
        </button>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-[17rem] p-2">
        <ul role="listbox" aria-label="Dates" className="flex flex-col">
          {DATE_PRESETS.map((preset) => (
            <li key={preset.value}>
              <button
                type="button"
                role="option"
                aria-selected={value.preset === preset.value}
                onClick={() => pick({ preset: preset.value })}
                className={clsx(
                  'w-full rounded-md px-3 py-2 text-left text-sm hover:bg-gray-100',
                  value.preset === preset.value ? 'font-semibold text-blue-700' : 'text-gray-800'
                )}
              >
                {preset.label}
              </button>
            </li>
          ))}
        </ul>
        <div className="mt-1 border-t border-gray-200 px-1 pt-3 pb-1">
          <p className="mb-2 px-2 text-xs font-semibold tracking-wide text-gray-500 uppercase">Custom range</p>
          <div className="grid grid-cols-2 gap-2">
            <label className="text-xs text-gray-600">
              From
              <input
                type="date"
                value={start}
                onChange={(event) => setStart(event.target.value)}
                className="mt-1 h-9 w-full rounded-md border border-gray-300 bg-white px-2 text-sm text-gray-900"
              />
            </label>
            <label className="text-xs text-gray-600">
              To
              <input
                type="date"
                value={end}
                onChange={(event) => setEnd(event.target.value)}
                className="mt-1 h-9 w-full rounded-md border border-gray-300 bg-white px-2 text-sm text-gray-900"
              />
            </label>
          </div>
          <FieldError>{problem}</FieldError>
          <Button size="sm" block className="mt-3" onClick={apply}>
            Apply
          </Button>
        </div>
      </PopoverContent>
    </Popover>
  );
}

export default function AuditLogsPage(): ReactElement {
  const [typed, setTyped] = useState('');
  const [filters, setFilters] = useState<IAuditFilters>(NO_FILTERS);
  const [page, setPage] = useState(1);
  const [opened, setOpened] = useState<AuditEvent | null>(null);

  const facets = useQuery({
    queryKey: [...AUDIT_KEY, 'facets'],
    queryFn: () => unwrap(api.GET('/api/v2/audit/facets')),
    staleTime: 5 * 60_000
  });
  // The date presets are worked out when the filters change, so a page turn keeps the same window.
  const [params, setParams] = useState(() => auditParams(NO_FILTERS));
  useEffect(() => {
    setParams(auditParams(filters));
    setPage(1);
  }, [filters]);

  const list = useQuery({
    queryKey: [...AUDIT_KEY, 'events', params, page],
    queryFn: () =>
      unwrapPage(api.GET('/api/v2/audit/events', { params: { query: { ...params, page, page_size: PAGE_SIZE } } })),
    placeholderData: (previous) => previous
  });

  const rows = list.data?.data ?? [];
  const total = list.data?.meta.total ?? 0;
  const pages = pageCount(PAGE_SIZE, total);

  const applySearch = (): void => setFilters((current) => ({ ...current, q: typed }));
  const onSearchKey = (event: KeyboardEvent<HTMLInputElement>): void => {
    if (event.key === 'Enter') applySearch();
  };

  const exportCsv = (): void => {
    const link = document.createElement('a');
    link.href = exportUrl(filters);
    document.body.appendChild(link);
    link.click();
    link.remove();
  };

  const actionOptions = [
    { value: ALL, label: 'All actions' },
    ...(facets.data?.actions ?? []).map((action) => ({ value: action, label: action }))
  ];
  const entityOptions = [
    { value: ALL, label: 'All entities' },
    ...(facets.data?.entity_types ?? []).map((type) => ({ value: type, label: entityTypeLabel(type) }))
  ];
  const actorOptions = [
    { value: ALL, label: 'All actors' },
    ...(facets.data?.actors ?? []).map((actor) => ({ value: String(actor.id), label: actorOptionLabel(actor) }))
  ];

  return (
    <>
      <SecurityTabs />
      <div className={`mx-auto max-w-[87.5rem] ${LIST_PAGE}`}>
        <div className="flex flex-wrap items-start justify-between gap-x-8 gap-y-5">
          <div className="max-w-[22rem]">
            <h1 className="text-[1.75rem] leading-tight font-extrabold text-gray-900 sm:text-3xl">Audit trail</h1>
            <p className="mt-1.5 text-[0.9375rem] text-gray-600">
              Every security, access and governance event in this organization, in one place.
            </p>
          </div>

          <div className="flex min-w-0 flex-1 basis-full flex-col gap-3 lg:max-w-[58rem] lg:basis-0">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-[minmax(0,1.6fr)_repeat(3,minmax(0,1fr))]">
              <div className="relative sm:col-span-2 lg:col-span-3 xl:col-span-1">
                <Search
                  className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-blue-600"
                  aria-hidden
                />
                <input
                  type="search"
                  value={typed}
                  onChange={(event) => setTyped(event.target.value)}
                  onKeyDown={onSearchKey}
                  placeholder="Search name or SQL..."
                  aria-label="Search the Audit trail"
                  className="h-10 w-full rounded-full !border-blue-300 !pl-10 text-sm"
                />
              </div>
              <Select
                aria-label="Action"
                value={filters.action ?? ALL}
                options={actionOptions}
                onChange={(value) => setFilters((current) => ({ ...current, action: value === ALL ? null : value }))}
                className="!h-10 rounded-lg text-sm"
              />
              <Select
                aria-label="Entity"
                value={filters.entityType ?? ALL}
                options={entityOptions}
                onChange={(value) =>
                  setFilters((current) => ({ ...current, entityType: value === ALL ? null : value }))
                }
                className="!h-10 rounded-lg text-sm"
              />
              <Select
                aria-label="Actor"
                value={filters.actorUserId === null ? ALL : String(filters.actorUserId)}
                options={actorOptions}
                onChange={(value) =>
                  setFilters((current) => ({ ...current, actorUserId: value === ALL ? null : Number(value) }))
                }
                className="!h-10 rounded-lg text-sm"
              />
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <DatesFilter
                value={filters.dates}
                onChange={(dates) => setFilters((current) => ({ ...current, dates }))}
              />
              <Button variant="outline" onClick={applySearch} className="rounded-lg shadow-xs">
                <Search className="h-4 w-4" aria-hidden /> Search
              </Button>
              <Button onClick={exportCsv} className="rounded-lg">
                <Download className="h-4 w-4" aria-hidden /> Export CSV
              </Button>
            </div>
          </div>
        </div>

        <div className={`mt-6 overflow-clip rounded-xl border border-gray-200 bg-white shadow-xs ${LIST_FILL}`}>
          <div className="relative overflow-x-auto">
            <table className="w-full min-w-[70rem] table-fixed text-left">
              <colgroup>
                <col className="w-[13.5rem]" />
                <col className="w-[16rem]" />
                <col className="w-[9rem]" />
                <col className="w-[12rem]" />
                <col className="w-[9rem]" />
                <col />
              </colgroup>
              <thead className="border-b border-gray-200 text-xs font-semibold tracking-wide text-gray-700 uppercase">
                <tr>
                  {['Time', 'Actor', 'Action', 'Entity', 'IP', 'User agent'].map((heading) => (
                    <th key={heading} scope="col" className="px-5 py-3.5 whitespace-nowrap">
                      {heading}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {list.isPending ? (
                  Array.from({ length: 3 }, (_, index) => (
                    <tr key={index} className="border-b border-gray-100">
                      <td colSpan={6} className="px-5 py-3">
                        <Skeleton className="h-5 w-full" />
                      </td>
                    </tr>
                  ))
                ) : rows.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-5 py-12 text-center text-sm text-gray-500">
                      {list.isError ? list.error.message : 'No events match these filters.'}
                    </td>
                  </tr>
                ) : (
                  rows.map((event) => (
                    <tr
                      key={event.id}
                      tabIndex={0}
                      onClick={() => setOpened(event)}
                      onKeyDown={(keyEvent) => {
                        if (keyEvent.key === 'Enter' || keyEvent.key === ' ') {
                          keyEvent.preventDefault();
                          setOpened(event);
                        }
                      }}
                      aria-label={`${event.action} ${entityLabel(event)}, open the entry`}
                      className="cursor-pointer border-b border-gray-100 text-sm hover:bg-gray-50 focus-visible:bg-gray-50 focus-visible:outline-none"
                    >
                      <td className="px-5 py-3.5 font-mono text-[0.8125rem] whitespace-nowrap text-gray-600">
                        {formatTime(event.created_at)}
                      </td>
                      <td className="truncate px-5 py-3.5 font-bold text-gray-900">{actorLabel(event)}</td>
                      <td className="px-5 py-3.5">
                        <span className="inline-block max-w-full truncate rounded-md bg-gray-100 px-2 py-0.5 align-middle font-mono text-xs font-bold text-gray-800">
                          {event.action}
                        </span>
                      </td>
                      <td className="truncate px-5 py-3.5 font-mono text-[0.8125rem] text-gray-600">
                        {entityLabel(event)}
                      </td>
                      <td className="truncate px-5 py-3.5 font-mono text-[0.8125rem] text-gray-800">
                        {event.ip_hash || '-'}
                      </td>
                      <td className="truncate px-5 py-3.5 text-gray-700" title={event.user_agent ?? undefined}>
                        {event.user_agent || '-'}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
          <ListFooter
            variant="card"
            className="flex flex-wrap items-center justify-between gap-3 border-t border-gray-200 bg-gray-50 px-5 py-3"
          >
            <p className="text-[0.8125rem] font-semibold text-gray-700">{showingText(rows.length, total)}</p>
            <Pager page={page} pages={pages} onPage={setPage} />
          </ListFooter>
        </div>

        <AuditDrawer event={opened} onClose={() => setOpened(null)} />
      </div>
    </>
  );
}
