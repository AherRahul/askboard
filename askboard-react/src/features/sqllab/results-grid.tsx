/**
 * The results grid (plan 02, 3.7): a page of up to 500 rows.
 *
 * - Header on light grey: a type icon in a small tinted square ("#" numbers, a clock for dates and times,
 *   "?" for text and the rest), then the bold name; numeric headers sit at the right, icon
 *   still first. Click a header to sort this page; drag its right edge to resize (80 to 400 px to
 *   start, from the header and the first 50 rows). Narrow results stretch to fill the grid's width.
 * - A "#" column of row numbers with a line on its right, sticky at the left; the header sticks to the top.
 * - Numbers right-aligned; NULL in grey italics; long values cut with an ellipsis, full text on hover.
 * - Only the rows in view are drawn (TanStack Virtual), so 500 rows scroll smoothly.
 */
import { useVirtualizer } from '@tanstack/react-virtual';
import clsx from 'clsx';
import { ArrowDown, ArrowUp } from 'lucide-react';
import { PointerEvent as ReactPointerEvent, ReactElement, useEffect, useMemo, useRef, useState } from 'react';
import { scaled } from '../../shared/utils/ui-scale';
import {
  BADGE,
  cellText,
  columnWidth,
  dtypeFamily,
  fillWidths,
  IColumn,
  Row,
  SortDirection,
  sortRows
} from './sqllab-logic';

// Pixel sizes at the browser's default scale; the grid shrinks them with the rest of the app (ui-scale.ts).
const ROW_PX = 32;
const NUMBER_COLUMN_PX = 56;

interface IResultsGridProps {
  columns: IColumn[];
  rows: Row[];
  /** The page's first row number minus one (offset 500 shows rows 501...). */
  offset: number;
  /** Shown under the header when there are no rows ("No rows returned."). */
  emptyText?: string;
}

export default function ResultsGrid({ columns, rows, offset, emptyText }: IResultsGridProps): ReactElement {
  const scrollRef = useRef<HTMLDivElement>(null);
  const rowHeight = scaled(ROW_PX);
  const numberColumn = scaled(NUMBER_COLUMN_PX);
  const [sort, setSort] = useState<{ column: string; direction: SortDirection } | null>(null);
  const [resized, setResized] = useState<Record<string, number>>({});

  // A new result: forget the sort and the dragged widths.
  const signature = columns.map((column) => `${column.name}:${column.type}`).join('|');
  const [seen, setSeen] = useState(signature);
  if (seen !== signature) {
    setSeen(signature);
    setSort(null);
    setResized({});
  }

  // The grid's inner width (without its scrollbar), so narrow results can stretch to fill it.
  const [gridWidth, setGridWidth] = useState(0);
  useEffect(() => {
    const element = scrollRef.current;
    if (!element || typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(([entry]) => setGridWidth(Math.floor(entry.contentRect.width)));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const widths = useMemo(() => {
    const natural = columns.map((column) => resized[column.name] ?? scaled(columnWidth(column, rows)));
    if (gridWidth === 0) return natural;
    const dragged = columns.map((column) => column.name in resized);
    return fillWidths(natural, dragged, gridWidth - numberColumn);
  }, [columns, rows, resized, gridWidth]);
  const totalWidth = numberColumn + widths.reduce((sum, width) => sum + width, 0);
  const shown = useMemo(() => (sort ? sortRows(rows, sort.column, sort.direction) : rows), [rows, sort]);

  const virtualizer = useVirtualizer({
    count: shown.length,
    getScrollElement: () => scrollRef.current,
    estimateSize: () => rowHeight,
    overscan: 12
  });

  const toggleSort = (name: string): void =>
    setSort((current) =>
      current?.column !== name
        ? { column: name, direction: 'asc' }
        : current.direction === 'asc'
          ? { column: name, direction: 'desc' }
          : null
    );

  const startResize = (event: ReactPointerEvent, name: string, from: number): void => {
    event.preventDefault();
    event.stopPropagation();
    const startX = event.clientX;
    const move = (moveEvent: PointerEvent): void =>
      setResized((current) => ({ ...current, [name]: Math.max(60, Math.round(from + moveEvent.clientX - startX)) }));
    const stop = (): void => {
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', stop);
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', stop);
  };

  return (
    <div
      ref={scrollRef}
      role="grid"
      aria-label="Query results"
      aria-rowcount={shown.length + 1}
      aria-colcount={columns.length + 1}
      className="relative min-h-0 flex-1 overflow-auto"
    >
      <div style={{ width: totalWidth, minWidth: '100%' }}>
        {/* header */}
        <div role="row" className="sticky top-0 z-20 flex h-9 border-b border-gray-200 bg-gray-100">
          <div
            role="columnheader"
            style={{ width: numberColumn }}
            className="sticky left-0 z-10 flex flex-none items-center border-r border-gray-200 bg-gray-100 px-3 text-[0.8125rem] font-semibold text-gray-700"
          >
            #
          </div>
          {columns.map((column, index) => {
            const family = dtypeFamily(column.type);
            const numeric = family === 'number';
            const sorted = sort?.column === column.name ? sort.direction : null;
            return (
              <div
                key={column.name}
                role="columnheader"
                aria-sort={sorted === 'asc' ? 'ascending' : sorted === 'desc' ? 'descending' : 'none'}
                style={{ width: widths[index] }}
                className="relative flex flex-none"
              >
                <button
                  type="button"
                  onClick={() => toggleSort(column.name)}
                  title={`${column.name} (${column.type})`}
                  className={clsx(
                    'flex min-w-0 flex-1 items-center gap-1.5 px-3 text-[0.8125rem] font-semibold text-gray-900 hover:bg-gray-200/60',
                    numeric && 'justify-end'
                  )}
                >
                  <span
                    aria-hidden
                    className="grid h-4 w-4 flex-none place-items-center rounded-[0.1875rem] bg-blue-50 text-[0.625rem] leading-none font-bold text-blue-600"
                  >
                    {BADGE[family]}
                  </span>
                  <span className="truncate">{column.name}</span>
                  {sorted === 'asc' && <ArrowUp className="h-3 w-3 flex-none text-gray-500" aria-hidden />}
                  {sorted === 'desc' && <ArrowDown className="h-3 w-3 flex-none text-gray-500" aria-hidden />}
                </button>
                <span
                  role="separator"
                  aria-orientation="vertical"
                  aria-label={`Resize ${column.name}`}
                  onPointerDown={(event) => startResize(event, column.name, widths[index])}
                  className="absolute top-0 right-0 z-10 h-full w-1.5 cursor-col-resize hover:bg-blue-600/30"
                />
              </div>
            );
          })}
        </div>

        {/* body: only the rows in view */}
        <div style={{ height: virtualizer.getTotalSize(), position: 'relative' }}>
          {virtualizer.getVirtualItems().map((item) => {
            const row = shown[item.index];
            return (
              <div
                key={item.key}
                role="row"
                aria-rowindex={item.index + 2}
                style={{ height: rowHeight, transform: `translateY(${item.start}px)` }}
                className={clsx(
                  'absolute top-0 left-0 flex w-full border-b border-gray-100 hover:bg-blue-50',
                  item.index % 2 === 1 ? 'bg-[#f8fafd]' : 'bg-white'
                )}
              >
                <div
                  role="rowheader"
                  style={{ width: numberColumn }}
                  className="sticky left-0 flex flex-none items-center border-r border-gray-200 bg-inherit px-3 text-[0.8125rem] text-blue-600 tabular-nums"
                >
                  {offset + item.index + 1}
                </div>
                {columns.map((column, index) => (
                  <Cell
                    key={column.name}
                    value={row[column.name]}
                    width={widths[index]}
                    numeric={dtypeFamily(column.type) === 'number'}
                  />
                ))}
              </div>
            );
          })}
        </div>
        {shown.length === 0 && emptyText && (
          <p className="sticky left-0 w-full py-6 text-center text-sm text-gray-500">{emptyText}</p>
        )}
      </div>
    </div>
  );
}

function Cell({ value, width, numeric }: { value: unknown; width: number; numeric: boolean }): ReactElement {
  const text = cellText(value);
  const isNull = value === null || value === undefined;
  return (
    <div
      role="gridcell"
      style={{ width }}
      title={text.length > 24 ? text : undefined}
      className={clsx(
        'flex-none truncate px-3 text-[0.8125rem] leading-8',
        numeric ? 'text-right tabular-nums' : 'text-left',
        isNull ? 'text-gray-400 italic' : 'text-gray-900'
      )}
    >
      {text}
    </div>
  );
}
