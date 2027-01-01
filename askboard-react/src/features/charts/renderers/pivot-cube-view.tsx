/**
 * The Pivot cube (plan 04, section 3.13.35): one pivot table per value, each on a face of a cube. The face
 * in front is a full, flat table you read and scroll; in the tilted view the cube's top and right faces show
 * beside it (the right face is the next value as a small heat grid, which turns to the front when clicked
 * or dragged). Tabs and arrows turn the cube too. Selecting a cell outlines it on every face and lists its
 * value for each one under the cube.
 *
 * The numbers come from pivot.ts, one model per value; six values at most (a cube has six faces).
 */
import clsx from 'clsx';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState, type PointerEvent, type ReactElement } from 'react';
import type { IChartTheme } from '../../../shared/utils/chart-theme';
import { formatPercent } from '../format';
import type { ChartConfig, IChartReply } from './chart-view';
import { planColumns } from './columns';
import { ScreenReaderTable } from './data-table';
import { alpha, mix } from './drawing-kit';
import type { IChartPick } from './echart-box';
import { nameOf, readBool, readString, valueFormatter } from './option-kit';
import { buildPivot, headerSpans, type IPivotColumn, type IPivotModel } from './pivot';
import { useBoxSize } from './use-box-size';

export const CUBE_FACES = 6;

interface IPivotCubeProps {
  reply: IChartReply;
  config: ChartConfig;
  theme: IChartTheme;
  locale?: string;
  currency?: string;
  onPick?: (pick: IChartPick) => void;
}

/** A cell picked on one face, found on the others by its row and column. */
interface ICellKey {
  row: string;
  column: string;
}

const columnKey = (column: IPivotColumn) => (column.total ? '\u0002total' : column.path.join('\u0001'));

/** One model per value: the same rows and columns, each face showing one measure. */
// eslint-disable-next-line react-refresh/only-export-components -- tested on its own; the view is the default use
export function cubeFaces(
  reply: IChartReply,
  config: ChartConfig
): { label: string; column: string; model: IPivotModel }[] {
  const plan = planColumns('pivot_3d', config, reply.columns);
  const measures = (plan.measures.y ?? []).slice(0, CUBE_FACES);
  return measures.map((measure) => ({
    label: nameOf({ config, labels: reply.labels }, measure.column),
    column: measure.column,
    model: buildPivot(
      reply.rows,
      reply.columns,
      { ...config, y: [measure.column] },
      undefined,
      reply.labels,
      reply.notAdditive
    )
  }));
}

export function PivotCubeView({ reply, config, theme, locale, currency, onPick }: IPivotCubeProps): ReactElement {
  const faces = useMemo(() => cubeFaces(reply, config), [reply, config]);
  const formats = useMemo(() => {
    const context = {
      chartType: 'pivot_3d',
      rows: reply.rows,
      columns: reply.columns,
      config,
      metricFormats: reply.metricFormats,
      labels: reply.labels,
      theme,
      locale,
      currency
    };
    return faces.map((face) => valueFormatter(context, face.column));
  }, [faces, reply, config, theme, locale, currency]);
  const [face, setFace] = useState(0);
  const [selected, setSelected] = useState<ICellKey | null>(null);
  const [box, size] = useBoxSize<HTMLDivElement>();
  const front = useRef<HTMLDivElement>(null);
  const turned = useRef(false);
  const drag = useRef<{ start: number; moved: number } | null>(null);
  const current = Math.min(face, Math.max(0, faces.length - 1));

  // The table's own height: the cube is drawn only as tall as it (up to the box), so a few rows don't sit
  // on a tall, empty front face.
  const [tableHeight, setTableHeight] = useState(0);
  const watcher = useRef<ResizeObserver | null>(null);
  const table = useCallback((node: HTMLTableElement | null) => {
    watcher.current?.disconnect();
    watcher.current = null;
    if (!node || typeof ResizeObserver === 'undefined') return;
    watcher.current = new ResizeObserver(() => setTableHeight(node.offsetHeight));
    watcher.current.observe(node);
  }, []);

  // The face that comes forward swings in from the side, unless motion is turned down.
  useEffect(() => {
    if (!turned.current) return;
    turned.current = false;
    const element = front.current;
    const still =
      typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (!element || still || typeof element.animate !== 'function') return;
    element.animate(
      [
        { transform: 'perspective(900px) rotateY(-28deg)', transformOrigin: 'left center', opacity: 0.35 },
        { transform: 'none', transformOrigin: 'left center', opacity: 1 }
      ],
      { duration: 260, easing: 'cubic-bezier(0.2, 0.7, 0.2, 1)' }
    );
  }, [current]);

  if (faces.length === 0)
    return <p className="grid h-full place-items-center text-sm text-gray-500">Add the row and value fields.</p>;

  const turn = (to: number) => {
    const next = (to + faces.length) % faces.length;
    if (next === current) return;
    turned.current = true;
    setFace(next);
  };
  const tilted = readString(config, 'pivot3dCubeAngle', 'tilted') !== 'flat';
  const heatmap = readBool(config, 'pivotHeatmap', true);
  const grid = config.showGrid !== false;
  const shown = faces[current];
  const model = shown.model;
  const share = model.share;
  const show = (value: number | null, index: number) =>
    value === null ? '' : share ? formatPercent(value) : (formats[index]?.(value) ?? String(value));
  const depth = size ? Math.round(Math.min(64, Math.max(26, Math.min(size.width, size.height) * 0.1))) : 40;
  const edge = tilted ? depth : 0;
  const next = faces.length > 1 ? faces[(current + 1) % faces.length] : null;
  const rowFields = model.rowHeader;
  const columnFields = model.columnFields.join(' / ');

  const valueAt = (target: IPivotModel, cell: ICellKey): number | null => {
    const row = target.rows.find((item) => item.id === cell.row);
    const index = target.columns.findIndex((column) => columnKey(column) === cell.column);
    return row && index >= 0 ? row.cells[index] : null;
  };
  const shadeOf = (value: number | null, max: number) =>
    heatmap && value !== null && max ? alpha(theme.series[0], 0.06 + (Math.abs(value) / max) * 0.5) : undefined;
  const selectedRow = selected ? model.rows.find((row) => row.id === selected.row) : null;
  const selectedColumn = selected ? model.columns.find((column) => columnKey(column) === selected.column) : null;

  const onDragStart = (event: PointerEvent<HTMLElement>) => {
    drag.current = { start: event.clientX, moved: 0 };
  };
  const onDragEnd = (event: PointerEvent<HTMLElement>) => {
    if (drag.current) drag.current.moved = event.clientX - drag.current.start;
  };
  // The click that ends a drag (or a key press, which has no drag): a drag to the right turns back, anything
  // else brings the right face round to the front, like turning a real cube.
  const onFaceClick = () => {
    const moved = drag.current?.moved ?? 0;
    drag.current = null;
    turn(current + (moved > 24 ? -1 : 1));
  };

  const levels = model.columnFields.length;
  const headerRows = Math.max(1, levels);
  const cell = clsx(
    'px-3 py-1.5 whitespace-nowrap',
    grid ? 'border-r border-b border-gray-100' : 'border-b border-gray-100'
  );

  return (
    <div className="flex h-full w-full min-w-0 flex-col">
      <div className="mb-2 flex min-w-0 flex-none items-center gap-1" role="toolbar" aria-label="Faces of the cube">
        <button
          type="button"
          aria-label="Turn to the previous face"
          title="Previous face"
          disabled={faces.length < 2}
          onClick={() => turn(current - 1)}
          className="grid h-7 w-7 flex-none place-items-center rounded-md text-gray-600 hover:bg-gray-100 disabled:opacity-40"
        >
          <ChevronLeft className="h-4 w-4" aria-hidden />
        </button>
        <div className="flex min-w-0 gap-1 overflow-x-auto">
          {faces.map((item, i) => (
            <button
              key={item.column}
              type="button"
              aria-pressed={i === current}
              onClick={() => turn(i)}
              className={clsx(
                'max-w-[12rem] flex-none truncate rounded-md px-2.5 py-1 text-xs font-medium',
                i === current ? 'bg-blue-50 text-blue-700' : 'text-gray-600 hover:bg-gray-100'
              )}
            >
              {item.label}
            </button>
          ))}
        </div>
        <button
          type="button"
          aria-label="Turn to the next face"
          title="Next face"
          disabled={faces.length < 2}
          onClick={() => turn(current + 1)}
          className="grid h-7 w-7 flex-none place-items-center rounded-md text-gray-600 hover:bg-gray-100 disabled:opacity-40"
        >
          <ChevronRight className="h-4 w-4" aria-hidden />
        </button>
      </div>

      <div ref={box} className="min-h-0 flex-1">
        <div className="relative" style={{ height: tableHeight ? tableHeight + edge + 2 : '100%', maxHeight: '100%' }}>
          {tilted && (
            <>
              {/* The top face: the cube's dimensions, set back at 45 degrees above the front face. */}
              <div
                aria-hidden
                className="absolute top-0 left-0 flex items-center overflow-hidden rounded-tl-md border border-gray-200 px-3 text-[11px] text-gray-500"
                style={{
                  width: `calc(100% - ${edge}px)`,
                  height: edge,
                  background: mix(theme.surface, theme.series[0], 0.06),
                  transform: 'skewX(-45deg)',
                  transformOrigin: 'left bottom'
                }}
              >
                <span className="truncate" style={{ transform: 'skewX(45deg)', paddingLeft: edge / 2 }}>
                  {rowFields}
                  {columnFields ? ` by ${columnFields}` : ''}
                </span>
              </div>
              {/* The right face: the next value as a small heat grid; drag or click it to turn the cube. */}
              <button
                type="button"
                aria-label={next ? `Turn to ${next.label}` : 'Add another value to fill this face'}
                disabled={!next}
                onPointerDown={onDragStart}
                onPointerUp={onDragEnd}
                onClick={onFaceClick}
                className="absolute top-0 right-0 cursor-grab overflow-hidden rounded-tr-md border border-gray-200 active:cursor-grabbing disabled:cursor-default"
                style={{
                  width: edge,
                  height: `calc(100% - ${edge}px)`,
                  top: edge,
                  background: mix(theme.surface, theme.ink, 0.05),
                  transform: 'skewY(-45deg)',
                  transformOrigin: 'left top'
                }}
              >
                {next ? (
                  <FaceGrid model={next.model} theme={theme} heatmap={heatmap} selected={selected} />
                ) : (
                  <span className="block p-1 text-[9px] leading-tight text-gray-400">Add a value</span>
                )}
              </button>
            </>
          )}
          <div
            ref={front}
            className="absolute bottom-0 left-0 overflow-auto rounded-b-md border border-gray-200 bg-white"
            style={{ top: edge, right: edge }}
          >
            <table ref={table} className="min-w-full border-separate border-spacing-0 text-sm text-gray-900">
              <caption className="sr-only">{shown.label}</caption>
              <thead className="sticky top-0 z-[2] bg-gray-50">
                {Array.from({ length: headerRows }, (_, level) => (
                  <tr key={level}>
                    {level === 0 && (
                      <th
                        scope="col"
                        rowSpan={headerRows}
                        className={clsx(cell, 'sticky left-0 z-[1] bg-gray-50 text-left font-medium text-gray-700')}
                      >
                        {model.rowHeader || shown.label}
                      </th>
                    )}
                    {levels === 0
                      ? model.columns.map((_, i) => (
                          <th key={i} scope="col" className={clsx(cell, 'text-right font-medium text-gray-700')}>
                            {shown.label}
                          </th>
                        ))
                      : headerSpans(model.columns, level).map((span, i) => (
                          <th
                            key={i}
                            scope="colgroup"
                            colSpan={span.span}
                            className={clsx(cell, 'text-center font-medium text-gray-700')}
                          >
                            {span.label}
                          </th>
                        ))}
                  </tr>
                ))}
              </thead>
              <tbody>
                {model.rows.map((row) => (
                  <tr key={row.id} className={clsx(row.total && 'font-semibold', row.group && 'font-medium')}>
                    <th
                      scope="row"
                      className={clsx(
                        cell,
                        'sticky left-0 z-[1] text-left font-[inherit]',
                        row.total ? 'bg-gray-50' : 'bg-white'
                      )}
                      style={{ paddingLeft: `${0.75 + row.depth}rem` }}
                    >
                      {row.total || !onPick ? (
                        row.label
                      ) : (
                        <button
                          type="button"
                          className="rounded hover:text-blue-600"
                          onClick={(event) => onPick({ name: row.label, additive: event.ctrlKey || event.metaKey })}
                        >
                          {row.label}
                        </button>
                      )}
                    </th>
                    {row.cells.map((value, i) => {
                      const column = model.columns[i];
                      const key = { row: row.id, column: columnKey(column) };
                      const on = selected?.row === key.row && selected.column === key.column;
                      const plain = row.total || column.total;
                      return (
                        <td
                          key={i}
                          aria-selected={on}
                          className={clsx(
                            cell,
                            'cursor-pointer text-right tabular-nums',
                            plain && 'bg-gray-50',
                            on && 'outline-2 -outline-offset-2 outline-blue-600'
                          )}
                          style={plain ? undefined : { backgroundColor: shadeOf(value, model.maxima[0]) }}
                          onClick={() => setSelected(on ? null : key)}
                        >
                          {show(value, current)}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {selected && selectedRow && (
        <div className="mt-2 flex min-w-0 flex-none flex-wrap items-baseline gap-x-4 gap-y-1 text-xs" role="status">
          <span className="font-semibold text-gray-900">
            {selectedRow.label}
            {selectedColumn && selectedColumn.path.length ? ` · ${selectedColumn.path.join(' / ')}` : ''}
          </span>
          {faces.map((item, i) => (
            <span key={item.column} className="text-gray-500">
              {item.label}{' '}
              <b className="font-semibold text-gray-900 tabular-nums">
                {show(valueAt(item.model, selected), i) || '-'}
              </b>
            </span>
          ))}
        </div>
      )}
      <ScreenReaderTable reply={reply} config={config} caption="Pivot cube data" locale={locale} currency={currency} />
    </div>
  );
}

/** A face as a small heat grid: a block per cell, darker for larger values, the selected cell outlined. */
function FaceGrid({
  model,
  theme,
  heatmap,
  selected
}: {
  model: IPivotModel;
  theme: IChartTheme;
  heatmap: boolean;
  selected: ICellKey | null;
}): ReactElement {
  const rows = model.rows.filter((row) => !row.total).slice(0, 40);
  const columns = model.columns.map((column, i) => ({ column, i })).filter(({ column }) => !column.total);
  const max = model.maxima[0] || 1;
  return (
    <span
      className="grid h-full w-full gap-px p-1"
      style={{ gridTemplateRows: `repeat(${Math.max(1, rows.length)}, minmax(0, 1fr))` }}
    >
      {rows.map((row) => (
        <span
          key={row.id}
          className="grid gap-px"
          style={{ gridTemplateColumns: `repeat(${Math.max(1, columns.length)}, minmax(0, 1fr))` }}
        >
          {columns.map(({ column, i }) => {
            const value = row.cells[i];
            const on = selected?.row === row.id && selected.column === columnKey(column);
            return (
              <span
                key={i}
                className="rounded-[1px]"
                style={{
                  background:
                    value === null
                      ? 'transparent'
                      : heatmap
                        ? alpha(theme.series[0], 0.12 + (Math.abs(value) / max) * 0.75)
                        : mix(theme.surface, theme.series[0], 0.25),
                  outline: on ? `2px solid ${theme.ink}` : undefined
                }}
              />
            );
          })}
        </span>
      ))}
    </span>
  );
}
