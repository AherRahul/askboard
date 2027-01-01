/**
 * ChartView: draws one chart from a chart reply, filling its parent (h-full w-full).
 *
 * The caller handles the states around a chart (waiting for fields, loading, errors, "No data for these
 * filters.", the truncated note, the footer); ChartView handles what only the type knows: drawing it, or
 * a message of its own in place of the drawing (a map whose regions are not on it, a pie of negatives,
 * a value field with no numbers in it: draw-checks.ts). It never leaves an empty frame.
 * The title and subtitle from GENERAL SETTINGS are drawn above the chart (Big Number has its own label).
 *
 * Drawn in this build (Batch A): Bar, Line, Pie, Scatter, Bubble, Funnel, Gauge, Waterfall and Filled map
 * with ECharts; Table, Pivot and Big Number in plain React; then the time and ranking types (Slope, Bump,
 * Stream, Control chart, Calendar heatmap, Cohort retention, Ridgeline, Waffle, Marimekko, Tornado, Dot plot,
 * Bullet) and the shape and map types, each from its options-*.ts builder. A type with no drawing (a key
 * the server knows but this build doesn't) shows its data as a table with a note.
 */
import clsx from 'clsx';
import { useMemo, type ReactElement } from 'react';
import { chartTheme, type IChartTheme } from '../../../shared/utils/chart-theme';
import { scaled } from '../../../shared/utils/ui-scale';
import { BigNumber } from './big-number';
import { ChartMessage } from './chart-message';
import { BATCH_A, typeName } from './chart-types';
import { DataTable, ScreenReaderTable } from './data-table';
import { drawSafely, NO_NUMBERS } from './draw-checks';
import { EChartBox, type IChartPick } from './echart-box';
import { useBoxSize } from './use-box-size';
import { GeoView } from './geo-view';
import { readString, type IBuilt, type IRenderContext } from './option-kit';
import { barOption, funnelOption, lineOption, pieOption } from './options';
import { gaugeOption } from './options-gauge';
import { scatterOption } from './options-scatter';
import { waterfallOption } from './options-waterfall';
import { controlOption } from './options-control';
import { bumpOption, slopeOption, streamOption } from './options-evolution';
import { calendarHeatmapOption, cohortOption } from './options-heat';
import { bulletOption } from './options-bullet';
import { dotPlotOption, tornadoOption } from './options-ranking';
import { ridgelineOption } from './options-ridgeline';
import { marimekkoOption, waffleOption } from './options-shares';
import { pie3dOption } from './options-3d';
import { bar3dOption } from './options-bar3d';
import { beeswarmOption, parallelOption } from './options-distribution';
import { hexbinOption } from './options-hexbin';
import { chordOption, circlePackOption } from './options-flow';
import { POINT_MAPS } from './geo-points';
import { PivotCubeView } from './pivot-cube-view';
import { PivotView } from './pivot-view';
import {
  fxSentence,
  fxText,
  noRateMessage,
  readFx,
  withReplyCurrency,
  type IFxNote,
  type IReplyCurrency
} from './reply-currency';

/** A chart reply; `currency` and `fx` say when its amounts were converted (reply-currency.ts). */
export interface IChartReply extends IReplyCurrency {
  rows: Record<string, unknown>[];
  columns: string[];
  metricFormats?: Record<string, string>;
  /** measures whose values can't be added across groups (rates, averages): never summed into "Other" */
  notAdditive?: string[];
  /** reply column -> the dataset's friendly name, shown in place of the raw name (nameOf) */
  labels?: Record<string, string>;
  /** Big Number: the same days of the period before, when its latest period is part-way through */
  periodToDate?: unknown;
}

export type ChartConfig = Record<string, unknown>;

export interface IChartViewProps {
  chartType: string;
  reply: IChartReply;
  config: ChartConfig;
  theme?: 'light' | 'dark';
  locale?: string;
  currency?: string;
  className?: string;
  /** a dashboard theme's series colours, in slot order (the app palette otherwise) */
  palette?: string[];
  /** a click on a bar, slice, point or region (dashboards: cross-filters) */
  onPick?: (pick: IChartPick) => void;
  /**
   * The note under the chart when the reply's amounts were converted (on by default). A board tile turns it
   * off and shows the same note in its own footer.
   */
  fxNote?: boolean;
}

/** Whether this build draws the type (Batch A); the others show their data as a table. */
// eslint-disable-next-line react-refresh/only-export-components -- the editor imports it from here with ChartView
export function isDrawn(chartType: string): boolean {
  return BATCH_A.has(chartType);
}

const BUILDERS: Record<string, (ctx: IRenderContext) => IBuilt> = {
  bar: barOption,
  line: lineOption,
  pie: pieOption,
  scatter: scatterOption,
  bubble: scatterOption,
  funnel: funnelOption,
  gauge: gaugeOption,
  waterfall: waterfallOption,
  slope: slopeOption,
  bump: bumpOption,
  stream: streamOption,
  control: controlOption,
  calendar_heatmap: calendarHeatmapOption,
  cohort: cohortOption,
  ridgeline: ridgelineOption,
  waffle: waffleOption,
  tornado: tornadoOption,
  dot_plot: dotPlotOption,
  bullet: bulletOption,
  marimekko: marimekkoOption,
  beeswarm: beeswarmOption,
  hexbin: hexbinOption,
  parallel: parallelOption,
  chord: chordOption,
  circle_pack: circlePackOption,
  pie_3d: pie3dOption,
  bar_3d: bar3dOption
};

/**
 * The types that lay themselves out in pixels, so they are rebuilt when their box changes size: Gauge, the
 * shaded-cell types (square calendar days, cohort numbers that only show when they fit) and the line
 * types whose names take a share of the width.
 */
const SIZED = new Set([
  'gauge',
  'calendar_heatmap',
  'cohort',
  'slope',
  'bump',
  // limit names that step aside when the lines crowd, value labels that need room beside the longest bar,
  // a waffle caption that gives way in a short box; legends that wrap onto a second row (wrapLegend)
  'control',
  'tornado',
  'waffle',
  'marimekko',
  // hexagons binned in pixels, circles packed with pixel padding, the 3D shapes' projections
  'hexbin',
  'circle_pack',
  'pie_3d',
  'bar_3d',
  // slice names that give way to the share alone when they would be cut beside a narrow pie
  'pie'
]);

interface IInnerProps {
  chartType: string;
  reply: IChartReply;
  config: ChartConfig;
  theme: IChartTheme;
  locale?: string;
  currency?: string;
  onPick?: (pick: IChartPick) => void;
}

/** An ECharts type: builds the option, shows the builder's message instead when it has one. */
function EChartView({ chartType, reply, config, theme, locale, currency, onPick }: IInnerProps): ReactElement {
  const [box, size] = useBoxSize<HTMLDivElement>();
  // Only the SIZED types lay themselves out in pixels; the others follow their box without being rebuilt.
  const sized = SIZED.has(chartType) ? size : null;
  const built = useMemo(() => {
    const build = BUILDERS[chartType];
    if (!build || (SIZED.has(chartType) && !sized)) return null;
    // Rows that can't make a chart (no numbers, all zero), or a builder that fails, show a message instead.
    return drawSafely(build, {
      chartType,
      rows: reply.rows,
      columns: reply.columns,
      config,
      metricFormats: reply.metricFormats,
      notAdditive: reply.notAdditive,
      labels: reply.labels,
      theme,
      locale,
      currency,
      px: scaled,
      size: sized ?? undefined
    });
  }, [chartType, reply, config, theme, locale, currency, sized]);
  // Nothing to draw because the shown currency has no rate: say that, not "change the filters".
  const shownMessage =
    built?.message?.title === NO_NUMBERS ? (noRateMessage(readFx(reply.fx)) ?? built.message) : built?.message;

  return (
    <div className="flex h-full w-full min-w-0 flex-col">
      <div ref={box} className="relative min-h-0 flex-1">
        {built?.option ? (
          <EChartBox option={built.option} label={`${typeName(chartType)} chart`} onPick={onPick} />
        ) : shownMessage ? (
          <ChartMessage title={shownMessage.title} lines={shownMessage.lines} />
        ) : null}
      </div>
      {built?.note && <p className="mt-2 flex-none text-xs text-gray-500">{built.note}</p>}
      <ScreenReaderTable
        reply={reply}
        config={config}
        caption={`${typeName(chartType)} data`}
        locale={locale}
        currency={currency}
      />
    </div>
  );
}

export default function ChartView({
  chartType,
  reply,
  config,
  theme = 'light',
  locale,
  currency,
  className,
  palette,
  onPick,
  fxNote = true
}: IChartViewProps): ReactElement {
  const paletteKey = palette?.join(',') ?? '';
  const colors = useMemo(() => {
    const base = chartTheme(theme);
    return paletteKey ? { ...base, series: paletteKey.split(',') } : base;
  }, [theme, paletteKey]);
  // The one place a converted reply's currency takes over: every type below reads the config and the
  // currency handed to it, so axes, labels, tooltips, tables, pivots, gauges and maps all follow.
  const shown = useMemo(() => withReplyCurrency(config, currency, reply.currency), [config, currency, reply.currency]);
  const fx = useMemo(() => readFx(reply.fx), [reply.fx]);
  const title = chartType === 'big_number' ? '' : readString(config, 'title');
  const subtitle = chartType === 'big_number' ? '' : readString(config, 'subtitle');
  const inner: IInnerProps = {
    chartType,
    reply,
    config: shown.config,
    theme: colors,
    locale,
    currency: shown.currency,
    onPick
  };

  let body: ReactElement;
  if (!isDrawn(chartType)) {
    body = (
      <div className="flex h-full min-h-0 flex-col">
        <p className="mb-2 flex-none text-xs text-gray-500">
          {typeName(chartType)} charts aren't drawn in this version. Here is the data.
        </p>
        <div className="min-h-0 flex-1">
          <DataTable reply={reply} config={shown.config} locale={locale} currency={shown.currency} />
        </div>
      </div>
    );
  } else if (chartType === 'table') {
    body = <DataTable reply={reply} config={shown.config} locale={locale} currency={shown.currency} />;
  } else if (chartType === 'pivot') {
    body = <PivotView {...inner} />;
  } else if (chartType === 'big_number') {
    body = <BigNumber {...inner} />;
  } else if (chartType === 'geo' || POINT_MAPS.has(chartType)) {
    body = <GeoView {...inner} />;
  } else if (chartType === 'pivot_3d') {
    body = <PivotCubeView {...inner} />;
  } else {
    body = <EChartView {...inner} />;
  }

  return (
    <div className={clsx('flex h-full w-full min-w-0 flex-col', className)}>
      {(title || subtitle) && (
        <div className="mb-2 min-w-0 flex-none">
          {title && <h3 className="truncate text-sm font-semibold text-gray-900">{title}</h3>}
          {subtitle && <p className="truncate text-xs text-gray-500">{subtitle}</p>}
        </div>
      )}
      <div className="relative min-h-0 flex-1">{body}</div>
      {fxNote && fx && <FxFootnote fx={fx} />}
    </div>
  );
}

/**
 * A converted reply's note, small and muted under the chart: how the amounts were converted and, when some
 * currencies had no rate, which ones (their amounts are empty). Two lines at most; the whole text is the
 * hover title.
 */
function FxFootnote({ fx }: { fx: IFxNote }): ReactElement {
  const text = fxText(fx);
  return (
    <p
      className="mt-1.5 line-clamp-2 min-w-0 flex-none text-[0.6875rem] leading-4 text-gray-500"
      title={fxSentence(fx)}
    >
      {text.note}
      {text.missing && <span className="text-amber-700"> {text.missing}</span>}
    </p>
  );
}
