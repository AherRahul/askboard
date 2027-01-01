/**
 * "Usage of {board}" (plan 13 3.16), opened from the board's "Usage" button by people who can change it.
 *
 * Top: the period ("Last 30 days"; 7, 30, 90 or 365 days). Scrolling body: three tiles (Opens, People, Public
 * link and embed opens), "Opens per day" (members and public as two lines), "Who opened it" (people, then one
 * unnamed row for public links and embeds) and "Tabs" (views per tab; a renamed tab keeps its count). Footer:
 * how an open is counted. Opens always include public ones; "Public link and embed opens" is their share.
 */
import { BarChart3 } from 'lucide-react';
import { ReactElement, ReactNode, useState } from 'react';
import { Dialog, DialogContent } from '../../shared/ui/overlays';
import { Select } from '../../shared/ui/controls';
import { Skeleton } from '../../shared/ui/spinner';
import { useDashboardUsage } from './usage-api';
import { OpensChart } from './usage-charts';
import { COUNTING_NOTE, formatWhen, PERIODS, whoRows } from './usage-logic';

function Tile({ label, value }: { label: string; value: number }): ReactElement {
  return (
    <div className="min-w-0 rounded-lg border border-gray-200 px-4 py-3">
      <p className="truncate text-xs font-medium text-gray-500">{label}</p>
      <p className="mt-1 text-2xl font-bold text-gray-900 tabular-nums">{value.toLocaleString()}</p>
    </div>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }): ReactElement {
  return (
    <section className="mt-6">
      <h3 className="text-sm font-semibold text-gray-900">{title}</h3>
      <div className="mt-2">{children}</div>
    </section>
  );
}

const TH = 'px-3 py-2 text-left text-xs font-semibold text-gray-500';
const TD = 'px-3 py-2 text-sm text-gray-800';

export function UsageDialog({
  dashboardId,
  name,
  onClose
}: {
  dashboardId: number;
  name: string;
  onClose: () => void;
}): ReactElement {
  const [days, setDays] = useState('30');
  const usage = useDashboardUsage(dashboardId, Number(days));
  const data = usage.data;
  const rows = data ? whoRows(data.people, data.totals.public_opens, data.totals.public_last_opened_at ?? null) : [];

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        width="max-w-[min(48rem,calc(100vw-2rem))]"
        title={
          <span className="flex min-w-0 items-center gap-2">
            <BarChart3 className="h-5 w-5 flex-none text-blue-600" aria-hidden />
            <span className="truncate">Usage of {name}</span>
          </span>
        }
      >
        <div className="flex items-center justify-between gap-3 px-6 pb-3">
          <p className="min-w-0 text-sm text-gray-500">Who opens this board, and which tabs they look at.</p>
          {/* The shared Select is w-full; the wrapper sets its width. */}
          <div className="w-40 flex-none">
            <Select value={days} options={PERIODS} onChange={setDays} aria-label="Period" className="!h-9 text-sm" />
          </div>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto px-6 pb-4" aria-busy={usage.isLoading}>
          {usage.isError ? (
            <p className="py-8 text-center text-sm text-gray-500">The usage couldn't load. Try again in a moment.</p>
          ) : !data ? (
            <div className="space-y-3">
              <Skeleton className="h-20 w-full" />
              <Skeleton className="h-56 w-full" />
            </div>
          ) : (
            <>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <Tile label="Opens" value={data.totals.opens} />
                <Tile label="People" value={data.totals.people} />
                <Tile label="Public link and embed opens" value={data.totals.public_opens} />
              </div>
              <Section title="Opens per day">
                <OpensChart series={data.series} />
              </Section>
              <Section title="Who opened it">
                {rows.length === 0 ? (
                  <p className="text-sm text-gray-500">Nobody opened it in this period.</p>
                ) : (
                  <div className="overflow-x-auto rounded-lg border border-gray-200">
                    <table className="w-full min-w-[28rem]">
                      <thead className="bg-gray-50">
                        <tr>
                          <th scope="col" className={TH}>
                            Person
                          </th>
                          <th scope="col" className={`${TH} text-right`}>
                            Opens
                          </th>
                          <th scope="col" className={TH}>
                            Last opened
                          </th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-gray-100">
                        {rows.map((row) => (
                          <tr key={row.key}>
                            <td className={`${TD} max-w-0 truncate ${row.isPublic ? 'text-gray-500 italic' : ''}`}>
                              {row.name}
                            </td>
                            <td className={`${TD} text-right tabular-nums`}>{row.opens.toLocaleString()}</td>
                            <td className={`${TD} whitespace-nowrap text-gray-600`}>{formatWhen(row.lastOpenedAt)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </Section>
              <Section title="Tabs">
                <div className="overflow-x-auto rounded-lg border border-gray-200">
                  <table className="w-full min-w-[20rem]">
                    <thead className="bg-gray-50">
                      <tr>
                        <th scope="col" className={TH}>
                          Tab
                        </th>
                        <th scope="col" className={`${TH} text-right`}>
                          Views
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-100">
                      {data.tabs.map((t) => (
                        <tr key={t.tab_key}>
                          <td className={`${TD} max-w-0 truncate`}>{t.name}</td>
                          <td className={`${TD} text-right tabular-nums`}>{t.views.toLocaleString()}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Section>
            </>
          )}
        </div>
        <p className="border-t border-gray-200 px-6 py-3 text-xs text-gray-500">{COUNTING_NOTE}</p>
      </DialogContent>
    </Dialog>
  );
}
