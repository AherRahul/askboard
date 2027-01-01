/**
 * Datasets (plan 03, 7 Tests, web).
 *
 * One CSV connection is uploaded for the whole file (the demo sales rows of the SQL Lab tests) and
 * deleted at the end, after the datasets made here. Names carry the run's stamp so reruns don't clash.
 *
 * 1. A table dataset through the New dataset dialog: document a column, add a calculated column and a
 *    metric, preview, change a setting through the unsaved bar, delete it from its page.
 * 2. A SQL dataset saved from SQL Lab: the list's search, chips and list view; a source change that
 *    would break a formula; switching to Import query and the import; delete from the card.
 * 3. A member without datasets.read can't open the page; the phone shows the counts and cards.
 */
import { Browser, Page } from '@playwright/test';
import { AVOCET, expect, signIn, test, workspaceUrl } from './helpers';
import { clearLimits } from './limits';

const REGIONS = ['North America', 'Europe', 'Asia Pacific', 'Latin America', 'Middle East', 'Africa'];
const CATEGORIES = ['Laptops', 'Phones', 'Tablets', 'Monitors', 'Audio', 'Cameras', 'Wearables', 'Printers', 'Storage'];

function demoCsv(): string {
  const lines = ['id,sold_on,region,category,revenue'];
  let id = 0;
  for (let day = 0; day < 12; day++) {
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
const NAME = `dataset source ${STAMP}`;
const TABLE = `dataset_source_${STAMP}`;
const TABLE_DATASET = `Orders ${STAMP}`;
const SQL_DATASET = `Revenue by region ${STAMP}`;
const DEMO = `SELECT region, category, SUM(revenue) AS revenue, COUNT(*) AS days\nFROM ${TABLE}\nGROUP BY region, category`;
const NO_DAYS = `SELECT region, category, SUM(revenue) AS revenue\nFROM ${TABLE}\nGROUP BY region, category`;

// ── Steps ───────────────────────────────────────────────────────────────────────────────────────

async function signedInPage(browser: Browser): Promise<Page> {
  clearLimits(['rl:login:*']);
  const page = await browser.newPage();
  await signIn(page, AVOCET.slug, AVOCET.admin);
  return page;
}

const toast = (page: Page, text: string | RegExp) => page.getByRole('status').filter({ hasText: text });
const editor = (page: Page) => page.locator('.monaco-editor').first();

async function setSql(page: Page, sql: string): Promise<void> {
  await editor(page).locator('.view-lines').click();
  await page.keyboard.press('ControlOrMeta+A');
  await page.keyboard.insertText(sql);
}

async function openDatasets(page: Page, query = ''): Promise<void> {
  await page.goto(workspaceUrl(AVOCET.slug, `/app/datasets${query}`));
  await expect(page.getByRole('heading', { name: 'Datasets', level: 1 })).toBeVisible();
}

/** Delete what this file made through the API, whatever state a failed run left behind. */
async function cleanUp(page: Page): Promise<void> {
  // Run in the page: Node can't resolve *.localhost, the browser can, and it holds the cookies.
  await page.evaluate(
    async ({ stamp, name }) => {
      const refreshed = (await (await fetch('/api/v2/auth/refresh', { method: 'POST' })).json()) as {
        data?: { csrf_token?: string };
      };
      const headers = { 'X-CSRF-Token': refreshed.data?.csrf_token ?? '' };
      const datasets = (await (await fetch(`/api/v2/datasets?q=${stamp}&page_size=100`)).json()) as {
        data?: { id: number }[];
      };
      for (const item of datasets.data ?? []) {
        await fetch(`/api/v2/datasets/${item.id}?cascade=true`, { method: 'DELETE', headers });
      }
      const connections = (await (await fetch('/api/v2/connections?page_size=100')).json()) as {
        data?: { id: number; name: string }[];
      };
      for (const item of (connections.data ?? []).filter((connection) => connection.name === name)) {
        await fetch(`/api/v2/connections/${item.id}`, { method: 'DELETE', headers });
      }
    },
    { stamp: String(STAMP), name: NAME }
  );
}

// ── Tests ───────────────────────────────────────────────────────────────────────────────────────

test.describe.serial('Datasets on the demo sales data', () => {
  test.beforeAll(async ({ browser }, testInfo) => {
    test.skip(testInfo.project.name === 'phone', 'the dataset flows run on the desktop window');
    const page = await signedInPage(browser);
    await page.goto(workspaceUrl(AVOCET.slug, '/app/databases'));
    await page.getByRole('button', { name: 'Add source' }).first().click();
    const dialog = page.getByRole('dialog');
    await dialog.getByLabel('Search sources').fill('csv');
    await dialog.getByRole('button', { name: 'CSV file' }).click();
    await dialog
      .locator('input[type=file]')
      .setInputFiles({ name: 'demo_sales.csv', mimeType: 'text/csv', buffer: Buffer.from(demoCsv()) });
    await dialog.getByLabel('Name', { exact: true }).fill(NAME);
    await dialog.getByRole('button', { name: 'Connect', exact: true }).click();
    await expect(toast(page, 'Source connected')).toBeVisible();
    await page.close();
  });

  test.afterAll(async ({ browser }, testInfo) => {
    if (testInfo.project.name === 'phone') return;
    const page = await signedInPage(browser);
    await cleanUp(page);
    await page.close();
  });

  test('a table dataset: create, document, calculate, measure, preview, configure, delete', async ({ page }) => {
    await signIn(page, AVOCET.slug, AVOCET.admin);
    await openDatasets(page);
    await expect(page.getByText('Total datasets')).toBeVisible();

    // New dataset, step 1: a connection, Table (the default), the file's one table.
    await page.getByRole('button', { name: 'Create Dataset' }).first().click();
    const dialog = page.getByRole('dialog', { name: 'New dataset' });
    const next = dialog.getByRole('button', { name: 'Next' });
    await expect(next).toBeDisabled();
    await dialog.locator('#new-dataset-connection').click();
    await page.getByRole('option', { name: new RegExp(`^${NAME} · `) }).click();
    await expect(dialog.getByRole('radio', { name: /Table/ })).toHaveAttribute('aria-checked', 'true');
    await dialog.getByRole('listbox', { name: 'Tables' }).getByRole('option', { name: TABLE }).click();
    await next.click();

    // Step 2: Direct query is the workspace default; Import shows its three fields.
    await expect(dialog.getByRole('radio', { name: /Direct query/ })).toHaveAttribute('aria-checked', 'true');
    await dialog.getByRole('radio', { name: /Import query/ }).click();
    await expect(dialog.getByLabel('Incremental key')).toBeVisible();
    await dialog.getByLabel('Incremental key').fill('not_a_column');
    await next.click();
    await expect(dialog.getByText('Pick a column from this table or query.')).toBeVisible();
    await dialog.getByRole('radio', { name: /Direct query/ }).click();
    await next.click();

    // Step 3: the table's name is prefilled.
    const name = dialog.getByLabel('Name', { exact: true });
    await expect(name).toHaveValue(TABLE);
    await name.fill(TABLE_DATASET);
    await dialog.getByRole('button', { name: 'Create dataset' }).click();
    await expect(toast(page, `Dataset "${TABLE_DATASET}" created`)).toBeVisible();
    await expect(page.getByRole('heading', { name: TABLE_DATASET, level: 1 })).toBeVisible();
    await expect(page.getByText(`${TABLE}.${TABLE}`)).toBeVisible();
    await expect(page.getByText('Synced')).toBeVisible();
    await expect(page.getByText('SELECT *')).toBeVisible();

    // Columns: 5, none documented; a description saves itself and stays after a reload.
    await page.getByRole('tab', { name: /Columns/ }).click();
    await expect(page).toHaveURL(/tab=columns/);
    await expect(page.getByText('0 of 5 documented. Ask AI has to guess what the others mean.')).toBeVisible();
    await page.getByLabel('Description of region').fill('Sales region of the order');
    await expect(page.getByText('Saved')).toBeVisible();
    await page.reload();
    await expect(page.getByLabel('Description of region')).toHaveValue('Sales region of the order');
    await expect(page.getByText('1 of 5 documented. Ask AI has to guess what the others mean.')).toBeVisible();
    await page.getByRole('button', { name: 'Undocumented only' }).click();
    await expect(page.getByLabel('Description of region')).toHaveCount(0);
    await page.getByRole('button', { name: 'Undocumented only' }).click();

    // A calculated column: a wrong column name is refused, then the right formula is added.
    await page.getByRole('button', { name: 'New calculated column' }).click();
    const calc = page.getByRole('dialog', { name: 'New calculated column' });
    await calc.getByLabel('Name', { exact: true }).fill('Revenue x2');
    await calc.getByLabel('Formula').fill('[revenu] * 2');
    await calc.getByRole('button', { name: 'Add column' }).click();
    await expect(calc.getByText(/Unknown column \[revenu\]/)).toBeVisible();
    await calc.getByLabel('Formula').fill('');
    await calc.getByRole('button', { name: 'revenue', exact: true }).click();
    await calc.getByLabel('Formula').press('End');
    await calc.getByLabel('Formula').pressSequentially(' * 2');
    await expect(calc.getByLabel('Formula')).toHaveValue('[revenue] * 2');
    await calc.getByRole('button', { name: 'Add column' }).click();
    await expect(toast(page, 'Column added')).toBeVisible();
    await expect(page.getByText('revenue_x2', { exact: true })).toBeVisible();
    await expect(page.getByText('Calculated', { exact: true })).toBeVisible();
    await expect(page.getByRole('tab', { name: /Columns/ })).toContainText('6');

    // Metrics: the empty state, Add metric, then a formula that saves itself.
    await page.getByRole('tab', { name: /Metrics/ }).click();
    await expect(page.getByText('No metrics yet')).toBeVisible();
    await page.getByRole('button', { name: 'Add metric' }).click();
    await expect(toast(page, 'Metric added')).toBeVisible();
    await expect(page.getByLabel('Key of new_metric')).toBeFocused();
    await page.getByLabel('Key of new_metric').fill('Bad Key');
    await expect(
      page.getByText('Start with a lowercase letter, then use only lowercase letters, digits and underscores.')
    ).toBeVisible();
    await page.getByLabel('Key of new_metric').fill('total_revenue');
    await page.getByLabel('Formula of new_metric').fill('SUM([revenue])');
    await page.waitForResponse(
      (response) => response.url().includes('/metrics/') && response.request().method() === 'PATCH'
    );
    await page.reload();
    await expect(page.getByLabel('Key of total_revenue')).toHaveValue('total_revenue');
    await expect(page.getByLabel('Formula of total_revenue')).toHaveValue('SUM([revenue])');

    // Preview: the first 50 of 648 rows, with the calculated column.
    await page.getByRole('tab', { name: /Preview/ }).click();
    await expect(page.getByText(/^50\+ rows, \d+ ms$/)).toBeVisible();
    await expect(page.getByText('6 columns')).toBeVisible();
    await expect(page.getByRole('columnheader', { name: 'revenue_x2' })).toBeVisible();
    await page.getByRole('combobox', { name: 'Rows' }).click();
    await page.getByRole('option', { name: 'First 10 rows' }).click();
    await expect(page.getByText(/^10\+ rows, \d+ ms$/)).toBeVisible();

    // Settings: a change shows the unsaved bar; Discard puts it back; Save keeps it.
    await page.getByRole('tab', { name: /Settings/ }).click();
    await page.getByLabel('Business owner').fill('Analytics Engineering');
    const bar = page.getByRole('region', { name: 'Unsaved changes' });
    await expect(bar).toBeVisible();
    await bar.getByRole('button', { name: 'Discard' }).click();
    await expect(page.getByLabel('Business owner')).toHaveValue('');
    await page.getByLabel('Documentation URL').fill('docs.example.com');
    await bar.getByRole('button', { name: 'Save changes' }).click();
    await expect(page.getByText('Enter a full link starting with https://')).toBeVisible();
    await page.getByLabel('Documentation URL').fill('https://docs.example.com/orders');
    await page.locator('#settings-freshness').click();
    await page.getByRole('option', { name: 'Hourly' }).click();
    await expect(page.getByText('Answers are reused for up to an hour.')).toBeVisible();
    await bar.getByRole('button', { name: 'Save changes' }).click();
    await expect(toast(page, 'Dataset saved')).toBeVisible();
    await expect(bar).toHaveCount(0);

    // Delete from the page: nothing depends on it, so a plain confirm.
    await page.getByRole('button', { name: 'Delete dataset' }).click();
    const confirm = page.getByRole('dialog', { name: `Delete ${TABLE_DATASET}?` });
    await expect(confirm.getByText("This can't be undone.")).toBeVisible();
    await confirm.getByRole('button', { name: 'Delete', exact: true }).click();
    await expect(toast(page, `Dataset "${TABLE_DATASET}" deleted`)).toBeVisible();
    await expect(page).toHaveURL(/\/app\/datasets$/);
  });

  test('a SQL dataset from SQL Lab: list, breaking change, import, delete', async ({ page }) => {
    // The import runs on the worker; give it room.
    test.setTimeout(150_000);
    await signIn(page, AVOCET.slug, AVOCET.admin);
    await page.goto(workspaceUrl(AVOCET.slug, '/app/sqllab'));
    await expect(page.getByRole('button', { name: 'Run Query' })).toBeVisible();
    await page.locator('#sqllab-database').click();
    await page.getByRole('option', { name: NAME }).click();
    await setSql(page, DEMO);
    await page.keyboard.press('Escape');
    await page.getByRole('button', { name: 'Run Query' }).click();
    await expect(page.getByRole('tab', { name: 'Results (54)' })).toBeVisible();

    // Save Dataset: Save stays pale until the name has text; then the prompt to make a chart.
    await page.getByRole('button', { name: 'Dataset', exact: true }).click();
    const save = page.getByRole('dialog', { name: 'Save Dataset' });
    await expect(save.getByRole('button', { name: 'Save', exact: true })).toBeDisabled();
    await expect(save.getByRole('radio', { name: /Direct Query/ })).toHaveAttribute('aria-checked', 'true');
    await save.getByLabel('Dataset Name *').fill(SQL_DATASET);
    await save.getByRole('button', { name: 'Save', exact: true }).click();
    await expect(toast(page, `Dataset "${SQL_DATASET}" saved successfully!`)).toBeVisible();
    await expect(toast(page, 'Create a visual chart from your new dataset?')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Create Chart' })).toBeVisible();

    // The list: search, chips, the stat card that matches, list view, and back again.
    await openDatasets(page, `?q=${encodeURIComponent(String(STAMP))}`);
    const card = page.getByRole('article').filter({ hasText: SQL_DATASET });
    await expect(card).toContainText('Virtual view (SQL)');
    await expect(card).toContainText('Direct query');
    await expect(card).toContainText('Live');
    await expect(card).toContainText('Not used');
    await expect(card).toContainText('Freshness: Always fresh');
    await page.getByRole('group', { name: 'Show' }).getByRole('button', { name: 'Physical' }).click();
    await expect(page).toHaveURL(/filter=physical/);
    await expect(page.getByText('No datasets match your search.')).toBeVisible();
    await page.getByRole('button', { name: /Virtual views/ }).click();
    await expect(page).toHaveURL(/filter=virtual/);
    await expect(card).toBeVisible();
    await page.getByRole('button', { name: 'List view' }).click();
    await expect(page.getByRole('row').filter({ hasText: SQL_DATASET })).toBeVisible();
    // Back returns to the list as it was: the Physical chip and its empty result.
    await page.goBack();
    await expect(page).toHaveURL(/filter=physical/);
    await expect(page.getByText('No datasets match your search.')).toBeVisible();
    await page.getByRole('button', { name: 'Clear filters' }).click();
    await expect(page).not.toHaveURL(/filter=/);
    await expect(page.getByRole('row').filter({ hasText: SQL_DATASET })).toBeVisible();
    await page.getByRole('button', { name: 'Grid view' }).click();

    // The dataset page: a formula on `days`, then a source without `days` would break it.
    await openDatasets(page, `?q=${encodeURIComponent(SQL_DATASET)}`);
    await page
      .getByRole('link', { name: new RegExp(SQL_DATASET) })
      .first()
      .click();
    await expect(page.getByRole('heading', { name: SQL_DATASET, level: 1 })).toBeVisible();
    await page.getByRole('tab', { name: /Columns/ }).click();
    await page.getByRole('button', { name: 'New calculated column' }).click();
    const calc = page.getByRole('dialog', { name: 'New calculated column' });
    await calc.getByLabel('Name', { exact: true }).fill('Revenue per day');
    await calc.getByLabel('Formula').fill('DIVIDE([revenue], [days])');
    await calc.getByRole('button', { name: 'Add column' }).click();
    await expect(toast(page, 'Column added')).toBeVisible();

    await page.getByRole('tab', { name: /Source/ }).click();
    await expect(editor(page)).toBeVisible();
    await setSql(page, NO_DAYS);
    const bar = page.getByRole('region', { name: 'Unsaved changes' });
    await bar.getByRole('button', { name: 'Save changes' }).click();
    const breaking = page.getByRole('dialog', { name: 'This change affects other things' });
    await expect(breaking.getByText('days: removed')).toBeVisible();
    await expect(breaking.getByText('Calculated columns')).toBeVisible();
    await breaking.getByRole('button', { name: 'Cancel' }).click();
    await expect(bar).toBeVisible();
    await bar.getByRole('button', { name: 'Save changes' }).click();
    await page
      .getByRole('dialog', { name: 'This change affects other things' })
      .getByRole('button', { name: 'Save anyway' })
      .click();
    await expect(toast(page, 'Dataset saved')).toBeVisible();
    await expect(page.getByRole('tab', { name: /Columns/ })).toContainText('4');

    // Import query: saving starts the first import; the badge follows it to Synced.
    await page.getByRole('radio', { name: /Import query/ }).click();
    await expect(page.getByText('Import settings')).toBeVisible();
    await bar.getByRole('button', { name: 'Save changes' }).click();
    await expect(toast(page, 'Dataset saved')).toBeVisible();
    await expect(page.getByText(/Last import .* · 54 rows · /)).toBeVisible({ timeout: 45_000 });
    await expect(page.getByText('Synced')).toBeVisible();

    // The card shows the import; delete it from there.
    await openDatasets(page, `?q=${encodeURIComponent(SQL_DATASET)}`);
    const imported = page.getByRole('article').filter({ hasText: SQL_DATASET });
    await expect(imported).toContainText('Import query');
    await expect(imported).toContainText('54');
    await expect(imported).toContainText(/Imported (just now|\dm ago)/);
    await imported.getByRole('button', { name: 'Delete dataset' }).click();
    await page
      .getByRole('dialog', { name: `Delete ${SQL_DATASET}?` })
      .getByRole('button', { name: 'Delete', exact: true })
      .click();
    await expect(toast(page, `Dataset "${SQL_DATASET}" deleted`)).toBeVisible();
    await expect(imported).toHaveCount(0);
  });
});

test('a member without datasets.read cannot open Datasets', async ({ page }, testInfo) => {
  test.skip(testInfo.project.name === 'phone', 'permissions are the same on every window');
  await signIn(page, AVOCET.slug, AVOCET.member);
  await page.goto(workspaceUrl(AVOCET.slug, '/app/datasets'));
  await expect(page.getByRole('heading', { name: "You can't open Datasets" })).toBeVisible();
});

test('phone: the counts and the filter bar fit the narrow window', async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== 'phone', 'the narrow layout');
  await signIn(page, AVOCET.slug, AVOCET.admin);
  await openDatasets(page);
  await expect(page.getByText('Total datasets')).toBeVisible();
  await expect(page.getByLabel('Search datasets')).toBeVisible();
  const width = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(width).toBeLessThanOrEqual(390);
});
