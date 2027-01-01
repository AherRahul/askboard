/**
 * Bubble map, Density map and Flow map (plan 04, sections 3.13.20 to 3.13.22): points placed by latitude
 * and longitude over the bundled world map (Natural Earth 1:110m, see geo.ts), the view fitted to the
 * data's extent with a margin. No other outline data is used.
 *
 * Coordinates come from the LATITUDE and LONGITUDE slots as numbers. A row whose latitude is not between
 * -90 and 90, or whose longitude is not between -180 and 180, or that has no number at all, is left off
 * the map and counted in a note under it; when no row can be placed, the map gives way to a message.
 *
 * What the three maps share (placing a row, the fitted view, the world map under the points, and the note or
 * message for rows that can't be placed) is in geo-points-kit.ts.
 */
import { categoryLabel, toNumber } from '../format';
import { firstDim, planColumns, valueColumns } from './columns';
import { alpha, clamp, message, niceStep, readIn, rowsText, type Shape } from './drawing-kit';
import { rampOf } from './geo';
import { coordinateText, geoPiece, looksSwapped, missingNote, nothingPlaced, placeOf, viewOf } from './geo-points-kit';
import {
  baseOption,
  nameOf,
  pxOf,
  readBool,
  readString,
  seriesColor,
  tooltipHtml,
  tooltipPiece,
  valueFormatter,
  type IBuilt,
  type IRenderContext,
  type Row
} from './option-kit';

export const POINT_MAPS = new Set(['geo_bubble', 'geo_density', 'geo_flow']);

// ── Bubble map ──────────────────────────────────────────────────────────────────────────────────

/**
 * How much of the set sizes (bubble radii, heat spots) a box takes: all of them from about 420 pixels on
 * its short side, less below that, so a small dashboard tile isn't covered by marks sized for the editor.
 */
function boxShare(ctx: IRenderContext): number {
  if (!ctx.size) return 1;
  return clamp(Math.min(ctx.size.width, ctx.size.height) / 420, 0.4, 1);
}

/** Whether a key fits: under this height it would cover the map it explains. */
function roomForKey(ctx: IRenderContext): boolean {
  return !ctx.size || ctx.size.height >= 240;
}

/** A bubble's radius: the smallest for the smallest value, growing with the square root so area follows value. */
export function bubbleRadius(value: number, largest: number, min: number, max: number): number {
  if (!(largest > 0)) return min;
  return min + (max - min) * Math.sqrt(clamp(Math.abs(value) / largest, 0, 1));
}

/**
 * Bubble map (3.13.20): a circle at each row's place, its size from SIZE (or all the same), named from
 * NAME. Small bubbles are drawn over big ones; the biggest are named on the map; a key in the corner reads
 * the sizes. Reads: x (latitude), series (longitude), y (size), geoBubbleLabelColumn, geoBubbleOpacity,
 * geoBubbleMinRadius, geoBubbleMaxRadius, geoBubbleLabels (none, largest, all), geoShowLegend,
 * geoShowBorders, geoZoomControls, tooltipEnabled, colors and the value format.
 */
export function geoBubbleOption(ctx: IRenderContext): IBuilt {
  const { config, theme } = ctx;
  const px = pxOf(ctx);
  const plan = planColumns(ctx.chartType, config, ctx.columns);
  const latColumn = valueColumns(plan, 'x')[0]?.alias;
  const lonColumn = valueColumns(plan, 'series')[0]?.alias;
  const size = valueColumns(plan, 'y')[0] ?? null;
  const nameColumn = firstDim(plan, 'geoBubbleLabelColumn');
  if (!latColumn || !lonColumn) return message('Add the latitude and longitude columns.');

  const points: { place: [number, number]; value: number | null; name: string }[] = [];
  let missing = 0;
  for (const row of ctx.rows) {
    const place = placeOf(row[latColumn], row[lonColumn]);
    if (!place) {
      missing += 1;
      continue;
    }
    points.push({
      place,
      value: size ? toNumber(row[size.alias]) : null,
      name: nameColumn ? categoryLabel(row[nameColumn]) : ''
    });
  }
  const swapped = missing > 0 && looksSwapped(ctx.rows, latColumn, lonColumn);
  if (points.length === 0) return nothingPlaced(ctx.rows.length, swapped);

  const sizeLabel = size ? nameOf(ctx, size.column) : '';
  const format = size ? valueFormatter(ctx, size.column) : () => '';
  const short = size ? valueFormatter(ctx, size.column, 'compact') : () => '';
  const largest = Math.max(0, ...points.map((point) => Math.abs(point.value ?? 0)));
  const share = boxShare(ctx);
  const minR = Math.max(1.5, px(readIn(config, 'geoBubbleMinRadius', 4, 1, 40)) * share);
  const maxR = Math.max(minR, px(readIn(config, 'geoBubbleMaxRadius', 26, 2, 80)) * share);
  const radius = (value: number | null) =>
    size && value !== null ? bubbleRadius(value, largest, minR, maxR) : minR + 2;
  const color = seriesColor(ctx, 0, sizeLabel || 'Points', size?.column ?? null);
  const opacity = readIn(config, 'geoBubbleOpacity', 0.55, 0.1, 1);
  // Largest first, so the small ones land on top and stay clickable.
  points.sort((a, b) => Math.abs(b.value ?? 0) - Math.abs(a.value ?? 0));
  const labels = nameColumn ? readString(config, 'geoBubbleLabels', 'largest') : 'none';
  const named = labels === 'all' ? points.length : labels === 'largest' ? Math.min(8, points.length) : 0;

  // The size key: three bubbles (the largest value and two rounder ones under it), nested on one baseline.
  const graphic: Shape[] = [];
  if (size && largest > 0 && readBool(config, 'geoShowLegend', true) && roomForKey(ctx)) {
    const step = niceStep(largest, 2);
    const values = [...new Set([largest, Math.max(step / 2, largest / 4), largest / 16])].filter((value) => value > 0);
    const base = px(12) + maxR * 2;
    const left = px(14);
    const children: Shape[] = values.map((value) => {
      const r = bubbleRadius(value, largest, minR, maxR);
      return {
        type: 'circle',
        shape: { cx: left + maxR, cy: base - r, r },
        style: { fill: 'none', stroke: theme.muted, lineWidth: 1 }
      };
    });
    values.forEach((value, i) => {
      const r = bubbleRadius(value, largest, minR, maxR);
      children.push({
        type: 'text',
        style: {
          text: short(value),
          x: left + maxR * 2 + px(8),
          y: base - 2 * r + (i === values.length - 1 ? px(4) : 0),
          verticalAlign: 'middle',
          fill: theme.muted,
          fontSize: px(11)
        }
      });
    });
    children.push({
      type: 'text',
      style: { text: sizeLabel, x: left, y: base + px(14), fill: theme.ink, fontSize: px(11), fontWeight: 600 }
    });
    graphic.push({ type: 'group', left: 0, bottom: px(6), silent: true, children });
  }

  return {
    note: missingNote(missing, swapped),
    option: {
      ...baseOption(ctx),
      geo: geoPiece(
        ctx,
        points.map((point) => point.place)
      ),
      graphic,
      tooltip: tooltipPiece(ctx, {
        trigger: 'item',
        formatter: (item: { dataIndex: number }) => {
          const point = points[item.dataIndex];
          if (!point) return '';
          const lines = [{ name: 'Latitude, longitude', value: coordinateText(point.place) }];
          if (size) lines.unshift({ name: sizeLabel, value: point.value === null ? 'No value' : format(point.value) });
          return tooltipHtml(point.name || coordinateText(point.place), lines);
        }
      }),
      series: [
        {
          type: 'scatter',
          id: 'bubbles',
          name: sizeLabel || 'Points',
          coordinateSystem: 'geo',
          geoIndex: 0,
          itemStyle: { color: alpha(color, opacity), borderColor: color, borderWidth: 1 },
          emphasis: {
            scale: false,
            itemStyle: { color: alpha(color, Math.min(1, opacity + 0.25)), borderColor: theme.ink }
          },
          labelLayout: { hideOverlap: true },
          data: points.map((point, i) => ({
            name: point.name,
            value: [...point.place, point.value ?? 0],
            symbolSize: radius(point.value) * 2,
            label:
              i < named
                ? {
                    show: true,
                    position: 'right',
                    formatter: point.name,
                    color: theme.ink,
                    fontSize: px(11),
                    textBorderColor: theme.surface,
                    textBorderWidth: 3
                  }
                : { show: false }
          }))
        }
      ]
    }
  };
}

// ── Density map ─────────────────────────────────────────────────────────────────────────────────

/**
 * Density map (3.13.21): a heat layer over the map, brighter where points crowd together, or where they
 * carry more WEIGHT. Hovering any spot says how many points are near it. Reads: x (latitude), series
 * (longitude), y (weight), geoDensityRadius, geoDensityOpacity, geoDensityBlur, geoColorScheme,
 * geoShowLegend, geoShowBorders, geoZoomControls, tooltipEnabled and the value format.
 */
export function geoDensityOption(ctx: IRenderContext): IBuilt {
  const { config, theme } = ctx;
  const px = pxOf(ctx);
  const plan = planColumns(ctx.chartType, config, ctx.columns);
  const latColumn = valueColumns(plan, 'x')[0]?.alias;
  const lonColumn = valueColumns(plan, 'series')[0]?.alias;
  const weight = valueColumns(plan, 'y')[0] ?? null;
  if (!latColumn || !lonColumn) return message('Add the latitude and longitude columns.');

  const points: { place: [number, number]; weight: number }[] = [];
  let missing = 0;
  let negatives = 0;
  for (const row of ctx.rows) {
    const place = placeOf(row[latColumn], row[lonColumn]);
    if (!place) {
      missing += 1;
      continue;
    }
    const value = weight ? toNumber(row[weight.alias]) : 1;
    if (value === null) continue;
    if (value < 0) {
      negatives += 1;
      continue;
    }
    points.push({ place, weight: value });
  }
  const swapped = missing > 0 && looksSwapped(ctx.rows, latColumn, lonColumn);
  if (points.length === 0 && missing) return nothingPlaced(ctx.rows.length, swapped);
  if (points.length === 0) {
    return message('There is nothing to draw.', [
      negatives ? 'Every weight is below zero; a heat layer needs weights of zero or more.' : 'No row has a weight.'
    ]);
  }

  // Hover cells: the view split into about forty columns, each saying how many points fall in it.
  const view = viewOf(points.map((point) => point.place));
  const cell = Math.max(0.05, (view[1][0] - view[0][0]) / 40);
  const cells = new Map<string, { place: [number, number]; count: number; weight: number }>();
  for (const point of points) {
    const cx = (Math.floor(point.place[0] / cell) + 0.5) * cell;
    const cy = (Math.floor(point.place[1] / cell) + 0.5) * cell;
    const key = `${cx}|${cy}`;
    const item = cells.get(key) ?? { place: [cx, cy] as [number, number], count: 0, weight: 0 };
    item.count += 1;
    item.weight += point.weight;
    cells.set(key, item);
  }
  const hover = [...cells.values()];

  // The heat layer adds up each point's opacity, so the scale is set from how crowded the busy cells are:
  // a cell as heavy as the 90th percentile glows almost fully, quieter ones stay pale. Scaled from one
  // point's weight, every stack of points would glow full and the map would show solid discs.
  const crowds = hover.map((spot) => spot.weight).sort((a, b) => a - b);
  const crowd = Math.max(1e-9, crowds[Math.floor((crowds.length - 1) * 0.9)] || crowds[crowds.length - 1] || 1);
  // With weights under one, a cell that heavy glows full; otherwise each unit of weight adds `1 / top`.
  const top = crowd <= 1 ? crowd : 1 / (1 - Math.pow(0.08, 1 / crowd));
  const radius = Math.max(3, px(readIn(config, 'geoDensityRadius', 24, 4, 80)) * boxShare(ctx));
  const blur = readBool(config, 'geoDensityBlur', true);
  const weightLabel = weight ? nameOf(ctx, weight.column) : '';
  const formatWeight = weight ? valueFormatter(ctx, weight.column) : (value: unknown) => String(value);
  const notes = [missingNote(missing, swapped)];
  if (negatives)
    notes.push(`${rowsText(negatives)} with a weight below zero ${negatives === 1 ? 'is' : 'are'} left out.`);

  return {
    note: notes.filter(Boolean).join(' ') || null,
    option: {
      ...baseOption(ctx),
      geo: geoPiece(
        ctx,
        points.map((point) => point.place)
      ),
      visualMap: {
        type: 'continuous',
        show: readBool(config, 'geoShowLegend', true) && roomForKey(ctx),
        seriesIndex: 0,
        min: 0,
        max: top,
        calculable: false,
        orient: 'horizontal',
        left: px(12),
        bottom: px(10),
        itemWidth: px(10),
        itemHeight: px(120),
        text: [weight ? `More ${weightLabel}` : 'More points', 'Fewer'],
        textGap: px(6),
        textStyle: { color: theme.muted, fontSize: px(11) },
        inRange: { color: rampOf({ geoColorScheme: 'warm', ...config }, theme.mode) }
      },
      tooltip: tooltipPiece(ctx, {
        trigger: 'item',
        formatter: (item: { seriesId?: string; dataIndex: number }) => {
          const spot = item.seriesId === 'density-hover' ? hover[item.dataIndex] : null;
          if (!spot) return '';
          const lines = [{ name: 'Points here', value: spot.count.toLocaleString(ctx.locale ?? 'en-US') }];
          if (weight) lines.push({ name: `Total ${weightLabel}`, value: formatWeight(spot.weight) });
          return tooltipHtml(`Near ${coordinateText(spot.place)}`, lines);
        }
      }),
      series: [
        {
          type: 'heatmap',
          id: 'density',
          coordinateSystem: 'geo',
          geoIndex: 0,
          pointSize: radius,
          blurSize: blur ? radius : px(2),
          minOpacity: 0,
          maxOpacity: readIn(config, 'geoDensityOpacity', 0.85, 0.1, 1),
          silent: true,
          data: points.map((point) => [...point.place, point.weight])
        },
        {
          type: 'scatter',
          id: 'density-hover',
          coordinateSystem: 'geo',
          geoIndex: 0,
          symbol: 'rect',
          symbolSize: px(14),
          itemStyle: { color: 'rgba(0, 0, 0, 0)' },
          emphasis: { itemStyle: { color: 'rgba(0, 0, 0, 0)', borderColor: theme.ink, borderWidth: 1 } },
          data: hover.map((spot) => ({ name: '', value: spot.place }))
        }
      ]
    }
  };
}

// ── Flow map ────────────────────────────────────────────────────────────────────────────────────

export interface IGeoFlow {
  from: [number, number];
  to: [number, number];
  value: number;
  rows: number;
}

/** Rows with the same start and end (to about 10 metres) combined into one flow: values added, rows counted. */
export function combineFlows(
  rows: Row[],
  columns: { fromLat: string; fromLon: string; toLat: string; toLon: string; value: string | null }
): { flows: IGeoFlow[]; missing: number; negatives: number } {
  const flows = new Map<string, IGeoFlow>();
  let missing = 0;
  let negatives = 0;
  for (const row of rows) {
    const from = placeOf(row[columns.fromLat], row[columns.fromLon]);
    const to = placeOf(row[columns.toLat], row[columns.toLon]);
    if (!from || !to) {
      missing += 1;
      continue;
    }
    const value = columns.value ? toNumber(row[columns.value]) : 1;
    if (value === null) continue;
    if (value < 0) {
      negatives += 1;
      continue;
    }
    const key = [...from, ...to].map((part) => part.toFixed(4)).join('|');
    const flow = flows.get(key) ?? { from, to, value: 0, rows: 0 };
    flow.value += value;
    flow.rows += 1;
    flows.set(key, flow);
  }
  return { flows: [...flows.values()], missing, negatives };
}

/**
 * Flow map (3.13.22): a line from each start to each end, wider for more VALUE (or more rows), curved or
 * straight, with the ends marked (starts as rings, ends as dots). Only the largest flows are drawn when
 * there are many (geoFlowMax). Reads: x and series (start latitude and longitude), geoFlowToLatColumn and
 * geoFlowToLonColumn (end), y (value), geoFlowOpacity, geoFlowMinWidth, geoFlowMaxWidth, geoFlowCurve
 * (curved, straight), geoFlowCurvature, geoFlowMax, geoFlowShowEndpoints, geoShowBorders,
 * geoZoomControls, tooltipEnabled, colors and the value format.
 */
export function geoFlowOption(ctx: IRenderContext): IBuilt {
  const { config, theme } = ctx;
  const px = pxOf(ctx);
  const plan = planColumns(ctx.chartType, config, ctx.columns);
  const fromLat = valueColumns(plan, 'x')[0]?.alias;
  const fromLon = valueColumns(plan, 'series')[0]?.alias;
  const toLat = valueColumns(plan, 'geoFlowToLatColumn')[0]?.alias;
  const toLon = valueColumns(plan, 'geoFlowToLonColumn')[0]?.alias;
  const measure = valueColumns(plan, 'y')[0] ?? null;
  if (!fromLat || !fromLon || !toLat || !toLon)
    return message('Add start and end latitude and longitude columns for each flow.');

  const {
    flows: all,
    missing,
    negatives
  } = combineFlows(ctx.rows, {
    fromLat,
    fromLon,
    toLat,
    toLon,
    value: measure?.alias ?? null
  });
  if (all.length === 0 && missing) return nothingPlaced(ctx.rows.length, false);
  if (all.length === 0) return message('There are no flows to draw.', ['No row has a value of zero or more.']);

  const limit = Math.round(readIn(config, 'geoFlowMax', 150, 1, 2000));
  const flows = [...all].sort((a, b) => b.value - a.value).slice(0, limit);
  const largest = Math.max(0, ...flows.map((flow) => flow.value));
  const minWidth = px(readIn(config, 'geoFlowMinWidth', 1, 0.5, 20));
  const maxWidth = Math.max(minWidth, px(readIn(config, 'geoFlowMaxWidth', 7, 1, 30)));
  const widthOf = (value: number) => (largest > 0 ? minWidth + ((maxWidth - minWidth) * value) / largest : minWidth);
  const valueLabel = measure ? nameOf(ctx, measure.column) : 'Rows';
  const format = measure ? valueFormatter(ctx, measure.column) : (value: unknown) => String(value);
  const color = seriesColor(ctx, 0, valueLabel, measure?.column ?? null);
  const opacity = readIn(config, 'geoFlowOpacity', 0.6, 0.05, 1);
  const curved = readString(config, 'geoFlowCurve', 'curved') !== 'straight';
  const curveness = curved ? readIn(config, 'geoFlowCurvature', 0.2, 0, 1) : 0;

  // The ends: one mark per place, with what leaves and arrives there.
  const ends = new Map<string, { place: [number, number]; out: number; in: number }>();
  const endOf = (place: [number, number]) => {
    const key = place.map((part) => part.toFixed(4)).join('|');
    const item = ends.get(key) ?? { place, out: 0, in: 0 };
    ends.set(key, item);
    return item;
  };
  for (const flow of flows) {
    endOf(flow.from).out += flow.value;
    endOf(flow.to).in += flow.value;
  }
  const endpoints = [...ends.values()];
  const showEnds = readBool(config, 'geoFlowShowEndpoints', true);

  const notes = [missingNote(missing, false)];
  if (negatives)
    notes.push(`${rowsText(negatives)} with a value below zero ${negatives === 1 ? 'is' : 'are'} left out.`);
  if (all.length > flows.length)
    notes.push(
      `Showing the ${flows.length.toLocaleString('en-US')} largest of ${all.length.toLocaleString('en-US')} flows.`
    );

  const series: Record<string, unknown>[] = [
    {
      type: 'lines',
      id: 'flows',
      name: valueLabel,
      coordinateSystem: 'geo',
      geoIndex: 0,
      polyline: false,
      symbol: ['none', 'arrow'],
      symbolSize: px(7),
      lineStyle: { color, opacity, curveness, cap: 'round' },
      emphasis: { lineStyle: { opacity: Math.min(1, opacity + 0.3) } },
      // Thin lines last, so a small flow is never buried under a big one.
      data: [...flows].reverse().map((flow) => ({
        name: '',
        coords: [flow.from, flow.to],
        value: flow.value,
        lineStyle: { width: widthOf(flow.value) }
      }))
    }
  ];
  if (showEnds) {
    series.push({
      type: 'scatter',
      id: 'flow-ends',
      name: 'Ends',
      coordinateSystem: 'geo',
      geoIndex: 0,
      symbolSize: px(7),
      z: 3,
      data: endpoints.map((end) => ({
        name: '',
        value: end.place,
        // Starts are rings, ends are dots: a place that is both reads as a dot.
        itemStyle:
          end.in > 0
            ? { color, borderColor: theme.surface, borderWidth: 1 }
            : { color: theme.surface, borderColor: color, borderWidth: 1.5 }
      }))
    });
  }
  const reversed = [...flows].reverse();

  return {
    note: notes.filter(Boolean).join(' ') || null,
    option: {
      ...baseOption(ctx),
      geo: geoPiece(
        ctx,
        flows.flatMap((flow) => [flow.from, flow.to])
      ),
      tooltip: tooltipPiece(ctx, {
        trigger: 'item',
        formatter: (item: { seriesId?: string; dataIndex: number }) => {
          if (item.seriesId === 'flow-ends') {
            const end = endpoints[item.dataIndex];
            if (!end) return '';
            return tooltipHtml(coordinateText(end.place), [
              { name: 'Leaving', value: format(end.out) },
              { name: 'Arriving', value: format(end.in) }
            ]);
          }
          const flow = reversed[item.dataIndex];
          if (!flow) return '';
          const lines = [{ name: valueLabel, value: format(flow.value), color }];
          if (measure) lines.push({ name: 'Rows', value: flow.rows.toLocaleString(ctx.locale ?? 'en-US'), color: '' });
          return tooltipHtml(
            `${coordinateText(flow.from)} → ${coordinateText(flow.to)}`,
            lines.map((line) => ({ ...line, color: line.color || undefined }))
          );
        }
      }),
      series
    }
  };
}

/** The builder of a point map type. */
export function pointMapOption(ctx: IRenderContext): IBuilt {
  if (ctx.chartType === 'geo_density') return geoDensityOption(ctx);
  if (ctx.chartType === 'geo_flow') return geoFlowOption(ctx);
  return geoBubbleOption(ctx);
}
