/**
 * Settings sections built in phase 07 (plan 07, 3.17 to 3.22; 7.3 web), in the Plover Labs workspace:
 *
 * 1. Governance & guardrails: an out-of-range value keeps Save off, a saved value survives a reload, shortening a
 *    retention asks first.
 * 2. Search settings finds a governance field and opens its section at it; an unknown section says so.
 * 3. Workspace features: switching Key Management off hides its tab and its page says an admin switched it off;
 *    switching it back on brings both back.
 * 4. Appearance & branding: Night, Violet and Compact paint the app for the admin and for a member; a logo
 *    address that isn't https is refused.
 * 5. Danger zone: Plover's admin hasn't been given the rights, so both buttons are off. A freshly signed-up
 *    workspace gets them through the CLI, is suspended (everyone signed out, sign-in refused), reactivated, then
 *    deleted. Plover Labs itself is never suspended or deleted.
 *
 * Every value a test changes is put back at the end, through the API when a step fails half-way.
 */
import { execSync } from 'node:child_process';
import path from 'node:path';
import { Browser, Page } from '@playwright/test';
import { codeFor, expect, PLOVER, rootUrl, signIn, test, workspaceUrl } from './helpers';

const SERVER_DIR = path.resolve(import.meta.dirname, '..', '..', 'askboard-server');

const bar = (page: Page) => page.getByRole('region', { name: 'Unsaved changes' });
const ploverUrl = (pathname: string): string => workspaceUrl(PLOVER.slug, pathname);

/** The support commands the plan keeps off the web (grant rights, reactivate). */
function cli(...args: string[]): void {
  execSync(`docker compose exec -T api python -m app.cli ${args.join(' ')}`, { cwd: SERVER_DIR, stdio: 'pipe' });
}

/**
 * A changing API call made from inside the signed-in page (Node can't resolve *.localhost; the browser can), used
 * to put values back when a step failed. A refresh first gives a CSRF token of its own.
 */
async function apiPut(page: Page, pathname: string, body: unknown): Promise<void> {
  if (!page.url().startsWith(ploverUrl('/'))) await page.goto(ploverUrl('/app'));
  const status = await page.evaluate(
    async ({ pathname, body }) => {
      const refreshed = await fetch('/api/v2/auth/refresh', { method: 'POST', credentials: 'include' });
      const token = ((await refreshed.json()) as { data?: { csrf_token?: string } }).data?.csrf_token ?? '';
      const reply = await fetch(`/api/v2${pathname}`, {
        method: 'PUT',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': token },
        body: JSON.stringify(body)
      });
      return reply.status;
    },
    { pathname, body }
  );
  expect(status, `PUT ${pathname}`).toBe(200);
}

/** The saved workspace settings, key to value. */
async function savedSettings(page: Page): Promise<Record<string, string>> {
  const rows = await page.evaluate(async () => {
    const reply = await fetch('/api/v2/workspace/settings', { credentials: 'include' });
    return ((await reply.json()) as { data: { key: string; value: unknown }[] }).data;
  });
  return Object.fromEntries(rows.map((row) => [row.key, String(row.value)]));
}

// ── 1. Governance & guardrails ──────────────────────────────────────────────────────────────────

test.describe('Governance & guardrails', () => {
  test.beforeEach(async ({ page }) => {
    await signIn(page, PLOVER.slug, PLOVER.admin);
    await page.goto(ploverUrl('/app/settings/governance'));
    await expect(page.getByRole('heading', { name: 'Query limits' })).toBeVisible();
  });

  test('an out-of-range timeout keeps Save off; a changed ceiling saves and survives a reload', async ({ page }) => {
    const timeout = page.locator('#governance-query_timeout_seconds');
    const rows = page.locator('#governance-python_max_result_rows');
    const original = { timeout: await timeout.inputValue(), rows: await rows.inputValue() };
    const changed = String(Number(original.rows) === 100_000 ? 90_000 : 100_000);

    try {
      await timeout.fill('4000');
      await expect(page.getByText('Use a value from 1 to 3,600.')).toBeVisible();
      await expect(timeout).toHaveAttribute('aria-invalid', 'true');
      await expect(bar(page).getByRole('button', { name: 'Save changes' })).toBeDisabled();
      await bar(page).getByRole('button', { name: 'Discard' }).click();
      await expect(timeout).toHaveValue(original.timeout);
      await expect(bar(page)).toBeHidden();

      await rows.fill(changed);
      await bar(page).getByRole('button', { name: 'Save changes' }).click();
      await expect(page.getByText('Settings saved')).toBeVisible();
      await expect(bar(page)).toBeHidden();
      await page.reload();
      await expect(rows).toHaveValue(changed);

      await rows.fill(original.rows);
      await bar(page).getByRole('button', { name: 'Save changes' }).click();
      await expect(bar(page)).toBeHidden();
    } finally {
      const now = await savedSettings(page);
      if (now.python_max_result_rows !== original.rows) {
        await apiPut(page, '/workspace/settings', [{ key: 'python_max_result_rows', value: original.rows }]);
      }
    }
  });

  test('shortening a retention asks first; Cancel keeps the draft unsaved', async ({ page }) => {
    const retention = page.locator('#governance-audit_log_retention_days');
    const original = await retention.inputValue();
    await retention.fill(String(Math.max(1, Number(original) - 30)));
    await bar(page).getByRole('button', { name: 'Save changes' }).click();

    const dialog = page.getByRole('alertdialog').or(page.getByRole('dialog'));
    await expect(dialog.getByText('Shorten retention?')).toBeVisible();
    await dialog.getByRole('button', { name: 'Cancel' }).click();
    await expect(dialog).toBeHidden();
    await expect(bar(page)).toBeVisible();
    await bar(page).getByRole('button', { name: 'Discard' }).click();
    await expect(retention).toHaveValue(original);
    expect((await savedSettings(page)).audit_log_retention_days).toBe(original);
  });
});

// ── 2. Search settings and the section you can't open ──────────────────────────────────────────

test('Search settings opens Governance at the audit retention field; an unknown section says so', async ({ page }) => {
  await signIn(page, PLOVER.slug, PLOVER.admin);
  await page.goto(ploverUrl('/app/settings/general'));
  await page.getByLabel('Search settings').fill('audit trail');
  await page
    .getByRole('list', { name: 'Matching settings' })
    .getByRole('button', { name: /Audit Trail Retention \(days\)/ })
    .click();
  await expect(page).toHaveURL(/\/app\/settings\/governance#setting-audit-retention$/);
  await expect(page.locator('#setting-audit-retention')).toBeInViewport();

  await page.goto(ploverUrl('/app/settings/audit-log'));
  await expect(page.getByRole('alert').filter({ hasText: "This section isn't available to you." })).toBeVisible();
});

// ── 3. Workspace features ───────────────────────────────────────────────────────────────────────

test('switching Key Management off hides its tab and page; switching it on brings them back', async ({ page }) => {
  await signIn(page, PLOVER.slug, PLOVER.admin);
  const tabs = page.getByRole('navigation', { name: 'Security' });
  const keyPart = (): ReturnType<Page['getByRole']> =>
    page.getByRole('switch', { name: 'Encryption keys', exact: true });
  const save = async (): Promise<void> => {
    await page.getByRole('button', { name: 'Save', exact: true }).click();
    await expect(page.getByText('Workspace features saved.')).toBeVisible();
  };

  try {
    await page.goto(ploverUrl('/app/settings/features'));
    await page.getByLabel('Search features').fill('encryption keys');
    await expect(page.getByRole('region', { name: 'Roles & Governance' })).toBeVisible();
    await expect(page.getByRole('region', { name: 'Boards' })).toBeHidden();
    await expect(keyPart()).toBeChecked();
    await keyPart().click();
    await expect(keyPart()).not.toBeChecked();
    await save();

    await page.goto(ploverUrl('/app/audit-logs'));
    await expect(tabs.getByRole('link', { name: 'Audit trail' })).toBeVisible();
    await expect(tabs.getByRole('link', { name: 'Encryption keys' })).toHaveCount(0);
    await page.goto(ploverUrl('/app/key-management'));
    await expect(page.getByText('An admin has switched Encryption keys off for this workspace.')).toBeVisible();

    await page.goto(ploverUrl('/app/settings/features'));
    await keyPart().click();
    await expect(keyPart()).toBeChecked();
    await save();
    await page.goto(ploverUrl('/app/key-management'));
    await expect(page.getByRole('heading', { level: 1, name: 'Encryption keys' })).toBeVisible();
    await expect(tabs.getByRole('link', { name: 'Encryption keys' })).toBeVisible();
  } finally {
    await apiPut(page, '/workspace/features', { switches: { 'roles.key_management': true } });
  }
});

// ── 4. Appearance & branding ────────────────────────────────────────────────────────────────────

const DEFAULT_LOOK = [
  { key: 'ui_theme', value: 'default' },
  { key: 'ui_accent', value: 'default' },
  { key: 'ui_density', value: 'balanced' }
];

/** The member (no right to change settings) signs in on a fresh device and gets the workspace's look. */
async function expectMemberSees(browser: Browser, theme: string, accent: string): Promise<void> {
  const context = await browser.newContext();
  const page = await context.newPage();
  try {
    await signIn(page, PLOVER.slug, PLOVER.member);
    await expect(page.locator('html')).toHaveAttribute('data-dv-theme', theme);
    await expect(page.locator('html')).toHaveAttribute('data-dv-accent', accent);
  } finally {
    await context.close();
  }
}

test('Night, Violet and Compact paint the app for everyone; Paper puts the look back', async ({ page, browser }) => {
  await signIn(page, PLOVER.slug, PLOVER.admin);
  await page.goto(ploverUrl('/app/settings/appearance'));
  const html = page.locator('html');

  try {
    await page.getByRole('radio', { name: 'Night', exact: true }).click();
    await page.getByRole('radio', { name: 'Violet', exact: true }).click();
    await page.getByRole('radio', { name: 'Compact', exact: true }).click();
    await expect(page.getByRole('radio', { name: 'Night', exact: true })).toHaveAttribute('aria-checked', 'true');
    // Not saved yet: only the preview shows the look.
    await expect(html).not.toHaveAttribute('data-dv-theme', 'midnight');

    await bar(page).getByRole('button', { name: 'Save changes' }).click();
    await expect(page.getByText('Settings saved')).toBeVisible();
    await expect(html).toHaveAttribute('data-dv-theme', 'midnight');
    await expect(html).toHaveAttribute('data-dv-accent', 'violet');
    await expect(html).toHaveAttribute('data-dv-density', 'compact');
    expect(await page.evaluate(() => getComputedStyle(document.documentElement).colorScheme)).toBe('dark');

    await expectMemberSees(browser, 'midnight', 'violet');

    // A logo address that isn't https is refused before it is sent.
    const logo = page.locator('#appearance-logo');
    await logo.fill('http://example.com/logo.svg');
    await expect(page.getByText('Use an https:// address of an image.')).toBeVisible();
    await expect(bar(page).getByRole('button', { name: 'Save changes' })).toBeDisabled();
    await bar(page).getByRole('button', { name: 'Discard' }).click();
    await expect(logo).toHaveValue('');

    await page.getByRole('radio', { name: 'Paper', exact: true }).click();
    await page.getByRole('radio', { name: "Theme's own accent", exact: true }).click();
    await page.getByRole('radio', { name: 'Balanced', exact: true }).click();
    await bar(page).getByRole('button', { name: 'Save changes' }).click();
    await expect(html).toHaveAttribute('data-dv-theme', 'default');
    await expect(html).toHaveAttribute('data-dv-density', 'balanced');
    expect(await page.evaluate(() => document.documentElement.style.getPropertyValue('--color-white'))).toBe('');
  } finally {
    await apiPut(page, '/workspace/settings', DEFAULT_LOOK);
  }
});

// ── 5. Danger zone ──────────────────────────────────────────────────────────────────────────────

test("Plover's admin hasn't been given the rights: both buttons are off", async ({ page }) => {
  await signIn(page, PLOVER.slug, PLOVER.admin);
  await page.goto(ploverUrl('/app/settings/danger'));
  await expect(page.getByRole('heading', { name: 'Suspend or delete this workspace' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Suspend Workspace' })).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Delete Workspace' })).toBeDisabled();
  await expect(page.getByText('Only members Askboard support has allowed')).toBeVisible();
});

test('a fresh workspace is suspended, reactivated by support, then deleted', async ({ page }, testInfo) => {
  // Each run signs up one workspace; the desktop project is enough.
  test.skip(testInfo.project.name === 'phone', 'desktop only');
  test.setTimeout(120_000);
  const stamp = Date.now().toString(36);
  const name = `Danger Drill ${stamp}`;
  const slug = `danger-drill-${stamp}`;
  const email = `owner-${stamp}@drill.example`;
  const password = 'Correct-Horse-9';

  await page.goto(rootUrl('/signup'));
  await page.getByLabel('First Name').fill('Tamsin');
  await page.getByLabel('Last Name').fill('Quillby');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Mobile number').fill('98765 43210');
  await page.getByLabel('Workspace name').fill(name);
  await page.getByLabel('Password').fill(password);
  await page.getByRole('checkbox').click();
  const sentAfter = new Date();
  await page.getByRole('button', { name: 'Create Account' }).click();
  await page.getByLabel('6-digit code').fill(await codeFor(email, sentAfter));
  await page.getByRole('button', { name: 'Verify' }).click();
  await page.waitForURL(new RegExp(`${slug}\\.localhost:5173/app$`));

  cli('grant-danger-rights', slug, email);
  await page.goto(workspaceUrl(slug, '/app/settings/danger'));
  await page.getByRole('button', { name: 'Suspend Workspace' }).click();

  const dialog = page.getByRole('dialog', { name: 'Suspend this workspace?' });
  const confirm = dialog.getByRole('button', { name: 'Suspend workspace' });
  await expect(confirm).toBeDisabled();
  await dialog.locator('#danger-reason').fill('Drill: checking the suspend flow.');
  await dialog.locator('#danger-name').fill(name.toLowerCase());
  await expect(confirm).toBeDisabled();
  await dialog.locator('#danger-name').fill(name);
  await confirm.click();

  await page.waitForURL(new RegExp(`${slug}\\.localhost:5173/login`));
  await expect(page.getByText(`${name} is suspended. Everyone was signed out`)).toBeVisible();
  await page.getByLabel('Email address').fill(email);
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByText('This workspace is suspended. Contact your admin.')).toBeVisible();

  cli('reactivate-workspace', slug);
  await signIn(page, slug, email, password);
  await page.goto(workspaceUrl(slug, '/app/settings/danger'));
  await page.getByRole('button', { name: 'Delete Workspace' }).click();
  const deleting = page.getByRole('dialog', { name: 'Delete this workspace for good?' });
  await deleting.locator('#danger-name').fill(name);
  await deleting.locator('#danger-reason').fill('Drill over: removing the test workspace.');
  await deleting.getByRole('button', { name: 'Delete workspace' }).click();
  await page.waitForURL(rootUrl('/login'));
});
