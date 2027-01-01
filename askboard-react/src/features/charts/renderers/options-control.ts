/**
 * The Control chart's option builder (plan 04, section 3.13.5): the value over time, its mean, the control
 * limits and the points that break a rule. Like options.ts it takes the render context and returns the
 * option to draw, or a message instead; time-charts.test.ts checks it with the other Evolution types.
 */
import {
  axisFormatter,
  baseOption,
  categoryAxis,
  gridPiece,
  legendPiece,
  nameOf,
  pxOf,
  readBool,
  readList,
  readString,
  tooltipHtml,
  tooltipPiece,
  valueAxis,
  valueFormatter,
  type IBuilt,
  type IRenderContext
} from './option-kit';
import {
  mean,
  readNumberIn,
  refuse,
  seriesGrid,
  shortFormatter,
  textWidth,
  type IAxisPoint,
  type ISeriesGrid
} from './series-grid';

/** The bias correction of the average moving range of two points (d2 for n = 2). */
const D2 = 1.128;

export interface IControlLimits {
  mean: number;
  sigma: number;
  upper: number;
  lower: number;
}

/**
 * The centre line and limits: the mean, and sigma from the average moving range (an XmR chart, the usual
 * choice for one value per period) or from the standard deviation.
 */
export function controlLimits(values: number[], method: string, sigmas: number): IControlLimits {
  const centre = mean(values);
  let sigma: number;
  if (method === 'standard-deviation') {
    const variance = values.reduce((sum, value) => sum + (value - centre) ** 2, 0) / Math.max(1, values.length - 1);
    sigma = Math.sqrt(variance);
  } else {
    const ranges = values.slice(1).map((value, i) => Math.abs(value - values[i]));
    sigma = mean(ranges) / D2;
  }
  return { mean: centre, sigma, upper: centre + sigmas * sigma, lower: centre - sigmas * sigma };
}

export const CONTROL_RULES: Record<number, string> = {
  1: 'Beyond the control limits',
  2: '2 of 3 points past 2σ on one side',
  3: '4 of 5 points past 1σ on one side',
  4: '8 points in a row on one side of the mean'
};

/**
 * The rules each point breaks (the Western Electric rules, numbered as in Customize), for points in order.
 * Rule 1 uses the chart's own limits; rules 2 and 3 use 2σ and 1σ.
 */
export function controlBreaks(values: number[], limits: IControlLimits, rules: number[]): number[][] {
  const breaks = values.map(() => [] as number[]);
  const { mean: centre, sigma } = limits;
  const side = (value: number) => Math.sign(value - centre);
  const past = (value: number, k: number) => Math.abs(value - centre) > k * sigma;
  const flag = (i: number, rule: number) => {
    if (!breaks[i].includes(rule)) breaks[i].push(rule);
  };
  const window = (size: number, needed: number, k: number, rule: number) => {
    for (let start = 0; start + size <= values.length; start += 1) {
      for (const sign of [1, -1]) {
        const hits = [];
        for (let i = start; i < start + size; i += 1) if (side(values[i]) === sign && past(values[i], k)) hits.push(i);
        if (hits.length >= needed) hits.forEach((i) => flag(i, rule));
      }
    }
  };
  if (rules.includes(1)) values.forEach((value, i) => (value > limits.upper || value < limits.lower) && flag(i, 1));
  if (rules.includes(2) && sigma > 0) window(3, 2, 2, 2);
  if (rules.includes(3) && sigma > 0) window(5, 4, 1, 3);
  if (rules.includes(4)) {
    let start = 0;
    for (let i = 1; i <= values.length; i += 1) {
      if (i === values.length || side(values[i]) !== side(values[start]) || side(values[i]) === 0) {
        if (side(values[start]) !== 0 && i - start >= 8) for (let j = start; j < i; j += 1) flag(j, 4);
        start = i;
      }
    }
  }
  return breaks.map((list) => list.sort((a, b) => a - b));
}

/** The numbered rules a config turns on ("1, 2" or [1, 2]); all four when unset. */
export function controlRulesOf(config: Record<string, unknown>): number[] {
  if (config.controlRules === undefined || config.controlRules === null) return [1, 2, 3, 4];
  return readList(config, 'controlRules')
    .map(Number)
    .filter((rule) => rule >= 1 && rule <= 4);
}

/** The total of the first measure at each X, across SERIES values; null where no row has a value. */
function totalsOf(grid: ISeriesGrid): (number | null)[] {
  const first = grid.measures[0].alias;
  return grid.labels.map((_, i) => {
    let total: number | null = null;
    for (const item of grid.series) {
      const value = item.values[i];
      if (item.measure.alias === first && value !== null) total = (total ?? 0) + value;
    }
    return total;
  });
}

/**
 * Control chart (3.13.5): the value over time with its mean and the upper and lower control limits (mean
 * plus or minus N sigma, N from Customize); points that break a rule are drawn in the theme's "bad" status
 * colour with a shape of their own (a diamond beyond the limits, a ring for the other rules) and named in
 * the legend and tooltip. Reads: x, y (the first measure), series (added together), controlSigma,
 * controlSigmaMethod (moving-range, standard-deviation), controlRules, controlBands, controlPointSize,
 * showGrid, tooltipEnabled, colors and the value format.
 */
export function controlOption(ctx: IRenderContext): IBuilt {
  const { config, theme } = ctx;
  const px = pxOf(ctx);
  const grid = seriesGrid(ctx, { max: 10_000, keep: 'largest' });
  if (!grid) return refuse('Add the time and measure fields.');
  const totals = totalsOf(grid);
  const present = totals.flatMap((value, i) => (value === null ? [] : [i]));
  if (present.length < 3) {
    return refuse('A control chart needs at least three points.', [
      `There ${present.length === 1 ? 'is 1' : `are ${present.length}`} for these filters. Widen the date range, or choose a finer time grain.`
    ]);
  }
  const values = present.map((i) => totals[i] as number);
  const sigmas = readNumberIn(config, 'controlSigma', 3, 1, 6);
  const limits = controlLimits(values, readString(config, 'controlSigmaMethod', 'moving-range'), sigmas);
  const breaks = controlBreaks(values, limits, controlRulesOf(config));
  const breakAt = new Map(present.map((at, k) => [at, breaks[k]]));

  const measure = grid.measures[0];
  const name = nameOf(ctx, measure.column);
  const color = grid.series.find((item) => item.measure.alias === measure.alias)?.color ?? theme.series[0];
  const format = valueFormatter(ctx, measure.column);
  const short = shortFormatter(ctx, measure.column);
  // Past about 120 points (a day grain over months) the points would touch: the line thins, its own
  // points hide and the flags shrink, so the rule breaks still stand out without burying the line.
  const dense = present.length > 120;
  const size = px(readNumberIn(config, 'controlPointSize', 8, 4, 16)) * (dense ? 0.7 : 1);
  const notes: string[] = [];
  if (grid.measures.length > 1) notes.push(`A control chart follows one measure: only ${name} is drawn.`);
  if (grid.groupColumn) notes.push('The SERIES values are added together; the limits are worked out on the total.');

  // Reference lines: the mean solid, the limits dashed, both in the secondary text colour. Their names sit
  // in a margin right of the plot, so they never cover the points that run close to a limit; the tooltip
  // spells them out.
  const sigmaText = `${Number.isInteger(sigmas) ? sigmas : sigmas.toFixed(1)}σ`;
  const lineNames = {
    mean: `Mean ${short(limits.mean)}`,
    upper: `UCL ${short(limits.upper)}`,
    lower: `LCL ${short(limits.lower)}`
  };
  // In a short box the three names would print over each other: roughly how many pixels a unit takes
  // (the plot height over the span of the points and limits) says which still have a line of their own.
  const span = Math.max(limits.upper, ...values) - Math.min(limits.lower, ...values) || 1;
  const plotHeight = (ctx.size?.height ?? 400) - px(70);
  const apart = (a: number, b: number) => Math.abs(a - b) * (plotHeight / span) >= px(13);
  const named = {
    mean: apart(limits.upper, limits.mean) && apart(limits.mean, limits.lower),
    upper: true,
    lower: apart(limits.upper, limits.lower)
  };
  const shownNames = (Object.keys(named) as (keyof typeof named)[])
    .filter((key) => named[key])
    .map((key) => lineNames[key]);
  const nameRoom = px(14) + Math.max(...shownNames.map((text) => textWidth(text, px(11))));
  const markLines: Record<string, unknown>[] = [
    { yAxis: limits.mean, lineStyle: { type: 'solid' }, label: { show: named.mean, formatter: lineNames.mean } },
    { yAxis: limits.upper, label: { formatter: lineNames.upper } },
    { yAxis: limits.lower, label: { show: named.lower, formatter: lineNames.lower } }
  ];
  const bands = readList(config, 'controlBands').map(Number);
  for (const band of config.controlBands === undefined ? [1, 2] : bands) {
    if (!(band > 0) || band >= sigmas || limits.sigma === 0) continue;
    for (const sign of [1, -1]) {
      markLines.push({
        yAxis: limits.mean + sign * band * limits.sigma,
        lineStyle: { color: theme.axis, type: 'dotted', width: 1 },
        label: { show: false }
      });
    }
  }

  const beyond = present.filter((at) => breakAt.get(at)?.includes(1));
  const others = present.filter(
    (at) => (breakAt.get(at) ?? []).some((rule) => rule !== 1) && !breakAt.get(at)?.includes(1)
  );
  const BEYOND = 'Beyond the limits';
  const RULE = 'Other rule broken';
  const point = (at: number) => ({ value: [at, totals[at]], name: grid.labels[at] });

  const series: Record<string, unknown>[] = [
    {
      type: 'line',
      id: 'control-line',
      name,
      color,
      data: totals.map((value) => (value === null ? '-' : value)),
      connectNulls: true,
      symbol: 'circle',
      symbolSize: size,
      showSymbol: !dense,
      lineStyle: { width: dense ? 1.25 : 2, color },
      itemStyle: { color, borderColor: theme.surface, borderWidth: 2 },
      emphasis: { scale: 1.25 },
      markLine: {
        silent: true,
        symbol: 'none',
        lineStyle: { color: theme.muted, type: 'dashed', width: 1.5 },
        label: { color: theme.muted, fontSize: px(11), position: 'end', distance: px(6) },
        data: markLines
      }
    },
    // Invisible: keeps the limits inside the value axis, whose range otherwise follows the points only.
    {
      type: 'scatter',
      id: 'control-extent',
      silent: true,
      symbolSize: 0,
      tooltip: { show: false },
      data: [
        [0, limits.upper],
        [0, limits.lower]
      ]
    }
  ];
  if (beyond.length) {
    series.push({
      type: 'scatter',
      id: 'control-beyond',
      name: BEYOND,
      symbol: 'diamond',
      symbolSize: size + px(6),
      itemStyle: { color: theme.bad, borderColor: theme.surface, borderWidth: 2, opacity: 1 },
      z: 4,
      data: beyond.map(point)
    });
  }
  if (others.length) {
    series.push({
      type: 'scatter',
      id: 'control-rules',
      name: RULE,
      symbol: 'circle',
      symbolSize: size + px(4),
      itemStyle: { color: theme.surface, borderColor: theme.bad, borderWidth: dense ? 1.75 : 2.5, opacity: 1 },
      z: 4,
      data: others.map(point)
    });
  }
  const flagged = [...(beyond.length ? [BEYOND] : []), ...(others.length ? [RULE] : [])];
  const { legend, room } = legendPiece(ctx, flagged.length ? [name, ...flagged] : [], 'top');
  if (flagged.length) {
    // The ring is drawn as a filled circle in the surface colour with a status-colour edge: an
    // 'emptyCircle' icon would take the series fill and vanish.
    legend.data = [
      { name, icon: 'roundRect' },
      ...(beyond.length ? [{ name: BEYOND, icon: 'diamond' }] : []),
      ...(others.length
        ? [{ name: RULE, icon: 'circle', itemStyle: { color: theme.surface, borderColor: theme.bad, borderWidth: 2 } }]
        : [])
    ];
    legend.itemWidth = px(12);
  }

  return {
    note: notes.join(' ') || null,
    option: {
      ...baseOption(ctx),
      legend,
      grid: gridPiece(ctx, room, { right: nameRoom }),
      tooltip: tooltipPiece(ctx, {
        trigger: 'axis',
        axisPointer: { type: 'line', lineStyle: { color: theme.muted, type: 'dashed' } },
        formatter: (raw: IAxisPoint[]) => {
          const at = raw.find((entry) => entry.seriesId === 'control-line')?.dataIndex ?? raw[0]?.dataIndex ?? 0;
          const value = totals[at];
          if (value === null || value === undefined) return '';
          const rows = [{ name, value: format(value), color }];
          const broken = breakAt.get(at) ?? [];
          for (const rule of broken) rows.push({ name: `Rule ${rule}`, value: CONTROL_RULES[rule], color: theme.bad });
          rows.push({ name: `Upper limit (+${sigmaText})`, value: format(limits.upper), color: '' });
          rows.push({ name: 'Mean', value: format(limits.mean), color: '' });
          rows.push({ name: `Lower limit (-${sigmaText})`, value: format(limits.lower), color: '' });
          return tooltipHtml(
            grid.labels[at] ?? '',
            rows.map((row) => ({ ...row, color: row.color || undefined }))
          );
        }
      }),
      xAxis: categoryAxis(ctx, grid.labels, { boundaryGap: false }),
      yAxis: valueAxis(ctx, {
        scale: true,
        showGrid: readBool(config, 'showGrid', true),
        formatter: axisFormatter(ctx, measure.column)
      }),
      series
    }
  };
}
