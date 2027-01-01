/**
 * Settings > Integrations (plan 10, 3.10 to 3.13 and 4.11), signed in as the Kestrel admin on the desktop window:
 *
 * 1. The page: the summary line, the four cards with their badges and footers, each dialog's fields and defaults.
 * 2. Staged saves: a Slack webhook typed in the dialog waits in the Unsaved changes bar; Discard drops it, Save
 *    changes stores it, and the webhook is never shown back (the field stays empty, with a mask).
 * 3. Test buttons report the server's answer: a webhook that isn't Slack's is refused before anything is sent,
 *    Test SMTP with no host asks for one, and an SMTP server that doesn't answer is named. Slack and Meta are never
 *    called: WhatsApp's "Test connection" is only checked for being off without a phone number ID and token.
 *
 * Whatever a test saves is put back through the API at the end, also after a failure.
 */
import { Page } from '@playwright/test';
import { expect, KESTREL, signIn, test, workspaceUrl } from './helpers';

const STAMP = Date.now();
const PAGE = workspaceUrl(KESTREL.slug, '/app/settings/integrations');
const WEBHOOK = `https://hooks.slack.com/services/T0E2E/B0E2E/${STAMP}`;
const BAD_WEBHOOK = 'Paste the webhook URL Slack gave you. It starts with https://hooks.slack.com/.';
const STAGED = 'Nothing is saved yet. Use Save changes at the bottom of the page to keep these changes.';
const SUMMARY = /^(\d) of 4 integrations connected for alerts and digests\.$/;

interface ISetting {
  key: string;
  value: string | null;
  is_secret: boolean;
  is_set: boolean;
}

/** An API call from inside the signed-in page (Node can't resolve *.localhost; the browser can). */
async function api<T>(page: Page, method: string, pathname: string, body?: unknown): Promise<T> {
  const reply = await page.evaluate(
    async ({ method, pathname, body }) => {
      const refreshed = await fetch('/api/v2/auth/refresh', { method: 'POST', credentials: 'include' });
      const token = ((await refreshed.json()) as { data?: { csrf_token?: string } }).data?.csrf_token ?? '';
      const response = await fetch(`/api/v2${pathname}`, {
        method,
        credentials: 'include',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': token },
        body: body === undefined ? undefined : JSON.stringify(body)
      });
      return { status: response.status, json: (await response.json().catch(() => null)) as { data?: unknown } | null };
    },
    { method, pathname, body }
  );
  expect(reply.status, `${method} ${pathname}: ${JSON.stringify(reply.json)}`).toBeLessThan(300);
  return reply.json?.data as T;
}

const readSettings = async (page: Page): Promise<Map<string, ISetting>> =>
  new Map((await api<ISetting[]>(page, 'GET', '/workspace/settings')).map((row) => [row.key, row]));

const toast = (page: Page, text: string | RegExp) => page.getByRole('status').filter({ hasText: text });

/** The number in "n of 4 connected integrations...". */
async function connectedCount(page: Page): Promise<number> {
  const text = (await page.getByText(SUMMARY).textContent()) ?? '';
  return Number(SUMMARY.exec(text.trim())?.[1] ?? NaN);
}

async function openCard(page: Page, id: string, title: string, dialogTitle: string) {
  await page
    .locator(`#${id}`)
    .getByRole('button', { name: new RegExp(`^(Connect|Manage|Configure) ${title.replace(/[()]/g, '\\$&')}$`) })
    .click();
  const dialog = page.getByRole('dialog', { name: dialogTitle });
  await expect(dialog).toBeVisible();
  return dialog;
}

test.beforeEach(async ({ page }) => {
  await signIn(page, KESTREL.slug, KESTREL.admin);
});

test('the page: summary, four cards and each dialog’s fields and defaults', async ({ page }) => {
  await page.goto(PAGE);
  await expect(page.getByRole('heading', { name: 'Messaging and AI services' })).toBeVisible();
  await expect(page.getByText(SUMMARY)).toBeVisible();
  await expect(page.getByRole('link', { name: 'Manage sources' })).toHaveAttribute('href', /\/app\/databases$/);
  for (const title of ['WhatsApp Business', 'Slack Workspace', 'Email (SMTP)']) {
    const card = page.getByRole('article', { name: title });
    await expect(card.getByRole('heading', { name: title })).toBeVisible();
    await expect(card.getByText(/^(Connected|Not connected|Not in plan)$/i)).toBeVisible();
  }
  const saved = await readSettings(page);

  // WhatsApp: the fields, "en" by default, and the test off until there's a phone number ID and a token.
  const whatsapp = await openCard(page, 'setting-whatsapp', 'WhatsApp Business', 'Configure WhatsApp Business');
  await expect(whatsapp.getByLabel('Phone number ID')).toBeFocused();
  await expect(whatsapp.getByLabel('Message template (optional)')).toHaveAttribute('placeholder', 'askboard_alert');
  await expect(whatsapp.getByLabel('Template language')).toHaveValue(
    saved.get('whatsapp.template_language')?.value ?? 'en'
  );
  await expect(whatsapp.getByText(STAGED)).toBeVisible();
  if (!saved.get('whatsapp.phone_number_id')?.value && !saved.get('whatsapp.access_token')?.is_set) {
    await expect(whatsapp.getByRole('button', { name: 'Test connection' })).toBeDisabled();
    await whatsapp.getByLabel('Phone number ID').fill('106540352242922');
    await expect(whatsapp.getByRole('button', { name: 'Test connection' })).toBeDisabled(); // still no token
  }
  await whatsapp.getByRole('button', { name: 'Close', exact: true }).last().click();

  // Slack: the webhook field, the optional bot token, and the footnote.
  const slack = await openCard(page, 'setting-slack', 'Slack Workspace', 'Configure Slack Webhook');
  await expect(slack.getByLabel('Slack Webhook URL')).toBeFocused();
  await expect(slack.getByLabel('Bot token (optional)')).toBeVisible();
  await expect(slack.getByText(STAGED)).toBeVisible();
  await slack.getByRole('button', { name: 'Close', exact: true }).last().click();

  // SMTP: port 587 and TLS on unless the workspace saved others.
  const smtp = await openCard(page, 'setting-smtp', 'Email (SMTP)', 'Configure Email (SMTP)');
  await expect(smtp.getByLabel('SMTP Port')).toHaveValue(saved.get('smtp.port')?.value ?? '587');
  if (saved.get('smtp.tls')?.value !== 'false') {
    await expect(smtp.getByRole('switch', { name: 'SMTP TLS' })).toBeChecked();
  }
  await smtp.getByRole('button', { name: 'Close', exact: true }).last().click();

  // Opening and closing changed nothing, except WhatsApp's typed ID: drop it.
  const bar = page.getByRole('region', { name: 'Unsaved changes' });
  if (await bar.isVisible()) await bar.getByRole('button', { name: 'Discard' }).click();
  await expect(bar).toBeHidden();
});

test('a Slack webhook waits for Save changes, Discard drops it, and it is never shown back', async ({ page }) => {
  await page.goto(PAGE);
  const before = await readSettings(page);
  test.skip(
    Boolean(before.get('slack.webhook_url')?.is_set),
    'Kestrel already has a Slack webhook; this test could not put the unknown secret back'
  );
  const bar = page.getByRole('region', { name: 'Unsaved changes' });
  const count = await connectedCount(page);

  try {
    // A wrong address is named in the field and keeps Save off.
    let dialog = await openCard(page, 'setting-slack', 'Slack Workspace', 'Configure Slack Webhook');
    await dialog.getByLabel('Slack Webhook URL').fill('https://example.com/hook');
    await expect(dialog.getByText(BAD_WEBHOOK)).toBeVisible();
    await dialog.getByRole('button', { name: 'Close', exact: true }).last().click();
    await expect(bar).toBeVisible();
    await expect(bar.getByRole('button', { name: 'Save changes' })).toBeDisabled();

    // Discard drops the change: the field is empty again.
    await bar.getByRole('button', { name: 'Discard' }).click();
    await expect(bar).toBeHidden();
    dialog = await openCard(page, 'setting-slack', 'Slack Workspace', 'Configure Slack Webhook');
    await expect(dialog.getByLabel('Slack Webhook URL')).toHaveValue('');

    // A real-looking webhook, closed, waits in the bar; Save changes stores it.
    await dialog.getByLabel('Slack Webhook URL').fill(WEBHOOK);
    await dialog.getByRole('button', { name: 'Close', exact: true }).last().click();
    await expect(page.locator('#setting-slack')).toContainText('Inactive'); // the card shows what is saved
    await bar.getByRole('button', { name: 'Save changes' }).click();
    await expect(toast(page, 'Integrations saved')).toBeVisible();
    await expect(bar).toBeHidden();

    const card = page.getByRole('article', { name: 'Slack Workspace' });
    await expect(card.getByText(/^Connected$/i)).toBeVisible();
    await expect(card).toContainText('Active');
    await expect.poll(() => connectedCount(page)).toBe(count + 1);

    // The webhook never comes back: an empty field with a mask, and only "is set" from the API.
    dialog = await openCard(page, 'setting-slack', 'Slack Workspace', 'Configure Slack Webhook');
    await expect(dialog.getByLabel('Slack Webhook URL')).toHaveValue('');
    await expect(dialog.getByLabel('Slack Webhook URL')).toHaveAttribute('placeholder', '••••••••');
    await expect(dialog.getByText('Leave as is to keep the current webhook URL.')).toBeVisible();
    await dialog.getByRole('button', { name: 'Close', exact: true }).last().click();
    await expect(bar).toBeHidden();
    const after = (await readSettings(page)).get('slack.webhook_url');
    expect(after?.is_set).toBe(true);
    expect(after?.value ?? null).toBeNull();
    expect(JSON.stringify(after)).not.toContain(String(STAMP));
  } finally {
    await api(page, 'PUT', '/workspace/settings', [{ key: 'slack.webhook_url', value: null }]);
  }
});

test('test buttons show the server’s answer without reaching Slack or Meta', async ({ page }) => {
  test.setTimeout(60_000);
  await page.goto(PAGE);
  const bar = page.getByRole('region', { name: 'Unsaved changes' });

  // Slack: a webhook that isn't Slack's is refused before anything is sent.
  const slack = await openCard(page, 'setting-slack', 'Slack Workspace', 'Configure Slack Webhook');
  await slack.getByLabel('Slack Webhook URL').fill('https://example.com/hook');
  await slack.getByRole('button', { name: 'Send Test Message' }).click();
  await expect(slack.getByRole('status').filter({ hasText: BAD_WEBHOOK })).toBeVisible();
  await slack.getByRole('button', { name: 'Close', exact: true }).last().click();

  // SMTP: no host, then a host that doesn't answer (port 1 on the API's own machine).
  const smtp = await openCard(page, 'setting-smtp', 'Email (SMTP)', 'Configure Email (SMTP)');
  await smtp.getByLabel('SMTP Host').fill('');
  await smtp.getByRole('button', { name: 'Test SMTP' }).click();
  await expect(smtp.getByRole('status').filter({ hasText: 'Enter the SMTP host first.' })).toBeVisible();
  await smtp.getByLabel('SMTP Host').fill('localhost');
  await smtp.getByLabel('SMTP Port').fill('1');
  await smtp.getByLabel('SMTP User').fill('alerts-e2e');
  await smtp.getByLabel('SMTP From').fill('reports@kestrel.example');
  const tls = smtp.getByRole('switch', { name: 'SMTP TLS' });
  if (await tls.isChecked()) await tls.click();
  await smtp.getByRole('button', { name: 'Test SMTP' }).click();
  await expect(smtp.getByRole('status').filter({ hasText: /^Couldn't reach localhost:1/ })).toBeVisible({
    timeout: 20_000
  });
  await smtp.getByRole('button', { name: 'Close', exact: true }).last().click();

  // Tests never save: the bar still holds the typed values; Discard drops them.
  await expect(bar).toBeVisible();
  await bar.getByRole('button', { name: 'Discard' }).click();
  await expect(bar).toBeHidden();
});
