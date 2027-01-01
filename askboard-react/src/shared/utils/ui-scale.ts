/**
 * The app is drawn at 90 % of the browser's default size: index.css sets the root font size to 90 %, and
 * every rem-based size (Tailwind's text, spacing, widths and radii) follows it, like a 90 % browser zoom.
 *
 * A few sizes are set in JavaScript pixels instead (Monaco's font and line height, a virtual grid's row
 * height, chart label sizes). They go through scaled() so they shrink with the rest of the page.
 */

const DEFAULT_ROOT_PX = 16;
let cached: number | null = null;

/** The root font size over the browser default: 0.9 in the app, 1 where no stylesheet is loaded (unit tests). */
export function uiScale(): number {
  if (cached !== null) return cached;
  if (typeof window === 'undefined' || typeof document === 'undefined') return 1;
  const rootPx = parseFloat(window.getComputedStyle(document.documentElement).fontSize);
  if (!Number.isFinite(rootPx) || rootPx <= 0) return 1;
  const scale = rootPx / DEFAULT_ROOT_PX;
  // Kept only once the page has loaded, so a read before the stylesheet arrived is never remembered.
  if (document.readyState === 'complete') cached = scale;
  return scale;
}

/** A size given in pixels at the browser's default scale, in pixels at the app's scale (rounded). */
export function scaled(px: number): number {
  return Math.round(px * uiScale());
}
