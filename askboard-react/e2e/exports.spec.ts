/**
 * PDF and CSV downloads (plan 06, 7 Tests, Playwright).
 *
 * Runs as the Osprey Labs admin, on the desktop window. One CSV connection, one SQL dataset, a Bar chart
 * and a dashboard (the chart and a region filter) are made for the file and deleted at the end; names
 * carry the run's stamp.
 *
 * 1. "Download as PDF" with A4 landscape: the dialog's texts, "Preparing PDF...", the file downloads as
 *    "{name} - {YYYY-MM-DD}.pdf", its pages are A4 turned on their side, toast "PDF downloaded".
 * 2. US Letter portrait, light colours, with a filter picked: the pages are 8.5 x 11 inches.
 * 3. The tile menu's "Chart data" and "Dataset rows": UTF-8 with a BOM, CRLF lines, the page filter applied.
 * 4. A public link: with "Let visitors download a PDF" off there is no button; with it on, a signed-out
 *    visitor downloads an A4 portrait PDF through the link (no cover page option).
 *
 * The PDF is made by the API's export worker (compose's worker-export): its Chromium opens this app's print
 * page through host.docker.internal:5173, so that address has to reach the Vite server.
 */
import { readFileSync } from 'node:fs';
import { Browser, Page } from '@playwright/test';
import { expect, OSPREY, signIn, test, workspaceUrl } from './helpers';
import { clearLimits } from './limits';

const REGIONS = ['North America', 'Europe', 'Asia Pacific', 'Latin America'];
const CATEGORIES = ['Laptops', 'Phones', 'Tablets'];

/** 5 days × 4 regions × 3 categories = 60 rows. */
function salesCsv(): string {
  const lines = ['id,sold_on,region,category,revenue'];
  let id = 0;
  for (let day = 0; day < 5; day++) {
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
const CONNECTION = `export source ${STAMP}`;
const TABLE = `export_source_${STAMP}`; // an uploaded file's table is named after its connection
const DATASET = `Export sales ${STAMP}`;
const BAR = `Revenue by region ${STAMP}`;
const DASHBOARD = `Exports board ${STAMP}`;

const toast = (page: Page, text: string | RegExp) => page.getByRole('status').filter({ hasText: text });

async function signedInPage(browser: Browser): Promise<Page> {
  clearLimits(['rl:login:*', 'rl:export:*']);
  const page = await browser.newPage();
  await signIn(page, OSPREY.slug, OSPREY.admin);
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

/** The CSV file as a connection (the upload route takes a multipart form). */
async function uploadCsv(page: Page, name: string, csv: string): Promise<number> {
  return page.evaluate(
    async ({ name, csv }) => {
      const refreshed = (await (await fetch('/api/v2/auth/refresh', { method: 'POST' })).json()) as {
        data?: { csrf_token?: string };
      };
      const form = new FormData();
      form.append('name', name);
      form.append('db_type', 'csv');
      form.append('file', new Blob([csv], { type: 'text/csv' }), 'export_sales.csv');
      const response = await fetch('/api/v2/connections/upload', {
        method: 'POST',
        headers: { 'X-CSRF-Token': refreshed.data?.csrf_token ?? '' },
        body: form
      });
      const reply = (await response.json()) as { data?: { id: number } };
      return reply.data?.id ?? 0;
    },
    { name, csv }
  );
}

async function cleanUp(page: Page): Promise<void> {
  const boards = await apiCall<{ data?: { id: number }[] }>(page, 'GET', `/api/v2/dashboards?q=${STAMP}&page_size=50`);
  for (const item of boards.data ?? []) await apiCall(page, 'DELETE', `/api/v2/dashboards/${item.id}`);
  const datasets = await apiCall<{ data?: { id: number }[] }>(page, 'GET', `/api/v2/datasets?q=${STAMP}&page_size=50`);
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

/** The first page's size in PDF points (1/72 inch), read from its MediaBox. */
function mediaBox(path: string): [number, number] {
  const text = readFileSync(path).toString('latin1');
  expect(text.startsWith('%PDF-')).toBe(true);
  const match = /\/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]/.exec(text);
  expect(match, 'the PDF has a MediaBox').toBeTruthy();
  return [Number(match![1]), Number(match![2])];
}

/** The CSV's rows (the BOM and CRLF line ends checked on the way). */
function csvLines(path: string): string[] {
  const bytes = readFileSync(path);
  expect([...bytes.subarray(0, 3)]).toEqual([0xef, 0xbb, 0xbf]);
  const text = bytes.subarray(3).toString('utf8');
  expect(text.endsWith('\r\n')).toBe(true);
  return text.trimEnd().split('\r\n');
}

let slug = '';
let chartId = 0;
let dashboardId = 0;

test.describe.serial('Downloads of a small sales board', () => {
  test.beforeAll(async ({ browser }, testInfo) => {
    test.skip(testInfo.project.name === 'phone', 'downloads run on the desktop window');
    const page = await signedInPage(browser);
    await page.goto(workspaceUrl(OSPREY.slug, '/app'));
    const connectionId = await uploadCsv(page, CONNECTION, salesCsv());
    expect(connectionId).toBeTruthy();
    const dataset = await apiCall<{ data?: { id: number }; error?: unknown }>(page, 'POST', '/api/v2/datasets', {
      name: DATASET,
      connection_id: connectionId,
      source_type: 'sql',
      schema_name: null,
      table_name: null,
      sql_text: `SELECT sold_on, region, category, revenue FROM ${TABLE}`,
      query_mode: 'direct_query',
      cache_timeout: 0
    });
    expect(dataset.data?.id, JSON.stringify(dataset.error)).toBeTruthy();
    const datasetId = dataset.data?.id ?? 0;
    const chart = await apiCall<{ data?: { id: number }; error?: unknown }>(page, 'POST', '/api/v2/charts', {
      name: BAR,
      chart_type: 'bar',
      dataset_id: datasetId,
      config: { x: 'region', y: ['revenue'], metricAggregations: { revenue: 'sum' } },
      cache_timeout: -1
    });
    expect(chart.data?.id, JSON.stringify(chart.error)).toBeTruthy();
    chartId = chart.data?.id ?? 0;

    const board = await apiCall<{ data?: { id: number; version: number; slug: string }; error?: unknown }>(
      page,
      'POST',
      '/api/v2/dashboards',
      { name: DASHBOARD }
    );
    expect(board.data?.id, JSON.stringify(board.error)).toBeTruthy();
    slug = board.data?.slug ?? '';
    dashboardId = board.data?.id ?? 0;
    const saved = await apiCall<{ success: boolean; error?: unknown }>(
      page,
      'PUT',
      `/api/v2/dashboards/${board.data?.id}/document`,
      {
        base_version: board.data?.version,
        name: DASHBOARD,
        tabs: [],
        // The description puts a tooltip (the ⓘ) in the tile's head: the print page and the public link once
        // crashed on it (no tooltip provider outside the signed-in app), so every PDF of such a board timed out.
        layout_items: [
          {
            item_key: 'bar',
            kind: 'chart',
            ref_id: chartId,
            x: 0,
            y: 0,
            w: 8,
            h: 7,
            config: { description: 'Revenue by region, all months' }
          }
        ],
        filters: [{ key: 'region', name: 'Region', kind: 'multi_value', dataset_id: datasetId, column: 'region' }],
        publish: true // public links show the published version
      }
    );
    expect(saved.success, JSON.stringify(saved.error)).toBe(true);
    await page.close();
  });

  test.afterAll(async ({ browser }, testInfo) => {
    if (testInfo.project.name === 'phone') return;
    const page = await signedInPage(browser);
    await cleanUp(page);
    await page.close();
  });

  test('Download as PDF: A4 landscape', async ({ page }) => {
    test.setTimeout(150_000);
    await signIn(page, OSPREY.slug, OSPREY.admin);
    await page.goto(workspaceUrl(OSPREY.slug, `/app/dashboards/${slug}`));
    await expect(page.locator('[data-tile]').getByRole('heading', { name: BAR })).toBeVisible();

    await page.getByRole('button', { name: 'Download as PDF' }).click();
    const dialog = page.getByRole('dialog', { name: 'Download as PDF' });
    await expect(dialog).toBeVisible();
    await expect(dialog.getByText(DASHBOARD)).toBeVisible();
    for (const text of ['Paper', 'Orientation', 'Colors', "The board's theme", 'White pages that save ink'])
      await expect(dialog.getByText(text, { exact: true })).toBeVisible();
    await expect(dialog.getByRole('checkbox', { name: 'Cover page (this board has none)' })).toBeDisabled();
    await expect(dialog.getByRole('checkbox', { name: 'List the active filters on every page' })).toBeChecked();
    await dialog.getByRole('radio', { name: 'A4' }).click();
    await dialog.getByRole('radio', { name: 'Landscape' }).click();
    await expect(dialog.getByRole('radio', { name: 'A4' })).toHaveAttribute('aria-checked', 'true');

    const download = page.waitForEvent('download', { timeout: 120_000 });
    await dialog.getByRole('button', { name: 'Download PDF' }).click();
    await expect(dialog.getByRole('button', { name: 'Preparing PDF...' })).toBeVisible();
    const file = await download;
    // the date is the requester's day in the workspace's time zone
    expect(file.suggestedFilename()).toMatch(new RegExp('^' + DASHBOARD + ' - \\d{4}-\\d{2}-\\d{2}\\.pdf$'));
    const [width, height] = mediaBox(await file.path());
    expect(Math.abs(width - 841.89)).toBeLessThan(2); // 297 mm
    expect(Math.abs(height - 595.28)).toBeLessThan(2); // 210 mm
    await expect(toast(page, 'PDF downloaded')).toBeVisible();
    await expect(dialog).toBeHidden();
  });

  test('Download as PDF: US Letter portrait, light, with a filter picked', async ({ page }) => {
    test.setTimeout(150_000);
    await signIn(page, OSPREY.slug, OSPREY.admin);
    // The region filter picked through the address, as a shared link would carry it.
    const picked = Buffer.from(JSON.stringify({ f: { region: ['Europe'] }, c: [] })).toString('base64url');
    await page.goto(workspaceUrl(OSPREY.slug, `/app/dashboards/${slug}?f=${picked}`));
    await expect(page.locator('[data-tile]').getByRole('heading', { name: BAR })).toBeVisible();

    await page.getByRole('button', { name: 'Download as PDF' }).click();
    const dialog = page.getByRole('dialog', { name: 'Download as PDF' });
    await dialog.getByRole('radio', { name: 'US Letter' }).click();
    await dialog.getByRole('radio', { name: 'Portrait' }).click();
    await dialog.getByRole('radio', { name: /Printer-friendly/ }).click();
    const download = page.waitForEvent('download', { timeout: 120_000 });
    await dialog.getByRole('button', { name: 'Download PDF' }).click();
    const file = await download;
    const [width, height] = mediaBox(await file.path());
    expect(Math.abs(width - 612)).toBeLessThan(2);
    expect(Math.abs(height - 792)).toBeLessThan(2);
    await expect(toast(page, 'PDF downloaded')).toBeVisible();

    // The dialog remembers the last choices.
    await page.getByRole('button', { name: 'Download as PDF' }).click();
    await expect(dialog.getByRole('radio', { name: 'US Letter' })).toHaveAttribute('aria-checked', 'true');
    await expect(dialog.getByRole('radio', { name: 'Portrait' })).toHaveAttribute('aria-checked', 'true');
    await dialog.getByRole('button', { name: 'Cancel' }).click();
    await expect(dialog).toBeHidden();
  });

  test('the tile menu: Chart data and Dataset rows', async ({ page }) => {
    await signIn(page, OSPREY.slug, OSPREY.admin);
    const picked = Buffer.from(JSON.stringify({ f: { region: ['Europe', 'Asia Pacific'] }, c: [] })).toString(
      'base64url'
    );
    await page.goto(workspaceUrl(OSPREY.slug, `/app/dashboards/${slug}?f=${picked}`));
    const tile = page.locator('[data-tile]').filter({ has: page.getByRole('heading', { name: BAR }) });
    await expect(tile.getByRole('heading', { name: BAR })).toBeVisible();

    await tile.hover();
    await tile.getByRole('button', { name: `Options for ${BAR}` }).click();
    let download = page.waitForEvent('download');
    await page.getByRole('menuitem', { name: 'Chart data' }).click();
    let file = await download;
    expect(file.suggestedFilename()).toBe(`${BAR} - chart data.csv`);
    const chartRows = csvLines(await file.path());
    expect(chartRows[0]).toMatch(/^region,/);
    expect(
      chartRows
        .slice(1)
        .map((line) => line.split(',')[0])
        .sort()
    ).toEqual(['Asia Pacific', 'Europe']);

    await tile.hover();
    await tile.getByRole('button', { name: `Options for ${BAR}` }).click();
    download = page.waitForEvent('download');
    await page.getByRole('menuitem', { name: 'Dataset rows' }).click();
    file = await download;
    expect(file.suggestedFilename()).toBe(`${BAR} - rows.csv`);
    const rows = csvLines(await file.path());
    expect(rows[0]).toBe('sold_on,region,category,revenue');
    expect(rows).toHaveLength(1 + 5 * 2 * 3); // 5 days of 2 regions' 3 categories
    expect(rows[1]).toMatch(/^2026-01-0\d[ ,]/);
  });
  test('a public link: Download PDF only when the link allows it', async ({ page, browser }) => {
    test.setTimeout(150_000);
    await signIn(page, OSPREY.slug, OSPREY.admin);
    const options = await apiCall<{ data: { default_role_id: number } }>(
      page,
      'GET',
      `/api/v2/dashboards/${dashboardId}/share-options`
    );
    const newLink = (allowDownload: boolean) =>
      apiCall<{ data?: { url: string }; error?: unknown }>(
        page,
        'POST',
        `/api/v2/dashboards/${dashboardId}/share-links`,
        {
          kind: 'public',
          name: `${allowDownload ? 'PDF' : 'View only'} link ${STAMP}`,
          role_id: options.data.default_role_id,
          filters_mode: 'editable',
          allow_download: allowDownload
        }
      );
    const viewOnly = await newLink(false);
    expect(viewOnly.data?.url, JSON.stringify(viewOnly.error)).toBeTruthy();
    const withPdf = await newLink(true);
    expect(withPdf.data?.url, JSON.stringify(withPdf.error)).toBeTruthy();

    const visitor = await browser.newContext();
    const guest = await visitor.newPage();
    const heading = guest.locator('[data-tile]').getByRole('heading', { name: BAR });

    await guest.goto(viewOnly.data!.url);
    await expect(heading).toBeVisible();
    await expect(guest.getByRole('button', { name: 'Download PDF' })).toHaveCount(0);

    await guest.goto(withPdf.data!.url);
    await expect(heading).toBeVisible();
    await guest.getByRole('button', { name: 'Download PDF' }).click();
    const dialog = guest.getByRole('dialog', { name: 'Download as PDF' });
    await expect(dialog.getByText(DASHBOARD)).toBeVisible();
    await expect(dialog.getByRole('checkbox', { name: /Cover page/ })).toHaveCount(0);
    await dialog.getByRole('radio', { name: 'A4' }).click();
    await dialog.getByRole('radio', { name: 'Portrait' }).click();
    const download = guest.waitForEvent('download', { timeout: 120_000 });
    await dialog.getByRole('button', { name: 'Download PDF' }).click();
    const file = await download;
    expect(file.suggestedFilename()).toMatch(new RegExp('^' + DASHBOARD + ' - \\d{4}-\\d{2}-\\d{2}\\.pdf$'));
    const [width, height] = mediaBox(await file.path());
    expect(Math.abs(width - 595.28)).toBeLessThan(2); // 210 mm
    expect(Math.abs(height - 841.89)).toBeLessThan(2); // 297 mm
    await expect(toast(guest, 'PDF downloaded')).toBeVisible();
    await visitor.close();
  });
});
