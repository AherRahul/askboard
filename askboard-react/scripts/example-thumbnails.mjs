/**
 * Renders the preview image of each live example (plan 12, 3.17 and 7.3 step 6): the top of the real public
 * dashboard, as a visitor sees it, saved as public/site/examples/<slug>.jpg for the example cards
 * (src/site/components/example-card.tsx).
 *
 * Usage: `npm run site:thumbnails`, with the app running (Vite on :5173 and the API, so the examples' public
 * dashboards load). Options: `--base <url>` for another address (default http://localhost:5173), `--only <slug>`
 * for one example. Run it again whenever an example dashboard changes; the images are committed.
 *
 * The list of examples (slug and public link token) comes from src/site/content/examples, loaded through a Vite
 * server in middleware mode like scripts/site-files.mjs, so this script never keeps its own copy of it. The
 * browser is Playwright's Chromium (PW_CHROMIUM_PATH picks a local build, as the e2e config does).
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { createServer } from 'vite';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const outDir = path.join(root, 'public', 'site', 'examples');

/**
 * The window the dashboard is drawn in, and the scale the image is saved at (1440 x 900 -> 960 x 600). A desktop
 * width, so the number tiles have room for their figures; 960 px wide stays sharp on the cards on 2x screens.
 */
const VIEWPORT = { width: 1440, height: 900 };
const SCALE = 2 / 3;
/** At least this many charts drawn (canvas or svg wider than 100 px) before the picture is taken. */
const MIN_CHARTS = 3;
/** Charts animate in: wait this long after the page goes quiet before taking the picture. */
const SETTLE_MS = 2500;

function option(name, fallback) {
  const argv = process.argv.slice(2);
  const at = argv.findIndex((arg) => arg === `--${name}` || arg.startsWith(`--${name}=`));
  if (at < 0) return fallback;
  return argv[at].includes('=') ? argv[at].split('=')[1] : (argv[at + 1] ?? fallback);
}

async function loadExamples() {
  const server = await createServer({
    root,
    configFile: false,
    logLevel: 'error',
    appType: 'custom',
    optimizeDeps: { noDiscovery: true, include: [] },
    server: { middlewareMode: true, hmr: false, ws: false, watch: null }
  });
  try {
    const { EXAMPLES } = await server.ssrLoadModule('/src/site/content/examples/index.ts');
    return EXAMPLES.map(({ slug, token, name }) => ({ slug, token, name }));
  } finally {
    await server.close();
  }
}

const base = option('base', 'http://localhost:5173').replace(/\/$/, '');
const only = option('only', null);
const examples = (await loadExamples()).filter((example) => !only || example.slug === only);
if (examples.length === 0) {
  console.error(only ? `No published example "${only}".` : 'No published examples.');
  process.exit(1);
}

fs.mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch({ executablePath: process.env.PW_CHROMIUM_PATH || undefined });
let failed = 0;
try {
  const context = await browser.newContext({ viewport: VIEWPORT, deviceScaleFactor: SCALE, reducedMotion: 'reduce' });
  const page = await context.newPage();
  for (const example of examples) {
    const url = `${base}/embed/dashboards/${example.token}`;
    try {
      const response = await page.goto(url, { waitUntil: 'networkidle', timeout: 60_000 });
      if (!response || !response.ok()) throw new Error(`HTTP ${response ? response.status() : 'no response'}`);
      // the embed page has no title: wait for the charts themselves (none at all means the seed hasn't run)
      await page.waitForFunction(
        (min) =>
          [...document.querySelectorAll('canvas, svg')].filter((el) => el.getBoundingClientRect().width > 100).length >=
          min,
        MIN_CHARTS,
        { timeout: 30_000 }
      );
      await page.waitForTimeout(SETTLE_MS);
      const file = path.join(outDir, `${example.slug}.jpg`);
      await page.screenshot({ path: file, type: 'jpeg', quality: 82 });
      console.log(`${example.slug}: ${path.relative(root, file)} (${Math.round(fs.statSync(file).size / 1024)} KB)`);
    } catch (error) {
      failed += 1;
      console.error(`${example.slug}: failed at ${url}: ${error.message}`);
    }
  }
} finally {
  await browser.close();
}
process.exit(failed ? 1 : 0);
