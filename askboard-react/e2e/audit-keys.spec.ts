/**
 * Audit Logs and Key Management (plan 07, 3.14 and 3.16; 7.3 web), in the Plover Labs workspace.
 *
 * 1. Key Management: a rotation cadence that is out of range keeps Save off; a changed cadence saves and is put
 *    back; Rotate Now asks first, runs in the background and says how many connections were re-encrypted.
 * 2. Audit Logs: the key settings change shows as an "update" entry; the Action filter, a search with no match,
 *    the Dates presets, the entry's drawer with the changed fields marked, and Export CSV.
 * 3. The member (no right to read the audit log or the keys) can't open either page.
 *
 * Both pages are read in one sign-in each; the key cadence is put back at the end, through the API when a step
 * failed half-way.
 */
import { readFile } from 'node:fs/promises';
import { Page } from '@playwright/test';
import { expect, PLOVER, signIn, test, workspaceUrl } from './helpers';

const ploverUrl = (pathname: string): string => workspaceUrl(PLOVER.slug, pathname);
const tabs = (page: Page) => page.getByRole('navigation', { name: 'Security' });

/** The saved rotation cadence, read from inside the page (Node can't resolve *.localhost). */
async function savedRotationDays(page: Page): Promise<number> {
  return page.evaluate(async () => {
    const reply = await fetch('/api/v2/workspace/keys', { credentials: 'include' });
    return ((await reply.json()) as { data: { rotation_days: number } }).data.rotation_days;
  });
}

async function putRotationDays(page: Page, days: number): Promise<void> {
  const status = await page.evaluate(async (rotationDays) => {
    const refreshed = await fetch('/api/v2/auth/refresh', { method: 'POST', credentials: 'include' });
    const token = ((await refreshed.json()) as { data?: { csrf_token?: string } }).data?.csrf_token ?? '';
    const reply = await fetch('/api/v2/workspace/keys', {
      method: 'PUT',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': token },
      body: JSON.stringify({ rotation_days: rotationDays })
    });
    return reply.status;
  }, days);
  expect(status, 'PUT /workspace/keys').toBe(200);
}

test('Key Management: settings save, then Rotate Now re-encrypts in the background', async ({ page }) => {
  await signIn(page, PLOVER.slug, PLOVER.admin);
  await page.goto(ploverUrl('/app/key-management'));
  await expect(page.getByRole('heading', { level: 1, name: 'Encryption keys' })).toBeVisible();
  await expect(tabs(page).getByRole('link', { name: 'Encryption keys' })).toHaveAttribute('aria-current', 'page');
  for (const card of ['Status', 'Master Key', 'Protected Connections', 'Last Rotation', 'Next Rotation']) {
    await expect(page.getByRole('region', { name: card, exact: true })).toBeVisible();
  }

  const days = page.locator('#key-rotation-days');
  const save = page.getByRole('button', { name: 'Save Settings' });
  const original = Number(await days.inputValue());
  const changed = original === 120 ? 90 : 120;

  try {
    await expect(save).toBeDisabled();
    await days.fill('0');
    await expect(page.getByText(/^Use a value from \d+ to [\d,]+\.$/)).toBeVisible();
    await expect(save).toBeDisabled();

    await days.fill(String(changed));
    await expect(save).toBeEnabled();
    await save.click();
    await expect(page.getByText('Key settings saved.')).toBeVisible();
    await page.reload();
    await expect(days).toHaveValue(String(changed));

    await page.getByRole('button', { name: 'Rotate Now' }).click();
    const dialog = page.getByRole('dialog').or(page.getByRole('alertdialog'));
    await expect(dialog.getByText('Rotate the key now?')).toBeVisible();
    await dialog.getByRole('button', { name: 'Rotate now' }).click();
    // The worker reseals every connection, then the page's 2-second poll sees the rotation finish.
    await expect(page.getByText(/^Key rotated\. \d+ connections? re-encrypted\.$/)).toBeVisible({ timeout: 30_000 });
    await expect(page.getByRole('region', { name: 'Last Rotation', exact: true })).not.toHaveText(
      /^Last Rotation\s*-\s*$/
    );
  } finally {
    if ((await savedRotationDays(page)) !== original) await putRotationDays(page, original);
  }
  await page.reload();
  await expect(days).toHaveValue(String(original));
});

test('Audit Logs: filters, the entry drawer and Export CSV', async ({ page }) => {
  await signIn(page, PLOVER.slug, PLOVER.admin);
  // Two entries of our own: the key cadence changed and put back.
  const original = await savedRotationDays(page);
  await putRotationDays(page, original === 120 ? 90 : 120);
  await putRotationDays(page, original);

  await page.goto(ploverUrl('/app/audit-logs'));
  await expect(page.getByRole('heading', { level: 1, name: 'Audit trail' })).toBeVisible();
  await expect(tabs(page).getByRole('link', { name: 'Audit trail' })).toHaveAttribute('aria-current', 'page');
  const rows = page.getByRole('row').filter({ has: page.getByRole('cell') });
  await expect(rows.first()).toBeVisible();
  await expect(page.getByText(/^[\d,]+ of [\d,]+ events?$/)).toBeVisible();

  // The Action filter: only "update" entries.
  await page.getByRole('combobox', { name: 'Action' }).click();
  await page.getByRole('option', { name: 'update', exact: true }).click();
  await expect(page.getByRole('combobox', { name: 'Action' })).toHaveText('update');
  await expect(rows.first()).toContainText('update');
  await expect(rows.filter({ hasNot: page.getByText('update', { exact: true }) })).toHaveCount(0);

  // The Entity filter narrows to the workspace key.
  await page.getByRole('combobox', { name: 'Entity' }).click();
  await page.getByRole('option', { name: 'Workspace keys', exact: true }).click();
  await expect(rows.first()).toContainText('workspace_key');

  // The drawer: the fields and Before/After, with the changed key marked.
  await rows.first().click();
  const drawer = page.getByRole('dialog');
  await expect(drawer).toBeVisible();
  await expect(drawer.getByText('Before', { exact: true })).toBeVisible();
  await expect(drawer.getByText('After', { exact: true })).toBeVisible();
  await expect(drawer.locator('[data-changed]').first()).toContainText('rotation_days');
  await drawer.getByRole('button', { name: 'Close' }).click();
  await expect(drawer).toBeHidden();

  // Dates: Today keeps today's entries; a search with no match empties the table.
  await page.getByRole('button', { name: /^Dates: / }).click();
  await page.getByRole('option', { name: 'Today' }).click();
  await expect(page.getByRole('button', { name: 'Dates: Today' })).toBeVisible();
  await expect(rows.first()).toContainText('update');
  await page.getByLabel('Search the Audit trail').fill('no-such-entry-anywhere');
  await page.getByLabel('Search the Audit trail').press('Enter');
  await expect(page.getByText('No events match these filters.')).toBeVisible();
  await page.getByLabel('Search the Audit trail').fill('');
  await page.getByRole('button', { name: 'Search', exact: true }).click();
  await expect(rows.first()).toContainText('update');

  // Export CSV downloads the filtered entries.
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('button', { name: 'Export CSV' }).click()
  ]);
  expect(download.suggestedFilename()).toMatch(/\.csv$/);
  const file = await download.path();
  const csv = await readFile(file, 'utf8');
  expect(csv.split(/\r?\n/, 1)[0]).toMatch(/action/i);
  expect(csv).toContain(',update,workspace_key,');
  expect(csv).not.toContain(',login,');
});

test("the member can't open Audit Logs or Key Management", async ({ page }) => {
  await signIn(page, PLOVER.slug, PLOVER.member);
  await page.goto(ploverUrl('/app/audit-logs'));
  await expect(page.getByRole('heading', { name: "You can't open the Audit trail" })).toBeVisible();
  await page.goto(ploverUrl('/app/key-management'));
  await expect(page.getByRole('heading', { name: "You can't open Encryption keys" })).toBeVisible();
});
