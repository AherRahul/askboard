/**
 * Data Context, Verified Answers and AI Activity (plan 08, sections 3.17 to 3.22; 7.3 web), in the Heron Labs
 * workspace.
 *
 * The admin uploads a small sales CSV as a connection and makes one SQL dataset on it (through the API, in the
 * page, before the tests). Names carry the run's stamp so reruns don't clash; everything is deleted at the end
 * (verified answers, the dataset, the connection - its Data Context goes with it), and the AI setting the third
 * test flips is put back.
 *
 * 1. Data Context: pick the database, read the table's columns and sample values, describe the table and a
 *    column, save with Ctrl+S; after a reload the text is still there and the table is marked described.
 * 2. Verified Answers: the tab on Saved Queries, the add dialog (question, Applies to, SQL in the editor, Run SQL,
 *    Mark as verified), the card, the search, Withdraw, and deleting it.
 * 3. AI Activity: an AI settings change shows as a row; the Kind, Result, Member and Dates filters, and the
 *    Arguments disclosure.
 */
import { Browser, Locator, Page } from '@playwright/test';
import { expect, HERON, signIn, test, workspaceUrl } from './helpers';
import { clearLimits } from './limits';

const REGIONS = ['Africa', 'Asia Pacific', 'Europe', 'Latin America', 'Middle East', 'North America'];
const CATEGORIES = ['Laptops', 'Phones', 'Tablets'];

function salesCsv(): string {
  const lines = ['id,sold_on,region,category,revenue'];
  let id = 0;
  for (let day = 0; day < 2; day++) {
    const soldOn = new Date(Date.UTC(2026, 0, 1 + day)).toISOString().slice(0, 10);
    REGIONS.forEach((region, r) =>
      CATEGORIES.forEach((category, c) => {
        id += 1;
        lines.push(`${id},${soldOn},${region},${category},${1000 + r * 50 + c * 10 + day}`);
      })
    );
  }
  return `${lines.join('\n')}\n`;
}

const STAMP = Date.now();
const SOURCE = `ai context source ${STAMP}`;
const TABLE = `ai_context_source_${STAMP}`;
const DATASET = `AI rows ${STAMP}`;
const QUESTION = `Revenue by region ${STAMP}`;
const DESCRIPTION = `One row per product sold on a day, run ${STAMP}.`;
const REGION_MEANING = 'The sales region the order was booked in.';

const heronUrl = (pathname: string): string => workspaceUrl(HERON.slug, pathname);
const toast = (page: Page, text: string | RegExp) => page.getByRole('status').filter({ hasText: text });

// ── Steps ───────────────────────────────────────────────────────────────────────────────────────

async function adminPage(browser: Browser): Promise<Page> {
  clearLimits(['rl:login:*']);
  const page = await browser.newPage();
  await signIn(page, HERON.slug, HERON.admin);
  return page;
}

/** Pick an option of a select (a Radix trigger found by its label). */
async function choose(page: Page, label: string, option: string | RegExp): Promise<void> {
  await page.getByRole('combobox', { name: label }).click();
  await page.getByRole('option', { name: option }).click();
}

/** One API call made in the page (Node can't resolve *.localhost, the browser can), with the CSRF token. */
async function callApi(
  page: Page,
  method: string,
  path: string,
  body?: unknown
): Promise<{ status: number; data: unknown }> {
  return page.evaluate(
    async ({ method, path, body }) => {
      const refreshed = (await (await fetch('/api/v2/auth/refresh', { method: 'POST' })).json()) as {
        data?: { csrf_token?: string };
      };
      const headers: Record<string, string> = { 'X-CSRF-Token': refreshed.data?.csrf_token ?? '' };
      if (body !== undefined) headers['Content-Type'] = 'application/json';
      const reply = await fetch(path, {
        method,
        headers,
        body: body === undefined ? undefined : JSON.stringify(body)
      });
      const text = await reply.text();
      return { status: reply.status, data: text ? ((JSON.parse(text) as { data?: unknown }).data ?? null) : null };
    },
    { method, path, body }
  );
}

/** The connection and its dataset, made in the page. */
async function setUp(page: Page): Promise<void> {
  await page.evaluate(
    async ({ source, dataset, table, csv }) => {
      const refreshed = (await (await fetch('/api/v2/auth/refresh', { method: 'POST' })).json()) as {
        data?: { csrf_token?: string };
      };
      const csrf = refreshed.data?.csrf_token ?? '';
      const form = new FormData();
      form.append('name', source);
      form.append('db_type', 'csv');
      form.append('file', new Blob([csv], { type: 'text/csv' }), 'sales.csv');
      const uploaded = await fetch('/api/v2/connections/upload', {
        method: 'POST',
        headers: { 'X-CSRF-Token': csrf },
        body: form
      });
      if (!uploaded.ok) throw new Error(`upload: ${uploaded.status} ${await uploaded.text()}`);
      const connection = (await uploaded.json()) as { data?: { id: number } };
      const made = await fetch('/api/v2/datasets', {
        method: 'POST',
        headers: { 'X-CSRF-Token': csrf, 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: dataset,
          connection_id: connection.data?.id,
          source_type: 'sql',
          table_name: null,
          sql_text: `SELECT * FROM ${table}`,
          query_mode: 'direct_query',
          cache_timeout: 0
        })
      });
      if (!made.ok) throw new Error(`dataset: ${made.status} ${await made.text()}`);
    },
    { source: SOURCE, dataset: DATASET, table: TABLE, csv: salesCsv() }
  );
}

/** Delete what this file made, whatever state a failed run left behind: answers, then the dataset and source. */
async function cleanUp(page: Page): Promise<void> {
  await page.evaluate(
    async ({ stamp, source }) => {
      const refreshed = (await (await fetch('/api/v2/auth/refresh', { method: 'POST' })).json()) as {
        data?: { csrf_token?: string };
      };
      const headers = { 'X-CSRF-Token': refreshed.data?.csrf_token ?? '' };
      const answers = (await (await fetch(`/api/v2/verified-answers?q=${stamp}&page_size=100`)).json()) as {
        data?: { id: number; question: string }[];
      };
      for (const answer of (answers.data ?? []).filter((item) => item.question.includes(stamp))) {
        await fetch(`/api/v2/verified-answers/${answer.id}`, { method: 'DELETE', headers });
      }
      const datasets = (await (await fetch(`/api/v2/datasets?q=${stamp}&page_size=100`)).json()) as {
        data?: { id: number }[];
      };
      for (const item of datasets.data ?? []) {
        await fetch(`/api/v2/datasets/${item.id}?cascade=true`, { method: 'DELETE', headers });
      }
      const connections = (await (await fetch('/api/v2/connections?page_size=100')).json()) as {
        data?: { id: number; name: string }[];
      };
      for (const item of (connections.data ?? []).filter((connection) => connection.name === source)) {
        await fetch(`/api/v2/connections/${item.id}`, { method: 'DELETE', headers });
      }
    },
    { stamp: String(STAMP), source: SOURCE }
  );
}

/** Replace the text of the (only) Monaco editor inside `scope`; no Escape, which would close a dialog. */
async function setSql(page: Page, scope: Locator, sql: string): Promise<void> {
  await scope.locator('.monaco-editor .view-lines').click();
  await page.keyboard.press('ControlOrMeta+A');
  await page.keyboard.insertText(sql);
}

// ── Tests ───────────────────────────────────────────────────────────────────────────────────────

test.describe.serial('Data glossary, verified answers and the AI log', () => {
  test.beforeAll(async ({ browser }, testInfo) => {
    test.skip(testInfo.project.name === 'phone', 'the AI context flows run on the desktop window');
    const page = await adminPage(browser);
    await setUp(page);
    await page.close();
  });

  test.afterAll(async ({ browser }, testInfo) => {
    if (testInfo.project.name === 'phone') return;
    const page = await adminPage(browser);
    await cleanUp(page);
    await page.close();
  });

  test('Data Context: read the columns, describe the table, save with Ctrl+S', async ({ page }) => {
    await signIn(page, HERON.slug, HERON.admin);
    await page.goto(heronUrl('/app/data-context'));
    await expect(page.getByRole('heading', { level: 1, name: 'Data glossary' })).toBeVisible();
    await choose(page, 'Source', SOURCE);

    const tables = page.getByRole('complementary', { name: 'Tables and views' });
    await tables.getByRole('button', { name: new RegExp(TABLE) }).click();
    const editor = page.getByRole('region', { name: `Table ${TABLE}` });
    await expect(editor.getByRole('heading', { level: 2, name: TABLE })).toBeVisible();
    await expect(editor.getByText('Columns not read yet')).toBeVisible();

    // Read Columns: the five columns, their types, and a sample of each one's values.
    await page.getByRole('button', { name: 'Fetch columns and sample values' }).click();
    await expect(toast(page, 'Read 5 columns.')).toBeVisible();
    await expect(editor.getByText('5 columns read')).toBeVisible();
    const dictionary = page.getByRole('region', { name: 'Column descriptions' });
    const regionRow = dictionary.getByRole('row').filter({ has: page.getByTitle('region', { exact: true }) });
    await expect(regionRow).toHaveCount(1);
    await expect(regionRow.locator('[title*="Europe"]').first()).toBeVisible();
    await expect(page.getByText('0 of 5 columns documented', { exact: false })).toBeVisible();

    // Describe the table and the region column: the button turns to Save Changes; Ctrl+S saves.
    const save = editor.getByRole('button', { name: /^(Saved|Save Changes|Saving)/ });
    await expect(save).toHaveText(/^Saved/);
    await page.locator('#table-description').fill(DESCRIPTION);
    await dictionary.getByLabel('Display label of region').fill('Sales region');
    await dictionary.getByLabel('Business meaning of region').fill(REGION_MEANING);
    await expect(save).toHaveText(/^Save Changes/);
    await expect(page.getByText('1 of 5 columns documented', { exact: false })).toBeVisible();
    await page.keyboard.press('Control+S');
    await expect(toast(page, 'Saved.')).toBeVisible();
    await expect(save).toHaveText(/^Saved/);
    await expect(save).toBeDisabled();

    // After a reload the text is still there, and the table counts as described.
    await page.reload();
    await choose(page, 'Source', SOURCE);
    await tables.getByRole('button', { name: new RegExp(TABLE) }).click();
    await expect(page.locator('#table-description')).toHaveValue(DESCRIPTION);
    await expect(dictionary.getByLabel('Business meaning of region')).toHaveValue(REGION_MEANING);
    await expect(dictionary.getByLabel('Display label of region')).toHaveValue('Sales region');
    const listed = tables.getByRole('button', { name: new RegExp(TABLE) });
    await expect(listed.getByLabel('Described', { exact: true })).toBeVisible();
  });

  test('Verified Answers: add one through the dialog, find it, withdraw it, delete it', async ({ page }) => {
    await signIn(page, HERON.slug, HERON.admin);
    await page.goto(heronUrl('/app/savedqueries?tab=verified'));
    await expect(page.getByRole('tab', { name: 'Verified Answers' })).toHaveAttribute('aria-selected', 'true');
    await expect(page.getByRole('heading', { level: 2, name: 'Verified answers' })).toBeVisible();

    await page.getByRole('button', { name: 'Add answer' }).first().click();
    const dialog = page.getByRole('dialog', { name: 'Add verified answer' });
    await expect(dialog).toBeVisible();
    await dialog.getByLabel('Question').fill(QUESTION);
    await choose(page, 'Applies to', DATASET);
    await setSql(
      page,
      dialog,
      `SELECT region, SUM(revenue) AS revenue FROM "${DATASET}" GROUP BY region ORDER BY region`
    );

    // Run SQL runs it the way Insight AI would and shows the first rows.
    await dialog.getByRole('button', { name: 'Run SQL' }).click();
    const result = dialog.getByRole('table');
    await expect(result.getByRole('columnheader', { name: 'region' })).toBeVisible();
    await expect(result.getByRole('cell', { name: 'Africa', exact: true })).toBeVisible();
    await expect(dialog.getByText(/^\d+ rows?/)).toBeVisible();

    await dialog.getByLabel('Note').fill('Revenue is the booked amount, before returns.');
    await dialog.getByRole('checkbox', { name: 'Mark as verified' }).check();
    await dialog.getByRole('button', { name: 'Save answer' }).click();
    await expect(toast(page, 'Answer added.')).toBeVisible();
    await expect(dialog).toBeHidden();

    // The card: the question, Verified, and the dataset it applies to; the search finds it.
    await page.getByLabel('Search questions or SQL').fill(String(STAMP));
    const card = page.getByRole('article', { name: QUESTION });
    await expect(card).toBeVisible();
    await expect(card.getByText('Verified', { exact: true })).toBeVisible();
    await expect(card.getByText(DATASET, { exact: true })).toBeVisible();
    await page.getByLabel('Search questions or SQL').fill(`no such answer ${STAMP}`);
    await expect(card).toBeHidden();
    await page.getByLabel('Search questions or SQL').fill(String(STAMP));
    await expect(card).toBeVisible();

    // Withdraw: Not verified; then delete it.
    await card.getByRole('button', { name: 'Withdraw' }).click();
    await expect(toast(page, 'Answer withdrawn.')).toBeVisible();
    await expect(card.getByText('Not verified')).toBeVisible();
    await card.getByRole('button', { name: `Delete "${QUESTION}"` }).click();
    const confirm = page.getByRole('dialog', { name: 'Delete this verified answer?' });
    await confirm.getByRole('button', { name: 'Delete' }).click();
    await expect(toast(page, 'Answer deleted.')).toBeVisible();
    await expect(card).toBeHidden();
  });

  test('AI Activity: a settings change, the filters and the arguments', async ({ page }) => {
    await signIn(page, HERON.slug, HERON.admin);

    // Two AI settings changes (voice flipped and put back) make two "settings" rows.
    const settings = await callApi(page, 'GET', '/api/v2/ai/settings');
    expect(settings.status, 'GET /ai/settings').toBe(200);
    const voice = (settings.data as { assistant: { voice: boolean } }).assistant.voice;
    expect((await callApi(page, 'PUT', '/api/v2/ai/settings', { assistant: { voice: !voice } })).status).toBe(200);
    expect((await callApi(page, 'PUT', '/api/v2/ai/settings', { assistant: { voice } })).status).toBe(200);
    const me = (await callApi(page, 'GET', '/api/v2/me')).data as { user: { first_name: string; email: string } };

    await page.goto(heronUrl('/app/ai-activity'));
    await expect(page.getByRole('heading', { level: 1, name: 'AI log' })).toBeVisible();
    const rows = page.locator('tbody tr').filter({ hasText: 'Changed the AI settings' });

    await choose(page, 'Kind', 'Settings changes');
    await expect(rows.first()).toBeVisible();
    await expect(rows.first()).toContainText(me.user.email);
    await expect(rows.first()).toContainText('Succeeded');

    // Arguments: the changed setting's name, as JSON.
    await rows.first().getByRole('button', { name: 'Arguments' }).click();
    await expect(rows.first().getByRole('button', { name: 'Arguments' })).toHaveAttribute('aria-expanded', 'true');
    await expect(page.locator('tbody pre').first()).toContainText('insight_ai_voice');

    // Result: no settings change was refused.
    await choose(page, 'Result', 'Refused');
    await expect(page.getByText('No AI log entries found.')).toBeVisible();
    await expect(page.getByText('0-0 of 0', { exact: true })).toBeVisible();
    await choose(page, 'Result', 'Any result');
    await expect(rows.first()).toBeVisible();

    // Member: the admin's own rows.
    await choose(page, 'Member', new RegExp(me.user.first_name));
    await expect(rows.first()).toBeVisible();

    // Dates: Today, through the calendar popover. Cancel changes nothing; Apply asks for today's rows only.
    await page.getByRole('button', { name: 'Dates: All dates' }).click();
    const presets = page.getByRole('list', { name: 'Presets' });
    await presets.getByRole('button', { name: 'Today' }).click();
    await page.getByRole('button', { name: 'Cancel' }).click();
    await expect(page.getByRole('button', { name: 'Dates: All dates' })).toBeVisible();
    await page.getByRole('button', { name: 'Dates: All dates' }).click();
    await presets.getByRole('button', { name: 'Today' }).click();
    const asked = page.waitForRequest(
      (request) => request.url().includes('/api/v2/ai/activity?') && new URL(request.url()).searchParams.has('from')
    );
    await page.getByRole('button', { name: 'Apply' }).click();
    const params = new URL((await asked).url()).searchParams;
    expect(params.get('kind')).toBe('settings');
    expect(params.get('from')).not.toBeNull();
    expect(params.get('to')).not.toBeNull();
    await expect(page.getByRole('button', { name: 'Dates: Today' })).toBeVisible();
    await expect(rows.first()).toBeVisible();
  });
});
