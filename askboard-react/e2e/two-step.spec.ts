/**
 * Two-step sign-in (plan 07, 3.18, 3.23, 3.24 and 8): setting it up in User Settings, signing in with a
 * code and with a recovery code, turning it off, and a workspace that requires it making a member set it
 * up at sign-in. Also the Security & access page's domain list (left unsaved).
 *
 * Uses Wren Labs only, and puts it back after every test, pass or fail: two-step off for its admin and
 * member, the requirement off (see restoreWren). Codes are worked out here the way an authenticator app
 * does (RFC 6238), from the key the page shows under the QR code.
 */
import { createHmac } from 'node:crypto';
import { Browser, Page } from '@playwright/test';
import { clearLimits } from './limits';
import { SEED_PASSWORD, signIn, WREN, workspaceUrl, expect, test } from './helpers';

// ── Codes, like an authenticator app ────────────────────────────────────────────────────────────

const STEP_MS = 30_000;
const BASE32 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';

function fromBase32(text: string): Buffer {
  const bytes: number[] = [];
  let bits = 0;
  let value = 0;
  for (const char of text.replace(/[\s=]/g, '').toUpperCase()) {
    value = (value << 5) | BASE32.indexOf(char);
    bits += 5;
    if (bits >= 8) {
      bytes.push((value >> (bits - 8)) & 0xff);
      bits -= 8;
      value &= (1 << bits) - 1;
    }
  }
  return Buffer.from(bytes);
}

/** RFC 4226: six digits for one 30-second step. */
function codeAt(secret: string, step: number): string {
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(step));
  const digest = createHmac('sha1', fromBase32(secret)).update(counter).digest();
  const offset = digest[digest.length - 1] & 0x0f;
  return String((digest.readUInt32BE(offset) & 0x7fffffff) % 1_000_000).padStart(6, '0');
}

/** What the spec knows about one Wren account's two-step sign-in, so it can always turn it off again. */
interface IAccount {
  email: string;
  secret?: string;
  /** The last step whose code was used: the server takes each step's code once. */
  lastStep?: number;
  codes: string[];
}

const admin: IAccount = { email: WREN.admin, codes: [] };
const member: IAccount = { email: WREN.member, codes: [] };

/** A code the server hasn't seen yet: this step's, or the next step's once this one is used up. */
async function freshCode(account: IAccount): Promise<string> {
  if (!account.secret) throw new Error(`No two-step key known for ${account.email}`);
  for (;;) {
    const now = Math.floor(Date.now() / STEP_MS);
    if (account.lastStep === undefined || now > account.lastStep) {
      account.lastStep = now;
      return codeAt(account.secret, now);
    }
    await new Promise((resolve) => setTimeout(resolve, (now + 1) * STEP_MS - Date.now() + 1500));
  }
}

/** Six digits that match no step the server accepts right now. */
function wrongCode(account: IAccount): string {
  const now = Math.floor(Date.now() / STEP_MS);
  const good = new Set([now - 1, now, now + 1, now + 2].map((step) => codeAt(account.secret ?? '', step)));
  for (let n = 0; ; n++) {
    const code = String(n).padStart(6, '0');
    if (!good.has(code)) return code;
  }
}

// ── The API from a page (Node can't resolve *.localhost; the browser can) ───────────────────────

interface IReply {
  status: number;
  body: {
    data?: Record<string, unknown>;
    error?: { code: string; message: string; details?: Record<string, unknown> };
  };
}

async function apiFetch(page: Page, method: string, path: string, body?: unknown): Promise<IReply> {
  return page.evaluate(
    async ({ method, path, body }) => {
      // Changing requests carry the CSRF token; a refresh hands out the current one. Sign-in steps come
      // before any session, so they have none to ask for.
      let csrf = '';
      if (method !== 'GET' && !/^\/api\/v2\/auth\/(login|two-step\/)/.test(path)) {
        const refreshed = (await (await fetch('/api/v2/auth/refresh', { method: 'POST' })).json()) as {
          data?: { csrf_token?: string };
        };
        csrf = refreshed.data?.csrf_token ?? '';
      }
      const response = await fetch(path, {
        method,
        headers: { 'X-CSRF-Token': csrf, 'Content-Type': 'application/json' },
        body: body === undefined ? undefined : JSON.stringify(body)
      });
      return { status: response.status, body: (await response.json()) as IReply['body'] };
    },
    { method, path, body }
  );
}

/** Sign in through the API, answering whatever second step comes up with what the spec knows. */
async function signInByApi(page: Page, account: IAccount): Promise<void> {
  const login = await apiFetch(page, 'POST', '/api/v2/auth/login', {
    email: account.email,
    password: SEED_PASSWORD,
    remember: false,
    organization_slug: WREN.slug
  });
  if (login.status === 200) return;
  const error = login.body.error;
  const token = error?.details?.challenge_token as string | undefined;
  if (error?.code === 'two_step_required' && token) {
    const proof =
      account.codes.length > 0 ? { recovery_code: account.codes.shift() } : { code: await freshCode(account) };
    const verified = await apiFetch(page, 'POST', '/api/v2/auth/two-step/verify', { challenge_token: token, ...proof });
    if (verified.status === 200) return;
    throw new Error(`Couldn't pass two-step sign-in as ${account.email}: ${verified.body.error?.code}`);
  }
  if (error?.code === 'two_step_setup_required' && token) {
    // Setup forced (the requirement is still on): set it up, so it can be turned off below.
    const setup = await apiFetch(page, 'POST', '/api/v2/auth/two-step/setup', { challenge_token: token });
    account.secret = String(setup.body.data?.secret ?? '');
    account.lastStep = undefined;
    const enabled = await apiFetch(page, 'POST', '/api/v2/auth/two-step/enable', {
      challenge_token: token,
      code: await freshCode(account)
    });
    account.codes = (enabled.body.data?.recovery_codes as string[] | undefined) ?? [];
    if (enabled.status === 200) return;
  }
  throw new Error(`Couldn't sign in as ${account.email}: ${error?.code}`);
}

async function turnOffByApi(page: Page, account: IAccount): Promise<void> {
  const state = await apiFetch(page, 'GET', '/api/v2/me/two-step');
  if (state.body.data?.enabled) {
    const code = account.codes.shift() ?? (await freshCode(account));
    const off = await apiFetch(page, 'POST', '/api/v2/me/two-step/disable', { code });
    if (off.status !== 200) throw new Error(`Couldn't turn two-step off for ${account.email}: ${off.body.error?.code}`);
  }
  account.secret = undefined;
  account.lastStep = undefined;
  account.codes = [];
}

/**
 * Wren Labs as it was: the requirement off (first, since two-step can't be turned off while it's on),
 * then two-step off for the admin and the member. Signs in through the API in a context of its own.
 */
async function restoreWren(browser: Browser): Promise<void> {
  clearLimits(['rl:login:*']);
  const context = await browser.newContext();
  const page = await context.newPage();
  try {
    await page.goto(workspaceUrl(WREN.slug, '/login'));
    await signInByApi(page, admin);
    const policy = await apiFetch(page, 'PUT', '/api/v2/workspace/two-step-policy', { required: false });
    if (policy.status !== 200) throw new Error(`Couldn't switch the requirement off: ${policy.body.error?.code}`);
    await turnOffByApi(page, admin);
    await apiFetch(page, 'POST', '/api/v2/auth/logout');
    await signInByApi(page, member);
    await turnOffByApi(page, member);
    await apiFetch(page, 'POST', '/api/v2/auth/logout');
  } finally {
    await context.close();
  }
}

// ── Steps on screen ─────────────────────────────────────────────────────────────────────────────

async function openUserSettings(page: Page): Promise<void> {
  await page.getByRole('button', { name: /^Account:/ }).click();
  await page.getByRole('menuitem', { name: 'User Settings' }).click();
  await expect(page.getByRole('dialog', { name: 'User Settings' })).toBeVisible();
}

async function signOut(page: Page): Promise<void> {
  await page.getByRole('button', { name: /^Account:/ }).click();
  await page.getByRole('menuitem', { name: 'Sign out' }).click();
  await page.waitForURL(workspaceUrl(WREN.slug, '/login'));
}

async function typePassword(page: Page, email: string): Promise<void> {
  await page.goto(workspaceUrl(WREN.slug, '/login'));
  await page.getByLabel('Email address').fill(email);
  await page.getByLabel('Password', { exact: true }).fill(SEED_PASSWORD);
  await page.getByRole('button', { name: 'Sign in' }).click();
}

/** The setup box (User Settings or forced): note the key, type its first code, keep the recovery codes. */
async function setUp(page: Page, account: IAccount): Promise<void> {
  await expect(page.getByTestId('two-step-qr')).toBeVisible();
  account.secret = (await page.getByTestId('two-step-key').textContent()) ?? '';
  account.lastStep = undefined;
  await page.locator('#two-step-setup-code').fill(await freshCode(account));
  await page.getByRole('button', { name: 'Turn on' }).click();
  const list = page.getByTestId('recovery-codes');
  await expect(list.getByRole('listitem')).toHaveCount(10);
  account.codes = (await list.getByRole('listitem').allTextContents()).map((code) => code.trim());
  await list.getByRole('button', { name: "I've saved them" }).click();
}

// ── Tests ───────────────────────────────────────────────────────────────────────────────────────

test.describe.configure({ mode: 'serial' });

/** One set of Wren accounts: the phone project would only repeat the same steps. */
const DESKTOP_ONLY = 'one set of Wren accounts: desktop only';

test.afterEach(async ({ browser }, testInfo) => {
  if (testInfo.project.name === 'phone') return;
  await restoreWren(browser);
});

test('turn on two-step sign-in, sign in with a recovery code and with a code, then turn it off', async ({
  page
}, testInfo) => {
  test.skip(testInfo.project.name === 'phone', DESKTOP_ONLY);
  test.setTimeout(150_000);
  await signIn(page, WREN.slug, WREN.admin);
  await openUserSettings(page);
  const card = page.getByTestId('two-step-card');
  await expect(card.getByText(/^Off\. Switch it on/)).toBeVisible();
  await card.getByRole('button', { name: 'Set up two-step sign-in' }).click();
  await setUp(page, admin);
  await expect(card.getByText('10 recovery codes left.')).toBeVisible();
  await expect(page.getByTestId('signed-in-devices').getByText('This device')).toBeVisible();
  await page.keyboard.press('Escape');
  await signOut(page);

  // The password alone isn't enough now; a wrong code says so; a recovery code gets in.
  await typePassword(page, WREN.admin);
  await expect(page.getByRole('heading', { name: 'Two-step sign-in' })).toBeVisible();
  await page.locator('#two-step-code').fill(wrongCode(admin));
  await expect(page.getByText("That code isn't right.")).toBeVisible();
  await page.getByRole('button', { name: 'Use a recovery code' }).click();
  const recovery = admin.codes.shift() ?? '';
  await page.getByLabel('Recovery code').fill(recovery.replace('-', ' ').toUpperCase());
  await page.getByRole('button', { name: 'Verify' }).click();
  await page.waitForURL(/wren-labs\.localhost:5173\/app/);
  await expect(page.getByTestId('recovery-code-banner')).toHaveText(
    /You used a recovery code\. 9 left\. Make new codes in User Settings\./
  );
  await signOut(page);

  // A code from the app; six digits send themselves.
  await typePassword(page, WREN.admin);
  await page.locator('#two-step-code').fill(await freshCode(admin));
  await page.waitForURL(/wren-labs\.localhost:5173\/app/);
  await expect(page.getByTestId('recovery-code-banner')).toBeHidden();

  // Turn it off with a recovery code (the lost-phone way).
  await openUserSettings(page);
  await expect(card.getByText('9 recovery codes left.')).toBeVisible();
  await card.getByRole('button', { name: 'Turn off' }).click();
  await card.locator('#two-step-confirm-code').fill(admin.codes.shift() ?? '');
  await card.getByRole('button', { name: 'Turn off' }).click();
  await expect(page.getByText('Two-step sign-in is off.')).toBeVisible();
  await expect(card.getByText(/^Off\. Switch it on/)).toBeVisible();
  admin.secret = undefined;
  admin.codes = [];
});

test('a workspace that requires two-step sign-in makes a member set it up at sign-in', async ({
  page,
  browser
}, testInfo) => {
  test.skip(testInfo.project.name === 'phone', DESKTOP_ONLY);
  test.setTimeout(150_000);
  await signIn(page, WREN.slug, WREN.admin);
  await page.goto(workspaceUrl(WREN.slug, '/app/settings/security'));
  const required = page.getByRole('switch', { name: 'Require two-step sign-in' });
  await expect(required).toBeDisabled();
  await expect(page.getByText(/Turn on two-step sign-in for your own account first/)).toBeVisible();

  // "your user settings" opens the dialog; once two-step is on, the switch comes alive.
  await page.getByRole('button', { name: 'your user settings' }).click();
  await page.getByTestId('two-step-card').getByRole('button', { name: 'Set up two-step sign-in' }).click();
  await setUp(page, admin);
  await page.keyboard.press('Escape');
  await expect(required).toBeEnabled();
  await expect(page.getByTestId('two-step-count')).toHaveText(/^1 of \d+ members? uses? two-step sign-in\.$/);
  await required.click();
  const bar = page.getByRole('region', { name: 'Unsaved changes' });
  await bar.getByRole('button', { name: 'Save changes' }).click();
  await expect(page.getByText('Settings saved')).toBeVisible();
  await expect(required).toBeChecked();

  // The member signs in: the code is set up before the workspace opens.
  const memberContext = await browser.newContext();
  try {
    const other = await memberContext.newPage();
    await typePassword(other, WREN.member);
    await expect(other.getByRole('heading', { name: 'Set up two-step sign-in' })).toBeVisible();
    await expect(other.getByText(/^Wren Labs asks everyone to use two-step sign-in\./)).toBeVisible();
    await setUp(other, member);
    await other.waitForURL(/wren-labs\.localhost:5173\/app/);
    // Required here, so it can't be turned off.
    await openUserSettings(other);
    const card = other.getByTestId('two-step-card');
    await expect(card.getByText('Required by Wren Labs.')).toBeVisible();
    await expect(card.getByRole('button', { name: 'Turn off' })).toBeDisabled();
  } finally {
    await memberContext.close();
  }

  // The admin switches the requirement off again (restoreWren turns two-step off for both).
  await required.click();
  await bar.getByRole('button', { name: 'Save changes' }).click();
  await expect(required).not.toBeChecked();
});

test('Security & access: allowed invite domains, checked as you type, and Discard', async ({ page }, testInfo) => {
  test.skip(testInfo.project.name === 'phone', DESKTOP_ONLY);
  await signIn(page, WREN.slug, WREN.admin);
  await page.goto(workspaceUrl(WREN.slug, '/app/settings/security'));
  const input = page.getByLabel('Domain to allow');
  await expect(
    page.getByText('No domains listed, so people with any email address can be invited.')
  ).toBeVisible();

  await input.fill('not a domain');
  await input.press('Enter');
  await expect(page.getByText("That doesn't look like a domain, such as acme-retail.com.")).toBeVisible();
  await input.fill('@Acme-Retail.com');
  await page.getByRole('button', { name: 'Add Domain' }).click();
  await expect(page.getByRole('list', { name: 'Allowed domains' }).getByText('@acme-retail.com')).toBeVisible();

  await page.getByRole('button', { name: 'Edit as comma-separated list' }).click();
  await expect(page.getByLabel('Allowed domains, separated by commas')).toHaveValue('acme-retail.com');
  await page.getByLabel('Allowed domains, separated by commas').fill('acme-retail.com, partner.com');
  await page.getByRole('button', { name: 'Done' }).click();
  await expect(page.getByRole('list', { name: 'Allowed domains' }).getByRole('listitem')).toHaveCount(2);

  // Nothing is saved: Discard puts the page back.
  const bar = page.getByRole('region', { name: 'Unsaved changes' });
  await bar.getByRole('button', { name: 'Discard' }).click();
  await expect(bar).toBeHidden();
  await expect(
    page.getByText('No domains listed, so people with any email address can be invited.')
  ).toBeVisible();
});
