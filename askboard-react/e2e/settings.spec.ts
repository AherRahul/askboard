/**
 * Settings > General & regional: the Unsaved changes bar, Discard, Save, and the leave guard
 * (plan 00, 7.3 item 14). Uses Kestrel Labs' admin and puts the saved value back at the end.
 */
import { Page } from '@playwright/test';
import { KESTREL, signIn, workspaceUrl, expect, test } from './helpers';

const bar = (page: Page) => page.getByRole('region', { name: 'Unsaved changes' });
const currency = (page: Page) => page.locator('#currency');

async function pickCurrency(page: Page, code: string): Promise<void> {
  await currency(page).click();
  await page.getByRole('option', { name: new RegExp(`^${code} `) }).click();
}

test.beforeEach(async ({ page }) => {
  await signIn(page, KESTREL.slug, KESTREL.admin);
  await page.goto(workspaceUrl(KESTREL.slug, '/app/settings/general'));
  await expect(currency(page)).toBeVisible();
});

test('change, Discard, change again, Save, and the value survives a reload', async ({ page }) => {
  const original = (await currency(page).textContent())?.slice(0, 3) ?? 'USD';
  const other = original === 'INR' ? 'EUR' : 'INR';

  await pickCurrency(page, other);
  await expect(bar(page)).toBeVisible();
  await bar(page).getByRole('button', { name: 'Discard' }).click();
  await expect(bar(page)).toBeHidden();
  await expect(currency(page)).toHaveText(new RegExp(`^${original}`));

  await pickCurrency(page, other);
  await bar(page).getByRole('button', { name: 'Save changes' }).click();
  await expect(page.getByText('Settings saved')).toBeVisible();
  await expect(bar(page)).toBeHidden();

  await page.reload();
  await expect(currency(page)).toHaveText(new RegExp(`^${other}`));

  // Put the saved value back.
  await pickCurrency(page, original);
  await bar(page).getByRole('button', { name: 'Save changes' }).click();
  await expect(bar(page)).toBeHidden();
});

test('leaving with unsaved changes asks first', async ({ page }) => {
  await pickCurrency(page, 'EUR');
  await page.getByRole('link', { name: /Security & access/ }).click();

  const dialog = page.getByRole('dialog', { name: 'Leave without saving?' });
  await expect(dialog).toBeVisible();
  await dialog.getByRole('button', { name: 'Stay' }).click();
  await expect(page).toHaveURL(/\/app\/settings\/general$/);
  await expect(bar(page)).toBeVisible();

  await page.getByRole('link', { name: /Security & access/ }).click();
  await page.getByRole('dialog', { name: 'Leave without saving?' }).getByRole('button', { name: 'Leave' }).click();
  await expect(page).toHaveURL(/\/app\/settings\/security$/);
});

test('search finds a setting and opens it', async ({ page }) => {
  await page.getByLabel('Search settings').fill('week');
  await page.getByRole('button', { name: /First Day of Week/ }).click();
  await expect(page).toHaveURL(/\/app\/settings\/general#setting-week-start$/);
  await expect(page.locator('#setting-week-start')).toBeInViewport();
});
