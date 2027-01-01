/**
 * Insight AI (plan 08, 7.3 item 11), in the Kestrel Labs workspace with the scripted stand-in model
 * ("fake-scripted": DV_AI_FAKE_MODEL is on in the dev containers, and it never reaches a provider):
 *
 * 1. Settings > Integrations: the AI services dialog turns the assistant on with the fake model; the change
 *    waits in the Unsaved changes bar, and is there after a reload.
 * 2. A question streams an answer: a table, a chart card, "Sources and steps" naming the dataset, the usage line;
 *    the chat takes the question as its title.
 * 3. Stop ends a long answer with "Stopped.".
 * 4. A question card (ask_user): choosing "Average" continues the same answer.
 * 5. Share and Make private.
 * 6. A dashboard asks first: the approval card opens the Approve AI action page, Reject ends it, and the chat's
 *    card follows.
 *
 * A small store dataset is made for the run (every name carries its stamp) and removed at the end, with the
 * run's conversations; the AI settings are put back as they were.
 */
import { Browser, Page } from '@playwright/test';
import { clearLimits } from './limits';
import { expect, KESTREL, signIn, test, workspaceUrl } from './helpers';
import { apiCall, makeStoreBoard, removeStoreBoard, storeNames, toast } from './store-board';

const names = storeNames('insight');
const kestrelUrl = (pathname: string): string => workspaceUrl(KESTREL.slug, pathname);
const started = new Date().toISOString();

interface IAssistant {
  enabled: boolean;
  provider: string;
  model: string;
}
let savedAssistant: IAssistant | null = null;

async function signedInPage(browser: Browser): Promise<Page> {
  clearLimits(['rl:login:*']);
  const page = await browser.newPage();
  await signIn(page, KESTREL.slug, KESTREL.admin);
  return page;
}

const composer = (page: Page) => page.getByRole('textbox', { name: 'Ask about your data' });
const conversations = (page: Page) => page.getByRole('list', { name: 'Conversations' });

/** Sends a question from the composer and waits for its answer to end. */
async function ask(page: Page, question: string): Promise<void> {
  await composer(page).fill(question);
  await composer(page).press('Enter');
  await expect(page.getByText(question, { exact: true }).first()).toBeVisible();
}

const answerDone = async (page: Page): Promise<void> =>
  expect(page.getByRole('button', { name: 'Send' })).toBeVisible({ timeout: 45_000 });

test.describe.serial('Ask AI with the scripted model', () => {
  test.beforeAll(async ({ browser }, testInfo) => {
    test.skip(testInfo.project.name === 'phone', 'the chat flows run on the desktop window');
    const page = await signedInPage(browser);
    const settings = await apiCall<{ data?: { assistant: IAssistant } }>(page, 'GET', '/api/v2/ai/settings');
    savedAssistant = settings.data?.assistant ?? null;
    // Start from the assistant off, so the dialog is what turns it on.
    await apiCall(page, 'PUT', '/api/v2/ai/settings', { assistant: { enabled: false } });
    await makeStoreBoard(page, KESTREL.slug, names);
    await page.close();
  });

  test.afterAll(async ({ browser }, testInfo) => {
    if (testInfo.project.name === 'phone') return;
    const page = await signedInPage(browser);
    await page.goto(kestrelUrl('/app'));
    const list = await apiCall<{ data?: { id: number; created_at: string }[] }>(
      page,
      'GET',
      '/api/v2/ai/conversations?page=1&page_size=50'
    );
    for (const item of list.data ?? []) {
      if (item.created_at >= started) await apiCall(page, 'DELETE', `/api/v2/ai/conversations/${item.id}`);
    }
    await removeStoreBoard(page, names);
    if (savedAssistant) {
      await apiCall(page, 'PUT', '/api/v2/ai/settings', {
        assistant: { enabled: savedAssistant.enabled, provider: savedAssistant.provider, model: savedAssistant.model }
      });
    }
    await page.close();
  });

  test('Settings: the dialog turns the assistant on with the scripted model', async ({ page }) => {
    await signIn(page, KESTREL.slug, KESTREL.admin);
    await page.goto(kestrelUrl('/app/settings/integrations'));
    await expect(page.getByRole('heading', { name: 'Messaging and AI services' })).toBeVisible();
    const card = page.locator('#setting-ai-services');
    await expect(card.getByRole('heading', { name: 'AI services' })).toBeVisible();
    await card.getByRole('button', { name: 'Configure' }).click();

    const dialog = page.getByRole('dialog', { name: 'Set up AI services' });
    await expect(dialog.getByText('Select AI Provider')).toBeVisible();
    await dialog.getByRole('switch', { name: 'Ask AI assistant' }).click();
    await expect(dialog.getByText('Raw SQL access')).toBeVisible();
    await dialog.getByLabel('Model').fill('');
    // A provider other than Anthropic needs a model.
    await dialog.getByLabel('Provider', { exact: true }).click();
    await page.getByRole('option', { name: 'OpenAI', exact: true }).click();
    await expect(dialog.getByText('Enter a model name.')).toBeVisible();
    await dialog.getByLabel('Model').fill('fake-scripted');
    await expect(dialog.getByText('Enter a model name.')).toBeHidden();
    await dialog.getByRole('button', { name: 'Close', exact: true }).last().click();
    await expect(dialog).toBeHidden();

    const bar = page.getByRole('region', { name: 'Unsaved changes' });
    await bar.getByRole('button', { name: 'Save changes' }).click();
    await expect(toast(page, 'Settings saved')).toBeVisible();
    await expect(bar).toBeHidden();

    await page.reload();
    await card.getByRole('button', { name: 'Configure' }).click();
    await expect(dialog.getByRole('switch', { name: 'Ask AI assistant' })).toHaveAttribute('data-state', 'checked');
    await expect(dialog.getByLabel('Model')).toHaveValue('fake-scripted');
  });

  test('Asking: steps, a table, a chart, Sources and steps and the usage line', async ({ page }) => {
    await signIn(page, KESTREL.slug, KESTREL.admin);
    await page.goto(kestrelUrl('/app/insight-ai'));
    await expect(page.getByRole('heading', { name: 'What would you like to know?' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Which region had the highest revenue?' })).toBeVisible();

    const question = `Show revenue for each store as a chart ${names.stamp}`;
    await ask(page, question);
    await expect(page).toHaveURL(/\/app\/insight-ai\/\d+$/);
    await answerDone(page);

    await expect(page.getByRole('table').first()).toBeVisible();
    await expect(page.locator('figure').first()).toBeVisible();
    await page.getByRole('button', { name: /Sources and steps/ }).click();
    await expect(page.getByText(names.dataset).first()).toBeVisible();
    await expect(page.getByText(/tokens · .*model call/)).toBeVisible();
    // The chat takes the question as its title once the answer ends.
    await expect(conversations(page).getByRole('link', { name: question })).toBeVisible();
  });

  test('Stop ends a long answer', async ({ page }) => {
    await signIn(page, KESTREL.slug, KESTREL.admin);
    await page.goto(kestrelUrl('/app/insight-ai'));
    await ask(page, 'Give me a slow answer please');
    const stop = page.getByRole('button', { name: 'Stop' });
    await expect(stop).toBeVisible();
    await page.waitForTimeout(1500);
    await stop.click();
    await expect(page.getByText('Stopped.')).toBeVisible({ timeout: 15_000 });
    await answerDone(page);
  });

  test('A question card: choosing a figure continues the answer', async ({ page }) => {
    await signIn(page, KESTREL.slug, KESTREL.admin);
    await page.goto(kestrelUrl('/app/insight-ai'));
    await ask(page, 'Which store sold the most?');
    await expect(page.getByText('Which figure should I use?')).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText('Or type your answer below.')).toBeVisible();
    await page.getByRole('button', { name: 'Average', exact: true }).click();
    await answerDone(page);
    await expect(page.getByRole('table').first()).toBeVisible({ timeout: 30_000 });
    await expect(page.getByRole('button', { name: 'Average', exact: true })).toHaveAttribute('aria-pressed', 'true');
  });

  test('Share and Make private', async ({ page }) => {
    await page.context().grantPermissions(['clipboard-read', 'clipboard-write'], { origin: kestrelUrl('') });
    await signIn(page, KESTREL.slug, KESTREL.admin);
    await page.goto(kestrelUrl('/app/insight-ai'));
    await conversations(page).getByRole('link').first().click();
    await page.getByRole('button', { name: 'Share', exact: true }).click();
    await expect(toast(page, 'Shared. Everyone in the workspace can read this chat.')).toBeVisible();
    await page.getByRole('button', { name: 'Make private' }).click();
    await expect(toast(page, 'This chat is private again.')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Share', exact: true })).toBeVisible();
  });

  test('A dashboard asks first: reject it on the approval page', async ({ page }) => {
    await signIn(page, KESTREL.slug, KESTREL.admin);
    await page.goto(kestrelUrl('/app/insight-ai'));
    await ask(page, 'Build a dashboard of store revenue');
    await answerDone(page);
    await expect(page.getByText('Waiting for your approval')).toBeVisible();
    await expect(page.getByText(/Expires in \d\d:\d\d/).first()).toBeVisible();
    const chat = page.url();
    await page.getByRole('button', { name: 'Review and approve' }).click();

    await expect(page.getByRole('heading', { name: 'Approve AI action' })).toBeVisible();
    await expect(page.getByText('pending', { exact: true })).toBeVisible();
    await expect(page.getByText(/Requested by Ask AI/)).toBeVisible();
    await page.getByRole('button', { name: 'Exact request' }).click();
    await expect(page.locator('pre')).toBeVisible();
    // Adding a dashboard asks "Yes, add it" / "No, don't add it" rather than Approve / Reject (plan 08, 3.16).
    await expect(page.getByRole('button', { name: 'Yes, add it' })).toBeVisible();
    await page.getByRole('button', { name: "No, don't add it" }).click();
    await expect(page.getByText('rejected', { exact: true })).toBeVisible();
    await expect(toast(page, 'Rejected - nothing was changed.')).toBeVisible();

    await page.getByRole('link', { name: 'Back to the app' }).click();
    await expect(page).toHaveURL(chat);
    await expect(page.getByText('Rejected', { exact: true })).toBeVisible({ timeout: 15_000 });
  });
});
