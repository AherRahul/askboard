/**
 * SQL Lab, Saved Queries and Query History (plan 02, 7 Tests, web).
 *
 * One CSV connection is uploaded for the whole file (the demo sales data: 6 regions x 9 categories x 12
 * days, so the demo query returns 54 rows) and deleted again at the end, which also deletes its saved
 * queries. Its name is unique to the run, and the table is named after it ("demo sales 123" ->
 * demo_sales_123). The tests run in order: Query History reads the runs SQL Lab made.
 */
import { readFileSync } from 'node:fs';
import { Browser, Page } from '@playwright/test';
import { AVOCET, expect, signIn, test, workspaceUrl } from './helpers';
import { clearLimits } from './limits';

const REGIONS = ['North America', 'Europe', 'Asia Pacific', 'Latin America', 'Middle East', 'Africa'];
const CATEGORIES = ['Laptops', 'Phones', 'Tablets', 'Monitors', 'Audio', 'Cameras', 'Wearables', 'Printers', 'Storage'];

/** The same rows the server tests use (tests/test_sqllab.py, demo_csv). */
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
const NAME = `demo sales ${STAMP}`;
const TABLE = `demo_sales_${STAMP}`;
const DEMO = `SELECT region, category, SUM(revenue) AS revenue, COUNT(*) AS days\nFROM ${TABLE}\nGROUP BY region, category\nORDER BY revenue DESC`;
const SAVED_NAME = `Revenue by region ${STAMP}`;

// ── Steps ───────────────────────────────────────────────────────────────────────────────────────

async function signedInPage(browser: Browser): Promise<Page> {
  clearLimits(['rl:login:*']);
  const page = await browser.newPage();
  await signIn(page, AVOCET.slug, AVOCET.admin);
  return page;
}

async function uploadDemo(page: Page): Promise<void> {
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
  await expect(page.getByRole('status').filter({ hasText: 'Source connected' })).toBeVisible();
}

async function deleteDemo(page: Page): Promise<void> {
  await page.goto(workspaceUrl(AVOCET.slug, '/app/databases'));
  await page.getByLabel('Search by name, engine or file').fill(NAME);
  await page.getByRole('button', { name: 'Grid view' }).click();
  await page.getByRole('article', { name: NAME }).getByRole('button', { name: 'Delete' }).click();
  await page.getByRole('alertdialog').getByRole('button', { name: 'Delete', exact: true }).click();
  await expect(page.getByRole('article', { name: NAME })).toHaveCount(0);
}

async function openSqlLab(page: Page, path = '/app/sqllab'): Promise<void> {
  await page.goto(workspaceUrl(AVOCET.slug, path));
  await expect(page.getByRole('button', { name: 'Run Query' })).toBeVisible();
  await expect(editor(page)).toBeVisible();
}

async function chooseDemo(page: Page): Promise<void> {
  await page.locator('#sqllab-database').click();
  await page.getByRole('option', { name: NAME }).click();
  await expect(page.locator('#sqllab-schema')).toContainText(TABLE);
}

const editor = (page: Page) => page.locator('.monaco-editor').first();
const editorLines = (page: Page) => editor(page).locator('.view-lines .view-line');
/** The editor's text as shown (Monaco draws spaces as no-break spaces). */
const editorText = async (page: Page): Promise<string> =>
  ((await editor(page).locator('.view-lines').innerText()) ?? '').replace(/\u00a0/g, ' ');

/**
 * Replace the editor's text: select all, then type it in one go so no suggestion gets accepted.
 * Escape then closes any suggestion list; in a dialog it would close the dialog, so it can be skipped.
 */
async function setSql(page: Page, sql: string, { escape = true } = {}): Promise<void> {
  await editor(page).locator('.view-lines').click();
  await page.keyboard.press('ControlOrMeta+A');
  await page.keyboard.insertText(sql);
  if (escape) await page.keyboard.press('Escape');
}

const resultTab = (page: Page, name: string | RegExp) =>
  page.getByRole('tablist', { name: 'Result' }).getByRole('tab', { name });
const queryTab = (page: Page, name: string) =>
  page.getByRole('tablist', { name: 'Query tabs' }).getByRole('tab', { name });

// ── Tests ───────────────────────────────────────────────────────────────────────────────────────

test.describe.serial('SQL editor with the demo sales data', () => {
  test.beforeAll(async ({ browser }, testInfo) => {
    test.skip(testInfo.project.name === 'phone', 'the editor flows run on the desktop window');
    const page = await signedInPage(browser);
    await uploadDemo(page);
    await page.close();
  });

  test.afterAll(async ({ browser }, testInfo) => {
    if (testInfo.project.name === 'phone') return;
    const page = await signedInPage(browser);
    await deleteDemo(page);
    await page.close();
  });

  test('browse, run, read the log and stats, explain, format, history, tabs', async ({ page }) => {
    await signIn(page, AVOCET.slug, AVOCET.admin);
    await openSqlLab(page);
    await expect(queryTab(page, 'Query 1')).toHaveAttribute('aria-selected', 'true');
    await expect(resultTab(page, 'Results (0)')).toBeVisible();
    await expect(page.getByText('No results yet', { exact: true })).toBeVisible();
    await chooseDemo(page);

    // The schema browser: one table; its 5 columns with type badges.
    const tree = page.getByRole('tree', { name: `Tables in ${TABLE}` });
    await tree.getByRole('button', { name: `Show the columns of ${TABLE}` }).click();
    const columns = tree.getByRole('group').getByRole('treeitem');
    await expect(columns).toHaveCount(5);
    await expect(columns.nth(0)).toContainText('#');
    await expect(columns.filter({ hasText: 'region' })).toContainText('a');
    await expect(columns.filter({ hasText: 'region' })).toContainText(/VARCHAR/i);

    // Autocomplete: after "table." the table's columns, each with its type.
    await editor(page).locator('.view-lines').click();
    await page.keyboard.press('ControlOrMeta+A');
    await page.keyboard.type(`SELECT ${TABLE}.re`);
    const suggest = page.locator('.suggest-widget');
    await expect(suggest).toBeVisible();
    await expect(suggest.locator('.monaco-list-row')).toHaveCount(2);
    await expect(suggest).toContainText(`${TABLE}.region: VARCHAR`);
    await page.keyboard.press('Escape');

    // Run the demo query with Ctrl+Enter.
    await setSql(page, DEMO);
    await page.keyboard.press('ControlOrMeta+Enter');
    await expect(resultTab(page, 'Results (54)')).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText('Rows 1\u201354')).toBeVisible();
    await expect(page.getByRole('grid', { name: 'Query results' })).toContainText('Africa');
    await expect(page.getByText(/^Query took \d+(ms|\.\ds)$/)).toBeVisible();

    await resultTab(page, 'Execution log').click();
    await expect(page.getByText('Status: success')).toBeVisible();
    await expect(page.getByText(`Schema: ${TABLE}`)).toBeVisible();
    await expect(page.getByText('Rows: 54')).toBeVisible();
    await expect(page.getByText(/^Message: Returned 54 rows in \d+ ms$/)).toBeVisible();

    await resultTab(page, 'Query stats').click();
    for (const label of ['Duration', 'Rows', 'Columns']) {
      await expect(page.getByRole('tabpanel').getByText(label, { exact: true })).toBeVisible();
    }

    // Explain opens the Plan tab.
    await page.getByRole('button', { name: 'Explain' }).click();
    await expect(resultTab(page, 'Plan')).toHaveAttribute('aria-selected', 'true');
    await expect(page.getByRole('tabpanel').locator('pre')).toContainText(/GROUP/i);

    // Format lays the query out over 11 lines; Ctrl+Z puts it back.
    await page.getByRole('button', { name: 'Format' }).click();
    await expect(editorLines(page)).toHaveCount(11);
    expect(await editorText(page)).toContain('  SUM(revenue) AS revenue,');
    await editor(page).locator('.view-lines').click();
    await page.keyboard.press('ControlOrMeta+Z');
    await expect(editorLines(page)).toHaveCount(4);

    // History lists the run.
    await resultTab(page, /History/).click();
    await expect(page.getByRole('tabpanel')).toContainText(`${NAME} \u00b7 54 rows`);

    // A new tab starts with the default SQL; picking a run from History puts that SQL in it.
    await page.getByRole('button', { name: 'New query tab' }).click();
    await expect(queryTab(page, 'Query 2')).toHaveAttribute('aria-selected', 'true');
    await expect.poll(() => editorText(page)).toContain('SELECT 1 AS ready;');
    await resultTab(page, /History/).click();
    await page.getByRole('tabpanel').getByRole('button').filter({ hasText: TABLE }).first().click();
    await expect.poll(() => editorText(page)).toContain(`FROM ${TABLE}`);

    // Both tabs survive a reload, each with its own SQL.
    await queryTab(page, 'Query 1').click();
    await setSql(page, 'SELECT 42 AS answer');
    await page.reload();
    await expect(queryTab(page, 'Query 2')).toBeVisible();
    await expect(queryTab(page, 'Query 1')).toHaveAttribute('aria-selected', 'true');
    await expect.poll(() => editorText(page)).toContain('SELECT 42 AS answer');
    await queryTab(page, 'Query 2').click();
    await expect.poll(() => editorText(page)).toContain(`FROM ${TABLE}`);
  });

  test('save a query, find it on Saved Queries, open it in SQL Lab, delete it', async ({ page }) => {
    await signIn(page, AVOCET.slug, AVOCET.admin);
    await openSqlLab(page);
    await chooseDemo(page);
    await setSql(page, `SELECT region, SUM(revenue) AS revenue FROM ${TABLE} GROUP BY region`);

    await page.getByRole('button', { name: 'Save', exact: true }).click();
    const dialog = page.getByRole('dialog', { name: 'Save query' });
    const save = dialog.getByRole('button', { name: 'Save', exact: true });
    await expect(save).toBeDisabled();
    await dialog.getByLabel('Name').fill(SAVED_NAME);
    await expect(save).toBeEnabled();
    await save.click();
    await expect(page.getByRole('status').filter({ hasText: 'Query saved' })).toBeVisible();
    await expect(queryTab(page, SAVED_NAME)).toHaveAttribute('aria-selected', 'true');

    await page.goto(workspaceUrl(AVOCET.slug, '/app/savedqueries'));
    await expect(page.getByRole('heading', { level: 1, name: 'Query library' })).toBeVisible();
    await page.getByLabel('Search name or SQL').fill(String(STAMP));
    const row = page.getByRole('row', { name: new RegExp(SAVED_NAME) });
    await expect(row).toContainText(NAME);
    await expect(page.getByText('1-1 of 1 saved queries', { exact: true })).toBeVisible();

    // Edit its SQL; a cancelled edit doesn't linger the next time the dialog opens.
    const edited = `SELECT region, MAX(revenue) AS best FROM ${TABLE} GROUP BY region`;
    // exact: names match by substring, and "Open in SQL editor" contains "edit".
    await row.getByRole('button', { name: 'Edit', exact: true }).click();
    let edit = page.getByRole('dialog', { name: 'Edit saved query' });
    await expect.poll(() => editorText(page)).toContain('SUM(revenue) AS revenue');
    await setSql(page, 'SELECT 1 AS thrown_away', { escape: false });
    await edit.getByRole('button', { name: 'Cancel' }).click();
    await row.getByRole('button', { name: 'Edit', exact: true }).click();
    edit = page.getByRole('dialog', { name: 'Edit saved query' });
    await expect.poll(() => editorText(page)).toContain('SUM(revenue) AS revenue');
    await setSql(page, edited, { escape: false });
    await edit.getByRole('button', { name: 'Save', exact: true }).click();
    await expect(page.getByRole('status').filter({ hasText: 'Query saved' })).toBeVisible();
    await expect(row).toContainText('MAX(revenue) AS best');

    await row.getByRole('button', { name: 'Open in SQL editor' }).click();
    await page.waitForURL(/\/app\/sqllab$/);
    // Opening from another page always adds a tab (plan 4.10), next to the one the save renamed.
    await expect(queryTab(page, SAVED_NAME)).toHaveCount(2);
    await expect(queryTab(page, SAVED_NAME).last()).toHaveAttribute('aria-selected', 'true');
    await expect.poll(() => editorText(page)).toContain('MAX(revenue) AS best');

    await page.goto(workspaceUrl(AVOCET.slug, '/app/savedqueries'));
    await page.getByLabel('Search name or SQL').fill(String(STAMP));
    await page
      .getByRole('row', { name: new RegExp(SAVED_NAME) })
      .getByRole('button', { name: 'Delete' })
      .click();
    await page.getByRole('dialog').getByRole('button', { name: 'Delete', exact: true }).click();
    await expect(page.getByRole('status').filter({ hasText: 'Saved query deleted' })).toBeVisible();
    await expect(page.getByText('No saved queries match your search.')).toBeVisible();
  });

  test('Query History shows the cards, finds the runs and exports CSV', async ({ page }) => {
    await signIn(page, AVOCET.slug, AVOCET.admin);
    await page.goto(workspaceUrl(AVOCET.slug, '/app/queryhistory'));
    await expect(page.getByRole('heading', { level: 1, name: 'Run history' })).toBeVisible();
    for (const card of ['Total Queries (24h)', 'Avg Execution Time', 'Failure Rate']) {
      await expect(page.getByText(card, { exact: true })).toBeVisible();
    }

    await page.getByLabel('Search run history').fill(TABLE);
    const rows = page.getByRole('row').filter({ hasText: NAME });
    await expect(rows.first()).toBeVisible();
    await expect(rows.first()).toContainText(AVOCET.admin);

    const download = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Export CSV' }).click();
    const file = await download;
    expect(file.suggestedFilename()).toMatch(/\.csv$/);
    const text = readFileSync(await file.path(), 'utf8');
    expect(text).toContain('Status,SQL,User,Email,Source,Schema');
    expect(text).toContain(TABLE);
  });
});

test('phone: the database picker opens as a sheet', async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== 'phone', 'the sheet is the phone layout');
  await signIn(page, AVOCET.slug, AVOCET.admin);
  await page.goto(workspaceUrl(AVOCET.slug, '/app/sqllab'));
  await expect(page.getByRole('button', { name: 'Run Query' })).toBeVisible();
  await page.getByRole('button', { name: 'Source and schema' }).click();
  await expect(page.getByRole('dialog', { name: 'Source and schema' })).toBeVisible();
});
