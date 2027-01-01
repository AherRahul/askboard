/**
 * The app shell: Quick Launcher, User Settings, the phone drawer (plan 00, 7.3 item 14).
 * Uses Kestrel Labs' admin, so it never signs out the people the auth tests use.
 */
import { KESTREL, signIn, workspaceUrl, expect, test } from './helpers';

test.beforeEach(async ({ page }) => {
  await signIn(page, KESTREL.slug, KESTREL.admin);
});

test('Quick Launcher: Ctrl+K opens, typing filters, Enter goes, Ctrl+Enter opens a new tab', async ({ page, context }, testInfo) => {
  test.skip(testInfo.project.name === 'phone', 'keyboard shortcuts are for desktop');

  await page.keyboard.press('Control+k');
  const search = page.getByLabel('Search the workspace');
  await expect(search).toBeFocused();
  await search.fill('sql');
  const results = page.getByRole('listbox', { name: 'Results' });
  await expect(results.getByText('SQL editor', { exact: true })).toBeVisible();
  await expect(results.getByText('Settings', { exact: true })).toHaveCount(0);
  await page.keyboard.press('Enter');
  await page.waitForURL(workspaceUrl(KESTREL.slug, '/app/sqllab'));

  await page.keyboard.press('Control+k');
  await page.getByLabel('Search the workspace').fill('settings');
  const tab = context.waitForEvent('page');
  await page.keyboard.press('Control+Enter');
  const opened = await tab;
  await opened.waitForURL(/\/app\/settings\/general$/);
});

test('User Settings: a new name shows in the top bar', async ({ page }) => {
  const openSettings = async (): Promise<void> => {
    await page.getByRole('button', { name: /^Account:/ }).click();
    await page.getByRole('menuitem', { name: 'User Settings' }).click();
    await expect(page.getByRole('dialog', { name: 'User Settings' })).toBeVisible();
  };

  await openSettings();
  await page.getByLabel('Full name').fill('Maya Iyer-Test');
  await page.getByRole('button', { name: 'Save Changes' }).click();
  await expect(page.getByRole('button', { name: 'Account: Maya Iyer-Test' })).toBeVisible();

  // Put the sample name back.
  await page.keyboard.press('Escape');
  await openSettings();
  await page.getByLabel('Full name').fill('Maya Iyer');
  await page.getByRole('button', { name: 'Save Changes' }).click();
  await expect(page.getByRole('button', { name: 'Account: Maya Iyer' })).toBeVisible();
});

test('phone: the drawer opens the pages and closes behind itself', async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== 'phone', 'phone only');
  await page.getByRole('button', { name: 'Open the menu' }).click();
  const drawer = page.getByRole('dialog', { name: 'Menu' });
  await expect(drawer).toBeVisible();
  await drawer.getByRole('link', { name: 'Settings' }).click();
  await page.waitForURL(workspaceUrl(KESTREL.slug, '/app/settings/general'));
  await expect(drawer).toBeHidden();
});
