/**
 * Databases (plan 01, 7 Tests, web): upload a CSV and work with its card, connect the local Postgres,
 * the form's rules, and who may open the page.
 *
 * The Postgres test needs the compose stack's `DV_ALLOW_PRIVATE_NETWORKS: "true"` and the `demo`
 * database in the local Postgres (host.docker.internal:5434, user dataviz). Every connection made here
 * has a name unique to the run and is deleted again through the page.
 */
import { readFileSync } from 'node:fs';
import { Page } from '@playwright/test';
import { AVOCET, expect, signIn, test, workspaceUrl } from './helpers';
import { clearLimits } from './limits';

const CSV = 'region,product,units,price,sold_on\nNorth,Tea,10,2.5,2026-01-01\nSouth,Coffee,4,3.75,2026-01-02\nEast,Tea,7,2.5,2026-01-03\n';

// eslint-disable-next-line no-empty-pattern -- Playwright passes fixtures first; this hook needs none
test.beforeEach(({}, testInfo) => {
  test.skip(testInfo.project.name === 'phone', 'the connector flows run on the desktop window');
  clearLimits(['rl:connection_test:*']);
});

async function openDatabases(page: Page): Promise<void> {
  await signIn(page, AVOCET.slug, AVOCET.admin);
  await page.goto(workspaceUrl(AVOCET.slug, '/app/databases'));
  await expect(page.getByRole('heading', { level: 1, name: 'Sources' })).toBeVisible();
}

async function openPicker(page: Page) {
  // The header's button (an empty workspace shows a second one in the list area).
  await page.getByRole('button', { name: 'Add source' }).first().click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByText('Add a source')).toBeVisible();
  return dialog;
}

async function deleteThroughThePage(page: Page, name: string): Promise<void> {
  await page.getByLabel('Search by name, engine or file').fill(name);
  await page.getByRole('button', { name: 'Grid view' }).click();
  await page.getByRole('article', { name }).getByRole('button', { name: 'Delete' }).click();
  const dialog = page.getByRole('alertdialog');
  await expect(dialog.getByText("This removes the connection and its stored credentials. This can't be undone.")).toBeVisible();
  await dialog.getByRole('button', { name: 'Delete', exact: true }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Source deleted' })).toBeVisible();
  await expect(page.getByRole('article', { name })).toHaveCount(0);
}

test('upload a CSV, test it, switch views, filter, search and export', async ({ page }) => {
  const name = `demo sales ${Date.now()}`;
  await openDatabases(page);

  const dialog = await openPicker(page);
  await dialog.getByLabel('Search sources').fill('csv');
  await dialog.getByRole('button', { name: 'CSV file' }).click();
  await expect(dialog.getByText('Drop a CSV file here or browse', { exact: true })).toBeVisible();
  await dialog.locator('input[type=file]').setInputFiles({ name: 'sales.csv', mimeType: 'text/csv', buffer: Buffer.from(CSV) });
  // Name is filled from the file; the trial user typed their own.
  await expect(dialog.getByLabel('Name', { exact: true })).toHaveValue('sales');
  await dialog.getByLabel('Name', { exact: true }).fill(name);
  await dialog.getByRole('button', { name: 'Test connection' }).click();
  await expect(dialog.getByRole('status')).toHaveText('Read 3 rows and 5 columns from sales.csv.');
  await dialog.getByRole('button', { name: 'Connect', exact: true }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Source connected' })).toBeVisible();

  const card = page.getByRole('article', { name });
  await expect(card).toContainText('sales.csv');
  await expect(card).toContainText('NOT TESTED');
  await expect(card).toContainText('CSV file');
  await expect(card).toContainText('Never tested');

  await card.getByRole('button', { name: 'Test connection' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Connection works' })).toBeVisible();
  await expect(card).toContainText('CONNECTED');
  await expect(card).toContainText('Tested just now');

  // Table view: the same data; a click only highlights the row.
  await page.getByRole('button', { name: 'List view' }).click();
  const row = page.getByRole('row', { name: new RegExp(name) });
  await expect(row).toContainText('CONNECTED');
  await row.click();
  await expect(row).toHaveAttribute('aria-selected', 'true');
  await expect(page).toHaveURL(/\/app\/databases$/);

  // Chips and the search.
  await page.getByLabel('Search by name, engine or file').fill(name);
  await expect(page.getByText('1-1 of 1 sources', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Servers', exact: true }).click();
  await expect(page.getByText('No sources match your filters.')).toBeVisible();
  await page.getByRole('button', { name: 'Apps & files', exact: true }).click();
  await expect(row).toBeVisible();
  await page.getByRole('button', { name: 'All', exact: true }).click();

  // Export: the filtered list, with a BOM.
  const downloading = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export CSV' }).click();
  const download = await downloading;
  expect(download.suggestedFilename()).toBe('databases.csv');
  const text = readFileSync(await download.path(), 'utf-8');
  expect(text.startsWith('\uFEFFName,Engine,Status,Datasets,Last checked,Created,File')).toBe(true);
  expect(text).toContain(`${name},CSV file,CONNECTED,0,`);

  await deleteThroughThePage(page, name);
});

test('connect the local Postgres: test banner, Connect, edit', async ({ page }) => {
  const name = `Local demo ${Date.now()}`;
  await openDatabases(page);
  const dialog = await openPicker(page);
  await dialog.getByLabel('Search sources').fill('postgresql');
  await expect(dialog.getByRole('button', { name: 'MySQL' })).toHaveCount(0);
  await dialog.getByRole('button', { name: 'PostgreSQL' }).click();

  await dialog.getByLabel('Name', { exact: true }).fill(name);
  await dialog.getByLabel('Host', { exact: true }).fill('host.docker.internal');
  await dialog.getByLabel('Port', { exact: true }).fill('5434');
  await dialog.getByLabel('Database', { exact: true }).fill('demo');
  await dialog.getByLabel('Username', { exact: true }).fill('dataviz');
  await dialog.getByLabel('Password', { exact: true }).fill('dataviz');
  await dialog.getByRole('button', { name: 'Test connection' }).click();
  const banner = dialog.getByRole('status');
  await expect(banner).toHaveText(/^Connected \(PostgreSQL [\d.]+, \d+ ms\)\. The connection to this server isn't encrypted\./);

  await dialog.getByRole('button', { name: 'Connect', exact: true }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Source connected' })).toBeVisible();
  const card = page.getByRole('article', { name });
  await expect(card).toContainText('CONNECTED');
  await expect(card).toContainText('Tested just now');
  await expect(card).toContainText('PostgreSQL');

  // Edit: the saved password is kept when left blank.
  await card.getByRole('button', { name: 'Edit', exact: true }).click();
  const edit = page.getByRole('dialog');
  await expect(edit.getByRole('heading', { name: `Edit ${name}` })).toBeVisible();
  await expect(edit.getByLabel('Password', { exact: true })).toHaveAttribute('placeholder', 'Leave blank to keep the saved one');
  await expect(edit.getByRole('button', { name: 'Change source' })).toHaveCount(0);
  await edit.getByRole('button', { name: 'Test connection' }).click();
  await expect(edit.getByRole('status')).toHaveText(/^Connected \(PostgreSQL/);
  await edit.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Source updated' })).toBeVisible();
  await expect(card).toContainText('CONNECTED');

  await deleteThroughThePage(page, name);
});

test('the form: Connect waits for required fields, one ADVANCED card opens, Change database, Discard changes?', async ({ page }) => {
  await openDatabases(page);
  const dialog = await openPicker(page);
  await expect(dialog.getByRole('button', { name: /Documents/ })).toBeVisible();
  await dialog.getByLabel('Search sources').fill('mssql');
  await dialog.getByLabel('Search sources').press('Enter');
  await expect(dialog.getByRole('heading', { name: 'Microsoft SQL Server' })).toBeVisible();

  const connect = dialog.getByRole('button', { name: 'Connect', exact: true });
  await expect(connect).toBeDisabled();
  await dialog.getByLabel('Name', { exact: true }).fill('Draft');
  await expect(connect).toBeDisabled();
  await dialog.getByLabel('Host', { exact: true }).fill('db.example.com');
  await expect(connect).toBeEnabled();

  // The SSL mode select shows only with the box ticked.
  await expect(dialog.getByLabel('SSL mode')).toHaveCount(0);
  await dialog.getByText('Encrypt the connection (SSL/TLS)').click();
  await expect(dialog.getByLabel('SSL mode')).toBeVisible();

  await dialog.getByRole('button', { name: /SQL editor/ }).click();
  await expect(dialog.getByText('Available in the SQL editor')).toBeVisible();
  await dialog.getByRole('button', { name: /^Other/ }).click();
  await expect(dialog.getByText('Available in the SQL editor')).toHaveCount(0);
  await expect(dialog.getByText('Passed to SQLAlchemy create_engine as keyword arguments.')).toBeVisible();

  // Esc with typed values asks first.
  await page.keyboard.press('Escape');
  const ask = page.getByRole('dialog', { name: 'Discard changes?' });
  await expect(ask).toBeVisible();
  await ask.getByRole('button', { name: 'Keep editing' }).click();
  await expect(dialog.getByLabel('Host', { exact: true })).toHaveValue('db.example.com');

  await dialog.getByRole('button', { name: 'Change source' }).click();
  await expect(dialog.getByText('Add a source')).toBeVisible();

  // Phase 13: the app connectors open their own form (e2e/app-connectors.spec.ts goes on, in Wren Labs).
  await dialog.getByRole('button', { name: 'Google Sheets' }).click();
  await expect(dialog.getByLabel('Spreadsheet link', { exact: true })).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Connect', exact: true })).toBeDisabled();
});

test('the DOCUMENTS tab and its dialog', async ({ page }) => {
  await openDatabases(page);
  await page.getByRole('tab', { name: 'Documents' }).click();
  await expect(page).toHaveURL(/\?tab=documents$/);
  await expect(page.getByText('Nothing here yet. Start a collection, then add PDF, text or Markdown files to it.')).toBeVisible();
  await page.getByRole('button', { name: 'New collection' }).click();
  const dialog = page.getByRole('dialog', { name: 'Documents for Ask AI' });
  // Phase 13 makes the button work once Name has text (e2e/documents.spec.ts goes on from here, in Wren Labs).
  await expect(dialog.getByRole('button', { name: 'Create and add files' })).toBeDisabled();
  await dialog.getByLabel('Name', { exact: true }).fill('HR policies');
  await expect(dialog.getByRole('button', { name: 'Create and add files' })).toBeEnabled();
  await dialog.getByRole('button', { name: 'Cancel' }).click();
  await page.reload();
  await expect(page.getByRole('tab', { name: 'Documents' })).toHaveAttribute('aria-selected', 'true');
});

test('a member without databases.read gets the "can\'t open" page', async ({ page }) => {
  await signIn(page, AVOCET.slug, AVOCET.member);
  await page.goto(workspaceUrl(AVOCET.slug, '/app/databases'));
  await expect(page.getByRole('heading', { name: "You can't open Sources" })).toBeVisible();
});
