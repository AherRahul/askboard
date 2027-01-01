/**
 * Dashboards (plan 05, 7 Tests, Playwright).
 *
 * Runs as the Kestrel Labs admin. One CSV connection, one SQL dataset and two charts (a Bar and a Pie)
 * are made for the file; the dashboard, the dataset (with its charts) and the connection are deleted at
 * the end. Names carry the run's stamp.
 *
 * 1. Build: "New dashboard", a chart and a Header block, a resize, a tab, Save; reload shows the same.
 * 2. The chart editor's "Add to dashboard" opens the dashboard with the chart placed, unsaved.
 * 3. A multi-select and a date range filter, added in the editor, narrow the tiles in view mode.
 * 4. Someone else saves first: Save shows the conflict dialog; "Overwrite with mine" saves.
 * 5. Unsaved edits survive closing the tab: reopening offers Restore.
 * 6. The list: search, the DRAFT / PUBLISHED badge, delete.
 * 7. The public "Online store" example: no sign-in, cross-filter from the pie, Clear all; on a phone,
 *    one column and the Filters sheet.
 *
 * The plan's "two browser contexts" conflict test makes the competing save through the API instead: the
 * app allows one signed-in device per account, so a second context would sign the first one out.
 */
import { Browser, Locator, Page } from '@playwright/test';
import { expect, KESTREL, PORT, signIn, test, workspaceUrl } from './helpers';
import { clearLimits } from './limits';

const REGIONS = ['North America', 'Europe', 'Asia Pacific', 'Latin America', 'Middle East', 'Africa'];
const CATEGORIES = ['Laptops', 'Phones', 'Tablets', 'Monitors'];

/** 6 days × 6 regions × 4 categories; revenue = 1000 + region × 97.5 + category × 13.25 + day. */
function demoCsv(): string {
  const lines = ['id,sold_on,region,category,revenue'];
  let id = 0;
  for (let day = 0; day < 6; day++) {
    const soldOn = new Date(Date.UTC(2026, 0, 1 + day)).toISOString().slice(0, 10);
    REGIONS.forEach((region, r) =>
      CATEGORIES.forEach((category, c) => {
        id += 1;
        lines.push(`${id},${soldOn},${region},${category},${1000 + r * 97.5 + c * 13.25 + day}`);
      })
    );
  }
  return `${lines.join('\n')}\n`;
}

const STAMP = Date.now();
const CONNECTION = `dashboard source ${STAMP}`;
const TABLE = `dashboard_source_${STAMP}`;
const DATASET = `Dashboard sales ${STAMP}`;
const BAR = `Revenue by region ${STAMP}`;
const PIE = `Revenue by category ${STAMP}`;
const DASHBOARD = `Sales board ${STAMP}`;
const SQL = `SELECT sold_on, region, category, revenue FROM ${TABLE}`;
const PUBLIC_EXAMPLE = `http://localhost:${PORT}/s/ex-online-store-r3n6t5`;

const toast = (page: Page, text: string | RegExp) => page.getByRole('status').filter({ hasText: text });
const tile = (page: Page, title: string): Locator =>
  page.locator('[data-tile]').filter({ has: page.getByRole('heading', { name: title, exact: true }) });
/** The side panel's Add tab (the editor opens on Dashboard when there are tiles). */
const openAdd = (page: Page) => page.locator('[role=tablist]').getByRole('tab', { name: 'Add' }).click();
const status = (page: Page, text: string) => page.locator('header [aria-live=polite]').filter({ hasText: text });

async function signedInPage(browser: Browser): Promise<Page> {
  clearLimits(['rl:login:*']);
  const page = await browser.newPage();
  await signIn(page, KESTREL.slug, KESTREL.admin);
  return page;
}

/** Calls the API from the page: Node can't resolve *.localhost, the browser can, and it holds the cookies. */
async function apiCall<T>(page: Page, method: string, path: string, body?: unknown): Promise<T> {
  return page.evaluate(
    async ({ method, path, body }) => {
      const refreshed = (await (await fetch('/api/v2/auth/refresh', { method: 'POST' })).json()) as {
        data?: { csrf_token?: string };
      };
      const response = await fetch(path, {
        method,
        headers: { 'X-CSRF-Token': refreshed.data?.csrf_token ?? '', 'Content-Type': 'application/json' },
        body: body === undefined ? undefined : JSON.stringify(body)
      });
      return (await response.json()) as T;
    },
    { method, path, body }
  );
}

interface IDocument {
  data: {
    dashboard: { id: number; version: number; slug: string };
    tabs: { key: string; name: string }[];
    layout_items: { kind: string; chart_id: number | null; tab: string | null; w: number; h: number }[];
    filters: { key: string; kind: string }[];
  };
}

const documentOf = (page: Page, slug: string) =>
  apiCall<IDocument>(page, 'GET', `/api/v2/dashboards/by-slug/${slug}/document`);

async function cleanUp(page: Page): Promise<void> {
  const boards = await apiCall<{ data?: { id: number }[] }>(page, 'GET', `/api/v2/dashboards?q=${STAMP}&page_size=50`);
  for (const item of boards.data ?? []) await apiCall(page, 'DELETE', `/api/v2/dashboards/${item.id}`);
  // A run that stops before the rename leaves the new board as "Untitled board", which the stamp
  // misses; the slug the build test noted still finds it.
  if (slug) {
    const left = await documentOf(page, slug);
    const id = left.data?.dashboard?.id;
    if (id) await apiCall(page, 'DELETE', `/api/v2/dashboards/${id}`);
  }
  const datasets = await apiCall<{ data?: { id: number }[] }>(page, 'GET', `/api/v2/datasets?q=${STAMP}&page_size=100`);
  for (const item of datasets.data ?? []) await apiCall(page, 'DELETE', `/api/v2/datasets/${item.id}?cascade=true`);
  const connections = await apiCall<{ data?: { id: number; name: string }[] }>(
    page,
    'GET',
    '/api/v2/connections?page_size=100'
  );
  for (const item of (connections.data ?? []).filter((connection) => connection.name === CONNECTION)) {
    await apiCall(page, 'DELETE', `/api/v2/connections/${item.id}`);
  }
}

let datasetId = 0;
let pieId = 0;
let slug = '';

test.describe.serial('Dashboards on a small sales file', () => {
  test.beforeAll(async ({ browser }, testInfo) => {
    test.skip(testInfo.project.name === 'phone', 'the editor runs on the desktop window');
    const page = await signedInPage(browser);
    await page.goto(workspaceUrl(KESTREL.slug, '/app/databases'));
    await page.getByRole('button', { name: 'Add source' }).first().click();
    const dialog = page.getByRole('dialog');
    await dialog.getByLabel('Search sources').fill('csv');
    await dialog.getByRole('button', { name: 'CSV file' }).click();
    await dialog
      .locator('input[type=file]')
      .setInputFiles({ name: 'dashboard_sales.csv', mimeType: 'text/csv', buffer: Buffer.from(demoCsv()) });
    await dialog.getByLabel('Name', { exact: true }).fill(CONNECTION);
    await dialog.getByRole('button', { name: 'Connect', exact: true }).click();
    await expect(toast(page, 'Source connected')).toBeVisible();

    const connections = await apiCall<{ data: { id: number; name: string }[] }>(
      page,
      'GET',
      '/api/v2/connections?page_size=100'
    );
    const connectionId = connections.data.find((item) => item.name === CONNECTION)?.id;
    const dataset = await apiCall<{ data?: { id: number }; error?: unknown }>(page, 'POST', '/api/v2/datasets', {
      name: DATASET,
      connection_id: connectionId,
      source_type: 'sql',
      schema_name: null,
      table_name: null,
      sql_text: SQL,
      query_mode: 'direct_query',
      cache_timeout: 0
    });
    expect(dataset.data?.id, JSON.stringify(dataset.error)).toBeTruthy();
    datasetId = dataset.data?.id ?? 0;

    const revenue = { y: ['revenue'], metricAggregations: { revenue: 'sum' } };
    for (const [name, type, x] of [
      [BAR, 'bar', 'region'],
      [PIE, 'pie', 'category']
    ] as const) {
      const chart = await apiCall<{ data?: { id: number }; error?: unknown }>(page, 'POST', '/api/v2/charts', {
        name,
        chart_type: type,
        dataset_id: datasetId,
        config: { x, ...revenue },
        cache_timeout: -1
      });
      expect(chart.data?.id, JSON.stringify(chart.error)).toBeTruthy();
      if (type === 'pie') pieId = chart.data?.id ?? 0;
    }
    await page.close();
  });

  test.afterAll(async ({ browser }, testInfo) => {
    if (testInfo.project.name === 'phone') return;
    const page = await signedInPage(browser);
    await cleanUp(page);
    await page.close();
  });

  test('build: a chart, a Header, a resize and a tab; Save; reload shows the same', async ({ page }) => {
    await signIn(page, KESTREL.slug, KESTREL.admin);
    await page.goto(workspaceUrl(KESTREL.slug, '/app/dashboards'));
    await expect(page.getByRole('heading', { name: 'Boards', level: 1 })).toBeVisible();
    await expect(page.getByText('Find, open and organise your boards.')).toBeVisible();

    await page.getByRole('button', { name: 'New board' }).first().click();
    await expect(page).toHaveURL(/\/app\/dashboards\/[^/]+\/edit$/);
    slug = /\/app\/dashboards\/([^/]+)\/edit/.exec(page.url())?.[1] ?? '';
    await expect(page.getByText('Nothing here yet')).toBeVisible();
    await expect(page.getByLabel('Board name')).toHaveValue(/^Untitled board/);
    await expect(status(page, 'All changes saved')).toBeVisible();

    await page.getByLabel('Board name').fill(DASHBOARD);
    await expect(status(page, 'Unsaved changes')).toBeVisible();

    // A chart from the Add panel: 6 × 6 at the first free spot.
    await page.getByLabel('Search charts').fill(String(STAMP));
    await page.getByRole('button', { name: new RegExp(BAR) }).click();
    await expect(tile(page, BAR)).toBeVisible();
    await expect(
      tile(page, BAR).getByRole('img', { name: 'Bar chart' }).getByText('Europe', { exact: true })
    ).toBeVisible();

    // A Header block opens the Selected panel.
    await page.getByRole('button', { name: 'Header', exact: true }).click();
    await expect(tile(page, 'Header')).toBeVisible();

    // Select the chart and widen it to 8 columns.
    await tile(page, BAR).getByRole('heading', { name: BAR }).click();
    await expect(page.getByText('Grid position and size')).toBeVisible();
    await page.getByLabel('Width').fill('8');
    await page.getByLabel('Width').press('Enter');

    // A second tab: it opens with its name selected for typing.
    await page.getByRole('button', { name: 'Add Tab' }).click();
    await expect(page.getByLabel('Tab name')).toHaveValue('Tab 1');
    await page.getByLabel('Tab name').press('Enter');
    await expect(page.getByRole('tab', { name: 'Tab 1' })).toBeVisible();

    await page.getByRole('button', { name: 'Save', exact: true }).click();
    await expect(status(page, 'All changes saved')).toBeVisible();

    const saved = await documentOf(page, slug);
    const chartItem = saved.data.layout_items.find((item) => item.kind === 'chart');
    expect(chartItem).toMatchObject({ w: 8, h: 6, tab: null });
    expect(saved.data.layout_items.some((item) => item.kind === 'header')).toBe(true);
    expect(saved.data.tabs.map((t) => t.name)).toEqual(['Tab 1']);

    await page.reload();
    await expect(page.getByLabel('Board name')).toHaveValue(DASHBOARD);
    await expect(status(page, 'All changes saved')).toBeVisible();
    await expect(page.getByRole('tab', { name: 'Tab 1' })).toBeVisible();
    await expect(tile(page, BAR)).toBeVisible();
    await expect(tile(page, 'Header')).toBeVisible();

    // "Done" goes to view mode: a draft until published.
    await page.getByRole('button', { name: 'Done', exact: true }).click();
    await expect(page).toHaveURL(new RegExp(`/app/dashboards/${slug}$`));
    await expect(page.getByRole('heading', { name: DASHBOARD, level: 1 })).toBeVisible();
    await expect(page.getByText('Draft', { exact: true })).toBeVisible();
    await expect(
      tile(page, BAR).getByRole('img', { name: 'Bar chart' }).getByText('Europe', { exact: true })
    ).toBeVisible();
  });

  test("the chart editor's Add to dashboard places the chart, unsaved", async ({ page }) => {
    await signIn(page, KESTREL.slug, KESTREL.admin);
    await page.goto(workspaceUrl(KESTREL.slug, `/app/charts/${pieId}/edit`));
    await page.getByRole('button', { name: 'Add to board' }).click();
    const dialog = page.getByRole('dialog', { name: 'Add to a board' });
    await expect(dialog.getByRole('button', { name: 'Save and add' })).toBeDisabled();
    await dialog.getByLabel('Search boards').fill(String(STAMP));
    await dialog.getByRole('option', { name: DASHBOARD }).click();
    await dialog.getByRole('button', { name: 'Save and add' }).click();

    await expect(page).toHaveURL(new RegExp(`/app/dashboards/${slug}/edit$`));
    await expect(tile(page, PIE)).toBeVisible();
    await expect(status(page, 'Unsaved changes')).toBeVisible();
    await page.getByRole('button', { name: 'Save', exact: true }).click();
    await expect(status(page, 'All changes saved')).toBeVisible();
    const saved = await documentOf(page, slug);
    expect(saved.data.layout_items.filter((item) => item.chart_id === pieId)).toHaveLength(1);
  });

  test('filters: a multi-select and a date range narrow the tiles in view mode', async ({ page }) => {
    await signIn(page, KESTREL.slug, KESTREL.admin);
    await page.goto(workspaceUrl(KESTREL.slug, `/app/dashboards/${slug}/edit`));
    await expect(tile(page, BAR)).toBeVisible();

    const addFilter = async (column: RegExp, name: string, type?: RegExp): Promise<void> => {
      await page.locator('[role=tablist]').getByRole('tab', { name: 'Board', exact: true }).click();
      await page.getByRole('button', { name: 'Add filter' }).click();
      const dialog = page.getByRole('dialog', { name: 'Add board filter' });
      await dialog.getByRole('combobox', { name: 'Dataset' }).click();
      await page.getByRole('option', { name: DATASET }).click();
      await dialog.getByRole('combobox', { name: 'Column' }).click();
      await page.getByRole('option', { name: column }).click();
      await expect(dialog.getByLabel('Filter name')).toHaveValue(name);
      if (type) {
        // Text columns default to a single select (plan 3.16): this one lets viewers pick several.
        await dialog.getByRole('combobox', { name: 'Filter type' }).click();
        await page.getByRole('option', { name: type }).click();
      }
      await dialog.getByRole('button', { name: 'Add filter', exact: true }).click();
      await expect(dialog).toBeHidden();
    };
    await addFilter(/^region /, 'Region', /^Dropdown \(Multi Select\)/);
    await addFilter(/^sold_on /, 'Sold on');
    await expect(page.getByRole('button', { name: 'Region: All' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Sold on: All' })).toBeVisible();
    await page.getByRole('button', { name: 'Save', exact: true }).click();
    await expect(status(page, 'All changes saved')).toBeVisible();
    const saved = await documentOf(page, slug);
    expect(saved.data.filters.map((f) => f.kind)).toEqual(['multi_value', 'date_range']);

    await page.getByRole('button', { name: 'Done', exact: true }).click();
    await expect(page.getByRole('heading', { name: DASHBOARD, level: 1 })).toBeVisible();

    // Region = Europe: both charts are on the dataset, so both are filtered.
    await page.getByRole('button', { name: 'Region: All' }).click();
    await expect(page.getByText(/Select all \(6\)/)).toBeVisible();
    await page.getByRole('option', { name: /Europe/ }).click();
    await page.getByRole('button', { name: 'Apply' }).click();
    await expect(page.getByRole('button', { name: 'Region: Europe' })).toBeVisible();
    await expect(tile(page, BAR).getByText('Filtered')).toBeVisible();
    await expect(tile(page, PIE).getByText('Filtered')).toBeVisible();
    await expect(page).toHaveURL(/[?&]f=/);

    // The numbers: Europe over all 6 days is 26,877.
    const viewData = async (expected: RegExp): Promise<void> => {
      await tile(page, BAR)
        .getByRole('button', { name: `Options for ${BAR}` })
        .click();
      await page.getByRole('menuitem', { name: 'View data' }).click();
      const dialog = page.getByRole('dialog', { name: BAR });
      await expect(dialog.getByText(expected).first()).toBeVisible();
      await expect(dialog.getByText('Asia Pacific')).toHaveCount(0);
      await page.keyboard.press('Escape');
    };
    await viewData(/26,?877/);

    // Sold on 1-2 January: 8 rows of Europe, 8,943.
    await page.getByRole('button', { name: 'Sold on: All' }).click();
    await expect(page.getByText('Leave one side empty for an open-ended range.')).toBeVisible();
    await page.getByRole('textbox', { name: 'From', exact: true }).fill('01-01-2026');
    await page.getByRole('textbox', { name: 'To', exact: true }).fill('02-01-2026');
    await page.getByRole('button', { name: 'Apply' }).click();
    await expect(page.getByRole('button', { name: 'Sold on: 01-01-2026 - 02-01-2026' })).toBeVisible();
    await viewData(/8,?943/);

    // A reload keeps the view; Clear all removes it.
    await page.reload();
    await expect(page.getByRole('button', { name: 'Region: Europe' })).toBeVisible();
    await page.getByRole('button', { name: 'Clear all' }).click();
    await expect(page.getByRole('button', { name: 'Region: All' })).toBeVisible();
    await expect(tile(page, BAR).getByText('Filtered')).toHaveCount(0);
  });

  test('someone else saves first: the conflict dialog, then Overwrite with mine', async ({ page }) => {
    await signIn(page, KESTREL.slug, KESTREL.admin);
    await page.goto(workspaceUrl(KESTREL.slug, `/app/dashboards/${slug}/edit`));
    await expect(tile(page, BAR)).toBeVisible();
    await openAdd(page);
    await page.getByRole('button', { name: 'Text', exact: true }).click();
    await expect(status(page, 'Unsaved changes')).toBeVisible();

    // The other editor: publishing makes a new version.
    const before = await documentOf(page, slug);
    const published = await apiCall<{ data?: { version: number }; error?: unknown }>(
      page,
      'PATCH',
      `/api/v2/dashboards/${before.data.dashboard.id}`,
      { version: before.data.dashboard.version, publish: true }
    );
    expect(published.data?.version, JSON.stringify(published.error)).toBe(before.data.dashboard.version + 1);

    await page.getByRole('button', { name: 'Save', exact: true }).click();
    const dialog = page.getByRole('dialog', { name: 'This board changed while you were editing' });
    await expect(dialog).toBeVisible();
    await expect(dialog.getByText(`saved version ${before.data.dashboard.version + 1}`)).toBeVisible();
    await dialog.getByRole('button', { name: 'Overwrite with mine' }).click();
    await expect(status(page, 'All changes saved')).toBeVisible();
    const after = await documentOf(page, slug);
    expect(after.data.dashboard.version).toBe(before.data.dashboard.version + 2);
    expect(after.data.layout_items.some((item) => item.kind === 'text')).toBe(true);
  });

  test('unsaved edits survive closing the tab: reopening offers Restore', async ({ page }) => {
    await signIn(page, KESTREL.slug, KESTREL.admin);
    const editor = workspaceUrl(KESTREL.slug, `/app/dashboards/${slug}/edit`);
    await page.goto(editor);
    await expect(tile(page, BAR)).toBeVisible();
    const tiles = await page.locator('[data-tile]').count();
    await openAdd(page);
    await page.getByRole('button', { name: 'Divider', exact: true }).click();
    await expect(page.locator('[data-tile]')).toHaveCount(tiles + 1);
    await page.waitForFunction(() =>
      Object.keys(localStorage).some((key) => key.startsWith('dataviz.dashboard.draft.'))
    );

    // Closing skips the "Leave without saving?" prompt, as a closed tab or a crash would.
    const context = page.context();
    await page.close();
    const again = await context.newPage();
    await again.goto(editor);
    await expect(again.getByText(/You have unsaved changes from/)).toBeVisible();
    await expect(again.locator('[data-tile]')).toHaveCount(tiles);
    await again.getByRole('button', { name: 'Restore', exact: true }).click();
    await expect(again.locator('[data-tile]')).toHaveCount(tiles + 1);
    await expect(status(again, 'Unsaved changes')).toBeVisible();

    // Discard puts it back and forgets the stored copy.
    await again.getByRole('button', { name: 'Discard changes' }).click();
    await again
      .getByRole('dialog', { name: 'Discard your changes?' })
      .getByRole('button', { name: 'Discard', exact: true })
      .click();
    await expect(again.locator('[data-tile]')).toHaveCount(tiles);
    await expect(status(again, 'All changes saved')).toBeVisible();
    await again.reload();
    await expect(again.getByText(/You have unsaved changes from/)).toHaveCount(0);
  });

  test('the list: search, the publish badge, delete', async ({ page }) => {
    await signIn(page, KESTREL.slug, KESTREL.admin);
    await page.goto(workspaceUrl(KESTREL.slug, '/app/dashboards'));
    await page.getByLabel('Search boards').fill(String(STAMP));
    await expect(page).toHaveURL(new RegExp(`q=${STAMP}`));
    const card = page.locator('article').filter({ hasText: DASHBOARD });
    await expect(card).toBeVisible();
    await expect(card.getByText('2 charts')).toBeVisible();
    await expect(card.getByText(/\d{2}-\d{2}-\d{4} \d{2}:\d{2}/)).toBeVisible();

    // Published by the conflict test: the badge takes it back to draft, then publishes again.
    await card.getByRole('button', { name: 'PUBLISHED' }).click();
    await expect(toast(page, 'Board unpublished')).toBeVisible();
    await expect(card.getByRole('button', { name: 'DRAFT' })).toBeVisible();
    await card.getByRole('button', { name: 'DRAFT' }).click();
    await expect(toast(page, 'Board published')).toBeVisible();
    await expect(card.getByRole('button', { name: 'PUBLISHED' })).toBeVisible();

    // The table view shows the same dashboard.
    await page.getByRole('button', { name: 'List view' }).click();
    await expect(page.getByRole('row').filter({ hasText: DASHBOARD })).toBeVisible();
    await page.getByRole('button', { name: 'Grid view' }).click();

    await card.getByRole('button', { name: 'Delete board' }).click();
    const confirm = page.getByRole('dialog', { name: 'Delete board?' });
    await expect(confirm.getByText(`"${DASHBOARD}" will be deleted. Its charts stay in Charts.`)).toBeVisible();
    await confirm.getByRole('button', { name: 'Delete', exact: true }).click();
    await expect(toast(page, 'Board deleted')).toBeVisible();
    await expect(page.getByText(`No boards match "${STAMP}"`)).toBeVisible();
  });
});

test.describe('The public Online store example', () => {
  test('no sign-in; a pie slice cross-filters the other tiles; Clear all', async ({ page }, testInfo) => {
    test.skip(testInfo.project.name === 'phone', 'the phone test below covers the small screen');
    const requests: string[] = [];
    page.on('request', (request) => requests.push(new URL(request.url()).pathname));
    await page.goto(PUBLIC_EXAMPLE);
    await expect(page.getByRole('heading', { name: 'Online store (sample)', level: 1 })).toBeVisible();
    await expect(page.getByText('Shared board · view only')).toBeVisible();
    await expect(page.getByText('Shared with', { exact: false })).toBeVisible();
    await expect(page).toHaveTitle('Shared board | Askboard');

    // The chart's own SVG (the menu's icons are lucide SVGs).
    const pie = tile(page, 'Orders by payment method');
    const chart = pie.locator('svg:not(.lucide)').first();
    await expect(chart.locator('path').first()).toBeVisible();
    const box = await chart.boundingBox();
    if (!box) throw new Error('the pie has no box');
    // Inside the ring whether or not the pie has a hole: about 30% of the shorter side from the centre.
    await page.mouse.click(box.x + box.width / 2 + Math.min(box.width, box.height) * 0.3, box.y + box.height / 2);

    const chip = page.getByText(/ · from Orders by payment method/);
    await expect(chip).toBeVisible();
    await expect(tile(page, 'Revenue by traffic source').getByText('Filtered')).toBeVisible();
    await expect(pie.getByText('Filtered')).toHaveCount(0);

    await page.getByRole('button', { name: 'Clear all' }).click();
    await expect(chip).toHaveCount(0);
    await expect(tile(page, 'Revenue by traffic source').getByText('Filtered')).toHaveCount(0);

    // Only the public calls: no session, no workspace API.
    const api = requests.filter((path) => path.startsWith('/api/'));
    expect(api.length).toBeGreaterThan(0);
    expect(api.every((path) => path.startsWith('/api/v2/public/'))).toBe(true);
  });

  test('on a phone: one column and the Filters sheet', async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== 'phone', 'phone only');
    await page.goto(PUBLIC_EXAMPLE);
    await expect(page.getByRole('heading', { name: 'Online store (sample)', level: 1 })).toBeVisible();
    const tiles = page.locator('[data-tile]');
    await expect(tiles.first()).toBeVisible();
    const boxes = await tiles.evaluateAll((nodes) =>
      nodes.slice(0, 4).map((node) => {
        const rect = node.getBoundingClientRect();
        return { x: Math.round(rect.x), width: Math.round(rect.width) };
      })
    );
    expect(boxes.length).toBeGreaterThan(1);
    for (const box of boxes) {
      expect(box.x).toBe(boxes[0].x);
      expect(box.width).toBeGreaterThan(300);
    }

    await page.getByRole('button', { name: 'Filters' }).click();
    const sheet = page.getByRole('dialog', { name: 'Filters' });
    await expect(sheet.getByRole('button', { name: 'Category: All' })).toBeVisible();
    await expect(sheet.getByRole('button', { name: /^Order date: / })).toBeVisible();
  });
});
