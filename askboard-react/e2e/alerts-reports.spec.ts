/**
 * Alerts & reports (plan 10, 3.1 to 3.9), following the KPI alerts recording step by step (3.30), signed in as the
 * Kestrel admin on the desktop window, in New York time like the recording:
 *
 * 1. The page: title, subtitle, the New menu, four stat cards tied to the pills and `?filter=`.
 * 2. New alert on the chart "Revenue by region" (four regions, one under 200,000): the issues box, the condition
 *    built from the chart's columns, Weekdays (Mon-Fri), recipients checked while typing, "Check against the data",
 *    "Send a test" (to Mailpit), Create with "Creating..." and the toast, the new row with "Never triggered" and
 *    "NEXT: ...".
 * 3. Settings > Integrations: a Slack webhook pasted and the dialog closed waits in the Unsaved changes bar
 *    (dropped with Discard: nothing is saved and Slack is never called).
 * 4. The row's actions: delivery log, send now (the email goes to Mailpit), pause and resume, edit, delete.
 *
 * The data (a CSV connection, a dataset and the chart) is made through the API and removed at the end, with any
 * alert a failed run left behind.
 */
import { Browser, Page } from '@playwright/test';
import { expect, KESTREL, newestMailTo, signIn, test, workspaceUrl } from './helpers';
import { clearLimits } from './limits';

const STAMP = Date.now();
const CONNECTION = `alert source ${STAMP}`;
const TABLE = `alert_source_${STAMP}`; // an uploaded file's table is named after its connection
const DATASET = `Alert sales ${STAMP}`;
const CHART = `Revenue by region ${STAMP}`;
const ALERT = `A region's revenue is below 200,000 ${STAMP}`;

/** Revenue per region (two rows each); Asia Pacific's total is the one under 200,000. */
const TOTALS: Record<string, number> = {
  'North America': 310_000,
  Europe: 260_000,
  'Asia Pacific': 180_000,
  'Latin America': 225_000
};

function salesCsv(): string {
  const lines = ['id,region,revenue'];
  let id = 0;
  for (const [region, total] of Object.entries(TOTALS)) {
    lines.push(`${++id},${region},${total - 40_000}`, `${++id},${region},40000`);
  }
  return `${lines.join('\n')}\n`;
}

const kestrelUrl = (pathname: string): string => workspaceUrl(KESTREL.slug, pathname);

/**
 * The newest email to the admin since `since`, from Mailpit. Mailpit's API now and then resets a connection on this
 * machine ("fetch failed: ECONNRESET"); a reset is tried again, a missing email is not.
 */
async function mailSince(since: Date): Promise<string> {
  for (let attempt = 1; ; attempt++) {
    try {
      return await newestMailTo(KESTREL.admin, since);
    } catch (error) {
      if (attempt >= 3 || !(error instanceof TypeError)) throw error;
    }
  }
}
const toast = (page: Page, text: string | RegExp) => page.getByRole('status').filter({ hasText: text });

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
      return (await response.json().catch(() => null)) as T;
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
      form.append('file', new Blob([csv], { type: 'text/csv' }), 'alert_sales.csv');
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

async function signedInPage(browser: Browser): Promise<Page> {
  clearLimits(['rl:login:*']);
  const page = await browser.newPage();
  await signIn(page, KESTREL.slug, KESTREL.admin);
  return page;
}

/** Everything this run made: its alerts first (they name the chart), then the dataset with the chart, then the file. */
async function cleanUp(page: Page): Promise<void> {
  const alerts = await apiCall<{ data?: { id: number }[] }>(page, 'GET', `/api/v2/alerts?q=${STAMP}&page_size=50`);
  for (const item of alerts?.data ?? []) await apiCall(page, 'DELETE', `/api/v2/alerts/${item.id}`);
  const datasets = await apiCall<{ data?: { id: number }[] }>(page, 'GET', `/api/v2/datasets?q=${STAMP}&page_size=50`);
  for (const item of datasets?.data ?? []) await apiCall(page, 'DELETE', `/api/v2/datasets/${item.id}?cascade=true`);
  const connections = await apiCall<{ data?: { id: number; name: string }[] }>(
    page,
    'GET',
    '/api/v2/connections?page_size=100'
  );
  for (const item of (connections?.data ?? []).filter((connection) => connection.name === CONNECTION)) {
    await apiCall(page, 'DELETE', `/api/v2/connections/${item.id}`);
  }
}

/** Pick `option` in the select (a Radix select: a combobox and a listbox of options) labelled `label`. */
async function choose(page: Page, label: string, option: string): Promise<void> {
  await page.getByRole('combobox', { name: label, exact: true }).click();
  await page.getByRole('option', { name: option, exact: true }).click();
}

test.use({ timezoneId: 'America/New_York' });

test.describe.serial('Alerts & reports: the KPI alerts recording', () => {
  test.beforeAll(async ({ browser }, testInfo) => {
    test.skip(testInfo.project.name === 'phone', 'the recording runs on the desktop window');
    const page = await signedInPage(browser);
    const connectionId = await uploadCsv(page, CONNECTION, salesCsv());
    expect(connectionId, 'the CSV connection').toBeTruthy();
    const dataset = await apiCall<{ data?: { id: number }; error?: unknown }>(page, 'POST', '/api/v2/datasets', {
      name: DATASET,
      connection_id: connectionId,
      source_type: 'sql',
      schema_name: null,
      table_name: null,
      sql_text: `SELECT region, revenue FROM ${TABLE}`,
      query_mode: 'direct_query',
      cache_timeout: 0
    });
    expect(dataset.data?.id, JSON.stringify(dataset.error)).toBeTruthy();
    const chart = await apiCall<{ data?: { id: number }; error?: unknown }>(page, 'POST', '/api/v2/charts', {
      name: CHART,
      chart_type: 'bar',
      dataset_id: dataset.data?.id,
      config: { x: 'region', y: ['revenue'], metricAggregations: { revenue: 'sum' } },
      cache_timeout: -1
    });
    expect(chart.data?.id, JSON.stringify(chart.error)).toBeTruthy();
    await page.close();
  });

  test.afterAll(async ({ browser }, testInfo) => {
    if (testInfo.project.name === 'phone') return;
    const page = await signedInPage(browser);
    await cleanUp(page);
    await page.close();
  });

  test.beforeEach(async ({ page }) => {
    await signIn(page, KESTREL.slug, KESTREL.admin);
  });

  test('the page: title, New menu, stat cards and pills', async ({ page }) => {
    await page.goto(kestrelUrl('/app/alerts-reports'));
    await expect(page.getByRole('heading', { level: 1, name: 'Alerts & digests' })).toBeVisible();
    await expect(
      page.getByText('Alerts check your data on a schedule; digests send it to people and channels.')
    ).toBeVisible();

    // The four cards; Alerts is the one picked with no ?filter=.
    for (const label of ['ALERTS', 'ACTIVE ALERTS', 'PAUSED ALERTS', 'DIGESTS']) {
      await expect(page.getByRole('button', { name: new RegExp(`^${label} [\\d,]+$`) })).toBeVisible();
    }
    await expect(page.getByRole('button', { name: /^ALERTS [\d,]+$/ })).toHaveAttribute('aria-pressed', 'true');

    // A pill changes the address and the highlighted card; a card does the same.
    const pills = page.getByRole('group', { name: 'Show' });
    await pills.getByRole('button', { name: 'Paused', exact: true }).click();
    await expect(page).toHaveURL(/[?&]filter=paused/);
    await expect(page.getByRole('button', { name: /^PAUSED ALERTS [\d,]+$/ })).toHaveAttribute('aria-pressed', 'true');
    await page.getByRole('button', { name: /^DIGESTS [\d,]+$/ }).click();
    await expect(page).toHaveURL(/[?&]filter=reports/);
    await pills.getByRole('button', { name: 'Alerts', exact: true }).click();
    await expect(page).not.toHaveURL(/filter=/);

    // A search with no match says so.
    await page.getByLabel('Search alerts and digests').fill(`nothing called this ${STAMP}`);
    await expect(page.getByText('No results. Change the search or the filter and try again.')).toBeVisible();
    await page.getByLabel('Search alerts and digests').fill('');

    // The New menu offers both kinds.
    await page.getByRole('button', { name: 'New', exact: true }).click();
    await expect(page.getByRole('menuitem')).toHaveText(['New alert', 'New digest']);
    await page.keyboard.press('Escape');
  });

  test('a new alert on Revenue by region, checked against the data and created', async ({ page }) => {
    test.setTimeout(90_000);
    await page.goto(kestrelUrl('/app/alerts-reports'));

    // Step 1: New > New alert. The dialog opens with Name focused and the defaults (Email, CSV, daily at 09:00).
    await page.getByRole('button', { name: 'New', exact: true }).click();
    await page.getByRole('menuitem', { name: 'New alert' }).click();
    const dialog = page.getByRole('dialog', { name: 'New alert' });
    await expect(dialog).toBeVisible();
    await expect(dialog.getByLabel('Name', { exact: true })).toBeFocused();
    await expect(dialog.getByRole('combobox', { name: 'Type', exact: true })).toHaveText('Alert');
    await expect(dialog.getByRole('combobox', { name: 'Channel', exact: true })).toHaveText(/^Email/);
    await expect(dialog.getByRole('combobox', { name: 'Dataset', exact: true })).toHaveText('Optional');
    await expect(dialog.getByRole('combobox', { name: 'Chart', exact: true })).toHaveText('Optional');
    await expect(dialog.getByRole('combobox', { name: 'Repeats', exact: true })).toHaveText('Daily');
    await expect(dialog.getByRole('combobox', { name: 'Format', exact: true })).toHaveText('CSV');
    await expect(dialog.getByLabel('Recipients')).toHaveAttribute('placeholder', 'a@x.com, b@x.com');
    const create = dialog.getByRole('button', { name: 'Create', exact: true });
    await expect(create).toBeDisabled();
    await expect(dialog.getByRole('button', { name: 'Check against the data' })).toBeDisabled();
    await expect(dialog.getByRole('button', { name: 'Send a test' })).toBeDisabled();

    // Step 2: the name; the issues box lists the two missing parts, and Create is on.
    await dialog.getByLabel('Name', { exact: true }).fill(ALERT);
    const issues = dialog.getByRole('status', { name: 'Issues' });
    await expect(issues).toContainText('Add at least one recipient so the message reaches someone.');
    await expect(issues).toContainText('Add a condition that says when the alert fires, such as revenue < 1000.');
    await expect(create).toBeEnabled();

    // Step 3: the chart, then "Any row's revenue is below 200000".
    await dialog.getByRole('combobox', { name: 'Chart', exact: true }).click();
    await page.getByLabel('Search charts').fill(String(STAMP));
    await page.getByRole('option', { name: CHART }).click();
    await expect(dialog.getByRole('combobox', { name: `Chart: ${CHART}` })).toBeVisible();
    await dialog.getByRole('button', { name: 'Add a comparison' }).click();
    const row = dialog.getByRole('group', { name: 'Comparison 1' });
    await expect(row.getByRole('combobox', { name: 'Quantifier 1' })).toHaveText("Any row's");
    await choose(page, 'Column 1', 'revenue');
    await choose(page, 'Operator 1', 'is below');
    await row.getByLabel('Value 1').fill('200000');
    await expect(dialog.getByText('Fires when: revenue < 200000')).toBeVisible();

    // Typing it and coming back keeps the condition.
    await dialog.getByRole('button', { name: 'Type it instead' }).click();
    await expect(dialog.getByLabel('Fires when')).toHaveValue('revenue < 200000');
    await dialog.getByRole('button', { name: 'Build it from the columns instead' }).click();
    await expect(dialog.getByText('Fires when: revenue < 200000')).toBeVisible();

    // Step 4: Repeats lists its seven options; Weekdays (Mon-Fri) at 09:00 in New York.
    await dialog.getByRole('combobox', { name: 'Repeats', exact: true }).click();
    await expect(page.getByRole('option')).toHaveText([
      'Every few minutes',
      'Hourly',
      'Daily',
      'Weekdays (Mon-Fri)',
      'Weekly',
      'Monthly',
      'Custom (cron)'
    ]);
    await page.getByRole('option', { name: 'Weekdays (Mon-Fri)' }).click();
    await expect(dialog.getByText('Weekdays at 09:00 (America/New_York)')).toBeVisible();

    // Step 5: recipients are checked while typing; a valid list clears the issue.
    const recipients = dialog.getByLabel('Recipients');
    await recipients.fill('a');
    await expect(dialog.getByText('Invalid email address: a', { exact: true })).toBeVisible();
    await recipients.fill(KESTREL.admin);
    await expect(dialog.getByText('Invalid email address: a', { exact: true })).toBeHidden();
    await expect(issues).toBeHidden();

    // Step 6: Check against the data.
    await dialog.getByRole('button', { name: 'Check against the data' }).click();
    await expect(dialog.getByRole('status', { name: 'Check result' })).toHaveText(
      'It would fire now: 1 row has revenue < 200000 (read 4 rows).'
    );

    // Send a test: one message now, marked as a test, to Mailpit (not part of the recording; 4.7).
    const testSince = new Date();
    await dialog.getByRole('button', { name: 'Send a test' }).click();
    await expect(toast(page, `Test sent to ${KESTREL.admin}`)).toBeVisible({ timeout: 20_000 });
    expect(await mailSince(testSince)).toContain(`[Test] Alert: ${ALERT}`);

    // Step 7: Create shows "Creating...", then the toast; the row is first, never triggered, with its next run.
    await create.click();
    await expect(dialog.getByRole('button', { name: /^(Creating\.\.\.|Create)$/ })).toBeVisible();
    await expect(toast(page, 'Alert created')).toBeVisible();
    await expect(dialog).toBeHidden();
    const first = page.getByRole('row').nth(1);
    await expect(first).toContainText(ALERT);
    await expect(first).toContainText('revenue < 200000 · on');
    await expect(first).toContainText('ACTIVE');
    await expect(first).toContainText('Never triggered');
    await expect(first).toContainText(/NEXT: /);
    await expect(first).toContainText('1 recipient');
  });

  test('a Slack webhook waits in the Unsaved changes bar until saved', async ({ page }) => {
    // Step 8: Settings > Integrations, paste a webhook, close. Discard at the end: nothing is saved.
    await page.goto(kestrelUrl('/app/settings/integrations'));
    const slack = page.locator('#setting-slack');
    await slack.getByRole('button', { name: /^(Connect|Manage) Slack Workspace$/ }).click();
    const dialog = page.getByRole('dialog', { name: 'Configure Slack Webhook' });
    await expect(
      dialog.getByText('Nothing is saved yet. Use Save changes at the bottom of the page to keep these changes.')
    ).toBeVisible();
    await dialog.getByLabel('Slack Webhook URL').fill(`https://hooks.slack.com/services/T0E2E/B0E2E/${STAMP}`);
    await dialog.getByRole('button', { name: 'Close', exact: true }).last().click();
    await expect(dialog).toBeHidden();
    const bar = page.getByRole('region', { name: 'Unsaved changes' });
    await expect(bar).toBeVisible();
    await bar.getByRole('button', { name: 'Discard' }).click();
    await expect(bar).toBeHidden();
  });

  test('the row actions: delivery log, send now, pause and resume, edit, delete', async ({ page }) => {
    test.setTimeout(90_000);
    // Step 9: back on the list.
    await page.goto(kestrelUrl('/app/alerts-reports'));
    const row = page.getByRole('row').filter({ hasText: ALERT });
    await expect(row).toBeVisible();

    // Each action names itself on hover.
    for (const name of ['Delivery log', 'Send now', 'Pause', 'Delete']) {
      await row.getByRole('button', { name, exact: true }).hover();
      await expect(page.getByRole('tooltip', { name })).toBeVisible();
      // Off the row, so the next tooltip opens on its own. Two moves: the tooltip closes on the pointer move after it
      // leaves (a real mouse sends many; Playwright's hover sends one).
      await page.getByRole('heading', { level: 1 }).hover({ position: { x: 10, y: 10 } });
      await page.getByRole('heading', { level: 1 }).hover({ position: { x: 20, y: 12 } });
      await expect(page.getByRole('tooltip')).toHaveCount(0);
    }

    // The delivery log is empty before the first run.
    await row.getByRole('button', { name: 'Delivery log', exact: true }).click();
    const log = page.getByRole('dialog', { name: 'Delivery log' });
    await expect(log).toContainText(ALERT);
    await expect(log.getByText(/^Nothing has run yet\. The first check is /)).toBeVisible();
    await log.getByRole('button', { name: 'Close', exact: true }).last().click();

    // Send now checks at once: it fires, and the email reaches Mailpit's inbox.
    const since = new Date();
    await row.getByRole('button', { name: 'Send now', exact: true }).click();
    await expect(toast(page, /^(Checked: it fired and was sent|Checking .* now)$/)).toBeVisible({ timeout: 20_000 });
    await expect(async () => {
      await page.reload();
      await expect(page.getByRole('row').filter({ hasText: ALERT })).toContainText('SENT');
    }).toPass({ timeout: 30_000 });
    const mail = await mailSince(since);
    expect(mail).toContain(`Alert: ${ALERT}`);
    expect(mail).toContain('It fired: revenue < 200000');
    await row.getByRole('button', { name: 'Delivery log', exact: true }).click();
    await expect(log.getByRole('row').nth(1)).toContainText('Fired');
    await log.getByRole('button', { name: 'Close', exact: true }).last().click();

    // Pause, then resume: the status pill, the toast and the Paused card follow.
    await row.getByRole('button', { name: 'Pause', exact: true }).click();
    await expect(toast(page, 'Alert paused')).toBeVisible();
    await expect(row).toContainText('PAUSED');
    await page.getByRole('button', { name: /^PAUSED ALERTS [\d,]+$/ }).click();
    await expect(page.getByRole('row').filter({ hasText: ALERT })).toBeVisible();
    await page.getByRole('row').filter({ hasText: ALERT }).getByRole('button', { name: 'Resume', exact: true }).click();
    await expect(toast(page, 'Alert resumed')).toBeVisible();
    await page.getByRole('group', { name: 'Show' }).getByRole('button', { name: 'Alerts', exact: true }).click();
    await expect(row).toContainText('ACTIVE');

    // The name opens Edit alert with the saved condition; Save changes waits for a change.
    await row.getByRole('button', { name: ALERT }).click();
    const edit = page.getByRole('dialog', { name: 'Edit alert' });
    await expect(edit.getByRole('combobox', { name: 'Type', exact: true })).toBeDisabled();
    await expect(edit.getByText('Fires when: revenue < 200000')).toBeVisible();
    await expect(edit.getByRole('combobox', { name: 'Repeats', exact: true })).toHaveText('Weekdays (Mon-Fri)');
    const saveChanges = edit.getByRole('button', { name: 'Save changes' });
    await expect(saveChanges).toBeDisabled();
    await edit.getByLabel('Value 1').fill('150000');
    await expect(edit.getByText('Fires when: revenue < 150000')).toBeVisible();
    await saveChanges.click();
    await expect(toast(page, 'Alert saved')).toBeVisible();
    await expect(edit).toBeHidden();
    await expect(row).toContainText('revenue < 150000 · on');

    // Delete asks first.
    await row.getByRole('button', { name: 'Delete', exact: true }).click();
    const confirm = page.getByRole('dialog', { name: `Delete ${ALERT}?` });
    await expect(confirm).toContainText("It stops at once and its delivery log is deleted. This can't be undone.");
    await confirm.getByRole('button', { name: 'Delete', exact: true }).click();
    await expect(toast(page, 'Alert deleted')).toBeVisible();
    await expect(row).toBeHidden();
  });
});
