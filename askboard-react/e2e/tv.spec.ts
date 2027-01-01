/**
 * TV screens (plan 06, 3.14 to 3.19, Tests, Playwright).
 *
 * Runs as the Kestrel Labs admin on the desktop window. A second browser context stands in for the TV: no one
 * signs in there. A store dashboard is made for the file and deleted at the end, with any TV left by a failed
 * run.
 *
 * 1. The TV opens /tv and shows a code. "Add a TV" refuses a wrong code; the right one adds the TV, which
 *    starts playing the dashboard within seconds and shows as "Playing".
 * 2. Pausing it shows "Paused" on the TV at its next heartbeat (once a minute: the TV's clock is
 *    fast-forwarded); playing it again brings the dashboard back.
 * 3. Removing it sends the TV back to a new code.
 */
import { Browser, Locator, Page } from '@playwright/test';
import { expect, KESTREL, rootUrl, signIn, test, workspaceUrl } from './helpers';
import { clearLimits } from './limits';
import { apiCall, bar as storeBar, makeStoreBoard, removeStoreBoard, storeNames, toast } from './store-board';

const NAMES = storeNames('tv');
const TV_NAME = `Lobby ${NAMES.stamp}`;
/** One heartbeat and a little more. */
const NEXT_BEAT = '01:05';

const bar = (page: Page, store: number): Locator => storeBar(page, NAMES, store);

async function signedInPage(browser: Browser): Promise<Page> {
  clearLimits(['rl:login:*']);
  const page = await browser.newPage();
  await signIn(page, KESTREL.slug, KESTREL.admin);
  return page;
}

/** The code on the TV, read from its boxes' label ("Code A B C D E F"). */
async function codeOn(tv: Page): Promise<string> {
  const boxes = tv.getByRole('group', { name: /^Code / });
  await expect(boxes).toBeVisible();
  return ((await boxes.getAttribute('aria-label')) ?? '').replace(/^Code /, '').replace(/ /g, '');
}

/** Deletes the TVs this run made (by the stamp in their names). */
async function removeTvs(page: Page): Promise<void> {
  const screens = await apiCall<{ data?: { id: number; name: string }[] }>(page, 'GET', '/api/v2/tv-screens');
  for (const screen of (screens.data ?? []).filter((item) => item.name.includes(String(NAMES.stamp)))) {
    await apiCall(page, 'DELETE', `/api/v2/tv-screens/${screen.id}`);
  }
}

test.describe.serial('A TV screen', () => {
  test.beforeAll(async ({ browser }, testInfo) => {
    test.skip(testInfo.project.name === 'phone', 'TV screens are set up on the desktop window');
    const page = await signedInPage(browser);
    await makeStoreBoard(page, KESTREL.slug, NAMES);
    await page.close();
  });

  test.afterAll(async ({ browser }, testInfo) => {
    if (testInfo.project.name === 'phone') return;
    const page = await signedInPage(browser);
    await removeTvs(page);
    await removeStoreBoard(page, NAMES);
    await page.close();
  });

  test('add a TV, pause it, play it again, remove it', async ({ page, browser }) => {
    clearLimits(['rl:tv_code:*', 'rl:tv_device:*']);

    // The TV: a fresh browser on /tv, with a clock the test can move forward.
    const room = await browser.newContext({ viewport: { width: 1600, height: 900 } });
    const tv = await room.newPage();
    await tv.clock.install();
    await tv.goto(rootUrl('/tv'));
    await expect(tv.getByRole('heading', { name: 'Askboard on this TV' })).toBeVisible();
    const code = await codeOn(tv);
    expect(code).toMatch(/^[ABCDEFGHJKMNPQRSTUVWXYZ23456789]{6}$/);

    // The admin: Dashboards, "...", TV screens, Add a TV.
    await signIn(page, KESTREL.slug, KESTREL.admin);
    await page.goto(workspaceUrl(KESTREL.slug, '/app/dashboards'));
    await page.getByRole('button', { name: 'More', exact: true }).click();
    await page.getByRole('menuitem', { name: 'TV screens' }).click();
    await expect(page).toHaveURL(/\/app\/dashboards\/tv$/);
    await expect(page.getByRole('heading', { level: 1, name: 'TV screens' })).toBeVisible();
    await page.getByRole('button', { name: 'Add a TV' }).first().click();
    const dialog = page.getByRole('dialog', { name: 'Add a TV' });

    await dialog.getByLabel('Name', { exact: true }).fill(TV_NAME);
    await dialog.getByRole('searchbox').fill(String(NAMES.stamp));
    await dialog
      .getByRole('list', { name: 'Boards to add' })
      .getByRole('button', { name: new RegExp(NAMES.dashboard) })
      .click();
    await expect(dialog.getByRole('list', { name: 'Boards on this TV, in play order' })).toContainText(NAMES.dashboard);

    // A code that isn't on any TV is refused, under the code.
    await dialog.getByLabel('Code on the TV').fill(code === 'ZZZZZZ' ? 'YYYYYY' : 'ZZZZZZ');
    await dialog.getByRole('button', { name: 'Add this TV' }).click();
    await expect(
      dialog.getByRole('alert').filter({ hasText: "That code isn't right or has expired. Check the TV." })
    ).toBeVisible();

    // The TV's own code.
    await dialog.getByLabel('Code on the TV').fill(code);
    await dialog.getByRole('button', { name: 'Add this TV' }).click();
    await expect(toast(page, 'TV added: it starts within seconds')).toBeVisible();
    await expect(dialog).toBeHidden();

    // Within seconds the TV plays the dashboard, every store, with nobody signed in.
    await expect(tv.getByRole('heading', { level: 1, name: NAMES.dashboard })).toBeVisible({ timeout: 15_000 });
    for (const store of [42, 57, 7]) await expect(bar(tv, store)).toBeVisible();
    await expect(tv.getByRole('status')).toContainText('Updated');

    // The admin's list shows it playing (the TV's first heartbeat has come in).
    await page.reload();
    const row = page.getByRole('list', { name: 'TV screens' }).getByRole('listitem').filter({ hasText: TV_NAME });
    await expect(row).toContainText('Playing');
    await expect(row).toContainText('1 board · 30 s a page · every 5 min');

    // Pause: the TV shows it at its next heartbeat.
    const play = row.getByRole('switch', { name: `Play on ${TV_NAME}` });
    await play.click();
    await expect(toast(page, 'TV paused')).toBeVisible();
    await expect(row).toContainText('Paused');
    await tv.clock.fastForward(NEXT_BEAT);
    await expect(tv.getByRole('heading', { name: 'Paused' })).toBeVisible();
    await expect(tv.getByText(TV_NAME)).toBeVisible();
    await expect(bar(tv, 42)).toHaveCount(0);

    // Play again: the dashboard comes back.
    await play.click();
    await expect(toast(page, 'TV playing')).toBeVisible();
    await tv.clock.fastForward(NEXT_BEAT);
    await expect(tv.getByRole('heading', { level: 1, name: NAMES.dashboard })).toBeVisible();
    await expect(bar(tv, 57)).toBeVisible();

    // Remove: the TV goes back to a new code at its next heartbeat.
    await row.getByRole('button', { name: `Options for ${TV_NAME}` }).click();
    await page.getByRole('menuitem', { name: 'Remove' }).click();
    await page.getByRole('dialog', { name: 'Remove this TV?' }).getByRole('button', { name: 'Remove' }).click();
    await expect(toast(page, 'TV removed')).toBeVisible();
    await expect(row).toHaveCount(0);
    await tv.clock.fastForward(NEXT_BEAT);
    await expect(tv.getByRole('heading', { name: 'Askboard on this TV' })).toBeVisible();
    expect(await codeOn(tv)).not.toBe(code);
    expect(await tv.evaluate(() => window.localStorage.getItem('dv:tv:device'))).toBeNull();
    await room.close();
  });
});
