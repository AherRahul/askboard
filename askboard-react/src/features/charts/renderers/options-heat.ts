/**
 * Pure ECharts option builders for the two Evolution types drawn as shaded cells: Calendar heatmap and
 * Cohort retention (plan 04, sections 3.13.6 and 3.13.7). Both shade on a single-hue ramp mixed from the
 * theme (sequentialRamp in series-grid.ts) and lay their cells out in pixels, so ChartView hands them the
 * size of their box. time-charts.test.ts checks them.
 */
import {
  categoryLabel,
  crossesYears,
  dateParts,
  formatDateTime,
  formatPercent,
  looksLikeDates,
  toNumber,
  type IDateParts
} from '../format';
import { firstDim, planColumns, valueColumns } from './columns';
import {
  baseOption,
  nameOf,
  pxOf,
  readBool,
  readString,
  tooltipHtml,
  tooltipPiece,
  valueFormatter,
  type IBuilt,
  type IRenderContext
} from './option-kit';
import {
  count,
  inkOn,
  mixColor,
  quantile,
  rampAt,
  readNumberIn,
  refuse,
  sequentialRamp,
  shortFormatter,
  textWidth,
  type ICustomApi,
  type ICustomParams
} from './series-grid';

const WEEKDAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
const DAY_MS = 86_400_000;

// ── Calendar heatmap ────────────────────────────────────────────────────────────────────────────

/** At most this many years are drawn (one calendar block each); older ones are left out with a note. */
export const CALENDAR_MAX_YEARS = 4;

function isoDay(parts: IDateParts): string {
  return `${parts.year}-${String(parts.month).padStart(2, '0')}-${String(parts.day).padStart(2, '0')}`;
}

/** Whole weeks a date range spans, for a week starting on `firstDay` (0 Sunday, 1 Monday). */
export function weeksSpanned(start: string, end: string, firstDay: number): number {
  const from = Date.parse(`${start}T00:00:00Z`);
  const to = Date.parse(`${end}T00:00:00Z`);
  const lead = (new Date(from).getUTCDay() - firstDay + 7) % 7;
  return Math.ceil((Math.round((to - from) / DAY_MS) + 1 + lead) / 7);
}

function lastDayOf(year: number, month: number): number {
  return new Date(Date.UTC(year, month, 0)).getUTCDate();
}

export interface ICalendarYear {
  year: number;
  /** the first and last day the block shows (whole months) */
  range: [string, string];
  weeks: number;
}

/**
 * One block per year: the whole year when the data spans several years (so the blocks line up week for
 * week), else just the months from the first day with data to the last.
 */
export function calendarYears(days: string[], firstDay: number): ICalendarYear[] {
  const years = [...new Set(days.map((day) => Number(day.slice(0, 4))))].sort((a, b) => a - b);
  return years.map((year) => {
    const inYear = days.filter((day) => day.startsWith(`${year}-`)).sort();
    const months =
      years.length > 1 ? [1, 12] : [Number(inYear[0].slice(5, 7)), Number(inYear[inYear.length - 1].slice(5, 7))];
    const start = `${year}-${String(months[0]).padStart(2, '0')}-01`;
    const end = `${year}-${String(months[1]).padStart(2, '0')}-${lastDayOf(year, months[1])}`;
    return { year, range: [start, end], weeks: weeksSpanned(start, end, firstDay) };
  });
}

/**
 * Calendar heatmap (3.13.6): one square per day on a calendar grid, a block per year, shaded on a
 * single-hue ramp with its key below. Days without data stay a quiet empty tint. Reads: x (the date,
 * grouped by day), y, calendarWeekStart (monday, sunday), calendarCellGap, calendarShowLegend,
 * calendarShowMonths, calendarShowWeekdays, tooltipEnabled and the value format.
 */
export function calendarHeatmapOption(ctx: IRenderContext): IBuilt {
  const { config, theme } = ctx;
  const px = pxOf(ctx);
  const plan = planColumns(ctx.chartType, config, ctx.columns);
  const dateColumn = firstDim(plan, 'x');
  const measure = valueColumns(plan, 'y')[0];
  if (!dateColumn || !measure) return refuse('Pick a date column and a metric to fill the calendar.');

  // Day totals, keyed "2026-03-04"; the label is the one the dashboards' cross-filter matches.
  const totals = new Map<string, number>();
  const labels = new Map<string, string>();
  const raws = ctx.rows.map((row) => row[dateColumn]);
  const withYear = crossesYears(raws);
  let notDates = 0;
  for (const row of ctx.rows) {
    const parts = typeof row[dateColumn] === 'string' ? dateParts(row[dateColumn]) : null;
    if (!parts) {
      if (row[dateColumn] !== null && row[dateColumn] !== undefined) notDates += 1;
      continue;
    }
    const value = toNumber(row[measure.alias]);
    if (value === null) continue;
    const day = isoDay(parts);
    totals.set(day, (totals.get(day) ?? 0) + value);
    labels.set(day, categoryLabel(row[dateColumn], 'day', withYear));
  }
  if (totals.size === 0) {
    return notDates
      ? refuse(`${nameOf(ctx, dateColumn)} doesn't hold dates.`, ['Choose a date column for DATE, such as an order date.'])
      : refuse('There are no days to show for these filters.');
  }

  const firstDay = readString(config, 'calendarWeekStart', 'monday') === 'sunday' ? 0 : 1;
  let years = calendarYears([...totals.keys()], firstDay);
  const notes: string[] = [];
  if (years.length > CALENDAR_MAX_YEARS) {
    notes.push(
      `Showing the latest ${CALENDAR_MAX_YEARS} years of ${years.length}; filter the dates to see the others.`
    );
    years = years.slice(-CALENDAR_MAX_YEARS);
  }
  if (notDates) notes.push(`${count(notDates, 'row')} without a date ${notDates === 1 ? 'is' : 'are'} left out.`);

  // Square cells as big as the box allows, the same size in every block. A small box (a dashboard tile)
  // gives up the weekday and month names once they no longer fit beside the squares, then the key, before
  // the squares shrink past reading.
  const width = ctx.size?.width ?? 900;
  const height = ctx.size?.height ?? 320;
  const maxWeeks = Math.max(...years.map((item) => item.weeks));
  const blockGap = px(10);
  const layout = (weekdays: boolean, months: boolean, key: boolean) => {
    const left = px(weekdays ? 34 : 8) + px(years.length > 1 ? 22 : 0);
    const monthRoom = months ? px(20) : px(4);
    const legendRoom = key ? px(36) : px(4);
    const fitWide = (width - left - px(12)) / maxWeeks;
    const fitHigh = (height - legendRoom - years.length * (monthRoom + blockGap)) / (7 * years.length);
    return { left, monthRoom, legendRoom, cell: Math.min(fitWide, fitHigh, px(36)) };
  };
  let fit = layout(true, true, true);
  // A weekday name needs a row about 7 px tall; a month name ("Sep") about 22 px of a month's 4.35 weeks.
  const showWeekdays = readBool(config, 'calendarShowWeekdays', true) && fit.cell >= px(7);
  const showMonths = readBool(config, 'calendarShowMonths', true) && fit.cell * 4.35 >= px(22);
  let showLegend = readBool(config, 'calendarShowLegend', true);
  fit = layout(showWeekdays, showMonths, showLegend);
  if (showLegend && fit.cell < px(6)) {
    showLegend = false;
    fit = layout(showWeekdays, showMonths, false);
  }
  const { left, monthRoom, legendRoom } = fit;
  const cell = Math.max(2, fit.cell);
  const gap = Math.min(readNumberIn(config, 'calendarCellGap', 3, 0, 8), cell / 4);
  const offsetX = left + Math.max(0, (width - left - px(12) - cell * maxWeeks) / 2);
  const shortNames = cell < px(14);
  // The blocks and their key sit together, centred in the box, so a wide box has no gap between them.
  const blockHeight = 7 * cell + monthRoom + blockGap;
  const offsetY = Math.max(0, (height - years.length * blockHeight - legendRoom) / 2);

  // A few record days (a sale, an outage) would leave every other day in the palest step, so the colour
  // scale tops out at the 98th percentile when the largest day is far above it; those days take the
  // darkest step, the key says "and above", and the tooltip keeps the true value.
  const values = [...totals.values()];
  const sorted = [...values].sort((a, b) => a - b);
  const min = sorted[0];
  const top = sorted[sorted.length - 1];
  const p98 = quantile(sorted, 0.98);
  const capped = sorted.length >= 50 && p98 > min && top - min > 1.5 * (p98 - min);
  const max = capped ? p98 : top === min ? min + 1 : top;
  const format = valueFormatter(ctx, measure.column);
  const compact = shortFormatter(ctx, measure.column);
  // The ramp starts a step above the empty tint, so the smallest day never reads as "no data".
  const ramp = sequentialRamp(theme).slice(1);
  ramp.unshift(mixColor(theme.surface, theme.series[0], 0.2));
  const empty = mixColor(theme.surface, theme.empty, 0.65);

  const calendar = years.map((item, b) => ({
    orient: 'horizontal',
    range: item.range,
    left: offsetX,
    top: offsetY + b * blockHeight + monthRoom,
    cellSize: [cell, cell],
    itemStyle: { color: empty, borderColor: theme.surface, borderWidth: gap },
    splitLine: { show: false },
    dayLabel: {
      show: showWeekdays,
      firstDay,
      nameMap: shortNames ? ['S', 'M', 'T', 'W', 'T', 'F', 'S'] : ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'],
      color: theme.muted,
      fontSize: px(10),
      margin: px(6)
    },
    monthLabel: {
      show: showMonths,
      nameMap: 'EN',
      position: 'start',
      color: theme.muted,
      fontSize: px(10),
      margin: px(6)
    },
    yearLabel: {
      show: years.length > 1,
      position: 'left',
      color: theme.ink,
      fontSize: px(11),
      fontWeight: 600,
      margin: px(showWeekdays ? 36 : 10)
    }
  }));
  const series = years.map((item, b) => ({
    type: 'heatmap',
    id: `calendar-${item.year}`,
    name: nameOf(ctx, measure.column),
    coordinateSystem: 'calendar',
    calendarIndex: b,
    emphasis: { itemStyle: { borderColor: theme.ink, borderWidth: 1 } },
    data: [...totals]
      .filter(([day]) => day >= item.range[0] && day <= item.range[1])
      .map(([day, value]) => ({ value: [day, Math.min(value, max), value], name: labels.get(day) }))
  }));

  return {
    note: notes.join(' ') || null,
    option: {
      ...baseOption(ctx),
      tooltip: tooltipPiece(ctx, {
        trigger: 'item',
        formatter: (item: { value: [string, number, number]; color: string }) => {
          const [day, , value] = item.value;
          const weekday = WEEKDAYS[new Date(`${day}T00:00:00Z`).getUTCDay()];
          return tooltipHtml(`${weekday}, ${formatDateTime(day)}`, [
            { name: nameOf(ctx, measure.column), value: format(value), color: item.color }
          ]);
        }
      }),
      visualMap: {
        show: showLegend,
        type: 'continuous',
        min,
        max,
        calculable: false,
        orient: 'horizontal',
        left: offsetX,
        top: offsetY + years.length * blockHeight + px(4),
        itemWidth: px(10),
        itemHeight: Math.min(px(160), Math.max(px(60), width / 4)),
        text: [capped ? `${compact(max)} and above` : compact(max), compact(min)],
        textGap: px(6),
        textStyle: { color: theme.muted, fontSize: px(11) },
        inRange: { color: ramp },
        dimension: 1,
        seriesIndex: series.map((_, i) => i)
      },
      calendar,
      series
    }
  };
}

// ── Cohort retention ────────────────────────────────────────────────────────────────────────────

/** Past these, the triangle has no room for a cell anyone could read. */
export const COHORT_MAX_ROWS = 120;
export const COHORT_MAX_PERIODS = 60;

export interface ICohortTable {
  cohorts: string[];
  /** the raw cohort values, for the cross-filter */
  cohortValues: unknown[];
  periods: number[];
  /** cohort -> period -> value (summed); missing cells are absent */
  cells: Map<number, Map<number, number>>;
  /** rows whose PERIODS SINCE isn't a number */
  skipped: number;
}

/** The reply as a cohort table: cohorts in the order they came, periods in number order. */
export function cohortTable(
  rows: Record<string, unknown>[],
  cohortColumn: string,
  periodColumn: string,
  valueColumn: string,
  grain: string | null
): ICohortTable {
  const raws: unknown[] = [];
  const index = new Map<string, number>();
  const periods = new Set<number>();
  const cells = new Map<number, Map<number, number>>();
  const dates = looksLikeDates(rows.map((row) => row[cohortColumn]));
  const withYear =
    dates && (grain === 'day' || grain === 'week' || !grain) && crossesYears(rows.map((row) => row[cohortColumn]));
  let skipped = 0;
  for (const row of rows) {
    const period = toNumber(row[periodColumn]);
    if (period === null) {
      skipped += 1;
      continue;
    }
    const label = categoryLabel(row[cohortColumn], dates ? (grain ?? 'day') : null, withYear);
    if (!index.has(label)) {
      index.set(label, raws.length);
      raws.push(row[cohortColumn]);
    }
    const at = index.get(label) as number;
    const value = toNumber(row[valueColumn]);
    if (value === null) continue;
    periods.add(period);
    const line = cells.get(at) ?? new Map<number, number>();
    line.set(period, (line.get(period) ?? 0) + value);
    cells.set(at, line);
  }
  return {
    cohorts: [...index.keys()],
    cohortValues: raws,
    periods: [...periods].sort((a, b) => a - b),
    cells,
    skipped
  };
}

/**
 * Cohort retention (3.13.7): the retention triangle. One row per cohort, one column per period since it
 * started; each cell is shaded by its share of the cohort's first period (or by its value), with the number
 * written in when it fits. In share mode the first column shows each cohort's size on a neutral cell, and an
 * average row (weighted by cohort size) closes the table. Reads: x (cohort), series (periods since), y,
 * cohortMode (rate, count), cohortScale (absolute, column), cohortTriangle, cohortShowAverages,
 * cohortLabelWidth, tooltipEnabled and the value format.
 */
export function cohortOption(ctx: IRenderContext): IBuilt {
  const { config, theme } = ctx;
  const px = pxOf(ctx);
  const plan = planColumns(ctx.chartType, config, ctx.columns);
  const cohortColumn = firstDim(plan, 'x');
  const periodColumn = firstDim(plan, 'series');
  const measure = valueColumns(plan, 'y')[0];
  if (!cohortColumn || !periodColumn || !measure) return refuse('Add a cohort, a periods-since field and a value.');
  const grains = (config.timeGrains as Record<string, string> | undefined) ?? {};
  const table = cohortTable(ctx.rows, cohortColumn, periodColumn, measure.alias, grains[cohortColumn] ?? null);
  if (table.periods.length === 0) {
    return table.skipped
      ? refuse(`${nameOf(ctx, periodColumn)} doesn't hold numbers.`, [
          'Choose a field that counts the periods since each cohort started: 0 for the first, then 1, 2, 3 and so on.'
        ])
      : refuse('There are no cohorts to show for these filters.');
  }
  if (table.cohorts.length > COHORT_MAX_ROWS || table.periods.length > COHORT_MAX_PERIODS) {
    return refuse('There are too many cohorts or periods to draw.', [
      `This reply has ${count(table.cohorts.length, 'cohort')} and ${count(table.periods.length, 'period')}; the most that fit are ${COHORT_MAX_ROWS} and ${COHORT_MAX_PERIODS}. Filter to a shorter time range, or group the cohorts by month or quarter.`
    ]);
  }
  const negative = [...table.cells.values()].some((line) => [...line.values()].some((value) => value < 0));
  const rate = readString(config, 'cohortMode', 'rate') !== 'count' && !negative;
  const triangle = readBool(config, 'cohortTriangle', true);
  const averages = readBool(config, 'cohortShowAverages', true);
  const byColumn = readString(config, 'cohortScale', 'absolute') === 'column';
  const firstPeriod = table.periods[0];
  const format = valueFormatter(ctx, measure.column);
  const short = shortFormatter(ctx, measure.column);
  const notes: string[] = [];
  if (negative && readString(config, 'cohortMode', 'rate') !== 'count')
    notes.push('Some values are below zero, so cells show values rather than shares of the first period.');
  if (table.skipped)
    notes.push(
      `${count(table.skipped, 'row')} without a number in PERIODS SINCE ${table.skipped === 1 ? 'is' : 'are'} left out.`
    );

  // The cells: the value, and in share mode its share of the cohort's first period.
  interface ICell {
    row: number;
    column: number;
    value: number;
    shown: number;
    size: boolean;
  }
  const cells: ICell[] = [];
  const bases = table.cohorts.map((_, row) => table.cells.get(row)?.get(firstPeriod) ?? null);
  let noBase = 0;
  table.cohorts.forEach((_, row) => {
    const line = table.cells.get(row) ?? new Map<number, number>();
    const base = bases[row];
    if (rate && !base) noBase += 1;
    // Without the triangle, periods a cohort hasn't reached count as zero, up to its last reached period.
    const reached = Math.max(-Infinity, ...line.keys());
    table.periods.forEach((period, column) => {
      let value = line.get(period);
      if (value === undefined && !triangle && period <= reached) value = 0;
      if (value === undefined) return;
      if (rate && column === 0) cells.push({ row, column, value, shown: value, size: true });
      else if (rate) {
        if (base) cells.push({ row, column, value, shown: value / base, size: false });
      } else cells.push({ row, column, value, shown: value, size: false });
    });
  });
  if (noBase)
    notes.push(
      `${count(noBase, 'cohort')} without a value in period ${firstPeriod} ${noBase === 1 ? 'has' : 'have'} no shares.`
    );
  const rowLabels = [...table.cohorts];
  if (averages && table.cohorts.length > 1) {
    const row = rowLabels.length;
    rowLabels.push(rate ? 'Weighted average' : 'Average');
    table.periods.forEach((_, column) => {
      const inColumn = cells.filter((cell) => cell.column === column && cell.row < row);
      if (inColumn.length === 0) return;
      if (rate && column === 0) {
        const total = inColumn.reduce((sum, cell) => sum + cell.value, 0) / inColumn.length;
        cells.push({ row, column, value: total, shown: total, size: true });
      } else if (rate) {
        const reached = inColumn.reduce((sum, cell) => sum + cell.value, 0);
        const started = inColumn.reduce((sum, cell) => sum + (bases[cell.row] ?? 0), 0);
        if (started)
          cells.push({ row, column, value: reached / inColumn.length, shown: reached / started, size: false });
      } else {
        const average = inColumn.reduce((sum, cell) => sum + cell.value, 0) / inColumn.length;
        cells.push({ row, column, value: average, shown: average, size: false });
      }
    });
  }

  // Shading: one scale for the table, or one per period column.
  const ramp = sequentialRamp(theme);
  const scaled = cells.filter((cell) => !cell.size);
  const extent = (list: ICell[]) => {
    const shown = list.map((cell) => cell.shown);
    return shown.length ? [Math.min(0, ...shown), Math.max(...shown)] : [0, 1];
  };
  const whole = extent(scaled);
  const columnExtent = table.periods.map((_, column) => extent(scaled.filter((cell) => cell.column === column)));
  const fillOf = (cell: ICell): string => {
    if (cell.size) return mixColor(theme.surface, theme.empty, 0.8);
    const [low, high] = byColumn ? columnExtent[cell.column] : whole;
    return rampAt(ramp, high > low ? (cell.shown - low) / (high - low) : 1);
  };
  const textOf = (cell: ICell) =>
    cell.size || !rate ? short(cell.value) : formatPercent(cell.shown, { decimals: cell.shown < 0.1 ? 1 : 0 });

  // Numbers go in the cells when they fit.
  const width = ctx.size?.width ?? 900;
  const height = ctx.size?.height ?? 420;
  const labelWidth = Math.min(px(readNumberIn(config, 'cohortLabelWidth', 110, 48, 260)), width * 0.35);
  const top = px(50);
  const cellWidth = (width - labelWidth - px(24)) / table.periods.length;
  const cellHeight = (height - top - px(8)) / rowLabels.length;
  const fontSize = px(11);
  const widest = Math.max(...cells.map((cell) => textWidth(textOf(cell), fontSize)));
  const numbers = cellWidth >= widest + px(8) && cellHeight >= px(15);
  const periodName = nameOf(ctx, periodColumn);

  const data = cells.map((cell) => ({
    value: [cell.column, cell.row, cell.shown],
    name: cell.row < table.cohorts.length ? table.cohorts[cell.row] : '',
    cell
  }));
  // Drawn as a custom series rather than a heatmap: every cell has a fill of its own (the size column is
  // neutral, the rest follow one ramp or a ramp per column), and ECharts' heatmap takes its colours only
  // from a visualMap.
  const gap = px(2);
  const renderCell = (params: ICustomParams, api: ICustomApi) => {
    const cell = cells[params.dataIndex];
    if (!cell) return null;
    const [x, y] = api.coord([api.value(0), api.value(1)]);
    const [w, h] = api.size([1, 1]);
    const fill = fillOf(cell);
    return {
      type: 'rect',
      shape: {
        x: x - w / 2 + gap / 2,
        y: y - h / 2 + gap / 2,
        width: Math.max(1, w - gap),
        height: Math.max(1, h - gap),
        r: px(2)
      },
      style: { fill },
      emphasis: { style: { stroke: theme.ink, lineWidth: 1 } },
      textContent: numbers ? { style: { text: textOf(cell), fill: inkOn(fill), fontSize } } : undefined,
      textConfig: numbers ? { position: 'inside' } : undefined
    };
  };

  return {
    note: notes.join(' ') || null,
    option: {
      ...baseOption(ctx),
      grid: { left: labelWidth, right: px(16), top, bottom: px(8) },
      tooltip: tooltipPiece(ctx, {
        trigger: 'item',
        formatter: (item: { data: { cell: ICell }; color: string }) => {
          const cell = item.data.cell;
          const cohort = rowLabels[cell.row];
          const period = table.periods[cell.column];
          const rows: { name: string; value: string; color?: string }[] = [];
          if (cell.size)
            rows.push({
              name: cell.row < table.cohorts.length ? 'Cohort size' : 'Average cohort size',
              value: format(cell.value)
            });
          else {
            rows.push({ name: nameOf(ctx, measure.column), value: format(cell.value), color: item.color });
            if (rate) rows.push({ name: `Share of period ${firstPeriod}`, value: formatPercent(cell.shown) });
          }
          return tooltipHtml(`${cohort} - ${periodName} ${period}`, rows);
        }
      }),
      xAxis: {
        type: 'category',
        position: 'top',
        data: table.periods.map(String),
        name: periodName,
        nameLocation: 'middle',
        nameGap: px(30),
        nameTextStyle: { color: theme.muted, fontSize: px(12), fontWeight: 500 },
        axisLine: { show: false },
        axisTick: { show: false },
        splitLine: { show: false },
        axisLabel: { color: theme.muted, fontSize: px(11), hideOverlap: true }
      },
      yAxis: {
        type: 'category',
        inverse: true,
        data: rowLabels,
        axisLine: { show: false },
        axisTick: { show: false },
        splitLine: { show: false },
        axisLabel: {
          color: theme.muted,
          fontSize: px(11),
          hideOverlap: true,
          width: labelWidth - px(10),
          overflow: 'truncate',
          ellipsis: '…',
          formatter: (value: string, index: number) => (index === table.cohorts.length ? `{strong|${value}}` : value),
          rich: { strong: { color: theme.ink, fontWeight: 600, fontSize: px(11) } }
        }
      },
      series: [
        {
          type: 'custom',
          id: 'cohort',
          name: nameOf(ctx, measure.column),
          renderItem: renderCell,
          encode: { x: 0, y: 1, tooltip: 2 },
          data
        }
      ]
    }
  };
}
