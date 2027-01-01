/**
 * The Pivot table (plan 04, section 3.13.34): row groups that fold open and shut, a header row per
 * COLUMNS field with merged cells, a Total column and a Total row, shares or raw values, heatmap shading,
 * and headers and row labels that stay in view while the grid scrolls. The numbers come from pivot.ts.
 */
import clsx from 'clsx';
import { ChevronDown, ChevronRight } from 'lucide-react';
import { useMemo, useState, type ReactElement } from 'react';
import type { IChartTheme } from '../../../shared/utils/chart-theme';
import { formatPercent } from '../format';
import type { ChartConfig, IChartReply } from './chart-view';
import { planColumns } from './columns';
import { readBool, valueFormatter } from './option-kit';
import { buildPivot, headerSpans } from './pivot';

interface IPivotViewProps {
  reply: IChartReply;
  config: ChartConfig;
  theme: IChartTheme;
  locale?: string;
  currency?: string;
}

export function PivotView({ reply, config, theme, locale, currency }: IPivotViewProps): ReactElement {
  const [collapsed, setCollapsed] = useState<Set<string>>(() => new Set());
  const model = useMemo(
    () => buildPivot(reply.rows, reply.columns, config, collapsed, reply.labels, reply.notAdditive),
    [reply, config, collapsed]
  );
  const formats = useMemo(() => {
    const plan = planColumns('pivot', config, reply.columns);
    const context = {
      chartType: 'pivot',
      rows: reply.rows,
      columns: reply.columns,
      config,
      metricFormats: reply.metricFormats,
      labels: reply.labels,
      theme,
      locale,
      currency
    };
    return (plan.measures.y ?? []).map((measure) => valueFormatter(context, measure.column));
  }, [reply, config, theme, locale, currency]);

  const expandable = readBool(config, 'pivotExpandableRows', true);
  const freezeHeaders = readBool(config, 'pivotFreezeHeaders', true);
  const freezeLabels = readBool(config, 'pivotFreezeRowLabels', true);
  const emptyAsZero = readBool(config, 'pivotEmptyAsZero', false);
  const heatmap = readBool(config, 'pivotHeatmap', false);
  const grid = config.showGrid !== false;

  const levels = model.columnFields.length;
  const measureRow = model.measures.length > 1 || levels === 0;
  const headerRows = levels + (measureRow ? 1 : 0);
  const show = (value: number | null, measure: number): string => {
    if (value === null) return emptyAsZero ? (formats[measure]?.(0) ?? '0') : '';
    return model.share ? formatPercent(value) : (formats[measure]?.(value) ?? String(value));
  };
  const toggle = (id: string) =>
    setCollapsed((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const cell = clsx(
    'px-3 py-1.5 whitespace-nowrap',
    grid ? 'border-r border-b border-gray-100' : 'border-b border-gray-100'
  );
  const labelCell = clsx(cell, 'text-left', freezeLabels && 'sticky left-0 z-[1]');

  return (
    <div className="h-full w-full overflow-auto rounded-lg border border-gray-200 bg-white">
      <table className="min-w-full border-separate border-spacing-0 text-sm text-gray-900">
        <thead className={clsx('bg-gray-50', freezeHeaders && 'sticky top-0 z-[2]')}>
          {Array.from({ length: Math.max(1, headerRows) }, (_, level) => (
            <tr key={level}>
              {level === 0 && (
                <th
                  scope="col"
                  rowSpan={Math.max(1, headerRows)}
                  className={clsx(labelCell, 'bg-gray-50 font-medium text-gray-700')}
                >
                  {model.rowHeader}
                </th>
              )}
              {level < levels
                ? headerSpans(model.columns, level).map((span, i) => (
                    <th
                      key={i}
                      scope="colgroup"
                      colSpan={span.span}
                      className={clsx(cell, 'text-center font-medium text-gray-700')}
                    >
                      {span.label}
                    </th>
                  ))
                : model.columns.map((column, i) => (
                    <th key={i} scope="col" className={clsx(cell, 'text-right font-medium text-gray-700')}>
                      {model.measures[column.measure]}
                    </th>
                  ))}
            </tr>
          ))}
        </thead>
        <tbody>
          {model.rows.map((row) => {
            const open = !collapsed.has(row.id);
            return (
              <tr key={row.id} className={clsx(row.total && 'font-semibold', row.group && 'font-medium')}>
                <th
                  scope="row"
                  className={clsx(labelCell, row.total ? 'bg-gray-50' : 'bg-white', 'font-[inherit]')}
                  style={{ paddingLeft: `${0.75 + row.depth}rem` }}
                >
                  {row.group && expandable ? (
                    <button
                      type="button"
                      onClick={() => toggle(row.id)}
                      aria-expanded={open}
                      className="inline-flex items-center gap-1 rounded hover:text-blue-600"
                    >
                      {open ? (
                        <ChevronDown className="h-3.5 w-3.5" aria-hidden />
                      ) : (
                        <ChevronRight className="h-3.5 w-3.5" aria-hidden />
                      )}
                      {row.label}
                    </button>
                  ) : (
                    row.label
                  )}
                </th>
                {row.cells.map((value, i) => {
                  const column = model.columns[i];
                  const max = model.maxima[column.measure];
                  const shade =
                    heatmap && !row.total && !column.total && value !== null && max
                      ? `rgba(0, 62, 221, ${(0.06 + (Math.abs(value) / max) * 0.5).toFixed(3)})`
                      : undefined;
                  return (
                    <td
                      key={i}
                      className={clsx(cell, 'text-right tabular-nums', (row.total || column.total) && 'bg-gray-50')}
                      style={shade ? { backgroundColor: shade } : undefined}
                    >
                      {show(value, column.measure)}
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
