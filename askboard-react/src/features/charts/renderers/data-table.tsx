/**
 * DataTable: the Table chart (plan 04, section 3.13.33), and the table every other chart shows in "View as
 * table" or while its drawing is still to come.
 *
 * "Search rows..." above (tableSearchEnabled), headers that sort ascending, descending, then not at all, a
 * bold "Total" row (showSummaryRow, per-column totals from tableTotals), a footer "N rows" with paging
 * (tablePageSize), comfortable or compact rows (tableDensity), gridlines (showGrid), data bars on the
 * measures (tableDataBars), a ranked list (tableRowStyle "ranked": numbered rows and a bar on the first
 * measure), and per-column names, formats, order and visibility (columnAliases, tableColumnFormats,
 * tableColumnOrder, tableHiddenColumns).
 */
import clsx from 'clsx';
import { ArrowDown, ArrowUp, ChevronsUpDown, Search } from 'lucide-react';
import { useMemo, useState, type ReactElement } from 'react';
import { TextInput } from '../../../shared/ui/field';
import { Pager } from '../../../shared/ui/pager';
import { toNumber } from '../format';
import type { ChartConfig, IChartReply } from './chart-view';
import { withReplyCurrency } from './reply-currency';
import {
  columnMax,
  formatCell,
  nextSort,
  searchRows,
  sortRows,
  tableColumns,
  totalsRow,
  type ITableColumn,
  type Row,
  type SortDir
} from './table-model';

interface IDataTableProps {
  reply: IChartReply;
  config: ChartConfig;
  locale?: string;
  currency?: string;
}

const PAGE_SIZES = [25, 50, 100, 250];

export function DataTable({ reply, config: chartConfig, locale, currency: fallback }: IDataTableProps): ReactElement {
  // A converted reply writes every amount in its own currency, the columns' own codes included
  // (reply-currency.ts). ChartView has usually done this already; doing it again changes nothing. It is
  // here for the tables drawn without ChartView: a board tile's "View data" and the editor's "View as table".
  const { config, currency } = useMemo(
    () => withReplyCurrency(chartConfig, fallback, reply.currency),
    [chartConfig, fallback, reply.currency]
  );
  const [query, setQuery] = useState('');
  const [sort, setSort] = useState<{ key: string; dir: SortDir } | null>(null);
  const [page, setPage] = useState(1);

  const columns = useMemo(() => tableColumns(reply.columns, reply.rows, config, reply.labels), [reply, config]);
  const read = useMemo(() => {
    const cache = new WeakMap<Row, Map<string, string>>();
    return (row: Row, column: ITableColumn): string => {
      let cells = cache.get(row);
      if (!cells) {
        cells = new Map();
        cache.set(row, cells);
      }
      let text = cells.get(column.key);
      if (text === undefined) {
        text = formatCell(row[column.key], column, config, { locale, currency, metricFormats: reply.metricFormats });
        cells.set(column.key, text);
      }
      return text;
    };
  }, [config, locale, currency, reply.metricFormats]);

  const searchOn = config.tableSearchEnabled !== false;
  const found = useMemo(
    () => (searchOn ? searchRows(reply.rows, columns, query, read) : reply.rows),
    [searchOn, reply.rows, columns, query, read]
  );
  const sorted = useMemo(
    () => sortRows(found, columns.find((column) => column.key === sort?.key) ?? null, sort?.dir ?? null),
    [found, columns, sort]
  );
  const size = PAGE_SIZES.includes(Number(config.tablePageSize)) ? Number(config.tablePageSize) : 25;
  const pages = Math.max(1, Math.ceil(sorted.length / size));
  const current = Math.min(page, pages);
  const shown = sorted.slice((current - 1) * size, current * size);

  const compact = config.tableDensity === 'compact';
  const grid = config.showGrid !== false;
  const ranked = config.tableRowStyle === 'ranked';
  const measures = columns.filter(
    (column) => column.kind === 'number' && (column.aggregation !== null || config.queryMode === 'raw')
  );
  // The columns with data bars: every measure, or the first one in a ranked list.
  const barred = (
    config.tableDataBars === true
      ? measures.map((column) => column.key)
      : ranked && measures[0]
        ? [measures[0].key]
        : []
  ).join('\u0001');
  const maxima = useMemo(() => {
    const out = new Map<string, number>();
    for (const key of barred ? barred.split('\u0001') : []) out.set(key, columnMax(sorted, key));
    return out;
  }, [sorted, barred]);
  const summary = config.showSummaryRow === true && sorted.length > 0;
  const totals = useMemo(
    () => (summary ? totalsRow(sorted, columns, config, config.queryMode === 'raw', reply.notAdditive) : null),
    [summary, sorted, columns, config, reply.notAdditive]
  );
  // "Total" goes in the # column of a ranked list, else in the first column without a total of its own.
  const labelAt = ranked
    ? -1
    : Math.max(
        0,
        columns.findIndex((column) => totals?.[column.key] === undefined)
      );

  const cell = clsx(
    compact ? 'px-3 py-1' : 'px-3 py-2',
    grid ? 'border-r border-b border-gray-100 last:border-r-0' : 'border-b border-gray-100'
  );

  return (
    <div className="flex h-full min-h-0 w-full flex-col">
      {searchOn && (
        <div className="mb-2 w-full max-w-xs flex-none">
          <TextInput
            icon={Search}
            value={query}
            onChange={(event) => {
              setQuery(event.target.value);
              setPage(1);
            }}
            placeholder="Search rows..."
            aria-label="Search rows"
            className="h-8 text-sm"
          />
        </div>
      )}
      <div className="min-h-0 flex-1 overflow-auto rounded-lg border border-gray-200 bg-white">
        <table className="w-full border-separate border-spacing-0 text-sm text-gray-900">
          <thead className="sticky top-0 z-[1] bg-gray-50">
            <tr>
              {ranked && <th className={clsx(cell, 'w-10 text-right font-medium text-gray-500')}>#</th>}
              {columns.map((column) => {
                const dir = sort?.key === column.key ? sort.dir : null;
                const Arrow = dir === 'asc' ? ArrowUp : dir === 'desc' ? ArrowDown : ChevronsUpDown;
                return (
                  <th
                    key={column.key}
                    scope="col"
                    aria-sort={dir === 'asc' ? 'ascending' : dir === 'desc' ? 'descending' : 'none'}
                    className={clsx(
                      cell,
                      'font-medium whitespace-nowrap text-gray-700',
                      column.kind === 'number' ? 'text-right' : 'text-left'
                    )}
                  >
                    <button
                      type="button"
                      onClick={() => {
                        setSort((now) => nextSort(now, column.key));
                        setPage(1);
                      }}
                      className={clsx(
                        'inline-flex items-center gap-1 rounded hover:text-gray-900',
                        column.kind === 'number' && 'flex-row-reverse'
                      )}
                    >
                      {column.label}
                      <Arrow className={clsx('h-3.5 w-3.5', dir ? 'text-blue-600' : 'text-gray-400')} aria-hidden />
                    </button>
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {shown.map((row, index) => (
              <tr key={(current - 1) * size + index} className="hover:bg-gray-50">
                {ranked && (
                  <td className={clsx(cell, 'text-right text-gray-500 tabular-nums')}>
                    {(current - 1) * size + index + 1}
                  </td>
                )}
                {columns.map((column) => {
                  const max = maxima.get(column.key);
                  const value = toNumber(row[column.key]);
                  const share = max && value !== null ? Math.round((Math.abs(value) / max) * 100) : 0;
                  return (
                    <td
                      key={column.key}
                      className={clsx(
                        cell,
                        column.kind === 'number' ? 'text-right tabular-nums' : 'text-left',
                        'whitespace-nowrap'
                      )}
                      style={
                        max
                          ? {
                              backgroundImage: `linear-gradient(to right, rgba(0, 62, 221, 0.12) ${share}%, transparent ${share}%)`
                            }
                          : undefined
                      }
                    >
                      {read(row, column)}
                    </td>
                  );
                })}
              </tr>
            ))}
            {shown.length === 0 && (
              <tr>
                <td className="px-3 py-6 text-center text-sm text-gray-500" colSpan={columns.length + (ranked ? 1 : 0)}>
                  No rows match "{query}".
                </td>
              </tr>
            )}
          </tbody>
          {totals && (
            <tfoot className="sticky bottom-0 bg-gray-50 font-semibold">
              <tr>
                {ranked && <td className={clsx(cell, 'text-left')}>Total</td>}
                {columns.map((column, index) => (
                  <td
                    key={column.key}
                    className={clsx(cell, column.kind === 'number' ? 'text-right tabular-nums' : 'text-left')}
                  >
                    {index === labelAt
                      ? 'Total'
                      : totals[column.key] === undefined || totals[column.key] === null
                        ? ''
                        : formatCell(totals[column.key], column, config, {
                            locale,
                            currency,
                            metricFormats: reply.metricFormats
                          })}
                  </td>
                ))}
              </tr>
            </tfoot>
          )}
        </table>
      </div>
      <div className="mt-2 flex flex-none items-center justify-between gap-3 text-xs text-gray-500">
        <span>
          {sorted.length.toLocaleString(locale)} {sorted.length === 1 ? 'row' : 'rows'}
        </span>
        {pages > 1 && <Pager page={current} pages={pages} onPage={setPage} mode="compact" />}
      </div>
    </div>
  );
}

/**
 * The data behind a drawn chart, for screen readers (the first 200 rows).
 * `sr-only` sits on a wrapping div, not on the table: a table box ignores `height: 1px` and `overflow: hidden`, so
 * an `sr-only` table keeps its full height and stretches whatever scrolls around it (a chat card's 60 rows added
 * about 1,000 px of empty space under the newest message, and "scroll to the bottom" landed in it).
 */
export function ScreenReaderTable({
  reply,
  config,
  caption,
  locale,
  currency
}: IDataTableProps & { caption: string }): ReactElement {
  const columns = tableColumns(reply.columns, reply.rows, config, reply.labels);
  return (
    <div className="sr-only">
      <table>
        <caption>{caption}</caption>
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column.key} scope="col">
                {column.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {reply.rows.slice(0, 200).map((row, index) => (
            <tr key={index}>
              {columns.map((column) => (
                <td key={column.key}>
                  {formatCell(row[column.key], column, config, {
                    locale,
                    currency,
                    metricFormats: reply.metricFormats
                  })}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
