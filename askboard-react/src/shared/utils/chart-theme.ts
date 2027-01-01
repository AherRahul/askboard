/*
 * The chart colours of Askboard, in one place.
 *
 * SERIES_COLORS is the categorical palette: series take it in order, and slot 1 (the brand cobalt) is
 * the colour of a single-series bar or line. It was checked as a set with a colour-vision validator on
 * white: every neighbouring pair stays distinct with red-green and blue-yellow colour blindness, and to
 * normal vision. The order is what keeps it safe, so take slots in order and never cycle them: past the
 * eighth series, the rest fold into one "Other". Slot 4 (yellow) is under 3:1 against white, so a chart
 * that uses it keeps a legend or labels naming every series.
 *
 * SERIES_COLORS_DARK is the same eight hues re-stepped for the dark surface (#0c1630): it passed the same
 * validator there (every pair at least 3:1 against the surface, worst neighbouring pair under deuteranopia
 * still distinct). A dark chart takes its slots from this list, never from the light one.
 */
export const SERIES_COLORS: string[] = [
  '#003edd', // cobalt (the brand)
  '#d97706', // amber
  '#00a38a', // teal
  '#e6a100', // yellow
  '#e0609a', // pink
  '#1f8f2e', // green
  '#7357e6', // violet
  '#e04848' // red
];

export const SERIES_COLORS_DARK: string[] = [
  '#5b84f0', // cobalt
  '#d07a12', // amber
  '#12a891', // teal
  '#c99208', // yellow
  '#e2609e', // pink
  '#2fa344', // green
  '#9483f0', // violet
  '#eb5b5b' // red
];

export const CHART_MUTED = '#56627c';
/** gridlines stay recessive: a hairline just darker than the page */
export const CHART_GRID = '#e9eef6';
/** the chart surface; also the 2px gap ring between pie slices */
export const CHART_SURFACE = '#ffffff';
export const TOOLTIP_BG = 'rgba(10, 22, 51, 0.92)';

export const CHART_FONT = "'Inter', ui-sans-serif, system-ui, sans-serif";

/** Every colour a chart needs besides its series, for one theme. */
export interface IChartTheme {
  mode: 'light' | 'dark';
  /** the categorical palette, in slot order */
  series: string[];
  /** the "Other" slice or series: a neutral that never reads as a ninth hue */
  other: string;
  surface: string;
  grid: string;
  /** the baseline and axis line, a step stronger than the grid */
  axis: string;
  /** primary text: values, titles */
  ink: string;
  /** secondary text: tick labels, legend, captions */
  muted: string;
  tooltipBg: string;
  tooltipText: string;
  /** Waterfall: rises, falls and totals */
  rise: string;
  fall: string;
  total: string;
  /** good and bad changes (Big Number deltas) */
  good: string;
  bad: string;
  /** regions or cells without data */
  empty: string;
}

export const LIGHT_CHART_THEME: IChartTheme = {
  mode: 'light',
  series: SERIES_COLORS,
  other: '#8f9ab0',
  surface: CHART_SURFACE,
  grid: CHART_GRID,
  axis: '#c5cedd',
  ink: '#0a1633',
  muted: CHART_MUTED,
  tooltipBg: TOOLTIP_BG,
  tooltipText: '#ffffff',
  rise: '#003edd',
  fall: '#e02424',
  total: CHART_MUTED,
  good: '#057a55',
  bad: '#e02424',
  empty: '#e9eef6'
};

export const DARK_CHART_THEME: IChartTheme = {
  mode: 'dark',
  series: SERIES_COLORS_DARK,
  other: '#8f9ab0',
  surface: '#0c1630',
  grid: '#1f2a47',
  axis: '#343f5a',
  ink: '#e9eef6',
  muted: '#a3adc2',
  tooltipBg: 'rgba(233, 238, 246, 0.96)',
  tooltipText: '#0a1633',
  rise: '#5b84f0',
  fall: '#eb5b5b',
  total: '#a3adc2',
  good: '#31c48d',
  bad: '#f98080',
  empty: '#1f2a47'
};

export function chartTheme(mode: 'light' | 'dark' = 'light'): IChartTheme {
  return mode === 'dark' ? DARK_CHART_THEME : LIGHT_CHART_THEME;
}

/**
 * The chart mode for a chart drawn on the app's own surfaces (Home, the chart editor, Team chat, Ask AI): the
 * appearance setting puts `color-scheme: dark` on <html> for a dark theme. Light chart colours there drew bright
 * grid lines and dim labels. Boards are not app surfaces: they keep their own theme setting.
 */
export function appChartMode(): 'light' | 'dark' {
  return document.documentElement.style.getPropertyValue('color-scheme') === 'dark' ? 'dark' : 'light';
}
