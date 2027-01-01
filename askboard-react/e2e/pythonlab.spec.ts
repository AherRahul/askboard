/**
 * Python Lab (plan 11, 7 Tests, web).
 *
 * The spec uploads its own CSV connection (the demo sales data: 6 regions x 9 categories x 12 days, so the
 * group-by script returns 54 rows), runs the starter script, stages `sales`, runs the staged and the error
 * scripts, saves an output as a dataset and the script as a saved script, and checks Format and Export. At the
 * end it deletes everything it made: scripts, the dataset, its runs and the connection. Names carry a stamp
 * unique to the run; the table is named after the connection ("pylab sales 123" -> pylab_sales_123).
 */
import { Browser, Page } from '@playwright/test';
import { expect, KESTREL, signIn, test, workspaceUrl } from './helpers';
import { clearLimits } from './limits';
import { apiCall, toast } from './store-board';

const REGIONS = ['North America', 'Europe', 'Asia Pacific', 'Latin America', 'Middle East', 'Africa'];
const CATEGORIES = ['Laptops', 'Phones', 'Tablets', 'Monitors', 'Audio', 'Cameras', 'Wearables', 'Printers', 'Storage'];

/** The demo sales rows SQL Lab's spec and the server tests use. */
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
const NAME = `pylab sales ${STAMP}`;
const TABLE = `pylab_sales_${STAMP}`;
const SCRIPT_NAME = `Revenue by region ${STAMP}`;
const DATASET_NAME = `Revenue By Region ${STAMP}`;

/** A run that reads the staged `sales` frame (6.6). */
const STAGED_SCRIPT = [
  'import pandas as pd',
  '',
  'df = sales.groupby(["region", "category"], as_index=False)["revenue"].sum()',
  'df = df.sort_values("revenue", ascending=False)',
  'lab.output("revenue_by_region", df)',
  'print(df.head())',
  ''
].join('\n');
const ERROR_SCRIPT = 'import pandas as pd\nraise ValueError("no rows for this region")\n';
const UNFORMATTED = "x=1\nif x :\n    print( 'formatted' )\n";

/** A sandbox run includes starting a container: allow for a slow first one. */
const RUN_TIMEOUT = 90_000;

// ── Steps ───────────────────────────────────────────────────────────────────────────────────────

async function signedInPage(browser: Browser): Promise<Page> {
  clearLimits(['rl:login:*']);
  const page = await browser.newPage();
  await signIn(page, KESTREL.slug, KESTREL.admin);
  return page;
}

async function uploadDemo(page: Page): Promise<void> {
  await page.goto(workspaceUrl(KESTREL.slug, '/app/databases'));
  await page.getByRole('button', { name: 'Add source' }).first().click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel('Search sources').fill('csv');
  await dialog.getByRole('button', { name: 'CSV file' }).click();
  await dialog
    .locator('input[type=file]')
    .setInputFiles({ name: 'pylab_sales.csv', mimeType: 'text/csv', buffer: Buffer.from(demoCsv()) });
  await dialog.getByLabel('Name', { exact: true }).fill(NAME);
  await dialog.getByRole('button', { name: 'Connect', exact: true }).click();
  await expect(toast(page, 'Source connected')).toBeVisible();
}

interface IListed {
  data?: { id: number | string; name?: string; created_at?: string }[];
}

/** Everything the run made: saved scripts and datasets (by the stamp), its runs, then the connection. */
async function cleanUp(page: Page, since: string): Promise<void> {
  const scripts = await apiCall<IListed>(page, 'GET', `/api/v2/python-lab/scripts?q=${STAMP}&page_size=100`);
  for (const item of scripts.data ?? []) await apiCall(page, 'DELETE', `/api/v2/python-lab/scripts/${item.id}`);
  const datasets = await apiCall<IListed>(page, 'GET', `/api/v2/datasets?q=${STAMP}&page_size=100`);
  for (const item of datasets.data ?? []) await apiCall(page, 'DELETE', `/api/v2/datasets/${item.id}?cascade=true`);
  const jobs = await apiCall<IListed>(page, 'GET', '/api/v2/python-lab/jobs?page_size=100');
  for (const item of (jobs.data ?? []).filter((job) => (job.created_at ?? '') >= since)) {
    await apiCall(page, 'DELETE', `/api/v2/python-lab/jobs/${item.id}`);
  }
  const connections = await apiCall<IListed>(page, 'GET', '/api/v2/connections?page_size=100');
  for (const item of (connections.data ?? []).filter((connection) => connection.name === NAME)) {
    await apiCall(page, 'DELETE', `/api/v2/connections/${item.id}`);
  }
}

const editor = (page: Page) => page.locator('.monaco-editor').first();
/** The editor's text as shown (Monaco draws spaces as no-break spaces). */
const editorText = async (page: Page): Promise<string> =>
  ((await editor(page).locator('.view-lines').innerText()) ?? '').replace(/\u00a0/g, ' ');

/** Replace the script: select all and type it in one go (no auto-closing, no suggestion accepted). */
async function setCode(page: Page, code: string): Promise<void> {
  await editor(page).locator('.view-lines').click();
  await page.keyboard.press('ControlOrMeta+A');
  await page.keyboard.insertText(code);
  await page.keyboard.press('Escape');
}

/** Ctrl+Enter in the editor (3.21). */
async function runScript(page: Page): Promise<void> {
  await editor(page).locator('.view-lines').click();
  await page.keyboard.press('ControlOrMeta+Enter');
}

const resultTab = (page: Page, name: string | RegExp) =>
  page.getByRole('tablist', { name: 'Result' }).getByRole('tab', { name });
const toolbarButton = (page: Page, name: string) => page.getByRole('button', { name, exact: true }).first();

// ── The test ────────────────────────────────────────────────────────────────────────────────────

test.describe.serial('Python editor with the demo sales data', () => {
  const since = new Date(Date.now() - 1000).toISOString();

  test.beforeAll(async ({ browser }, testInfo) => {
    test.skip(testInfo.project.name === 'phone', 'the editor flows run on the desktop window');
    const page = await signedInPage(browser);
    await uploadDemo(page);
    await page.close();
  });

  test.afterAll(async ({ browser }, testInfo) => {
    if (testInfo.project.name === 'phone') return;
    const page = await signedInPage(browser);
    await cleanUp(page, since);
    await page.close();
  });

  test('stage, run, read the results and log, save, format and export', async ({ page }) => {
    test.setTimeout(6 * 60_000);
    await signIn(page, KESTREL.slug, KESTREL.admin);
    await page.goto(workspaceUrl(KESTREL.slug, '/app/pythonlab'));

    // ── First visit (pythonlab-start.png) ──
    const panel = page.getByRole('complementary', { name: 'DataFrames and sources' });
    await expect(panel.getByText('DataFrames & Sources')).toBeVisible();
    await expect(panel.getByText('Start with a SQL query')).toBeVisible();
    await expect(panel.getByText('No DataFrames staged')).toBeVisible();
    await expect(panel.getByText('0 in Python')).toBeVisible();
    await expect(panel.getByRole('button', { name: /Stage DataFrame/ })).toBeVisible();
    await expect(panel.getByRole('button', { name: /Preview SQL results/ })).toBeVisible();
    for (const name of ['Save', 'Dataset', 'Scripts', 'Format', 'Export']) {
      await expect(toolbarButton(page, name)).toBeVisible();
    }
    await expect(toolbarButton(page, 'Dataset')).toBeDisabled();
    await expect(page.getByRole('tablist', { name: 'Script tabs' }).getByText('Python 1')).toBeVisible();
    await expect(editor(page)).toBeVisible();
    await expect.poll(() => editorText(page)).toContain('lab.output("summary", df)');
    await expect(page.getByRole('button', { name: /^Run Script$/ }).first()).toBeEnabled();
    await expect(
      page.getByText(/Time limit [\d,]+ s · [\d,]+ MB memory · [\d,]+ bytes of code · \d+ runs at a time/)
    ).toBeVisible();
    await expect(resultTab(page, 'Results (0)')).toHaveAttribute('aria-selected', 'true');
    await expect(resultTab(page, /^Execution log$/)).toBeVisible();
    await expect(page.getByText('Ready to run')).toBeVisible();

    // ── The starter script with Ctrl+Enter (pythonlab-ran-sample.png) ──
    await runScript(page);
    await expect(resultTab(page, 'Results (2)')).toBeVisible({ timeout: RUN_TIMEOUT });
    await expect(resultTab(page, 'Execution log (1)')).toBeVisible();
    await expect(page.getByText(/^Took \d+(ms|\.\ds)$/)).toBeVisible();
    await expect(toast(page, 'Run finished: 1 output')).toBeVisible();
    await expect(page.getByText('Rows 1\u20132 of 2')).toBeVisible();
    await expect(page.getByRole('grid', { name: 'Output rows' }).getByText('North', { exact: true })).toBeVisible();

    // ── Stage `sales` (pythonlab-staged-dataframe.png) ──
    await panel.locator('#pylab-source-database').click();
    await page.getByRole('option', { name: NAME }).click();
    await expect(panel.locator('#pylab-source-schema')).toContainText(TABLE);
    await panel.getByLabel('Variable name').fill('sales');
    await panel.getByLabel('SQL query').fill(`SELECT * FROM ${TABLE} LIMIT 500`);
    await panel.getByRole('button', { name: /Stage DataFrame/ }).click();
    await expect(toast(page, 'Staged as sales (also tables["sales"])')).toBeVisible();
    await expect(panel.getByText('1 staged')).toBeVisible();
    await expect(panel.getByText('1 in Python')).toBeVisible();
    await expect(panel.getByText('Add a SQL DataFrame')).toBeVisible();
    await expect(panel.getByLabel('Variable name')).toHaveAttribute('placeholder', 'e.g. df_2');
    const staged = panel.getByRole('listitem', { name: 'sales' });
    await expect(staged).toContainText(`${NAME} · ${TABLE}`);

    // ── Preview SQL (pythonlab-preview-sql.png) ──
    await staged.getByRole('button', { name: 'Run sales' }).click();
    const preview = page.getByRole('dialog', { name: 'SQL query preview' });
    await expect(preview.getByText(/100\+ rows, [\d,]+ ms/)).toBeVisible({ timeout: 30_000 });
    await expect(preview.getByText('In Python as sales')).toBeVisible();
    await preview.getByRole('button', { name: 'Close', exact: true }).first().click();
    await expect(preview).toBeHidden();

    // ── The staged script: 54 rows, 8 log lines (pythonlab-ran-staged.png, -log.png) ──
    await setCode(page, STAGED_SCRIPT);
    await runScript(page);
    await expect(resultTab(page, 'Results (54)')).toBeVisible({ timeout: RUN_TIMEOUT });
    await expect(page.getByText('Rows 1\u201354 of 54')).toBeVisible();
    await expect(resultTab(page, 'Execution log (8)')).toBeVisible();
    // Sorted by revenue, highest first: Africa has the highest prices in the demo data.
    await expect(page.getByRole('grid', { name: 'Output rows' }).getByRole('row').nth(1)).toHaveAccessibleName(
      '1 Africa Storage 14,377.5'
    );
    await resultTab(page, /^Execution log/).click();
    await expect(page.getByText('8 lines', { exact: true })).toBeVisible();
    const consoleLines = page.getByRole('list', { name: 'Console lines' }).getByRole('listitem');
    await expect(consoleLines).toHaveCount(8);
    await expect(consoleLines.first()).toContainText("[system] Loaded table 'sales' (500 rows)");
    await resultTab(page, /^Results/).click();

    // ── Save Dataset (pythonlab-dataset-open.png), then Phase 03's toasts ──
    await expect(toolbarButton(page, 'Dataset')).toBeEnabled();
    await toolbarButton(page, 'Dataset').click();
    const datasetDialog = page.getByRole('dialog', { name: 'Save Dataset' });
    const datasetName = datasetDialog.getByRole('textbox', { name: /Dataset Name/ });
    await expect(datasetName).toHaveValue('Revenue by region');
    await expect(datasetDialog.getByText('54 rows \u2022 3 columns')).toBeVisible();
    await datasetName.fill(DATASET_NAME);
    await datasetDialog.getByRole('button', { name: /Save Dataset/ }).click();
    await expect(toast(page, `Dataset "${DATASET_NAME}" saved successfully!`)).toBeVisible({ timeout: 30_000 });
    await expect(page.getByRole('button', { name: 'Create Chart' })).toBeVisible();

    // ── The error run (pythonlab-error-run.png) ──
    await setCode(page, ERROR_SCRIPT);
    await runScript(page);
    await expect(resultTab(page, /^Execution log \(\d+\)$/)).toHaveAttribute('aria-selected', 'true', {
      timeout: RUN_TIMEOUT
    });
    await expect(page.getByText('[ERROR] ValueError: no rows for this region (line 2)')).toBeVisible();
    await expect(resultTab(page, 'Results (0)')).toBeVisible();
    // Error toasts are alerts, not status messages.
    await expect(page.getByRole('alert').filter({ hasText: 'Run failed: ValueError' })).toBeVisible();
    await resultTab(page, /^Results/).click();
    await expect(page.getByRole('tabpanel', { name: 'Results' }).getByText('Line 2')).toBeVisible();

    // ── Format with Black ──
    await setCode(page, UNFORMATTED);
    await toolbarButton(page, 'Format').click();
    await expect(toast(page, 'Code formatted with Black')).toBeVisible();
    await expect.poll(() => editorText(page)).toContain('print("formatted")');

    // ── Export: a .py file made in the browser ──
    const download = page.waitForEvent('download');
    await toolbarButton(page, 'Export').click();
    expect((await download).suggestedFilename()).toBe('python_1.py');

    // ── Save Python Script (pythonlab-save-open.png) ──
    await toolbarButton(page, 'Save').click();
    const saveDialog = page.getByRole('dialog', { name: 'Save Python Script' });
    const saveButton = saveDialog.getByRole('button', { name: 'Save Script' });
    await expect(saveButton).toBeDisabled();
    await saveDialog.getByPlaceholder('e.g. Daily Revenue Transformation').fill(SCRIPT_NAME);
    await expect(saveButton).toBeEnabled();
    await saveButton.click();
    await expect(toast(page, `Script "${SCRIPT_NAME}" saved`)).toBeVisible();
    await expect(page.getByRole('tablist', { name: 'Script tabs' }).getByText(SCRIPT_NAME)).toBeVisible();

    // ── Saved Python Scripts (pythonlab-scripts-open.png) ──
    await toolbarButton(page, 'Scripts').click();
    const scripts = page.getByRole('dialog', { name: 'Saved Python Scripts' });
    await scripts.getByPlaceholder('Search saved scripts...').fill(`nothing-${STAMP}`);
    await expect(scripts.getByText('No saved scripts found.')).toBeVisible();
    await scripts.getByPlaceholder('Search saved scripts...').fill(String(STAMP));
    await expect(scripts.getByText(SCRIPT_NAME)).toBeVisible();
    await scripts.getByRole('button', { name: 'Close', exact: true }).first().click();
    await expect(scripts).toBeHidden();
  });
});
