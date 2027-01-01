/**
 * Settings > AI connectors (MCP) and the Connect an AI app page (plan 09, 3.1 to 3.18; 7.2 tasks 1 to 11), signed in
 * as the Kestrel admin:
 *
 * 1. Setup: the MCP server URL, the six client tabs with their steps (arrow keys move between tabs)
 *    and the workspace's default toolsets. Runs on the desktop window and the phone.
 * 2. Workspace policy: an out-of-range number keeps Save off; turning connectors on and saving changes the banner
 *    and survives a reload.
 * 3. Personal keys: a key made with the emailed code (read from Mailpit) is shown once, listed, narrowed through
 *    Edit key and revoked.
 * 4. Connect an AI app: a CLI's OAuth sign-in (dynamic registration, then /oauth/authorize) reaches the consent
 *    page; Allow access with the emailed code sends the browser back to the CLI with a code; the connection is
 *    listed under Connected AI clients and disconnected.
 *
 * The policy is put back as it was at the end of every test, through the API when a step failed half-way.
 */
import crypto from 'node:crypto';
import { Page } from '@playwright/test';
import { clearLimits } from './limits';
import { codeFor, expect, KESTREL, signIn, test, workspaceUrl } from './helpers';

const kestrelUrl = (pathname: string): string => workspaceUrl(KESTREL.slug, pathname);
const settingsUrl = (section: string): string => kestrelUrl(`/app/settings/mcp?section=${section}`);

/** The CLI in test 4: a loopback redirect (any port works for loopback, RFC 8252) answered by a stand-in page. */
const CLI_NAME = 'AlgoInsight e2e CLI';
const CALLBACK = 'http://127.0.0.1:47123/callback';

interface IPolicy {
  enabled: boolean;
  daily_tool_call_cap: number;
  version: number;
}

/**
 * An API call made from inside the signed-in page (Node can't resolve *.localhost; the browser can). A refresh first
 * gives a CSRF token of its own. Stays on the page when it is already on Kestrel, so an unsaved form doesn't block.
 */
async function api<T>(page: Page, method: string, pathname: string, body?: unknown): Promise<T> {
  if (!page.url().startsWith(kestrelUrl('/'))) await page.goto(kestrelUrl('/app'));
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
  expect(reply.status, `${method} ${pathname}`).toBeLessThan(300);
  return reply.json?.data as T;
}

const readPolicy = (page: Page): Promise<IPolicy> => api<IPolicy>(page, 'GET', '/mcp/settings');

/** Put `enabled` and the daily cap back as they were in `saved` (the only fields these tests change). */
async function restorePolicy(page: Page, saved: IPolicy): Promise<void> {
  const now = await readPolicy(page);
  if (now.enabled === saved.enabled && now.daily_tool_call_cap === saved.daily_tool_call_cap) return;
  await api(page, 'PUT', '/mcp/settings', {
    enabled: saved.enabled,
    daily_tool_call_cap: saved.daily_tool_call_cap,
    version: now.version
  });
}

/** Run `steps` with AI connectors on, then put the policy back. */
async function withConnectorsOn(page: Page, steps: () => Promise<void>): Promise<void> {
  const saved = await readPolicy(page);
  if (!saved.enabled) await api(page, 'PUT', '/mcp/settings', { enabled: true, version: saved.version });
  try {
    await steps();
  } finally {
    await restorePolicy(page, saved);
  }
}

/**
 * "Email me a code" in the Confirm it's you box, and the code from Mailpit. A code left open by an earlier, failed
 * run makes the server ask for a wait ("Wait 42 s before asking for another code."): wait it out and resend.
 */
async function emailedCode(page: Page): Promise<string> {
  const send = page.getByRole('button', { name: /^(Email me a code|Resend code)$/ });
  const waiting = page.getByText(/^Wait \d+ s before asking for another code\.$/);
  for (let attempt = 0; attempt < 2; attempt++) {
    const since = new Date();
    await send.click();
    await expect(page.getByRole('button', { name: /^Sent\. Resend in \d+ s$/ })).toBeVisible();
    if (!(await waiting.isVisible())) return codeFor(KESTREL.admin, since);
    await expect(send).toBeEnabled({ timeout: 65_000 });
  }
  throw new Error('No code was sent');
}

test.beforeEach(async ({ page }) => {
  await signIn(page, KESTREL.slug, KESTREL.admin);
});

// ── 1. Setup ────────────────────────────────────────────────────────────────────────────────────

test('Setup shows the server URL, each client’s steps and the workspace defaults', async ({ page }) => {
  await page.goto(settingsUrl('setup'));
  await expect(page.getByRole('heading', { name: 'Connect an AI client' })).toBeVisible();
  await expect(page.getByLabel('MCP server URL', { exact: true })).toHaveValue(/\/mcp$/);
  await expect(
    page.getByText('This address belongs to your workspace. An AI client connected through it can reach this workspace and no other.')
  ).toBeVisible();

  const tabs = page.getByRole('tablist', { name: 'AI clients' });
  await expect(tabs.getByRole('tab')).toHaveText([
    'Claude Code',
    'Gemini CLI',
    'Claude (web & desktop)',
    'ChatGPT',
    'Gemini',
    'Other clients'
  ]);
  const panel = page.getByRole('tabpanel');
  await expect(panel).toContainText('Under Personal keys and clients, make a new key and copy it.');
  await expect(panel).toContainText('claude mcp add --transport http askboard');
  await expect(panel).toContainText('--header "Authorization: Bearer aidv_pat_YOUR_KEY"');

  // Arrow keys move along the tab bar (and wrap); each tab keeps its own steps.
  await tabs.getByRole('tab', { name: 'Claude Code' }).focus();
  await page.keyboard.press('ArrowRight');
  await expect(tabs.getByRole('tab', { name: 'Gemini CLI' })).toBeFocused();
  await expect(tabs.getByRole('tab', { name: 'Gemini CLI' })).toHaveAttribute('aria-selected', 'true');
  await expect(panel).toContainText('Put this in ~/.gemini/settings.json, or in .gemini/settings.json inside the project:');
  await expect(panel).toContainText('"httpUrl"');

  await tabs.getByRole('tab', { name: 'ChatGPT' }).click();
  await expect(panel).toContainText('In ChatGPT, switch on Developer mode under Settings → Apps & Connectors → Advanced.');
  await page.keyboard.press('End');
  await expect(tabs.getByRole('tab', { name: 'Other clients' })).toHaveAttribute('aria-selected', 'true');
  await expect(panel).toContainText('npx @modelcontextprotocol/inspector');
  await page.keyboard.press('ArrowRight');
  await expect(tabs.getByRole('tab', { name: 'Claude Code' })).toHaveAttribute('aria-selected', 'true');

  await expect(page.getByText('Workspace defaults')).toBeVisible();
  await expect(page.getByText('Core', { exact: true }).first()).toBeVisible();
});

// ── 2. Workspace policy ─────────────────────────────────────────────────────────────────────────

test('turning connectors on and saving the policy', async ({ page }, testInfo) => {
  test.skip(testInfo.project.name === 'phone', 'the changing flows run on the desktop window');
  const saved = await readPolicy(page);
  try {
    // Start from "off", whatever the workspace was left at.
    if (saved.enabled) await api(page, 'PUT', '/mcp/settings', { enabled: false, version: saved.version });
    await page.goto(settingsUrl('policy'));
    await expect(page.getByText('AI connectors are switched off')).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Workspace MCP policy' })).toBeVisible();
    const save = page.getByRole('button', { name: 'Save', exact: true });
    await expect(save).toBeDisabled();

    // An out-of-range number says so and keeps Save off.
    const cap = page.locator('#setting-mcp-daily-cap-input');
    await cap.fill('1000001');
    await expect(page.getByText('Enter a whole number from 0 to 1,000,000.')).toBeVisible();
    await expect(save).toBeDisabled();

    const changedCap = saved.daily_tool_call_cap === 500 ? '400' : '500';
    await cap.fill(changedCap);
    const toggle = page.getByRole('switch', { name: 'Allow AI connectors' });
    await expect(toggle).not.toBeChecked();
    await toggle.click();
    await expect(toggle).toBeChecked();
    await save.click();
    await expect(page.getByText('Saved the AI connectors policy.')).toBeVisible();
    await expect(page.getByText('AI connectors are switched on')).toBeVisible();
    await expect(save).toBeDisabled();

    await page.reload();
    await expect(page.getByRole('switch', { name: 'Allow AI connectors' })).toBeChecked();
    await expect(page.locator('#setting-mcp-daily-cap-input')).toHaveValue(changedCap);
  } finally {
    await restorePolicy(page, saved);
  }
});

// ── 3. Personal keys ────────────────────────────────────────────────────────────────────────────

test('a personal key made with the emailed code is listed, narrowed and revoked', async ({ page }, testInfo) => {
  test.skip(testInfo.project.name === 'phone', 'the changing flows run on the desktop window');
  test.setTimeout(150_000);
  const name = `e2e key ${Date.now().toString(36)}`;

  await withConnectorsOn(page, async () => {
    await page.goto(settingsUrl('keys'));
    await page.getByRole('button', { name: 'New key' }).click();
    const dialog = page.getByRole('dialog', { name: 'New personal API key' });
    await expect(dialog).toBeVisible();
    await expect(dialog.getByLabel('Name', { exact: true })).toBeFocused();
    await expect(dialog.getByText(/^This workspace allows keys for up to \d+ days\.$/)).toBeVisible();
    await expect(dialog.getByRole('checkbox', { name: 'Read' })).toBeChecked();
    await expect(dialog.getByRole('checkbox', { name: 'Read' })).toBeDisabled();
    await expect(dialog.getByRole('checkbox', { name: 'Core' })).toBeChecked();
    const create = dialog.getByRole('button', { name: 'Create key' });
    await expect(create).toBeDisabled();

    await dialog.getByLabel('Name', { exact: true }).fill(name);
    const code = await emailedCode(page);
    await dialog.getByLabel('6-digit code').fill(code);
    await expect(create).toBeEnabled();
    await create.click();

    // Shown once, masked on screen; the copy button copies the real key.
    const copy = page.getByRole('dialog', { name: 'Copy your new key' });
    await expect(copy).toBeVisible();
    await expect(copy.getByLabel('Your new key', { exact: true })).toHaveValue(/^aidv_pat_•+$/);
    await expect(copy.getByText('Claude Code', { exact: true })).toBeVisible();
    await copy.getByRole('button', { name: "I've copied it" }).click();
    await expect(copy).toBeHidden();

    const keys = page.locator('#setting-mcp-keys');
    const row = keys.locator('tr', { hasText: name });
    await expect(row).toBeVisible();
    await expect(row).toContainText('Read');
    await expect(row).toContainText('Never');
    await expect(row).toContainText(/aidv_pat_\w+…/);

    // Edit key can only take away: untick Charts and save.
    await keys.getByRole('button', { name: `Edit ${name}` }).click();
    const edit = page.getByRole('dialog', { name: 'Edit key' });
    await expect(edit).toBeVisible();
    const charts = edit.getByRole('checkbox', { name: 'Charts' });
    await expect(charts).toBeChecked();
    await edit.getByText('Charts', { exact: true }).click();
    await expect(charts).not.toBeChecked();
    await edit.getByRole('button', { name: 'Save' }).click();
    await expect(page.getByText(`Saved "${name}".`)).toBeVisible();
    await expect(row).not.toContainText('Charts');

    await keys.getByRole('button', { name: `Revoke ${name}` }).click();
    await expect(page.getByText(`Revoked "${name}". Clients using it stop working now.`)).toBeVisible();
    await expect(row).toBeHidden();
  });
});

// ── 4. Connect an AI app ────────────────────────────────────────────────────────────────────────

test('a CLI signs in through the consent page with the emailed code, then is disconnected', async ({
  page
}, testInfo) => {
  test.skip(testInfo.project.name === 'phone', 'the changing flows run on the desktop window');
  test.setTimeout(150_000);
  clearLimits(['mcp:reg:*']);
  // The CLI's own little server: whatever the consent page sends the browser back to.
  await page.route('http://127.0.0.1:47123/**', (route) =>
    route.fulfill({ status: 200, contentType: 'text/html', body: '<p>The CLI got the answer.</p>' })
  );

  await withConnectorsOn(page, async () => {
    const client = await page.evaluate(
      async ({ name, callback }) => {
        const reply = await fetch('/oauth/register', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ client_name: name, redirect_uris: [callback], token_endpoint_auth_method: 'none' })
        });
        return (await reply.json()) as { client_id: string };
      },
      { name: CLI_NAME, callback: CALLBACK }
    );
    const verifier = crypto.randomBytes(40).toString('base64url');
    const query = new URLSearchParams({
      response_type: 'code',
      client_id: client.client_id,
      redirect_uri: CALLBACK,
      code_challenge: crypto.createHash('sha256').update(verifier).digest('base64url'),
      code_challenge_method: 'S256',
      state: 'e2e-state',
      scope: 'aidv:read aidv:write'
    });
    await page.goto(kestrelUrl(`/oauth/authorize?${query}`));
    await page.waitForURL(/\/app\/connect-ai\?request=/);

    await expect(page.getByRole('heading', { name: `Connect ${CLI_NAME} to ${KESTREL.name}` })).toBeVisible();
    await expect(page.getByText(`(${KESTREL.admin})`)).toBeVisible();
    await expect(page.getByRole('checkbox', { name: 'Read' })).toBeChecked();
    await expect(page.getByRole('checkbox', { name: 'Core' })).toBeChecked();
    await expect(page.getByText(/Signed in for up to \d+ days$/)).toBeVisible();
    const allow = page.getByRole('button', { name: 'Allow access' });
    await expect(allow).toBeDisabled();

    const code = await emailedCode(page);
    await page.getByLabel('6-digit code').fill(code);
    await allow.click();
    await expect(page.getByText(`Connected. You can go back to ${CLI_NAME}.`)).toBeVisible();
    await page.waitForURL(/127\.0\.0\.1:47123\/callback\?/);
    const answer = new URL(page.url());
    expect(answer.searchParams.get('code')).toBeTruthy();
    expect(answer.searchParams.get('state')).toBe('e2e-state');

    await page.goto(settingsUrl('keys'));
    const row = page.locator('#setting-mcp-clients tr', { hasText: CLI_NAME });
    await expect(row).toBeVisible();
    await expect(row).toContainText('Write');
    await row.getByRole('button', { name: 'Disconnect' }).click();
    await expect(page.getByText(`Disconnected ${CLI_NAME}. It's signed out now.`)).toBeVisible();
    await expect(row).toBeHidden();
  });
});
