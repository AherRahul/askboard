/**
 * SQL query preview (plan 11, 3.4): the first 100 rows of a source's SQL, as Python will see it.
 *
 *   [db] SQL query preview  `orders`
 *        shop db · public · 100+ rows, 42 ms
 *   ┌ # │ order_id │ placed_at │ ... ┐   (scrolls inside the dialog)
 *   In Python as orders                        [Close] [+ Stage as DataFrame]
 *
 * Opened from "Preview SQL results" (with Stage as DataFrame) and from a staged frame's Run (without it).
 * The call is POST /sql/run with `inline` and `preview` (6.13); refusals and parse errors show in a red box.
 */
import { Database, Plus } from 'lucide-react';
import { ReactElement, useEffect, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '../../shared/ui/overlays';
import { Spinner } from '../../shared/ui/spinner';
import { IPreview, previewSql } from './pythonlab-api';
import { formatCell, formatCount, MONO_STACK } from './pythonlab-logic';

export interface IPreviewSource {
  alias: string;
  connectionId: number;
  connectionName: string;
  schema: string | null;
  sql: string;
}

interface IPreviewDialogProps {
  source: IPreviewSource | null;
  onClose: () => void;
  /** "Stage as DataFrame": absent for a frame that is already staged. */
  onStage?: (preview: IPreview) => void;
  staging?: boolean;
}

const PREVIEW_ROWS = 100;

type State = { status: 'loading' } | { status: 'error'; message: string } | { status: 'ready'; preview: IPreview };

export default function PreviewDialog({
  source,
  onClose,
  onStage,
  staging = false
}: IPreviewDialogProps): ReactElement {
  const [state, setState] = useState<State>({ status: 'loading' });

  useEffect(() => {
    if (!source) return;
    let live = true;
    setState({ status: 'loading' });
    previewSql({ connectionId: source.connectionId, schema: source.schema, sql: source.sql, fetchSize: PREVIEW_ROWS })
      .then((preview) => live && setState({ status: 'ready', preview }))
      .catch(
        (error: unknown) =>
          live && setState({ status: 'error', message: error instanceof Error ? error.message : String(error) })
      );
    return () => {
      live = false;
    };
  }, [source]);

  const subtitle = (() => {
    if (!source) return '';
    const parts = [source.connectionName, ...(source.schema ? [source.schema] : [])];
    if (state.status === 'ready') {
      const { rows, hasMore, durationMs } = state.preview;
      parts.push(`${formatCount(rows.length)}${hasMore ? '+' : ''} rows, ${formatCount(durationMs)} ms`);
    }
    return parts.join(' \u00b7 ');
  })();

  return (
    <Dialog open={source !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent title="SQL query preview" bare width="max-w-[56.25rem]" className="bg-gray-50">
        <div className="flex-none px-6 pt-5 pr-14 pb-3">
          <div className="flex min-w-0 items-center gap-2">
            <Database className="h-5 w-5 flex-none text-blue-600" aria-hidden />
            <DialogTitle className="text-lg font-bold text-gray-900">SQL query preview</DialogTitle>
            {source && (
              <span
                style={{ fontFamily: MONO_STACK }}
                className="truncate rounded-md bg-blue-50 px-2 py-0.5 text-xs font-semibold text-blue-600"
              >
                {source.alias}
              </span>
            )}
          </div>
          <DialogDescription className="mt-1 text-sm text-gray-500">{subtitle}</DialogDescription>
        </div>

        <div className="min-h-0 flex-1 px-6">
          {state.status === 'loading' ? (
            <p className="flex items-center justify-center gap-2 py-12 text-sm text-gray-600">
              <Spinner className="h-4 w-4 text-blue-600" /> Running query...
            </p>
          ) : state.status === 'error' ? (
            <div
              role="alert"
              className="rounded-lg border border-red-200 bg-red-100/60 p-4 text-sm break-words whitespace-pre-wrap text-red-700"
            >
              {state.message}
            </div>
          ) : (
            <PreviewGrid preview={state.preview} />
          )}
        </div>

        <div className="flex flex-none flex-wrap items-center justify-between gap-3 px-6 pt-4 pb-5">
          <p style={{ fontFamily: MONO_STACK }} className="text-xs text-gray-500">
            In Python as <span className="font-semibold text-blue-600">{source?.alias}</span>
          </p>
          <div className="flex items-center gap-2">
            <Button variant="outline" onClick={onClose}>
              Close
            </Button>
            {onStage && (
              <Button
                onClick={() => state.status === 'ready' && onStage(state.preview)}
                disabled={state.status !== 'ready'}
                loading={staging}
              >
                {!staging && <Plus className="h-4 w-4" />} Stage as DataFrame
              </Button>
            )}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function PreviewGrid({ preview }: { preview: IPreview }): ReactElement {
  if (preview.columns.length === 0) {
    return <p className="py-10 text-center text-sm text-gray-500">The query returned no rows.</p>;
  }
  return (
    <div className="max-h-[min(70vh,36rem)] overflow-auto rounded-lg border border-gray-200 bg-white">
      <table aria-label="Preview rows" className="min-w-full border-collapse text-[0.8125rem]">
        <thead className="sticky top-0 z-10 bg-gray-100">
          <tr>
            <th scope="col" className="border-b border-gray-200 px-3 py-2 text-left font-semibold text-gray-700">
              #
            </th>
            {preview.columns.map((column) => (
              <th
                key={column}
                scope="col"
                className="border-b border-gray-200 px-3 py-2 text-left font-semibold whitespace-nowrap text-gray-900"
              >
                {column}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {preview.rows.map((row, index) => (
            <tr key={index} className="border-b border-gray-100 last:border-b-0">
              <td className="px-3 py-1.5 text-blue-600 tabular-nums">{index + 1}</td>
              {preview.columns.map((column) => {
                const value = row[column];
                return (
                  <td
                    key={column}
                    className={
                      typeof value === 'number'
                        ? 'px-3 py-1.5 text-right whitespace-nowrap text-gray-900 tabular-nums'
                        : 'max-w-[20rem] truncate px-3 py-1.5 whitespace-nowrap text-gray-900'
                    }
                  >
                    {formatCell(value)}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
