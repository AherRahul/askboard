/**
 * Small helpers shared by the hand-drawn types (Beeswarm, Hexbin, Parallel coordinates, Chord, Circle
 * packing, Pie (3D), Bar (3D) and the point maps): builder answers, number settings kept in range, colour
 * mixing for shading and sequential scales, and the few ECharts custom-series types they draw with.
 *
 * Colours are never new hexes: a shade is a palette colour mixed towards black or white, and a sequential
 * scale runs from the chart surface to a palette colour, so it follows the light and dark themes and a
 * dashboard's own palette.
 */
import type { IChartTheme } from '../../../shared/utils/chart-theme';
import { toNumber } from '../format';
import type { IBuilt } from './option-kit';

/** A builder's answer when it can't draw: a plain-English message instead of a chart. */
export function message(title: string, lines?: string[]): IBuilt {
  return { option: null, message: { title, lines } };
}

export function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

/** A number setting kept inside its range, or the fallback when it is unset or not a number. */
export function readIn(config: Record<string, unknown>, key: string, fallback: number, min: number, max: number) {
  const value = config[key];
  const number = value === '' || value === null || value === undefined ? null : toNumber(value);
  return clamp(number ?? fallback, min, max);
}

/** "12 rows" / "1 row". */
export function rowsText(count: number, noun = 'row'): string {
  return `${count.toLocaleString('en-US')} ${noun}${count === 1 ? '' : 's'}`;
}

// ── Colour ──────────────────────────────────────────────────────────────────────────────────────

/** A hex colour as [r, g, b], or null for anything else (rgba() text, names). */
function rgbOf(color: string): [number, number, number] | null {
  const match = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(color.trim());
  if (!match) return null;
  const hex = match[1].length === 3 ? [...match[1]].map((c) => c + c).join('') : match[1];
  const value = Number.parseInt(hex, 16);
  return [(value >> 16) & 255, (value >> 8) & 255, value & 255];
}

function hexOf([r, g, b]: number[]): string {
  return `#${[r, g, b]
    .map((part) =>
      Math.round(clamp(part, 0, 255))
        .toString(16)
        .padStart(2, '0')
    )
    .join('')}`;
}

/** `from` mixed towards `to` by `amount` (0 = from, 1 = to); colours that are not hex come back as they are. */
export function mix(from: string, to: string, amount: number): string {
  const a = rgbOf(from);
  const b = rgbOf(to);
  if (!a || !b) return from;
  return hexOf(a.map((part, i) => part + (b[i] - part) * clamp(amount, 0, 1)));
}

/** A palette colour in shadow (a side wall) or in light (a top face): mixed towards black or white. */
export function shade(color: string, amount: number): string {
  return amount >= 0 ? mix(color, '#ffffff', amount) : mix(color, '#000000', -amount);
}

/** A hex colour with an alpha, as rgba() text. */
export function alpha(color: string, opacity: number): string {
  const rgb = rgbOf(color);
  return rgb ? `rgba(${rgb[0]}, ${rgb[1]}, ${rgb[2]}, ${clamp(opacity, 0, 1)})` : color;
}

/**
 * A sequential scale of `steps` colours for magnitude: from a faint tint of the surface to the palette's
 * first colour (the brand slot), so low values sit close to the background in both themes. The dark
 * theme starts a deeper tint: a faint one on a near-black surface can't be told from the page.
 */
export function surfaceRamp(theme: IChartTheme, steps = 5, color = theme.series[0]): string[] {
  const floor = theme.mode === 'dark' ? 0.32 : 0.16;
  return Array.from({ length: steps }, (_, i) =>
    mix(theme.surface, color, floor + ((1 - floor) * i) / Math.max(1, steps - 1))
  );
}

// ── Numbers ─────────────────────────────────────────────────────────────────────────────────────

/** A round step for about `count` ticks over `span` (1, 2 or 5 times a power of ten). */
export function niceStep(span: number, count = 5): number {
  if (!(span > 0)) return 1;
  const raw = span / Math.max(1, count);
  const power = 10 ** Math.floor(Math.log10(raw));
  const unit = raw / power;
  return (unit <= 1 ? 1 : unit <= 2 ? 2 : unit <= 5 ? 5 : 10) * power;
}

/** The extent of `values` widened to round ticks ([3.2, 97] -> [0, 100]); a single value gets room around it. */
export function niceExtent(values: number[], count = 5): [number, number] {
  let low = Math.min(...values);
  let high = Math.max(...values);
  if (!Number.isFinite(low) || !Number.isFinite(high)) return [0, 1];
  if (low === high) {
    const pad = Math.abs(low) * 0.1 || 1;
    low -= pad;
    high += pad;
  }
  const step = niceStep(high - low, count);
  return [Math.floor(low / step) * step, Math.ceil(high / step) * step];
}

export function median(values: number[]): number {
  const sorted = [...values].sort((a, b) => a - b);
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

// ── ECharts custom series ───────────────────────────────────────────────────────────────────────

/** The parts of the custom series' renderItem API the builders use. */
export interface ICustomApi {
  value: (dimension: number) => number;
  coord: (point: [number, number]) => [number, number];
  size: (point: [number, number]) => number[];
  getWidth: () => number;
  getHeight: () => number;
  /** a visual the series was given (the colour a visual map chose for this item) */
  visual: (key: string) => string;
}

export interface ICustomParams {
  dataIndex: number;
  coordSys: { x: number; y: number; width: number; height: number };
}

/** An ECharts graphic element, as plain data. */
export type Shape = Record<string, unknown>;
