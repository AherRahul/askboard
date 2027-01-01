/**
 * The delivery log (plan 10, 3.8): each time an alert or report ran, whether it fired or was sent, to whom, and why
 * it failed. A modal about 760 px wide: WHEN, RESULT, TO, DETAIL, 20 a page with Previous / Next, newest first
 * (`GET /alerts/{id}/deliveries`).
 */
import clsx from 'clsx';
import { ReactElement, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Dialog, DialogContent } from '../../shared/ui/overlays';
import { Skeleton } from '../../shared/ui/spinner';
import { pageCount } from '../../shared/utils/paging';
import { usePreferences } from '../shell/app-layout';
import { useDeliveries } from './alerts-api';
import {
  DELIVERY_PAGE_SIZE,
  deliveryDetail,
  deliveryResult,
  emptyLogText,
  expressionOf,
  formatWhen,
  recipientsCell,
  ResultTone
} from './alerts-logic';
import type { IAlert } from './alerts-types';

const TONES: Record<ResultTone, string> = {
  amber: 'border-amber-300 bg-amber-50 text-amber-700',
  grey: 'border-gray-200 bg-gray-100 text-gray-700',
  green: 'border-green-200 bg-green-100 text-green-800',
  red: 'border-red-200 bg-red-100 text-red-800'
};

const COLUMNS = ['When', 'Result', 'To', 'Detail'];

function DeliveryLog({ alert }: { alert: IAlert }): ReactElement {
  const [page, setPage] = useState(1);
  const log = useDeliveries(alert.id, page);
  const rows = log.data?.data ?? [];
  const total = log.data?.meta.total ?? 0;
  const pages = pageCount(DELIVERY_PAGE_SIZE, total);
  const expression = expressionOf(alert);
  // The workspace's own locale and time zone ("26/12/2026, 07:00 am" in en-IN), not the browser's.
  const preferences = usePreferences().data;
  const when = (iso: string): string => formatWhen(iso, preferences?.locale, preferences?.timezone || undefined);

  return (
    <>
      <div className="min-h-0 flex-1 overflow-y-auto px-6 pt-4 pb-2">
        <div className="overflow-x-auto rounded-xl border border-gray-200">
          <table className="w-full min-w-[40rem] table-fixed text-left text-sm">
            <colgroup>
              <col className="w-[11rem]" />
              <col className="w-[9.5rem]" />
              <col className="w-[12rem]" />
              <col />
            </colgroup>
            <thead className="border-b border-gray-200 bg-gray-50 text-xs font-semibold tracking-wide text-gray-600 uppercase">
              <tr>
                {COLUMNS.map((heading) => (
                  <th key={heading} scope="col" className="px-4 py-3">
                    {heading}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {log.isPending ? (
                Array.from({ length: 3 }, (_, index) => (
                  <tr key={index} className="border-b border-gray-100 last:border-0">
                    <td colSpan={COLUMNS.length} className="px-4 py-3">
                      <Skeleton className="h-5 w-full" />
                    </td>
                  </tr>
                ))
              ) : log.isError ? (
                <tr>
                  <td colSpan={COLUMNS.length} className="px-4 py-8 text-center text-sm text-red-600">
                    {log.error.message}
                  </td>
                </tr>
              ) : rows.length === 0 ? (
                <tr>
                  <td colSpan={COLUMNS.length} className="px-4 py-8 text-center text-sm text-gray-600">
                    {emptyLogText(alert.type, alert.active ? alert.next_run_at : null)}
                  </td>
                </tr>
              ) : (
                rows.map((delivery) => {
                  const result = deliveryResult(alert.type, delivery);
                  const detail = deliveryDetail(alert.type, delivery, expression);
                  return (
                    <tr key={delivery.id} className="border-b border-gray-100 align-top last:border-0">
                      <td className="px-4 py-3 whitespace-nowrap text-gray-800">{when(delivery.started_at)}</td>
                      <td className="px-4 py-3">
                        <span
                          className={clsx(
                            'inline-block rounded-full border px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap',
                            TONES[result.tone]
                          )}
                        >
                          {result.label}
                        </span>
                      </td>
                      <td className="px-4 py-3 break-words text-gray-700" title={delivery.recipients.join(', ')}>
                        {recipientsCell(delivery.recipients)}
                      </td>
                      <td className="min-w-0 px-4 py-3">
                        <span className="flex flex-wrap items-center gap-1.5">
                          {delivery.is_test && (
                            <span className="rounded bg-blue-50 px-1.5 py-0.5 text-[0.6875rem] font-bold tracking-wide text-blue-700 uppercase">
                              Test
                            </span>
                          )}
                          <span
                            className={clsx(
                              'min-w-0 break-words',
                              delivery.status === 'failed' ? 'text-red-700' : 'text-gray-700'
                            )}
                          >
                            {detail}
                          </span>
                        </span>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
      <div className="flex flex-none items-center justify-between gap-3 px-6 pt-3 pb-5">
        <p className="text-[0.8125rem] text-gray-600">{total > 0 ? `Page ${page} of ${pages}` : ''}</p>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={() => setPage(page - 1)} disabled={page <= 1}>
            Previous
          </Button>
          <Button variant="outline" size="sm" onClick={() => setPage(page + 1)} disabled={page >= pages}>
            Next
          </Button>
        </div>
      </div>
    </>
  );
}

export default function DeliveryLogDialog({
  alert,
  onClose
}: {
  alert: IAlert | null;
  onClose: () => void;
}): ReactElement {
  return (
    <Dialog open={alert !== null} onOpenChange={(open) => !open && onClose()}>
      {alert && (
        <DialogContent title="Delivery log" description={alert.name} width="max-w-[47.5rem]">
          <DeliveryLog key={alert.id} alert={alert} />
        </DialogContent>
      )}
    </Dialog>
  );
}
