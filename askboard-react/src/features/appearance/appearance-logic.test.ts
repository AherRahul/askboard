import { describe, expect, it } from 'vitest';
import {
  ACCENT_KEYS,
  appearanceOf,
  appearanceTokens,
  applyAppearance,
  clearAppearance,
  contrast,
  DEFAULT_APPEARANCE,
  IAppearance,
  logoProblem,
  mix,
  readCachedAppearance,
  THEME_KEYS
} from './appearance-logic';

describe('reading a look', () => {
  it('keeps known values and reads anything else as the default', () => {
    expect(appearanceOf({ theme: 'midnight', accent: 'rose', density: 'compact' })).toEqual({
      theme: 'midnight',
      accent: 'rose',
      density: 'compact'
    });
    expect(appearanceOf({ theme: 'neon', accent: 7, density: null })).toEqual(DEFAULT_APPEARANCE);
    expect(appearanceOf(undefined)).toEqual(DEFAULT_APPEARANCE);
  });

  it('reads the cached look, and nothing from a broken cache', () => {
    expect(readCachedAppearance('{"theme":"cerrado","accent":"amber","density":"spacious"}')).toEqual({
      theme: 'cerrado',
      accent: 'amber',
      density: 'spacious'
    });
    expect(readCachedAppearance('{not json')).toBeNull();
    expect(readCachedAppearance(null)).toBeNull();
  });
});

describe('tokens', () => {
  it('sets nothing for the default look, so index.css stays exactly as it is', () => {
    expect(appearanceTokens(DEFAULT_APPEARANCE)).toEqual({});
  });

  it('sets only the accent scale for a picked accent on the default theme', () => {
    const tokens = appearanceTokens({ ...DEFAULT_APPEARANCE, accent: 'violet' });
    expect(tokens['--color-blue-600']).toBe('#7c3aed');
    expect(tokens['--color-gray-50']).toBeUndefined();
    expect(tokens['--spacing']).toBeUndefined();
  });

  it('steps light hues one shade darker so white button text stays readable', () => {
    expect(appearanceTokens({ ...DEFAULT_APPEARANCE, accent: 'cyan' })['--color-blue-600']).toBe('#0e7490');
    expect(appearanceTokens({ ...DEFAULT_APPEARANCE, accent: 'amber' })['--color-blue-600']).toBe('#b45309');
  });

  it('scales spacing for the densities', () => {
    expect(appearanceTokens({ ...DEFAULT_APPEARANCE, density: 'compact' })).toEqual({ '--spacing': '0.2125rem' });
    expect(appearanceTokens({ ...DEFAULT_APPEARANCE, density: 'spacious' })).toEqual({ '--spacing': '0.2875rem' });
  });

  it('gives a dark theme its surface, ink and readable status colours', () => {
    const tokens = appearanceTokens({ ...DEFAULT_APPEARANCE, theme: 'midnight' });
    expect(tokens['--color-white']).toBe('#131a26');
    expect(tokens['--color-gray-900']).toBe('#eef2f8');
    expect(tokens['--color-red-600']).toBe('#f87171');
    expect(tokens['--color-blue-600']).toBe('#7ab8ff');
  });

  it('lists every value the preview needs when asked for the complete set', () => {
    const tokens = appearanceTokens(DEFAULT_APPEARANCE, true);
    expect(tokens['--color-blue-600']).toBe('#0b1222');
    expect(tokens['--color-white']).toBe('#ffffff');
    expect(tokens['--spacing']).toBe('0.25rem');
    // The default theme's own saffron highlight and mark, not steps of its ink accent
    expect(tokens['--color-highlight']).toBe('#fad292');
    expect(tokens['--color-mark']).toBe('#f5a524');
  });

  it('takes the highlight and the mark from a picked accent', () => {
    const tokens = appearanceTokens({ ...DEFAULT_APPEARANCE, accent: 'violet' });
    expect(tokens['--color-highlight']).toBe('#ddd6fe');
    expect(tokens['--color-mark']).toBe('#a78bfa');
  });
});

describe('contrast on every theme and accent', () => {
  const looks: IAppearance[] = THEME_KEYS.flatMap((theme) =>
    ACCENT_KEYS.map((accent) => ({ theme, accent, density: 'balanced' as const }))
  );

  it.each(looks)('passes 4.5:1 for the pairs the app draws text with: $theme / $accent', (look) => {
    const t = appearanceTokens(look, true);
    const color = (name: string): string => t[`--color-${name}`];
    const surface = color('white');
    const pairs: [string, string, string][] = [
      ['ink on a card', color('gray-900'), surface],
      ['ink on the page', color('gray-900'), color('gray-50')],
      ['muted text on a card', color('gray-500'), surface],
      ['muted text on the page', color('gray-500'), color('gray-50')],
      ['a primary button', surface, color('blue-600')],
      ['a link on a card', color('blue-600'), surface],
      ['the active tab text', color('blue-700'), surface],
      ['a toast', surface, color('gray-900')],
      // The app lays the highlight on at 20-60 %, which only lightens it (or, in a dark theme, darkens it) towards
      // the surface, so the full-strength tint is the hardest case.
      ['text on the highlight', color('highlight-ink'), color('highlight')],
      ['the current nav item', color('blue-800'), color('highlight')]
    ];
    pairs.forEach(([what, text, background]) => {
      expect(contrast(text, background), `${what}: ${text} on ${background}`).toBeGreaterThanOrEqual(4.5);
    });
  });

  it.each(THEME_KEYS.filter((theme) => theme === 'midnight' || theme === 'social_vr'))(
    'keeps error text and error notes readable on %s',
    (theme) => {
      const t = appearanceTokens({ ...DEFAULT_APPEARANCE, theme }, true);
      expect(contrast(t['--color-red-600'], t['--color-white'])).toBeGreaterThanOrEqual(4.5);
      expect(contrast(t['--color-red-700'], t['--color-red-50'])).toBeGreaterThanOrEqual(4.5);
      expect(contrast(t['--color-white'], t['--color-red-600'])).toBeGreaterThanOrEqual(4.5);
    }
  );

  it('measures contrast like WCAG', () => {
    expect(contrast('#000000', '#ffffff')).toBeCloseTo(21, 5);
    expect(contrast('#ffffff', '#ffffff')).toBeCloseTo(1, 5);
    expect(mix('#ffffff', '#000000', 0.5)).toBe('#808080');
  });
});

describe('painting the page', () => {
  it('sets the tokens and attributes, and clears them again', () => {
    const root = document.createElement('div');
    applyAppearance(root, { theme: 'midnight', accent: 'rose', density: 'compact' });
    expect(root.getAttribute('data-dv-theme')).toBe('midnight');
    expect(root.style.getPropertyValue('--color-white')).toBe('#131a26');
    expect(root.style.getPropertyValue('--spacing')).toBe('0.2125rem');
    expect(root.style.getPropertyValue('color-scheme')).toBe('dark');

    // A lighter look drops what the dark one set.
    applyAppearance(root, { theme: 'default', accent: 'default', density: 'balanced' });
    expect(root.style.getPropertyValue('--color-white')).toBe('');
    expect(root.style.getPropertyValue('color-scheme')).toBe('');
    expect(root.getAttribute('data-dv-theme')).toBe('default');

    clearAppearance(root);
    expect(root.hasAttribute('data-dv-theme')).toBe(false);
  });
});

describe('the logo address', () => {
  it('takes an empty value or an https address of an image', () => {
    expect(logoProblem('')).toBeUndefined();
    expect(logoProblem('https://cdn.example/brand/logo.SVG?v=2')).toBeUndefined();
    expect(logoProblem('http://cdn.example/logo.png')).toBe('Use an https:// address of an image.');
    expect(logoProblem('https://cdn.example/logo')).toBe('Use an https:// address of an image.');
    expect(logoProblem('not a url')).toBe('Use an https:// address of an image.');
    expect(logoProblem(`https://a.example/${'x'.repeat(500)}.png`)).toBe('Use 500 characters at most.');
  });
});
