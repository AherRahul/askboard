/**
 * Charts (plan 04, 7 Tests, web).
 *
 * Runs as the Kestrel Labs admin. One CSV connection and one SQL dataset are made for the file and
 * deleted at the end (the dataset's delete takes its charts with it). Names carry the run's stamp.
 *
 * 1. A Bar from the picker: choose the source, place region and SUM(revenue) from the slot menus,
 *    the waiting hint moves on, the preview runs, rename, save ("Chart saved", the address takes the
 *    id), the generated SQL, then the card on the Charts page and its delete.
 * 2. A dataset's "Create chart" opens a Table on that dataset with the source locked; switching to
 *    RAW RECORDS lists rows.
 */
import { Browser, Page } from '@playwright/test';
import { expect, KESTREL, signIn, test, workspaceUrl } from './helpers';
import { clearLimits } from './limits';

const REGIONS = ['North America', 'Europe', 'Asia Pacific', 'Latin America', 'Middle East', 'Africa'];
const CATEGORIES = ['Laptops', 'Phones', 'Tablets', 'Monitors'];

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
const CONNECTION = `chart source ${STAMP}`;
const TABLE = `chart_source_${STAMP}`;
const DATASET = `Chart sales ${STAMP}`;
const CHART = `Revenue by region ${STAMP}`;
const SQL = `SELECT sold_on, region, category, revenue FROM ${TABLE}`;

const toast = (page: Page, text: string | RegExp) => page.getByRole('status').filter({ hasText: text });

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

async function cleanUp(page: Page): Promise<void> {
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

test.describe.serial('Charts on a small sales file', () => {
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
      .setInputFiles({ name: 'chart_sales.csv', mimeType: 'text/csv', buffer: Buffer.from(demoCsv()) });
    await dialog.getByLabel('Name', { exact: true }).fill(CONNECTION);
    await dialog.getByRole('button', { name: 'Connect', exact: true }).click();
    await expect(toast(page, 'Source connected')).toBeVisible();

    const connections = await apiCall<{ data: { id: number; name: string }[] }>(
      page,
      'GET',
      '/api/v2/connections?page_size=100'
    );
    const connectionId = connections.data.find((item) => item.name === CONNECTION)?.id;
    const created = await apiCall<{ data?: { id: number }; error?: unknown }>(page, 'POST', '/api/v2/datasets', {
      name: DATASET,
      connection_id: connectionId,
      source_type: 'sql',
      schema_name: null,
      table_name: null,
      sql_text: SQL,
      query_mode: 'direct_query',
      cache_timeout: 0
    });
    expect(created.data?.id, JSON.stringify(created.error)).toBeTruthy();
    datasetId = created.data?.id ?? 0;
    await page.close();
  });

  test.afterAll(async ({ browser }, testInfo) => {
    if (testInfo.project.name === 'phone') return;
    const page = await signedInPage(browser);
    await cleanUp(page);
    await page.close();
  });

  test('a Bar from the picker: place, preview, save, find on the list, delete', async ({ page }) => {
    await signIn(page, KESTREL.slug, KESTREL.admin);
    await page.goto(workspaceUrl(KESTREL.slug, '/app/charts'));
    await expect(page.getByRole('heading', { name: 'Charts', level: 1 })).toBeVisible();
    await expect(page.getByText('Total charts')).toBeVisible();

    // The picker: Bar, then Select.
    await page.getByRole('button', { name: 'Create Chart' }).first().click();
    const picker = page.getByRole('dialog', { name: 'Choose Visualization' });
    await picker
      .getByRole('radio')
      .filter({ has: page.getByText('Bar', { exact: true }) })
      .click();
    await picker.getByRole('button', { name: 'Select', exact: true }).click();
    await expect(page).toHaveURL(/\/app\/charts\/new\/edit\?chart_type=bar/);
    await expect(page.getByRole('heading', { name: 'Bar Preview' })).toBeVisible();
    await expect(page.getByLabel('Chart name')).toHaveValue('Untitled Bar');

    // The source: this run's dataset.
    await page.getByRole('combobox', { name: 'Chart source' }).click();
    await page.getByRole('option', { name: DATASET }).click();
    await expect(page.getByText('Fill in the required fields to see a preview')).toBeVisible();
    await expect(page.getByText('Add an X axis field and a Y metric.')).toBeVisible();
    await expect(page.getByText('Waiting for required fields')).toBeVisible();

    // X: region; the hint names only what is missing.
    await page.getByRole('button', { name: 'Add dimension to X Axis' }).click();
    await page.getByRole('menuitem', { name: 'region' }).click();
    await expect(page.getByText('Add the Y metric field.')).toBeVisible();

    // Y: revenue, summed by default.
    await page.getByRole('button', { name: 'Add metric to Y Metrics' }).click();
    await page.getByRole('menuitem', { name: 'revenue' }).click();
    await expect(page.getByRole('button', { name: 'Aggregation for revenue' })).toHaveText(/SUM/);
    await expect(page.getByText('Live data')).toBeVisible();
    await expect(page.getByText(/rows scanned/)).toBeVisible();
    await expect(page.getByRole('button', { name: 'Ready to save' })).toBeVisible();

    // The generated SQL.
    await page.getByRole('button', { name: 'Show query' }).click();
    const sql = page.getByRole('dialog', { name: 'Generated SQL query' });
    await expect(sql.getByText(/SUM\("revenue"\)/)).toBeVisible();
    await sql.getByRole('button', { name: 'Close' }).click();

    // Rename and save: the address takes the id.
    await page.getByLabel('Chart name').fill(CHART);
    await page.getByLabel('Chart name').press('Enter');
    await expect(page.getByText('Not saved yet')).toBeVisible();
    await page.getByRole('button', { name: 'Save', exact: true }).click();
    await expect(toast(page, 'Chart saved')).toBeVisible();
    await expect(page).toHaveURL(/\/app\/charts\/\d+\/edit$/);
    await expect(page.getByText('All changes saved')).toBeVisible();
    await expect(page.getByText('Not used yet')).toBeVisible();

    // An edit after saving shows "Unsaved changes" and Discard puts it back.
    await page.getByRole('button', { name: 'Aggregation for revenue' }).click();
    await page.getByRole('menuitem', { name: 'AVG' }).click();
    await expect(page.getByText('Unsaved changes')).toBeVisible();
    await page.getByRole('button', { name: 'Discard changes' }).click();
    await expect(page.getByText('All changes saved')).toBeVisible();

    // The list: the card, then delete it from there.
    await page.getByRole('button', { name: 'Back to charts' }).first().click();
    await expect(page.getByRole('heading', { name: 'Charts', level: 1 })).toBeVisible();
    await page.getByLabel('Search charts').fill(String(STAMP));
    const card = page.locator('article').filter({ hasText: CHART });
    await expect(card).toBeVisible();
    await expect(card.getByText(DATASET).first()).toBeVisible();
    await card.getByRole('button', { name: 'Delete chart' }).click();
    const confirm = page.getByRole('dialog', { name: 'Delete chart?' });
    await confirm.getByRole('button', { name: 'Delete', exact: true }).click();
    await expect(toast(page, 'Chart deleted')).toBeVisible();
    await expect(page.getByText('No charts match your filters.')).toBeVisible();
  });

  test("a dataset's Create chart opens a Table locked to it; raw records list the rows", async ({ page }) => {
    await signIn(page, KESTREL.slug, KESTREL.admin);

    // The quick launcher's "Create a chart" address opens the picker and drops its flag.
    await page.goto(workspaceUrl(KESTREL.slug, '/app/charts?new=1'));
    await expect(page.getByRole('dialog', { name: 'Choose Visualization' })).toBeVisible();
    await expect(page).toHaveURL(/\/app\/charts$/);
    await page.keyboard.press('Escape');

    await page.goto(workspaceUrl(KESTREL.slug, `/app/charts/new/edit?chart_type=table&dataset_id=${datasetId}`));
    await expect(page.getByRole('heading', { name: 'Table Preview' })).toBeVisible();
    await expect(page.getByLabel('Locked')).toBeVisible();
    await expect(page.getByRole('combobox', { name: 'Chart source' })).toHaveCount(0);

    // The automatic date card for sold_on.
    await expect(page.getByRole('button', { name: 'Date range for sold_on' })).toHaveText(/No filter applied/);

    await page.getByRole('radio', { name: 'Raw records' }).click();
    await page.getByRole('button', { name: /^Add column to / }).click();
    await page.getByRole('menuitem', { name: 'region' }).click();
    await expect(page.getByText('Live data')).toBeVisible();
    await expect(page.getByText(/rows scanned/)).toBeVisible();
    await page.getByRole('button', { name: 'Show query' }).click();
    await expect(page.getByRole('dialog', { name: 'Generated SQL query' }).getByText(/LIMIT 2001/)).toBeVisible();
  });
});
