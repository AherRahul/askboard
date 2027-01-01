/**
 * The workspace's look (plan 07, 3.20 and 4.15): theme, accent and density, turned into theme tokens.
 *
 * The app's components use Tailwind's stock colour names (bg-white, text-gray-900, bg-blue-600...) and index.css
 * rebuilds those scales around the brand. So a look is applied by overriding the same CSS variables on the root
 * element, not by renaming classes:
 *
 *   theme    the grey scale (page, hairlines, text), white (the card surface), the shadows, and in the dark
 *            themes the status colours (red, green, amber...) so they stay readable
 *   accent   the blue scale: primary buttons, links, active tabs, switches, focus rings, and the highlight
 *            (a soft tint of the accent behind the current nav item, selected cards and the text selection)
 *   density  Tailwind's --spacing, which every padding, gap, width and height is a multiple of
 *
 * The default theme, accent and density return no overrides: index.css stays exactly as it is. Accent "default"
 * means the theme's own accent (ink with saffron marks, light blue, periwinkle or ochre). Every pair the app draws
 * text with is checked for contrast in the test beside this file.
 */

export const THEME_KEYS = ['default', 'midnight', 'social_vr', 'cerrado'] as const;
export const ACCENT_KEYS = ['default', 'cyan', 'violet', 'rose', 'amber', 'emerald', 'blue', 'orange'] as const;
export const DENSITY_KEYS = ['compact', 'balanced', 'spacious'] as const;

export type ThemeKey = (typeof THEME_KEYS)[number];
export type AccentKey = (typeof ACCENT_KEYS)[number];
export type DensityKey = (typeof DENSITY_KEYS)[number];

export interface IAppearance {
  theme: ThemeKey;
  accent: AccentKey;
  density: DensityKey;
}

export const DEFAULT_APPEARANCE: IAppearance = { theme: 'default', accent: 'default', density: 'balanced' };

const isTheme = (value: unknown): value is ThemeKey => THEME_KEYS.includes(value as ThemeKey);
const isAccent = (value: unknown): value is AccentKey => ACCENT_KEYS.includes(value as AccentKey);
const isDensity = (value: unknown): value is DensityKey => DENSITY_KEYS.includes(value as DensityKey);

/** The server's values with anything unknown (a newer server, a hand-edited cache) read as the default. */
export function appearanceOf(
  raw: { theme?: unknown; accent?: unknown; density?: unknown } | null | undefined
): IAppearance {
  return {
    theme: isTheme(raw?.theme) ? raw.theme : DEFAULT_APPEARANCE.theme,
    accent: isAccent(raw?.accent) ? raw.accent : DEFAULT_APPEARANCE.accent,
    density: isDensity(raw?.density) ? raw.density : DEFAULT_APPEARANCE.density
  };
}

// ── Colour maths (sRGB hex only) ────────────────────────────────────────────────────────────────

function channels(hex: string): [number, number, number] {
  const value = hex.replace('#', '');
  const full = value.length === 3 ? [...value].map((c) => c + c).join('') : value;
  return [0, 2, 4].map((i) => parseInt(full.slice(i, i + 2), 16)) as [number, number, number];
}

const toHex = (parts: number[]): string =>
  `#${parts.map((part) => Math.round(part).toString(16).padStart(2, '0')).join('')}`;

/** `amount` of `color` over `base` (0 = base, 1 = color): the tints the dark themes fill with. */
export function mix(color: string, base: string, amount: number): string {
  const a = channels(color);
  const b = channels(base);
  return toHex(a.map((part, i) => part * amount + b[i] * (1 - amount)));
}

function luminance(hex: string): number {
  const [r, g, b] = channels(hex).map((part) => {
    const c = part / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** The WCAG contrast ratio of two colours, 1 to 21 (4.5 is the floor for body text). */
export function contrast(a: string, b: string): number {
  const [light, dark] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (light + 0.05) / (dark + 0.05);
}

// ── Scales ──────────────────────────────────────────────────────────────────────────────────────

export const STEPS = ['50', '100', '200', '300', '400', '500', '600', '700', '800', '900', '950'] as const;
type Step = (typeof STEPS)[number];
type Scale = Record<Step, string>;

/** The accents' hues and the status hues the dark themes re-tint (Tailwind's palette). */
const PALETTE: Record<string, Scale> = {
  cyan: {
    50: '#ecfeff',
    100: '#cffafe',
    200: '#a5f3fc',
    300: '#67e8f9',
    400: '#22d3ee',
    500: '#06b6d4',
    600: '#0891b2',
    700: '#0e7490',
    800: '#155e75',
    900: '#164e63',
    950: '#083344'
  },
  violet: {
    50: '#f5f3ff',
    100: '#ede9fe',
    200: '#ddd6fe',
    300: '#c4b5fd',
    400: '#a78bfa',
    500: '#8b5cf6',
    600: '#7c3aed',
    700: '#6d28d9',
    800: '#5b21b6',
    900: '#4c1d95',
    950: '#2e1065'
  },
  rose: {
    50: '#fff1f2',
    100: '#ffe4e6',
    200: '#fecdd3',
    300: '#fda4af',
    400: '#fb7185',
    500: '#f43f5e',
    600: '#e11d48',
    700: '#be123c',
    800: '#9f1239',
    900: '#881337',
    950: '#4c0519'
  },
  amber: {
    50: '#fffbeb',
    100: '#fef3c7',
    200: '#fde68a',
    300: '#fcd34d',
    400: '#fbbf24',
    500: '#f59e0b',
    600: '#d97706',
    700: '#b45309',
    800: '#92400e',
    900: '#78350f',
    950: '#451a03'
  },
  emerald: {
    50: '#ecfdf5',
    100: '#d1fae5',
    200: '#a7f3d0',
    300: '#6ee7b7',
    400: '#34d399',
    500: '#10b981',
    600: '#059669',
    700: '#047857',
    800: '#065f46',
    900: '#064e3b',
    950: '#022c22'
  },
  blue: {
    50: '#eff6ff',
    100: '#dbeafe',
    200: '#bfdbfe',
    300: '#93c5fd',
    400: '#60a5fa',
    500: '#3b82f6',
    600: '#2563eb',
    700: '#1d4ed8',
    800: '#1e40af',
    900: '#1e3a8a',
    950: '#172554'
  },
  orange: {
    50: '#fff7ed',
    100: '#ffedd5',
    200: '#fed7aa',
    300: '#fdba74',
    400: '#fb923c',
    500: '#f97316',
    600: '#ea580c',
    700: '#c2410c',
    800: '#9a3412',
    900: '#7c2d12',
    950: '#431407'
  },
  red: {
    50: '#fef2f2',
    100: '#fee2e2',
    200: '#fecaca',
    300: '#fca5a5',
    400: '#f87171',
    500: '#ef4444',
    600: '#dc2626',
    700: '#b91c1c',
    800: '#991b1b',
    900: '#7f1d1d',
    950: '#450a0a'
  },
  green: {
    50: '#f0fdf4',
    100: '#dcfce7',
    200: '#bbf7d0',
    300: '#86efac',
    400: '#4ade80',
    500: '#22c55e',
    600: '#16a34a',
    700: '#15803d',
    800: '#166534',
    900: '#14532d',
    950: '#052e16'
  }
};

/** The ink scale of index.css (the default accent on the default theme): 600 is the ink, 700 its hover. */
const INK: Scale = {
  50: '#f5f1ea',
  100: '#ede7dc',
  200: '#ddd5c6',
  300: '#a7a8ab',
  400: '#777a80',
  500: '#3c4252',
  600: '#0b1222',
  700: '#1c2640',
  800: '#0b1222',
  900: '#070c18',
  950: '#04070f'
};

/**
 * An accent on a light theme. Light hues (cyan, amber, emerald, orange) step one shade darker for the 600 to 900
 * steps, so white text on a primary button and a link on white both pass 4.5:1.
 */
function lightAccent(palette: Scale, darker: boolean): Scale {
  const shift = (step: Step, by: number): string =>
    palette[STEPS[Math.min(STEPS.indexOf(step) + by, STEPS.length - 1)]];
  const by = darker ? 1 : 0;
  return { ...palette, 600: shift('600', by), 700: shift('700', by), 800: shift('800', by), 900: shift('900', by) };
}

/**
 * A hue on a dark theme: the light steps (fills behind text) become faint tints of the hue over the card surface,
 * and the strong steps (text, buttons) become the hue's light shades, readable on the dark surface. White text on
 * a primary button turns into the surface colour, so the button keeps its contrast too.
 */
function darkScale(palette: Scale, surface: string): Scale {
  return {
    50: mix(palette[500], surface, 0.12),
    100: mix(palette[500], surface, 0.2),
    200: mix(palette[500], surface, 0.32),
    300: mix(palette[500], surface, 0.5),
    400: palette[500],
    500: palette[400],
    600: palette[400],
    700: palette[300],
    800: palette[200],
    900: palette[100],
    950: palette[50]
  };
}

const LIGHT_HUES = new Set(['cyan', 'amber', 'emerald', 'orange']);

// ── Themes ──────────────────────────────────────────────────────────────────────────────────────

interface ITheme {
  key: ThemeKey;
  label: string;
  dark: boolean;
  /** The grey scale, 50 (the page) to 950; 900 is the ink. */
  gray: Scale;
  /** Cards and fields (Tailwind's "white"). */
  surface: string;
  /** The theme's own accent, as applied (accent "default"). */
  accent: Scale;
  /**
   * With its own accent, a theme can set the highlight and the mark itself (the default theme's saffron, which is
   * not a step of its ink accent). Without these they come from the accent scale.
   */
  marks?: { highlight: string; highlightInk: string; mark: string };
  shadows: Record<string, string>;
}

/** index.css's values, kept here for the Appearance preview and the contrast test. */
const DEFAULT_THEME: ITheme = {
  key: 'default',
  label: 'Paper',
  dark: false,
  gray: {
    50: '#f7f4ee',
    100: '#efebe3',
    200: '#e5dfd4',
    300: '#d2cbbe',
    400: '#9a968f',
    500: '#5c6170',
    600: '#474c5b',
    700: '#33384a',
    800: '#1d2333',
    900: '#0b1222',
    950: '#060a14'
  },
  surface: '#ffffff',
  accent: INK,
  marks: { highlight: '#fad292', highlightInk: '#7a4a00', mark: '#f5a524' },
  shadows: {}
};

const darkShadows = (tint: string): Record<string, string> => ({
  xs: `0 1px 2px rgb(${tint} / 0.4)`,
  sm: `0 1px 2px rgb(${tint} / 0.4), 0 4px 12px rgb(${tint} / 0.3)`,
  DEFAULT: `0 1px 2px rgb(${tint} / 0.4), 0 4px 12px rgb(${tint} / 0.3)`,
  md: `0 1px 2px rgb(${tint} / 0.4), 0 10px 24px rgb(${tint} / 0.35)`,
  lg: `0 1px 2px rgb(${tint} / 0.4), 0 14px 34px rgb(${tint} / 0.4)`,
  xl: `0 2px 4px rgb(${tint} / 0.4), 0 30px 70px rgb(${tint} / 0.5)`
});

export const THEMES: Record<ThemeKey, ITheme> = {
  default: DEFAULT_THEME,
  // Near-black page, cool grey text, a light-blue line.
  midnight: {
    key: 'midnight',
    label: 'Night',
    dark: true,
    gray: {
      50: '#0b0f17',
      100: '#1a2231',
      200: '#263045',
      300: '#364159',
      400: '#6b7792',
      500: '#9aa5bd',
      600: '#b3bdd1',
      700: '#c8d0e0',
      800: '#dde3ee',
      900: '#eef2f8',
      950: '#f8fafc'
    },
    surface: '#131a26',
    accent: {
      50: '#16243a',
      100: '#1b2f4d',
      200: '#244069',
      300: '#35598f',
      400: '#4f86d6',
      500: '#6aa6f0',
      600: '#7ab8ff',
      700: '#a3cfff',
      800: '#c2dfff',
      900: '#dcecff',
      950: '#eef6ff'
    },
    shadows: darkShadows('0 0 0')
  },
  // Deep indigo page, lavender-grey text, a periwinkle line.
  social_vr: {
    key: 'social_vr',
    label: 'Indigo',
    dark: true,
    gray: {
      50: '#120f2e',
      100: '#241f52',
      200: '#312b66',
      300: '#433c80',
      400: '#7770a8',
      500: '#aaa4d2',
      600: '#bfbae0',
      700: '#d2cfea',
      800: '#e3e1f4',
      900: '#f2f1fb',
      950: '#faf9ff'
    },
    surface: '#1b1740',
    accent: {
      50: '#232056',
      100: '#2a2867',
      200: '#353589',
      300: '#4a50b8',
      400: '#6a78e8',
      500: '#7f90f8',
      600: '#8fa8ff',
      700: '#b3c4ff',
      800: '#cdd8ff',
      900: '#e2e8ff',
      950: '#f1f4ff'
    },
    shadows: darkShadows('5 3 20')
  },
  // Warm cream page, earthy text, an ochre line.
  cerrado: {
    key: 'cerrado',
    label: 'Sand',
    dark: false,
    gray: {
      50: '#f7f3ea',
      100: '#efe8da',
      200: '#e4dac6',
      300: '#cfc2a8',
      400: '#a39477',
      500: '#6e6150',
      600: '#5c5043',
      700: '#463c31',
      800: '#2f281f',
      900: '#1f1a13',
      950: '#14100b'
    },
    surface: '#fffdf8',
    accent: {
      50: '#fbf4e6',
      100: '#f6e7c8',
      200: '#edd09a',
      300: '#e0b25f',
      400: '#cf9334',
      500: '#b8781d',
      600: '#9a5f12',
      700: '#7d4b0f',
      800: '#5e3a10',
      900: '#47300f',
      950: '#2b1c08'
    },
    shadows: {
      xs: '0 1px 2px rgb(60 40 10 / 0.07)',
      sm: '0 1px 2px rgb(60 40 10 / 0.08), 0 4px 12px rgb(60 40 10 / 0.07)',
      DEFAULT: '0 1px 2px rgb(60 40 10 / 0.08), 0 4px 12px rgb(60 40 10 / 0.07)',
      md: '0 1px 2px rgb(60 40 10 / 0.08), 0 10px 24px rgb(60 40 10 / 0.09)',
      lg: '0 1px 2px rgb(60 40 10 / 0.08), 0 14px 34px rgb(60 40 10 / 0.11)',
      xl: '0 2px 4px rgb(60 40 10 / 0.08), 0 30px 70px rgb(60 40 10 / 0.18)'
    }
  }
};

export const THEME_OPTIONS = THEME_KEYS.map((key) => THEMES[key]);

/** The swatches (3.20): the plan's hexes; the applied shades come from the hue's scale. */
export const ACCENT_OPTIONS: { key: AccentKey; label: string; swatch: string }[] = [
  { key: 'default', label: "Theme's own accent", swatch: INK[600] },
  { key: 'cyan', label: 'Cyan', swatch: '#22d3ee' },
  { key: 'violet', label: 'Violet', swatch: '#8b5cf6' },
  { key: 'rose', label: 'Rose', swatch: '#f43f5e' },
  { key: 'amber', label: 'Amber', swatch: '#f59e0b' },
  { key: 'emerald', label: 'Emerald', swatch: '#10b981' },
  { key: 'blue', label: 'Blue', swatch: '#3b82f6' },
  { key: 'orange', label: 'Orange', swatch: '#f97316' }
];

export const DENSITY_OPTIONS: { key: DensityKey; label: string }[] = [
  { key: 'compact', label: 'Compact' },
  { key: 'balanced', label: 'Balanced' },
  { key: 'spacious', label: 'Spacious' }
];

/** Tailwind's --spacing step: compact 0.85, balanced 1 (index.css's 0.25rem), spacious 1.15 times (4.15). */
export const SPACING: Record<DensityKey, string> = { compact: '0.2125rem', balanced: '0.25rem', spacious: '0.2875rem' };

/** The status hues a dark theme re-tints, and the stock Tailwind steps the app uses of each. */
const DARK_STATUS = ['red', 'green', 'amber', 'emerald', 'violet'] as const;

/** The accent scale as applied: the theme's own, or the picked hue fitted to the theme. */
export function accentScale(look: Pick<IAppearance, 'theme' | 'accent'>): Scale {
  const theme = THEMES[look.theme];
  if (look.accent === 'default') return theme.accent;
  const palette = PALETTE[look.accent];
  return theme.dark ? darkScale(palette, theme.surface) : lightAccent(palette, LIGHT_HUES.has(look.accent));
}

// ── Tokens ──────────────────────────────────────────────────────────────────────────────────────

/**
 * The CSS variables a look sets. `complete` also lists the default values (the Appearance preview sets them on its
 * own box, so a preview of the default look inside a dark app still shows the default); otherwise only what
 * differs from index.css is listed, and the default look sets nothing at all.
 */
export function appearanceTokens(look: IAppearance, complete = false): Record<string, string> {
  const theme = THEMES[look.theme];
  const tokens: Record<string, string> = {};
  const set = (name: string, value: string): void => {
    tokens[`--${name}`] = value;
  };

  if (complete || look.theme !== 'default') {
    STEPS.forEach((step) => set(`color-gray-${step}`, theme.gray[step]));
    set('color-white', theme.surface);
    // The two "slate" uses follow the theme's grey.
    set('color-slate-50', theme.gray[50]);
    set('color-slate-100', theme.gray[100]);
    Object.entries(theme.shadows).forEach(([size, value]) =>
      set(size === 'DEFAULT' ? 'shadow' : `shadow-${size}`, value)
    );
  }
  if (complete || look.theme !== 'default' || look.accent !== 'default') {
    const accent = accentScale(look);
    STEPS.forEach((step) => set(`color-blue-${step}`, accent[step]));
    // The navy chrome names follow the accent's deep steps, so a picked hue reaches them too.
    set('color-navy', accent[800]);
    set('color-navy-deep', accent[900]);
    // The highlight (the current nav item, a selected card, avatars, the text selection) is a soft tint of the
    // accent with the accent's deep step as its text. A dark theme's accent scale runs the other way (200 is dark,
    // 800 light), so the same two steps give a dark tint with light text there. The mark (link underlines, the glow
    // of a focused field) is the accent's middle step. A theme's own accent can bring its own (the default's saffron).
    const own = look.accent === 'default' ? theme.marks : undefined;
    set('color-highlight', own?.highlight ?? accent[200]);
    set('color-highlight-ink', own?.highlightInk ?? accent[800]);
    set('color-mark', own?.mark ?? accent[400]);
  }
  if (theme.dark) {
    DARK_STATUS.forEach((hue) => {
      const scale = darkScale(PALETTE[hue], theme.surface);
      STEPS.forEach((step) => set(`color-${hue}-${step}`, scale[step]));
    });
  } else if (complete) {
    set('color-red-600', '#e02424'); // index.css's error red, for the preview's sample message
  }
  if (complete || look.density !== 'balanced') set('spacing', SPACING[look.density]);
  return tokens;
}

/** Whether the browser should draw its own controls (scrollbars, date pickers) dark. */
export const isDarkTheme = (theme: ThemeKey): boolean => THEMES[theme].dark;

// ── Applying to the page ────────────────────────────────────────────────────────────────────────

const ATTRIBUTES = { theme: 'data-dv-theme', accent: 'data-dv-accent', density: 'data-dv-density' } as const;
const applied = new WeakMap<HTMLElement, string[]>();

/** Clear what an earlier call set on this element. */
export function clearAppearance(root: HTMLElement): void {
  (applied.get(root) ?? []).forEach((name) => root.style.removeProperty(name));
  applied.delete(root);
  Object.values(ATTRIBUTES).forEach((name) => root.removeAttribute(name));
  root.style.removeProperty('color-scheme');
}

/**
 * Paint a look on an element (the app paints <html>, so dialogs and menus portalled to <body> follow). Inline
 * custom properties beat index.css's :root ones; the data attributes say which look is on (tests, styles).
 */
export function applyAppearance(root: HTMLElement, look: IAppearance): void {
  clearAppearance(root);
  const tokens = appearanceTokens(look);
  Object.entries(tokens).forEach(([name, value]) => root.style.setProperty(name, value));
  applied.set(root, Object.keys(tokens));
  root.setAttribute(ATTRIBUTES.theme, look.theme);
  root.setAttribute(ATTRIBUTES.accent, look.accent);
  root.setAttribute(ATTRIBUTES.density, look.density);
  if (isDarkTheme(look.theme)) root.style.setProperty('color-scheme', 'dark');
}

// ── The last look, per workspace (paints the shell before the server answers) ───────────────────

export const appearanceCacheKey = (slug: string): string => `appearance:${slug}`;

export function readCachedAppearance(text: string | null): IAppearance | null {
  if (!text) return null;
  try {
    return appearanceOf(JSON.parse(text) as Record<string, unknown>);
  } catch {
    return null;
  }
}

// ── The logo (3.20) ─────────────────────────────────────────────────────────────────────────────

export const LOGO_MAX = 500;
export const LOGO_PROBLEM = 'Use an https:// address of an image.';
const IMAGE_SUFFIXES = ['.svg', '.png', '.jpg', '.jpeg', '.gif', '.webp', '.avif', '.ico'];

/** The server's rule (PUT /workspace/appearance/logo): empty, or an https:// address of an image file. */
export function logoProblem(value: string): string | undefined {
  const text = value.trim();
  if (!text) return undefined;
  if (text.length > LOGO_MAX) return `Use ${LOGO_MAX} characters at most.`;
  let url: URL;
  try {
    url = new URL(text);
  } catch {
    return LOGO_PROBLEM;
  }
  const path = url.pathname.toLowerCase();
  if (url.protocol !== 'https:' || !url.hostname || /\s/.test(text) || !IMAGE_SUFFIXES.some((s) => path.endsWith(s)))
    return LOGO_PROBLEM;
  return undefined;
}

export const FOOTER_MAX = 200;
