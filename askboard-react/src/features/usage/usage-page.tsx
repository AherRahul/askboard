/**
 * "Board usage", /app/dashboards/usage (plan 13 3.16), from the Boards page's "..." menu.
 *
 * Every board the person can change: name, opens and people in the period, last opened, and a 30-day
 * sparkline; columns sort; a name opens that board's usage dialog. Below: "Not opened in 90 days", shown
 * only once counting has run for 90 days (before that a grey line says how many days so far).
 */
import clsx from 'clsx';
import { ArrowDown, ArrowLeft, ArrowUp } from 'lucide-react';
import { ReactElement, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Select } from '../../shared/ui/controls';
import { Skeleton } from '../../shared/ui/spinner';
import { useWorkspaceUsage, WorkspaceUsageItem } from './usage-api';
import { Sparkline } from './usage-charts';
import { UsageDialog } from './usage-panel';
import { COUNTING_NOTE, formatWhen, neverOpenedNote, PERIODS, sortUsageRows, UsageSortKey } from './usage-logic';

const COLUMNS: { key: UsageSortKey; label: string; numeric?: boolean }[] = [
  { key: 'name', label: 'Board' },
  { key: 'opens', label: 'Opens', numeric: true },
  { key: 'people', label: 'People', numeric: true },
  { key: 'last_opened_at', label: 'Last opened' }
];

/** The last 30 days as "YYYY-MM-DD", oldest first, for the sparkline's hover labels. */
function last30(): string[] {
  const out: string[] = [];
  const today = new Date();
  for (let i = 29; i >= 0; i -= 1) {
    const d = new Date(today.getFullYear(), today.getMonth(), today.getDate() - i);
    out.push(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`);
  }
  return out;
}

export default function UsagePage(): ReactElement {
  const [days, setDays] = useState('30');
  const [sort, setSort] = useState<{ key: UsageSortKey; desc: boolean }>({ key: 'opens', desc: true });
  const [open, setOpen] = useState<WorkspaceUsageItem | null>(null);
  const usage = useWorkspaceUsage(Number(days));
  const data = usage.data;
  const rows = useMemo(() => (data ? sortUsageRows(data.items, sort.key, sort.desc) : []), [data, sort]);
  const sparkDays = useMemo(last30, []);

  useEffect(() => {
    document.title = 'Board usage | Askboard';
  }, []);

  const sortBy = (key: UsageSortKey): void =>
    setSort((now) => (now.key === key ? { key, desc: !now.desc } : { key, desc: key !== 'name' }));

  return (
    <div className="mx-auto max-w-[62rem]">
      <Link
        to="/app/dashboards"
        className="inline-flex items-center gap-1.5 text-sm font-medium text-gray-600 hover:text-gray-900"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden />
        Boards
      </Link>
      <header className="mt-2 flex flex-wrap items-center justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-[1.75rem] leading-tight font-extrabold text-gray-900 sm:text-3xl">Board usage</h1>
          <p className="mt-1.5 text-[0.9375rem] text-gray-600">
            How often each board you can change was opened, and by how many people.
          </p>
        </div>
        {/* The shared Select is w-full; the wrapper sets its width. */}
        <div className="w-44 flex-none">
          <Select value={days} options={PERIODS} onChange={setDays} aria-label="Period" className="!h-10" />
        </div>
      </header>

      <div className="mt-6" aria-busy={usage.isLoading}>
        {usage.isError ? (
          <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {usage.error.message}
          </p>
        ) : !data ? (
          <div className="space-y-2">
            <Skeleton className="h-12" />
            <Skeleton className="h-12" />
            <Skeleton className="h-12" />
          </div>
        ) : rows.length === 0 ? (
          <p className="rounded-lg border border-dashed border-gray-300 px-4 py-10 text-center text-sm text-gray-500">
            There are no boards you can change yet.
          </p>
        ) : (
          <div className="overflow-x-auto rounded-lg border border-gray-200 bg-white">
            <table className="w-full min-w-[40rem]">
              <thead className="bg-gray-50">
                <tr>
                  {COLUMNS.map((col) => {
                    const active = sort.key === col.key;
                    return (
                      <th
                        key={col.key}
                        scope="col"
                        aria-sort={active ? (sort.desc ? 'descending' : 'ascending') : 'none'}
                        className={clsx(
                          'px-4 py-2.5 text-xs font-semibold whitespace-nowrap text-gray-500',
                          col.numeric ? 'text-right' : 'text-left'
                        )}
                      >
                        <button
                          type="button"
                          onClick={() => sortBy(col.key)}
                          className={clsx(
                            'inline-flex items-center gap-1 hover:text-gray-900',
                            active && 'text-gray-900'
                          )}
                        >
                          {col.label}
                          {active &&
                            (sort.desc ? (
                              <ArrowDown className="h-3.5 w-3.5" aria-hidden />
                            ) : (
                              <ArrowUp className="h-3.5 w-3.5" aria-hidden />
                            ))}
                        </button>
                      </th>
                    );
                  })}
                  <th
                    scope="col"
                    className="px-4 py-2.5 text-left text-xs font-semibold whitespace-nowrap text-gray-500"
                  >
                    Last 30 days
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {rows.map((row) => (
                  <tr key={row.dashboard_id}>
                    <td className="w-full max-w-0 px-4 py-2.5">
                      <button
                        type="button"
                        onClick={() => setOpen(row)}
                        className="block max-w-full truncate text-left text-sm font-semibold text-blue-700 hover:underline"
                        title={`Usage of ${row.name}`}
                      >
                        {row.name}
                      </button>
                    </td>
                    <td className="px-4 py-2.5 text-right text-sm text-gray-800 tabular-nums">
                      {row.opens.toLocaleString()}
                    </td>
                    <td className="px-4 py-2.5 text-right text-sm text-gray-800 tabular-nums">
                      {row.people.toLocaleString()}
                    </td>
                    <td className="px-4 py-2.5 text-sm whitespace-nowrap text-gray-600">
                      {formatWhen(row.last_opened_at)}
                    </td>
                    <td className="px-4 py-2.5">
                      <Sparkline
                        values={row.spark}
                        days={sparkDays}
                        label={`${row.name}: ${row.spark.reduce((a, b) => a + b, 0)} opens in the last 30 days`}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {data && (
        <section className="mt-8">
          <h2 className="text-base font-bold text-gray-900">Not opened in 90 days</h2>
          {data.never_opened === null || data.never_opened === undefined ? (
            <p className="mt-1.5 text-sm text-gray-500">{neverOpenedNote(data.counting_days)}</p>
          ) : data.never_opened.length === 0 ? (
            <p className="mt-1.5 text-sm text-gray-500">Every board was opened in the last 90 days.</p>
          ) : (
            <ul className="mt-2 divide-y divide-gray-100 rounded-lg border border-gray-200 bg-white">
              {data.never_opened.map((item) => (
                <li key={item.dashboard_id} className="px-4 py-2.5">
                  <Link
                    to={`/app/dashboards/${item.slug}`}
                    className="block truncate text-sm font-semibold text-blue-700 hover:underline"
                  >
                    {item.name}
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      <p className="mt-8 text-xs text-gray-500">{COUNTING_NOTE}</p>

      {open && <UsageDialog dashboardId={open.dashboard_id} name={open.name} onClose={() => setOpen(null)} />}
    </div>
  );
}
