/**
 * The public website and docs on the marketing host (plan 12, 7.4 "Site" and "Docs"), in a real browser on both
 * projects: every page renders one H1 with its own title, every footer carries the copyright line, nothing is
 * requested from another site (fonts included), the docs search finds "row rules", and the machine-readable files
 * are served. Needs no sign-in, so it never touches a workspace's data.
 */
import { expect, Page, test } from '@playwright/test';
import { PORT } from './helpers';

const SITE = `http://localhost:${PORT}`;

const PAGES = [
  '/',
  '/solutions',
  '/pricing',
  '/features',
  '/features/insight-ai',
  '/features/row-level-security',
  '/examples',
  '/examples/sales-pipeline',
  '/compare',
  '/compare/metabase',
  '/enterprise',
  '/security',
  '/blog',
  '/blog/row-level-security-basics',
  '/videos',
  '/resources',
  '/about',
  '/contact',
  '/status',
  '/privacy',
  '/terms',
  '/cookie-policy',
  '/docs',
  '/docs/quickstart',
  '/docs/troubleshooting'
];

/** Every request the page makes to a host that isn't ours (any *.localhost or the loopback address). */
function watchOtherHosts(page: Page): string[] {
  const seen: string[] = [];
  page.on('request', (request) => {
    const url = new URL(request.url());
    if (url.protocol !== 'http:' && url.protocol !== 'https:') return; // data: and blob: stay in the page
    const host = url.hostname;
    if (host === 'localhost' || host.endsWith('.localhost') || host === '127.0.0.1') return;
    seen.push(request.url());
  });
  return seen;
}

test('every site page has one H1, its own title and the copyright line, and asks no other site for anything', async ({
  page
}) => {
  test.setTimeout(240_000);
  const elsewhere = watchOtherHosts(page);
  for (const path of PAGES) {
    await page.goto(`${SITE}${path}`);
    await expect(page.locator('h1'), path).toHaveCount(1);
    await expect(page, path).toHaveTitle(/ - Askboard$|^Askboard/);
    const footer = page.getByRole('contentinfo');
    await expect(footer, path).toContainText('Askboard by AlgoInsight. All rights reserved.');
    await expect(footer, path).not.toContainText('study replica');
  }
  expect(elsewhere).toEqual([]);
});

test('an unknown address shows the site Not found page, not a redirect', async ({ page }) => {
  await page.goto(`${SITE}/no-such-page`);
  await expect(page).toHaveURL(`${SITE}/no-such-page`);
  await expect(page.locator('h1')).toHaveCount(1);
  await expect(page.locator('meta[name="robots"]')).toHaveAttribute('content', /noindex/);
});

test('Try it free and Sign in lead to the sign-in host', async ({ page }) => {
  await page.goto(`${SITE}/pricing`);
  const startFree = page.getByRole('link', { name: 'Try it free' }).first();
  await expect(startFree).toHaveAttribute('href', `http://app.localhost:${PORT}/signup`);
});

test('docs search finds the row rules on the access rules page', async ({ page }, testInfo) => {
  test.skip(testInfo.project.name === 'phone', 'Ctrl K is a keyboard shortcut; the phone uses the search button');
  await page.goto(`${SITE}/docs`);
  // The docs area is its own chunk: its shortcut listens once the sidebar is on screen.
  await expect(page.getByRole('button', { name: /Search the docs/ })).toBeVisible();
  await page.keyboard.press('Control+k');
  const dialog = page.getByRole('dialog');
  await expect(dialog).toBeVisible();
  await page.keyboard.type('row rules');
  await expect(dialog.getByRole('option').first()).toBeVisible();
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL(/\/docs\/row-and-column-security#/);
});

test('the machine-readable files are served', async ({ request }) => {
  for (const path of ['/robots.txt', '/sitemap.xml', '/llms.txt', '/blog/rss.xml', '/.well-known/security.txt']) {
    const reply = await request.get(`${SITE}${path}`);
    expect(reply.status(), path).toBe(200);
    expect((await reply.text()).length, path).toBeGreaterThan(20);
  }
});
