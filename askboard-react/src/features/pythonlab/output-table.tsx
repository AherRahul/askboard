/**
 * A table output (plan 11, 3.12): search, "Rows 1–54 of 54", then the grid.
 *
 * - "#" then the output's columns; header bold and sticky; row numbers grey.
 * - Text left, numbers right with grouping and at most 2 decimals; NaN and None as "–"; timestamps as ISO.
 * - Click a cell to copy its full value ("Copied").
 * - Only the rows in view are drawn (TanStack Virtual). The first 500 rows come with the run; scrolling near the
 *   end reads the next 500 while the output has more.
 */
import { useVirtualizer } from '@tanstack/react-virtual';
import clsx from 'clsx';
import { Search } from 'lucide-react';
import { ReactElement, useEffect, useMemo, useRef, useState } from 'react';
import { Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { scaled } from '../../shared/utils/ui-scale';
import { filterTableRows, formatCell, IColumnInfo, isNumericDtype, rawText, rowsRangeText } from './pythonlab-logic';
import { ITableState } from './run-store';

const ROW_PX = 32;
const NUMBER_COLUMN_PX = 56;

interface IOutputTableProps {
  table: ITableState;
  onMore: () => void;
}

/** A column's width from its name and its first 50 values: 80 to 360 px at the default scale. */
function naturalWidth(column: IColumnInfo, index: number, rows: unknown[][]): number {
  let longest = column.name.length + 2;
  for (const row of rows.slice(0, 50)) longest = Math.max(longest, formatCell(row[index], column.type).length);
  return Math.min(360, Math.max(80, longest * 7.5 + 28));
}

export default function OutputTable({ table, onMore }: IOutputTableProps): ReactElement {
  const scrollRef = useRef<HTMLDivElement>(null);
  const [search, setSearch] = useState('');
  const rowHeight = scaled(ROW_PX);
  const numberColumn = scaled(NUMBER_COLUMN_PX);
  const { columns, rows } = table;

  const shown = useMemo(() => filterTableRows(rows, columns, search), [rows, columns, search]);
  const numeric = useMemo(
    () =>
      columns.map(
        (column, index) =>
          isNumericDtype(column.type) || typeof rows.find((row) => row[index] !== null)?.[index] === 'number'
      ),
    [columns, rows]
  );

  // Natural widths, stretched to fill the grid when the table is narrow.
  const [gridWidth, setGridWidth] = useState(0);
  useEffect(() => {
    const element = scrollRef.current;
    if (!element || typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(([entry]) => setGridWidth(Math.floor(entry.contentRect.width)));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  const widths = useMemo(() => {
    const natural = columns.map((column, index) => scaled(naturalWidth(column, index, rows)));
    const total = natural.reduce((sum, width) => sum + width, 0);
    const room = gridWidth - numberColumn;
    if (room <= total || total === 0) return natural;
    return natural.map((width) => Math.floor((width / total) * room));
  }, [columns, rows, gridWidth, numberColumn]);
  const totalWidth = numberColumn + widths.reduce((sum, width) => sum + width, 0);

  const virtualizer = useVirtualizer({
    count: shown.length,
    getScrollElement: () => scrollRef.current,
    estimateSize: () => rowHeight,
    overscan: 12
  });
  const items = virtualizer.getVirtualItems();
  const lastIndex = items.length ? items[items.length - 1].index : -1;

  // Near the end of what's loaded: read the next page (not while searching, which looks at loaded rows only).
  useEffect(() => {
    if (!search && table.hasMore && !table.loading && lastIndex >= rows.length - 20) onMore();
  }, [search, table.hasMore, table.loading, lastIndex, rows.length, onMore]);

  const copy = async (value: unknown): Promise<void> => {
    try {
      await navigator.clipboard.writeText(rawText(value));
      toast.success('Copied');
    } catch {
      toast.error("Couldn't copy to the clipboard");
    }
  };

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex flex-none flex-wrap items-center gap-3 border-b border-gray-200 px-6 py-2.5">
        <div className="relative w-full max-w-[16rem]">
          <Search
            className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-gray-500"
            aria-hidden
          />
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search rows..."
            aria-label="Search rows"
            className="h-9 w-full !rounded-lg !pl-9 text-sm"
          />
        </div>
        <p className="text-xs text-gray-600 tabular-nums">
          {rowsRangeText(
            search ? shown.length : rows.length,
            search ? shown.length : table.rowCount,
            Boolean(search.trim()),
            rows.length
          )}
        </p>
        {table.loading && <Spinner className="h-3.5 w-3.5 text-blue-600" />}
        {table.error && (
          <p role="alert" className="text-xs text-red-600">
            {table.error}
          </p>
        )}
      </div>

      <div
        ref={scrollRef}
        role="grid"
        aria-label="Output rows"
        aria-rowcount={shown.length + 1}
        aria-colcount={columns.length + 1}
        className="relative min-h-0 flex-1 overflow-auto"
      >
        <div style={{ width: totalWidth, minWidth: '100%' }}>
          <div role="row" className="sticky top-0 z-20 flex h-9 border-b border-gray-200 bg-gray-50">
            <div
              role="columnheader"
              style={{ width: numberColumn }}
              className="sticky left-0 z-10 flex flex-none items-center border-r border-gray-200 bg-gray-50 px-3 text-[0.8125rem] font-semibold text-gray-700"
            >
              #
            </div>
            {columns.map((column, index) => (
              <div
                key={`${column.name}-${index}`}
                role="columnheader"
                title={`${column.name} (${column.type})`}
                style={{ width: widths[index] }}
                className={clsx(
                  'flex flex-none items-center truncate px-3 text-[0.8125rem] font-semibold text-gray-900',
                  numeric[index] && 'justify-end'
                )}
              >
                <span className="truncate">{column.name}</span>
              </div>
            ))}
          </div>

          <div style={{ height: virtualizer.getTotalSize(), position: 'relative' }}>
            {items.map((item) => {
              const row = shown[item.index];
              return (
                <div
                  key={item.key}
                  role="row"
                  aria-rowindex={item.index + 2}
                  style={{ height: rowHeight, transform: `translateY(${item.start}px)` }}
                  className="absolute top-0 left-0 flex w-full border-b border-gray-100 bg-white hover:bg-blue-50"
                >
                  <div
                    role="rowheader"
                    style={{ width: numberColumn }}
                    className="sticky left-0 flex flex-none items-center border-r border-gray-200 bg-inherit px-3 text-[0.8125rem] text-gray-500 tabular-nums"
                  >
                    {item.index + 1}
                  </div>
                  {columns.map((column, index) => {
                    const text = formatCell(row[index], column.type);
                    return (
                      <div
                        key={`${column.name}-${index}`}
                        role="gridcell"
                        tabIndex={-1}
                        onClick={() => void copy(row[index])}
                        title={text.length > 24 ? text : undefined}
                        style={{ width: widths[index] }}
                        className={clsx(
                          'flex-none cursor-copy truncate px-3 text-[0.8125rem] leading-8 text-gray-900',
                          numeric[index] ? 'text-right tabular-nums' : 'text-left'
                        )}
                      >
                        {text}
                      </div>
                    );
                  })}
                </div>
              );
            })}
          </div>
          {shown.length === 0 && (
            <p className="sticky left-0 w-full py-6 text-center text-sm text-gray-500">
              {search ? 'No rows match the search.' : 'The table has no rows.'}
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
