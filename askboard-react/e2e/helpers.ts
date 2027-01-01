/**
 * Shared steps for the end-to-end tests: addresses, the seeded people, signing in, and reading mail
 * from Mailpit.
 */
import { expect, Page, test as base } from '@playwright/test';
import { clearLimits } from './limits';

/** Every test starts under the per-minute sign-in limit (see limits.ts). */
export const test = base.extend<{ freshLimits: void }>({
  freshLimits: [
    // eslint-disable-next-line no-empty-pattern
    async ({}, use) => {
      clearLimits(['rl:login:*']);
      await use();
    },
    { auto: true }
  ]
});

export { expect };

export const PORT = 5173;
// 127.0.0.1, not localhost: Node tries IPv6 [::1] first, and on Windows the WSL port relay can hold [::1]:8025
// without answering (the mail lookups then fail with ECONNRESET). Docker publishes Mailpit on IPv4 too.
export const MAILPIT = 'http://127.0.0.1:8025';

/** The sample data `python -m app.cli seed` makes (local development only). */
export const SEED_PASSWORD = 'Sample-Pass-2026';
export const BLUEBIRD = { slug: 'bluebird-traders', name: 'Bluebird Traders', admin: 'admin@bluebird.example', member: 'member@bluebird.example' };
export const KESTREL = { slug: 'kestrel-labs', name: 'Kestrel Labs', admin: 'admin@kestrel.example', member: 'member@kestrel.example' };
/** The exports spec's own workspace, so it can run beside the Kestrel specs. */
export const OSPREY = { slug: 'osprey-labs', name: 'Osprey Labs', admin: 'admin@osprey.example', member: 'member@osprey.example' };
/** Phase 07: the row and column security spec's own workspace. */
export const HERON = { slug: 'heron-labs', name: 'Heron Labs', admin: 'admin@heron.example', member: 'member@heron.example' };
/** Phase 07: the two-step sign-in spec's own workspace (its accounts get two-step switched on and off). */
export const WREN = { slug: 'wren-labs', name: 'Wren Labs', admin: 'admin@wren.example', member: 'member@wren.example' };
/** Phase 07: the settings sections, audit log and key management specs' own workspace. */
export const PLOVER = { slug: 'plover-labs', name: 'Plover Labs', admin: 'admin@plover.example', member: 'member@plover.example' };
/** The sign-in, databases, datasets and SQL Lab specs' own workspace: no test signs in to the Bluebird demo, whose
 * admin is a real person's account and may be signed in on one device only. */
export const AVOCET = { slug: 'avocet-labs', name: 'Avocet Labs', admin: 'admin@avocet.example', member: 'member@avocet.example' };

export const rootUrl = (path: string): string => `http://app.localhost:${PORT}${path}`;
export const workspaceUrl = (slug: string, path: string): string => `http://${slug}.localhost:${PORT}${path}`;

/** Sign in on a workspace's own sign-in page and wait for Home. */
export async function signIn(page: Page, slug: string, email: string, password = SEED_PASSWORD): Promise<void> {
  await page.goto(workspaceUrl(slug, '/login'));
  await page.getByLabel('Email address').fill(email);
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.waitForURL(new RegExp(`${slug}\\.localhost:${PORT}/app`));
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
}

// ── Mailpit ─────────────────────────────────────────────────────────────────────────────────────

interface IMailSummary {
  ID: string;
  Created: string;
}

/** The text of the newest message to `address` sent after `since`, waiting up to 10 s for it. */
export async function newestMailTo(address: string, since: Date): Promise<string> {
  for (let attempt = 0; attempt < 20; attempt++) {
    const reply = await fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(`to:${address}`)}`);
    const { messages = [] } = (await reply.json()) as { messages?: IMailSummary[] };
    const fresh = messages.find((message) => Date.parse(message.Created) >= since.getTime() - 1000);
    if (fresh) {
      const message = (await (await fetch(`${MAILPIT}/api/v1/message/${fresh.ID}`)).json()) as { Text?: string };
      return message.Text ?? '';
    }
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  throw new Error(`No email to ${address}`);
}

/** The 6-digit code in the newest message to `address`. */
export async function codeFor(address: string, since: Date): Promise<string> {
  const text = await newestMailTo(address, since);
  const match = /\b(\d{6})\b/.exec(text);
  if (!match) throw new Error(`No code in the email to ${address}`);
  return match[1];
}
