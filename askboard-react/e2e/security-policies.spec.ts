/**
 * Row and column security (plan 07, sections 3.10 to 3.13; 7.3 web), in the Heron Labs workspace.
 *
 * The admin uploads the demo sales rows as a CSV connection and makes one SQL dataset on it (through the API, in
 * the page, before the tests); everything is deleted at the end, policies first (a dataset with rules can't be
 * deleted). Names carry the run's stamp so reruns don't clash.
 *
 * 1. The empty page: the tab row with "Who's covered", the header, the search card, the table and Security Health.
 * 2. A row rule through the dialog: the condition builder, a mistyped column with its suggestion, the member role
 *    under "Applies to", "Test as a member", Save; the row, Who's covered, switching it off, deleting it.
 * 3. A column rule: the checklist, Save, the Column-Level Rules tab.
 * 4. The member (no rights to read policies) can't open the page.
 */
import { Browser, Page } from '@playwright/test';
import { expect, HERON, signIn, test, workspaceUrl } from './helpers';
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
const SOURCE = `rls source ${STAMP}`;
const TABLE = `rls_source_${STAMP}`;
const DATASET = `RLS rows ${STAMP}`;
const ROW_RULE = `Europe only ${STAMP}`;
const COLUMN_RULE = `No revenue ${STAMP}`;

// ── Steps ───────────────────────────────────────────────────────────────────────────────────────

async function adminPage(browser: Browser): Promise<Page> {
  clearLimits(['rl:login:*']);
  const page = await browser.newPage();
  await signIn(page, HERON.slug, HERON.admin);
  return page;
}

const toast = (page: Page, text: string | RegExp) => page.getByRole('status').filter({ hasText: text });

async function openPolicies(page: Page): Promise<void> {
  await page.goto(workspaceUrl(HERON.slug, '/app/security-policies'));
  await expect(page.getByRole('heading', { name: 'Access rules', level: 1 })).toBeVisible();
}

/** Pick an option of a select (a Radix trigger found by its label). */
async function choose(page: Page, label: string, option: string | RegExp): Promise<void> {
  await page.getByRole('combobox', { name: label }).click();
  await page.getByRole('option', { name: option }).click();
}

/** The connection and its dataset, made in the page: Node can't resolve *.localhost, the browser can. */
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
      form.append('file', new Blob([csv], { type: 'text/csv' }), 'demo_sales.csv');
      const uploaded = await fetch('/api/v2/connections/upload', {
        method: 'POST',
        headers: { 'X-CSRF-Token': csrf },
        body: form
      });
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
    { source: SOURCE, dataset: DATASET, table: TABLE, csv: demoCsv() }
  );
}

/** Delete what this file made, whatever state a failed run left behind: policies, then the dataset and source. */
async function cleanUp(page: Page): Promise<void> {
  await page.evaluate(
    async ({ stamp, source }) => {
      const refreshed = (await (await fetch('/api/v2/auth/refresh', { method: 'POST' })).json()) as {
        data?: { csrf_token?: string };
      };
      const headers = { 'X-CSRF-Token': refreshed.data?.csrf_token ?? '' };
      const policies = (await (await fetch('/api/v2/security-policies')).json()) as {
        data?: { id: number; name: string }[];
      };
      for (const policy of (policies.data ?? []).filter((item) => item.name.includes(stamp))) {
        await fetch(`/api/v2/security-policies/${policy.id}`, { method: 'DELETE', headers });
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

// ── Tests ───────────────────────────────────────────────────────────────────────────────────────

test.describe.serial('Row and column security', () => {
  test.beforeAll(async ({ browser }, testInfo) => {
    test.skip(testInfo.project.name === 'phone', 'the policy flows run on the desktop window');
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

  test('the page: tabs, header, search, the table and Security Health', async ({ page }) => {
    await signIn(page, HERON.slug, HERON.admin);
    await openPolicies(page);
    const tabs = page.getByRole('navigation', { name: 'Security' });
    await expect(tabs.getByRole('link', { name: 'Access rules' })).toHaveAttribute('aria-current', 'page');
    await expect(page.getByRole('button', { name: "Who's covered" })).toBeVisible();
    await expect(page.getByRole('button', { name: 'New rule' })).toBeVisible();
    await expect(page.getByRole('tab', { name: 'Row-Level Rules' })).toHaveAttribute('aria-selected', 'true');
    for (const header of ['Rule name', 'Target dataset', 'Applied to', 'Status', 'Last modified', 'Actions']) {
      await expect(page.getByRole('columnheader', { name: header })).toBeVisible();
    }
    const health = page.getByRole('complementary', { name: 'Security Health' });
    await expect(health.getByRole('heading', { name: 'Security Health' })).toBeVisible();
    await expect(health.getByText("Rules that can't be applied don't count.")).toBeVisible();

    // A search that matches nothing.
    await page.getByLabel('Search rules').fill(`nothing ${STAMP}`);
    await expect(page.getByText('No access rules found.')).toBeVisible();
    await expect(page.getByText('0 of 0 rules', { exact: true })).toBeVisible();
  });

  test('a row rule: build, check, test as a member, save, who is covered, switch off, delete', async ({ page }) => {
    await signIn(page, HERON.slug, HERON.admin);
    await openPolicies(page);
    await page.getByRole('button', { name: 'New rule' }).click();
    const dialog = page.getByRole('dialog', { name: 'New rule' });
    await expect(dialog.getByText('No one yet. A draft applies to nobody until you pick who it covers.')).toBeVisible();

    // Saving with nothing filled in says what's missing.
    await dialog.getByRole('button', { name: 'Save rule' }).click();
    await expect(dialog.getByText('Give the rule a name.')).toBeVisible();
    await expect(dialog.getByText('Write a condition, or build one from a column.')).toBeVisible();

    await dialog.getByLabel('Rule name').fill(ROW_RULE);
    await expect(dialog.getByText('Give the rule a name.')).toBeHidden();
    await choose(page, 'Target Dataset', DATASET);
    await choose(page, 'Status', 'Active - enforced');

    // Applies to: the member role.
    await dialog.getByRole('button', { name: 'Applies to' }).click();
    await page.getByRole('option', { name: /^member\s?\d+ members?$/ }).click();
    await page.keyboard.press('Escape');
    await expect(dialog.getByText(/^Covers \d+ members? now\.$/)).toBeVisible();

    // A mistyped column: the check names the closest one.
    const condition = dialog.getByLabel('Condition');
    await condition.fill("regon = 'Europe'");
    await expect(dialog.getByText('There\'s no column "regon" in this dataset. Did you mean "region"?')).toBeVisible();

    // The builder writes it instead.
    await condition.fill('');
    await choose(page, 'Column', 'region');
    await dialog.getByLabel('Value', { exact: true }).fill('Europe');
    await dialog.getByRole('button', { name: 'Add', exact: true }).click();
    await expect(condition).toHaveValue("region = 'Europe'");
    await expect(dialog.getByText('This condition can be applied.')).toBeVisible();

    // Test as a member: 108 of the 648 rows (Europe: 12 days of 9 categories).
    await choose(page, 'Member to test as', new RegExp(HERON.member.replace('.', '\\.')));
    await dialog.getByRole('button', { name: "Show what they'd see" }).click();
    await expect(dialog.getByText(new RegExp(`^108 rows of 648 · as .+ · rules applied: ${ROW_RULE}$`))).toBeVisible();

    await dialog.getByRole('button', { name: 'Save rule' }).click();
    await expect(toast(page, 'Rule saved.')).toBeVisible();
    await expect(dialog).toBeHidden();

    const row = page.getByRole('row').filter({ hasText: ROW_RULE });
    await expect(row).toContainText("region = 'Europe'");
    await expect(row).toContainText(DATASET);
    await expect(row).toContainText('Active');

    // Who's covered: the member, limited by the rule.
    await page.getByRole('button', { name: "Who's covered" }).click();
    const covered = page.getByRole('dialog', { name: 'Who the rules limit' });
    await choose(page, 'Dataset', DATASET);
    const memberRow = covered.getByRole('row').filter({ hasText: HERON.member });
    await expect(memberRow).toContainText(ROW_RULE);
    await expect(covered.getByText(/^1 of \d+ members? (is|are) limited$/)).toBeVisible();
    await page.keyboard.press('Escape');

    // Switch it off from the row's actions, then delete it.
    await row.hover();
    await page.getByRole('button', { name: `Switch off ${ROW_RULE}` }).click();
    await expect(toast(page, 'Rule switched off.')).toBeVisible();
    await expect(row).toContainText('Draft');
    await row.hover();
    await page.getByRole('button', { name: `Delete ${ROW_RULE}` }).click();
    const confirm = page.getByRole('dialog', { name: `Delete ${ROW_RULE}?` });
    await expect(confirm.getByText('Members it covers see these rows and columns again.')).toBeVisible();
    await confirm.getByRole('button', { name: 'Delete rule' }).click();
    await expect(toast(page, 'Rule deleted.')).toBeVisible();
    await expect(page.getByRole('row').filter({ hasText: ROW_RULE })).toHaveCount(0);
  });

  test('a column rule hides the columns ticked', async ({ page }) => {
    await signIn(page, HERON.slug, HERON.admin);
    await openPolicies(page);
    await page.getByRole('button', { name: 'New rule' }).click();
    const dialog = page.getByRole('dialog', { name: 'New rule' });
    await dialog.getByLabel('Rule name').fill(COLUMN_RULE);
    await choose(page, 'Rule type', 'Column-level rule');
    await choose(page, 'Target Dataset', DATASET);
    const list = dialog.getByRole('list', { name: 'Columns to hide' });
    await expect(list.getByText('revenue', { exact: true })).toBeVisible();

    await dialog.getByRole('button', { name: 'Save rule' }).click();
    await expect(dialog.getByText('Pick at least one column to hide.')).toBeVisible();
    const revenue = list.getByRole('checkbox', { name: 'revenue', exact: true });
    await revenue.click();
    await expect(revenue).toBeChecked();
    await expect(dialog.getByText('1 selected')).toBeVisible();
    await dialog.getByRole('button', { name: 'Save rule' }).click();
    await expect(toast(page, 'Rule saved.')).toBeVisible();

    // It lists under Column-Level Rules, as a draft that hides revenue.
    await expect(page.getByRole('row').filter({ hasText: COLUMN_RULE })).toHaveCount(0);
    await page.getByRole('tab', { name: 'Column-Level Rules' }).click();
    const row = page.getByRole('row').filter({ hasText: COLUMN_RULE });
    await expect(row).toContainText('Hides: revenue');
    await expect(row).toContainText('Draft');
    await expect(row).toContainText('Nobody');

    // Clicking the row opens it for editing, with its fields.
    await row.getByText(COLUMN_RULE, { exact: true }).click();
    const editing = page.getByRole('dialog', { name: 'Edit rule' });
    await expect(editing.getByLabel('Rule name')).toHaveValue(COLUMN_RULE);
    await editing.getByRole('button', { name: 'Cancel' }).click();
    await expect(editing).toBeHidden();
  });

  test('a member without the right cannot open the page', async ({ page }) => {
    await signIn(page, HERON.slug, HERON.member);
    await page.goto(workspaceUrl(HERON.slug, '/app/security-policies'));
    await expect(page.getByRole('heading', { name: "You can't open Access rules" })).toBeVisible();
  });
});
