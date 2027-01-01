/**
 * Sharing (plan 06, Tests, Playwright).
 *
 * Runs as the Kestrel Labs admin on the desktop window. One CSV connection, one SQL dataset, a Bar chart of
 * revenue by store and a published dashboard with a Region filter are made for the file and deleted at the
 * end. Names carry the run's stamp.
 *
 * The embeds sit in a stand-in for a customer's site, dev/embed-test.html, served by dev/embed-host.mjs on
 * http://localhost:4100 (the trusted site) and http://localhost:4200 (not trusted). That page signs viewer
 * tokens with the embed's secret the way the customer's server would, and answers renewals.
 *
 * 1. An embed shows on its trusted site; the browser refuses it on any other site.
 * 2. Per-viewer rows (the phase's "done when" test): store 42 sees only store 42; [42, 57] sees both; no
 *    token shows the sign-in state; a renewal keeps the page without a reload; an edited token is refused.
 * 3. A public link with "Lock the filters I've set", opened in a fresh context: the locked chip, the value
 *    applied, no sign-in.
 * 4. A public link with a password: the password page, a wrong password, then the dashboard.
 */
import { Browser, Locator, Page } from '@playwright/test';
import { expect, KESTREL, signIn, test, workspaceUrl } from './helpers';
import { clearLimits } from './limits';
import { apiCall, bar as storeBar, makeStoreBoard, removeStoreBoard, storeNames, toast } from './store-board';

const NAMES = storeNames('sharing');
const STAMP = NAMES.stamp;
const DASHBOARD = NAMES.dashboard;
const TRUSTED = 'http://localhost:4100';
const UNTRUSTED = 'http://localhost:4200';

/** A store's bar label inside the chart. */
const bar = (scope: Page | ReturnType<Page['frameLocator']>, store: number): Locator => storeBar(scope, NAMES, store);

async function signedInPage(browser: Browser): Promise<Page> {
  clearLimits(['rl:login:*']);
  const page = await browser.newPage();
  await signIn(page, KESTREL.slug, KESTREL.admin);
  return page;
}

let dashboardId = 0;
let slug = '';

/** The dashboard's view page with the share dialog open on a tab. */
async function openShare(page: Page, tab: 'People' | 'Public links' | 'Embed'): Promise<Locator> {
  await page.goto(workspaceUrl(KESTREL.slug, `/app/dashboards/${slug}`));
  await expect(bar(page, 42)).toBeVisible();
  await page.getByRole('button', { name: 'Share', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: `Share “${DASHBOARD}”` });
  await dialog.getByRole('tab', { name: tab }).click();
  return dialog;
}

/** A new embed for the trusted site, made in the dialog; its card. */
async function newEmbed(page: Page, name: string, perViewer: boolean): Promise<Locator> {
  const dialog = await openShare(page, 'Embed');
  await dialog.getByRole('button', { name: 'New embed' }).click();
  await dialog.getByLabel('Trusted sites: where it may be shown (one per line)').fill(TRUSTED);
  await dialog.getByLabel('Name (only you see it)').fill(name);
  if (perViewer) {
    await dialog.getByRole('switch', { name: 'Limit each viewer to their own rows' }).click();
    await dialog.getByRole('combobox', { name: 'Limit rows by' }).click();
    await page.getByRole('option', { name: /^store_id / }).click();
  }
  await dialog.getByRole('button', { name: 'Create embed' }).click();
  await expect(toast(page, 'Embed created: copy the code into your page')).toBeVisible();
  return dialog.getByRole('article', { name });
}

/** The host page on a site, set up through its address. */
function hostUrl(site: string, settings: Record<string, string>): string {
  return `${site}/dev/embed-test.html?${new URLSearchParams(settings).toString()}`;
}

const embedFrame = (page: Page) => page.frameLocator('#embed');

test.describe.serial('Sharing a store dashboard', () => {
  test.beforeAll(async ({ browser }, testInfo) => {
    test.skip(testInfo.project.name === 'phone', 'the share dialog flows run on the desktop window');
    const page = await signedInPage(browser);
    ({ dashboardId, slug } = await makeStoreBoard(page, KESTREL.slug, NAMES));
    await page.close();
  });

  test.afterAll(async ({ browser }, testInfo) => {
    if (testInfo.project.name === 'phone') return;
    const page = await signedInPage(browser);
    await removeStoreBoard(page, NAMES);
    await page.close();
  });

  test('an embed shows on its trusted site and nowhere else', async ({ page }) => {
    await signIn(page, KESTREL.slug, KESTREL.admin);
    const card = await newEmbed(page, `Site embed ${STAMP}`, false);
    const address = await card.getByLabel('Embed address').inputValue();
    expect(address).toMatch(/\/embed\/dashboards\/[^/]+$/);

    // On the trusted site: the whole dashboard, no sign-in.
    await page.goto(hostUrl(TRUSTED, { embed: address }));
    for (const store of [42, 57, 7]) await expect(bar(embedFrame(page), store)).toBeVisible();

    // On another site the browser refuses the frame (frame-ancestors), so the dashboard never appears.
    await page.goto(hostUrl(UNTRUSTED, { embed: address }));
    await expect
      .poll(
        () =>
          page
            .frames()
            .find((frame) => frame !== page.mainFrame())
            ?.url() ?? '',
        { timeout: 10_000 }
      )
      .toMatch(/^chrome-error:/);
    await expect(embedFrame(page).getByText('Store 42')).toHaveCount(0);
  });

  test('per viewer: each viewer sees only their rows; renewal; refused tokens', async ({ page }) => {
    await signIn(page, KESTREL.slug, KESTREL.admin);
    const card = await newEmbed(page, `Viewer embed ${STAMP}`, true);
    const address = await card.getByLabel('Embed address').inputValue();
    // A new embed shows its secret once, ready to copy.
    const secret = await card.getByLabel('Embed secret').inputValue();
    expect(secret).toMatch(/^[A-Za-z0-9_-]{40,}$/);

    // Store 42's viewer: only store 42.
    await page.goto(hostUrl(TRUSTED, { embed: address, secret, rows: '{"store_id":42}' }));
    await expect(bar(embedFrame(page), 42)).toBeVisible();
    await expect(bar(embedFrame(page), 57)).toHaveCount(0);
    await expect(bar(embedFrame(page), 7)).toHaveCount(0);

    // A viewer with two stores sees both, and not the third.
    await page.goto(hostUrl(TRUSTED, { embed: address, secret, rows: '{"store_id":[42,57]}' }));
    await expect(bar(embedFrame(page), 42)).toBeVisible();
    await expect(bar(embedFrame(page), 57)).toBeVisible();
    await expect(bar(embedFrame(page), 7)).toHaveCount(0);

    // No token: nobody sees anything.
    await page.goto(hostUrl(TRUSTED, { embed: address }));
    await expect(embedFrame(page).getByText('This board needs a sign-in from the site it is shown on.')).toBeVisible();
    await expect(embedFrame(page).getByText('Store 42')).toHaveCount(0);

    // A token edited after signing (store 57 written over 42) is refused.
    await page.goto(hostUrl(TRUSTED, { embed: address, secret, rows: '{"store_id":42}', tamper: '{"store_id":57}' }));
    await expect(embedFrame(page).getByText("This board couldn't confirm who you are. Reload the page.")).toBeVisible();
    await expect(embedFrame(page).getByText('Store 57')).toHaveCount(0);

    // Renewal: a token that lasts 62 seconds is renewed a minute before it runs out, through postMessage,
    // and the page carries on without reloading (a mark left in the frame's window survives).
    await page.goto(hostUrl(TRUSTED, { embed: address, secret, rows: '{"store_id":42}', seconds: '62' }));
    await expect(bar(embedFrame(page), 42)).toBeVisible();
    const frame = page.frames().find((item) => item.url().includes('/embed/dashboards/'));
    expect(frame).toBeTruthy();
    const firstToken = new URL(frame!.url()).hash;
    await frame!.evaluate(() => Object.assign(window, { keptMark: 'still here' }));
    await expect(page.locator('#log')).toContainText('the embed asked for a new token');
    await expect(page.locator('#log')).toContainText('sent a new token');
    // The embed checks the new token with the server, then keeps it in its address for a reload.
    await expect.poll(() => new URL(frame!.url()).hash, { timeout: 10_000 }).not.toBe(firstToken);
    expect(await frame!.evaluate(() => (window as unknown as { keptMark?: string }).keptMark)).toBe('still here');
    await expect(bar(embedFrame(page), 42)).toBeVisible();
    await expect(bar(embedFrame(page), 57)).toHaveCount(0);
  });

  test("a public link with the filters I've set locked, in a fresh browser", async ({ page, browser }) => {
    await signIn(page, KESTREL.slug, KESTREL.admin);
    await page.goto(workspaceUrl(KESTREL.slug, `/app/dashboards/${slug}`));
    await expect(bar(page, 42)).toBeVisible();
    // Region = South on the dashboard, then share it with that value locked.
    await page.getByRole('button', { name: 'Region: All' }).click();
    await page.getByRole('option', { name: /South/ }).click();
    await page.getByRole('button', { name: 'Apply' }).click();
    await expect(page.getByRole('button', { name: 'Region: South' })).toBeVisible();
    await expect(bar(page, 42)).toHaveCount(0);

    await page.getByRole('button', { name: 'Share', exact: true }).click();
    const dialog = page.getByRole('dialog', { name: `Share “${DASHBOARD}”` });
    await dialog.getByRole('tab', { name: 'Public links' }).click();
    await expect(dialog.getByText('No public links yet')).toBeVisible();
    await dialog.getByRole('button', { name: 'New public link' }).click();
    await dialog.getByLabel('Name (only you see it)').fill(`Locked link ${STAMP}`);
    await dialog.getByRole('radio', { name: "Lock the filters I've set" }).check();
    await dialog.getByRole('button', { name: 'Create link' }).click();
    await expect(toast(page, 'Public link created: copy it to share')).toBeVisible();
    const card = dialog.getByRole('article', { name: `Locked link ${STAMP}` });
    await expect(card.getByText('Filters locked')).toBeVisible();
    const address = await card.getByLabel('Public link address').inputValue();

    // Someone with the link, signed out: South only, and the chip can't be changed.
    const visitor = await browser.newContext();
    const guest = await visitor.newPage();
    await guest.goto(address);
    await expect(guest).toHaveURL(address);
    await expect(bar(guest, 57)).toBeVisible();
    await expect(bar(guest, 42)).toHaveCount(0);
    await expect(bar(guest, 7)).toHaveCount(0);
    await expect(guest.getByTitle("Viewers see this value but can't change it.")).toContainText('South');
    await expect(guest.getByRole('button', { name: /^Region:/ })).toHaveCount(0);
    await visitor.close();
  });

  test('a public link with a password', async ({ page, browser }) => {
    await signIn(page, KESTREL.slug, KESTREL.admin);
    const options = await apiCall<{ data: { default_role_id: number } }>(
      page,
      'GET',
      `/api/v2/dashboards/${dashboardId}/share-options`
    );
    const link = await apiCall<{ data?: { url: string }; error?: unknown }>(
      page,
      'POST',
      `/api/v2/dashboards/${dashboardId}/share-links`,
      {
        kind: 'public',
        name: `Password link ${STAMP}`,
        role_id: options.data.default_role_id,
        password: 'harbour-lights',
        filters_mode: 'editable'
      }
    );
    expect(link.data?.url, JSON.stringify(link.error)).toBeTruthy();

    const visitor = await browser.newContext();
    const guest = await visitor.newPage();
    await guest.goto(link.data!.url);
    await expect(guest.getByRole('heading', { name: 'This board is protected' })).toBeVisible();
    await expect(guest.getByText('Enter the password you were given.')).toBeVisible();
    await guest.getByLabel('Password', { exact: true }).fill('not-the-one');
    await guest.getByRole('button', { name: 'Open board' }).click();
    await expect(guest.getByRole('alert').filter({ hasText: "That password isn't right." })).toBeVisible();
    await guest.getByLabel('Password', { exact: true }).fill('harbour-lights');
    await guest.getByRole('button', { name: 'Open board' }).click();
    await expect(bar(guest, 42)).toBeVisible();
    // The unlock lasts for the visit: a reload opens the dashboard straight away.
    await guest.reload();
    await expect(bar(guest, 42)).toBeVisible();
    await visitor.close();
  });
});
