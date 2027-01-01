/**
 * The 10 dashboard themes (plan 05, 3.17), each with a name and a one-line description for the theme picker.
 *
 * A theme is a set of tokens for the dashboard area only (the app shell keeps its own look): canvas, tile
 * fill and border, radius, spacing, text, the accent used by filter chips and badges, KPI size, and an
 * 8-colour series palette that charts take in order. Every palette was checked as a set with the colour
 * validator on a white surface: neighbouring slots stay apart under red-green and blue-yellow colour
 * blindness and to normal vision. Slot order is what keeps them safe, so charts take slots in order and
 * never cycle (past eight, series fold into "Other"). The yellow slot (#e6a100) is under 3:1 on white, as in
 * the app palette, so charts that use it keep a legend or labels.
 *
 * All 10 are light; the app's dark mode doesn't change a dashboard theme.
 */
import type { CSSProperties } from 'react';

export interface IDashboardTheme {
  key: string;
  name: string;
  description: string;
  canvas: string;
  tile: string;
  border: string;
  /** rem */
  radius: number;
  /** rem between tiles: the grid uses 12 px everywhere; this only pads the canvas edge */
  edge: number;
  ink: string;
  muted: string;
  accent: string;
  accentSoft: string;
  accentInk: string;
  /** KPI numbers grow by this much */
  kpiScale: number;
  series: string[];
}

const BASE_SERIES = ['#003edd', '#d97706', '#00a38a', '#e6a100', '#e0609a', '#1f8f2e', '#7357e6', '#e04848'];

export const THEMES: IDashboardTheme[] = [
  {
    key: 'o2f-operations',
    name: 'Teal Desk',
    description: 'Neutral grey and teal, compact panels for day-to-day operations',
    canvas: '#f3f5f7',
    tile: '#ffffff',
    border: '#e2e6ea',
    radius: 0.75,
    edge: 0.75,
    ink: '#111827',
    muted: '#6b7280',
    accent: '#0d9488',
    accentSoft: '#ccfbf1',
    accentInk: '#115e59',
    kpiScale: 1,
    series: ['#0d9488', '#d97706', '#003edd', '#e6a100', '#e0609a', '#1f8f2e', '#7357e6', '#e04848']
  },
  {
    key: 'ledger-blue',
    name: 'Finance Navy',
    description: 'Deep navy and tidy tables for finance teams',
    canvas: '#f2f5fa',
    tile: '#ffffff',
    border: '#d6deea',
    radius: 0.5,
    edge: 0.75,
    ink: '#0f1f45',
    muted: '#56627c',
    accent: '#2f54b8',
    accentSoft: '#dbe4f6',
    accentInk: '#1e3a8a',
    kpiScale: 1,
    series: ['#2f54b8', '#d97706', '#00a38a', '#e6a100', '#e0609a', '#1f8f2e', '#7357e6', '#e04848']
  },
  {
    key: 'nordic-frost',
    name: 'Open Grey',
    description: 'Pale grey, roomy spacing and light borders',
    canvas: '#f1f4f7',
    tile: '#fbfcfd',
    border: '#e6ebf0',
    radius: 1,
    edge: 1.25,
    ink: '#1c2733',
    muted: '#64748b',
    accent: '#2a72b8',
    accentSoft: '#dcebf7',
    accentInk: '#1d4f80',
    kpiScale: 1,
    series: ['#2a72b8', '#d97706', '#00a38a', '#e6a100', '#e0609a', '#1f8f2e', '#7357e6', '#e04848']
  },
  {
    key: 'sage-garden',
    name: 'Fern',
    description: 'Quiet greens for long analysis sessions',
    canvas: '#f1f5f0',
    tile: '#ffffff',
    border: '#dbe5d8',
    radius: 0.75,
    edge: 0.75,
    ink: '#1d2b20',
    muted: '#5f6f62',
    accent: '#2f8a4c',
    accentSoft: '#dcefe0',
    accentInk: '#1e5c32',
    kpiScale: 1,
    series: ['#2f8a4c', '#003edd', '#e6a100', '#e0609a', '#7357e6', '#d97706', '#00a38a', '#e04848']
  },
  {
    key: 'sunlit-sand',
    name: 'Saffron Paper',
    description: 'A cream page with amber marks',
    canvas: '#faf6ee',
    tile: '#fffdf8',
    border: '#ece2cf',
    radius: 0.75,
    edge: 0.75,
    ink: '#2b2116',
    muted: '#7a6a55',
    accent: '#b7701a',
    accentSoft: '#f6e6c8',
    accentInk: '#7c4a0f',
    kpiScale: 1,
    series: ['#b7701a', '#003edd', '#00a38a', '#e6a100', '#e0609a', '#1f8f2e', '#7357e6', '#e04848']
  },
  {
    key: 'lavender-studio',
    name: 'Violet Plan',
    description: 'Soft violet for plans and targets',
    canvas: '#f5f3fb',
    tile: '#ffffff',
    border: '#e4def5',
    radius: 0.875,
    edge: 0.75,
    ink: '#221a3d',
    muted: '#6b6485',
    accent: '#6d4fd1',
    accentSoft: '#e9e3fb',
    accentInk: '#4a32a3',
    kpiScale: 1,
    series: ['#6d4fd1', '#d97706', '#00a38a', '#e6a100', '#e0609a', '#1f8f2e', '#003edd', '#e04848']
  },
  {
    key: 'copper-briefing',
    name: 'Terracotta',
    description: 'Warm clay accents for leadership updates',
    canvas: '#f8f4f1',
    tile: '#ffffff',
    border: '#ebdcd2',
    radius: 0.625,
    edge: 0.75,
    ink: '#2a1a12',
    muted: '#7a6458',
    accent: '#b4532a',
    accentSoft: '#f6e1d6',
    accentInk: '#7d3519',
    kpiScale: 1.15,
    series: ['#b4532a', '#003edd', '#00a38a', '#e6a100', '#e0609a', '#1f8f2e', '#7357e6', '#e04848']
  },
  {
    key: 'rose-editorial',
    name: 'Rose Print',
    description: 'Gentle rose, set for easy reading',
    canvas: '#fbf4f6',
    tile: '#ffffff',
    border: '#f0dbe2',
    radius: 0.75,
    edge: 0.75,
    ink: '#2a1520',
    muted: '#76606a',
    accent: '#be3a64',
    accentSoft: '#f9dfe8',
    accentInk: '#8a2346',
    kpiScale: 1.05,
    series: ['#be3a64', '#003edd', '#d97706', '#00a38a', '#e6a100', '#1f8f2e', '#7357e6', '#e04848']
  },
  {
    key: 'mono-report',
    name: 'Ink and Paper',
    description: 'Black and white, packed like a printed report',
    canvas: '#f4f4f4',
    tile: '#ffffff',
    border: '#d4d4d4',
    radius: 0.25,
    edge: 0.5,
    ink: '#111111',
    muted: '#5c5c5c',
    accent: '#111111',
    accentSoft: '#e8e8e8',
    accentInk: '#111111',
    kpiScale: 1,
    // Charts keep colour: a greyscale set can't keep eight series apart.
    series: BASE_SERIES
  },
  {
    key: 'skyline',
    name: 'Sky',
    description: 'Light blues for product numbers',
    canvas: '#f2f8fd',
    tile: '#ffffff',
    border: '#d9e8f5',
    radius: 0.875,
    edge: 1.25,
    ink: '#0c2235',
    muted: '#5a7186',
    accent: '#0284c7',
    accentSoft: '#d8eefb',
    accentInk: '#075985',
    kpiScale: 1,
    series: ['#0284c7', '#d97706', '#00a38a', '#e6a100', '#e0609a', '#1f8f2e', '#7357e6', '#e04848']
  }
];

export const DEFAULT_THEME = THEMES[0];

export function themeOf(key: unknown): IDashboardTheme {
  return THEMES.find((theme) => theme.key === key) ?? DEFAULT_THEME;
}

/** The theme as CSS variables on the dashboard root; tiles, chips and badges read them. */
export function themeStyle(theme: IDashboardTheme): CSSProperties {
  return {
    '--dash-canvas': theme.canvas,
    '--dash-tile': theme.tile,
    '--dash-border': theme.border,
    '--dash-radius': `${theme.radius}rem`,
    '--dash-edge': `${theme.edge}rem`,
    '--dash-ink': theme.ink,
    '--dash-muted': theme.muted,
    '--dash-accent': theme.accent,
    '--dash-accent-soft': theme.accentSoft,
    '--dash-accent-ink': theme.accentInk,
    '--dash-kpi-scale': String(theme.kpiScale)
  } as CSSProperties;
}
