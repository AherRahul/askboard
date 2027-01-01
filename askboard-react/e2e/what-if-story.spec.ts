/**
 * What-if parameters and the Story Deck (plan 05 3.10 and 4.12, built in plan 13 part E; Playwright).
 *
 * Runs as the Heron Labs admin on the store board of `store-board.ts`, plus a "Net revenue" bar whose
 * calculated field is `SUM([revenue]) * (1 - {{param.discount}})`. Everything is deleted at the end.
 *
 * 1. The editor's "Parameters" panel adds a Discount slider (0 to 0.5); after Save, moving the slider in view
 *    mode sends the value with the data call and halves Store 42's net revenue; the address keeps it.
 * 2. The Story Deck: "+ Add Slide" twice (the second with a discount), a narrative and a title; "Present" waits
 *    for a save, then plays the story on the view page: the caption, "1 / 2", Right moves on, Esc leaves and
 *    the viewer's own controls are as they were. In view mode a slide card shows that slide's page.
 */
import { Page } from '@playwright/test';
import { expect, HERON, signIn, test, workspaceUrl } from './helpers';
import { clearLimits } from './limits';
import { apiCall, IStoreBoard, makeStoreBoard, removeStoreBoard, storeNames, tile } from './store-board';

const NAMES = storeNames('whatif');
const NET = `Net revenue ${NAMES.stamp}`;
/** Store 42 sells 120 + 121 + 122 + 123. */
const STORE_42 = 486;

const status = (page: Page, text: string) => page.locator('header [aria-live=polite]').filter({ hasText: text });
const discount = (page: Page) => page.getByRole('slider', { name: /Discount/ });

interface ITileRows {
  data: { parameters?: Record<string, unknown>; tiles: { key: string; rows: Record<string, unknown>[] }[] };
}

const store42 = (json: ITileRows) =>
  json.data?.tiles?.flatMap((t) => t.rows ?? []).find((r) => r.store === 'Store 42' && 'net' in r);

/**
 * Waits for the board's data call that ran with this discount and drew the Net revenue bar (tiles come in
 * batches), and gives Store 42's net revenue from it. The reply's `parameters` say which values the server used;
 * the request body can't be read here (the API client sends it as a stream, which Playwright doesn't record).
 */
async function netWhen(page: Page, dashboardId: number, used: number, act: () => Promise<unknown>) {
  const reply = page.waitForResponse(async (response) => {
    if (!response.url().endsWith(`/api/v2/dashboards/${dashboardId}/data`)) return false;
    const json = (await response.json()) as ITileRows;
    return json.data?.parameters?.discount === used && !!store42(json);
  });
  await act();
  return Number(store42((await (await reply).json()) as ITileRows)?.net);
}

const documentOf = <T>(page: Page, slug: string) =>
  apiCall<{ data: T }>(page, 'GET', `/api/v2/dashboards/by-slug/${slug}/document`);

test.describe.serial('What-if parameters and the Story Deck', () => {
  let board: IStoreBoard;

  test.beforeAll(async ({ browser }, testInfo) => {
    test.skip(testInfo.project.name === 'phone', 'the editor runs on the desktop window');
    clearLimits(['rl:login:*']);
    const page = await browser.newPage();
    await signIn(page, HERON.slug, HERON.admin);
    board = await makeStoreBoard(page, HERON.slug, NAMES);
    const datasets = await apiCall<{ data: { id: number; name: string }[] }>(
      page,
      'GET',
      `/api/v2/datasets?q=${NAMES.stamp}&page_size=50`
    );
    const chart = await apiCall<{ data?: { id: number }; error?: unknown }>(page, 'POST', '/api/v2/charts', {
      name: NET,
      chart_type: 'bar',
      dataset_id: datasets.data.find((d) => d.name === NAMES.dataset)?.id,
      config: {
        x: 'store',
        y: ['net'],
        calculatedFields: [{ name: 'net', formula: 'SUM([revenue]) * (1 - {{param.discount}})' }]
      },
      cache_timeout: -1
    });
    expect(chart.data?.id, JSON.stringify(chart.error)).toBeTruthy();
    await page.close();
  });

  test.afterAll(async ({ browser }, testInfo) => {
    if (testInfo.project.name === 'phone') return;
    const page = await browser.newPage();
    await signIn(page, HERON.slug, HERON.admin);
    await removeStoreBoard(page, NAMES);
    await page.close();
  });

  test('the editor adds a Discount slider; moving it in view mode changes the numbers', async ({ page }) => {
    await signIn(page, HERON.slug, HERON.admin);
    await page.goto(workspaceUrl(HERON.slug, `/app/dashboards/${board.slug}/edit`));
    await expect(status(page, 'All changes saved')).toBeVisible();

    // The Net revenue bar from the Add panel.
    await page.locator('[role=tablist]').getByRole('tab', { name: 'Add' }).click();
    await page.getByLabel('Search charts').fill(String(NAMES.stamp));
    await page.getByRole('button', { name: new RegExp(NET) }).click();
    await expect(tile(page, NET)).toBeVisible();

    // "Parameters" opens the panel; a new parameter is a 0 to 100 slider named after the label.
    await page.getByRole('button', { name: /^Parameters/ }).click();
    await expect(page.getByRole('heading', { name: 'What-if parameters' })).toBeVisible();
    await page.getByRole('button', { name: 'Add parameter' }).click();
    const field = (name: string) => page.getByLabel(name, { exact: true });
    await expect(field('Label')).toHaveValue('Parameter 1');
    await field('Label').fill('Discount');
    await expect(field('Key')).toHaveValue('discount');
    await expect(page.getByText('{{param.discount}}', { exact: true })).toBeVisible();
    await field('Max').fill('0.5');
    await field('Max').press('Enter');
    await field('Step').fill('0.1');
    await field('Step').press('Enter');
    await expect(discount(page)).toBeVisible();

    await page.getByRole('button', { name: 'Save', exact: true }).click();
    await expect(status(page, 'All changes saved')).toBeVisible();
    const saved = await documentOf<{ settings: { parameters: unknown[] } }>(page, board.slug);
    expect(saved.data.settings.parameters).toEqual([
      { key: 'discount', label: 'Discount', control: 'slider', type: 'number', min: 0, max: 0.5, step: 0.1, default: 0 }
    ]);

    // View mode: the default first, then half off once the slider rests at 0.5.
    const before = await netWhen(page, board.dashboardId, 0, () =>
      page.goto(workspaceUrl(HERON.slug, `/app/dashboards/${board.slug}`))
    );
    expect(before).toBeCloseTo(STORE_42);
    await expect(tile(page, NET)).toBeVisible();
    const after = await netWhen(page, board.dashboardId, 0.5, async () => {
      await discount(page).focus();
      for (let step = 0; step < 5; step++) await page.keyboard.press('ArrowRight');
    });
    expect(after).toBeCloseTo(STORE_42 / 2);
    await expect(page.getByRole('group', { name: 'What-if parameters' }).getByText('Reset')).toBeVisible();

    // The address keeps the value: a reload asks for the same numbers.
    expect(new URL(page.url()).searchParams.get('f')).toBeTruthy();
    const reloaded = await netWhen(page, board.dashboardId, 0.5, () => page.reload());
    expect(reloaded).toBeCloseTo(STORE_42 / 2);
  });

  test('the Story Deck: slides with a narrative, presented full screen', async ({ page }) => {
    await signIn(page, HERON.slug, HERON.admin);
    await page.goto(workspaceUrl(HERON.slug, `/app/dashboards/${board.slug}/edit`));
    await expect(status(page, 'All changes saved')).toBeVisible();

    await page.getByRole('button', { name: 'Story Deck' }).click();
    await expect(page.getByText('This story has no slides', { exact: false })).toBeVisible();
    await page.getByRole('button', { name: 'Add Slide' }).click();
    await expect(page.getByLabel('Title of slide 1')).toHaveValue('Board');
    await page.getByLabel('Narrative of slide 1').fill('Store 7 leads the North.');

    // The second slide carries a discount moved on the canvas (once the slider rests, the canvas asks again).
    await netWhen(page, board.dashboardId, 0.2, async () => {
      await discount(page).focus();
      for (let step = 0; step < 2; step++) await page.keyboard.press('ArrowRight');
    });
    await page.getByRole('button', { name: 'Add Slide' }).click();
    await page.getByLabel('Title of slide 2').fill('With a discount');

    // "Present" plays the saved story, so it waits for Save.
    await expect(page.getByRole('button', { name: 'Present', exact: true })).toBeDisabled();
    await page.getByRole('button', { name: 'Save', exact: true }).click();
    await expect(status(page, 'All changes saved')).toBeVisible();
    const saved = await documentOf<{ settings: { story: { slides: Record<string, unknown>[] } } }>(page, board.slug);
    expect(saved.data.settings.story.slides.map((s) => [s.title, s.parameters, s.narrative])).toEqual([
      ['Board', {}, 'Store 7 leads the North.'],
      ['With a discount', { discount: 0.2 }, '']
    ]);

    await page.getByRole('button', { name: 'Present', exact: true }).click();
    const show = page.getByRole('dialog', { name: 'Story presentation' });
    await expect(show).toBeVisible();
    await expect(page).toHaveURL(new RegExp(`/app/dashboards/${board.slug}$`));
    await expect(show.getByText('1 / 2', { exact: false })).toBeVisible();
    await expect(show.getByText('Store 7 leads the North.')).toBeVisible();
    await expect(show.locator('[data-tile]').filter({ hasText: NET })).toBeVisible();

    await page.keyboard.press('ArrowRight');
    await expect(show.getByText('2 / 2', { exact: false })).toBeVisible();
    await expect(show.getByText('With a discount')).toBeVisible();
    await expect(show.getByRole('group', { name: 'What-if parameters' }).getByText('0.2')).toBeVisible();

    await page.keyboard.press('Escape');
    await expect(show).toBeHidden();
    // The viewer's own page is as it was: no discount.
    await expect(page.getByRole('group', { name: 'What-if parameters' }).getByText('Reset')).toBeHidden();

    // View mode's Story Deck row: a card shows its slide's page.
    await page.getByRole('button', { name: 'Story Deck' }).click();
    await page.getByRole('button', { name: 'With a discount' }).click();
    await expect(page.getByRole('group', { name: 'What-if parameters' }).getByText('0.2')).toBeVisible();
  });
});
