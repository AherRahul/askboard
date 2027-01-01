/**
 * The Preview tab (plan 03, 3.20): the first rows of the dataset as the person may see them.
 * Choices above the dataset's Preview row limit are left out. "Run again" skips any cached answer.
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { Lock, RefreshCw } from 'lucide-react';
import { ReactElement, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Select } from '../../shared/ui/controls';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { Dataset, datasetKeys, getPreview, usePreview } from './datasets-api';
import { cellText, isNumericType, previewLimits, timingText } from './datasets-logic';
import { LABEL } from './dataset-visuals';

export default function PreviewTab({ dataset }: { dataset: Dataset }): ReactElement {
  const queryClient = useQueryClient();
  const rowLimit = Number(dataset.extra_json.preview_row_limit ?? 100) || 100;
  const limits = previewLimits(rowLimit);
  const [limit, setLimit] = useState(() => (limits.includes(50) ? 50 : limits[limits.length - 1]));
  const [rerunning, setRerunning] = useState(false);
  const preview = usePreview(dataset.id, limit);
  const data = preview.data;
  const busy = preview.isFetching || rerunning;

  const runAgain = (): void => {
    setRerunning(true);
    getPreview(dataset.id, limit, true)
      .then((next) => queryClient.setQueryData(datasetKeys.preview(dataset.id, limit), next))
      .catch((error: unknown) => {
        toast.error(error);
        void preview.refetch();
      })
      .finally(() => setRerunning(false));
  };

  const masked = data?.columns.some((column) => column.masked) ?? false;

  return (
    <section className="rounded-xl border border-gray-200 bg-white">
      <div className="flex flex-wrap items-center gap-3 border-b border-gray-200 px-4 py-3">
        <span className={LABEL}>Rows</span>
        <div className="w-[11.875rem]">
          <Select
            value={String(limit)}
            options={limits.map((value) => ({ value: String(value), label: `First ${value} rows` }))}
            onChange={(value) => setLimit(Number(value))}
            aria-label="Rows"
            className="!h-9 !text-sm"
          />
        </div>
        {data && !busy && <span className="text-xs text-gray-500">{data.columns.length} columns</span>}
        <span className="ml-auto text-xs text-gray-500" aria-live="polite">
          {busy ? 'Running…' : data ? timingText(data.row_count, data.has_more, data.duration_ms) : ''}
        </span>
        <Button variant="outline" size="sm" onClick={runAgain} disabled={busy}>
          <RefreshCw className={clsx('h-4 w-4', busy && 'animate-spin')} aria-hidden />
          Run again
        </Button>
      </div>

      {masked && (
        <p className="border-b border-gray-200 px-4 py-2 text-xs text-gray-500">
          Row or column rules apply to you here.
        </p>
      )}

      {preview.isError && !rerunning ? (
        <div role="alert" className="m-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          <p>{preview.error.message}</p>
          <Button variant="outline" size="sm" className="mt-2" onClick={runAgain}>
            Run again
          </Button>
        </div>
      ) : !data || (busy && !data) ? (
        <div className="space-y-2 p-4" aria-busy>
          {Array.from({ length: 8 }, (_, index) => (
            <Skeleton key={index} className="h-6 w-full" />
          ))}
        </div>
      ) : (
        <div className={clsx('overflow-x-auto', busy && 'opacity-60')}>
          <table className="w-max min-w-full border-collapse text-left text-[0.8125rem]">
            <thead>
              <tr className="border-b border-gray-200 bg-gray-50">
                <th scope="col" className="w-12 px-3 py-2 text-right font-semibold text-gray-400">
                  #
                </th>
                {data.columns.map((column) => (
                  <th
                    key={column.name}
                    scope="col"
                    className={clsx(
                      'px-3 py-2 font-bold whitespace-nowrap text-gray-900',
                      isNumericType(column.data_type) && 'text-right'
                    )}
                  >
                    <span className="inline-flex items-center gap-1">
                      {column.masked && <Lock className="h-3 w-3 text-gray-500" aria-label="Masked" />}
                      {column.name}
                    </span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.rows.length === 0 ? (
                <tr>
                  <td colSpan={data.columns.length + 1} className="px-3 py-8 text-center text-sm text-gray-500">
                    No rows.
                  </td>
                </tr>
              ) : (
                data.rows.map((row, rowIndex) => (
                  <tr key={rowIndex} className="border-b border-gray-100 last:border-b-0 hover:bg-gray-50/60">
                    <td className="px-3 py-1.5 text-right text-gray-400 tabular-nums">{rowIndex + 1}</td>
                    {data.columns.map((column, columnIndex) => {
                      const numeric = isNumericType(column.data_type);
                      const text = column.masked ? '••••' : cellText(row[columnIndex], column.data_type);
                      return (
                        <td
                          key={column.name}
                          title={text.length > 16 ? text : undefined}
                          className={clsx(
                            'max-w-[8.125rem] truncate px-3 py-1.5 text-gray-800',
                            numeric && 'text-right tabular-nums',
                            row[columnIndex] === null && 'text-gray-300'
                          )}
                        >
                          {row[columnIndex] === null && !column.masked ? 'null' : text}
                        </td>
                      );
                    })}
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
