/**
 * Team chat (plan 13, 7.3 "Playwright: two members chat in a channel and a DM with live delivery in two browser
 * contexts; mention shows in the other's bell; settings save and take effect"), in the Kestrel workspace:
 *
 * 1. The admin (Maya Iyer) and the member (Dev Menon), each in their own browser context, open #general: what one
 *    sends shows for the other without a reload (the stream, or the 15 s fallback polling).
 * 2. The admin starts a direct message with the member; it shows in the member's DIRECT MESSAGES and the message
 *    arrives live.
 * 3. The admin mentions the member in #general: the member's bell gets a badge, the panel says "Maya Iyer mentioned
 *    you in #general", and the row opens the message.
 * 4. Settings > Team chat: switching "Group messages" off is saved through the Unsaved changes bar and the member's
 *    New message dialog then offers a direct message only. The setting is put back at the end.
 *
 * The member gets a run role with Read Chat and Post in Chat first (a plain member holds no rights). The messages
 * this run sent are deleted at the end (the admin holds Manage Chat), and the role is taken away again.
 */
import { Browser, BrowserContext, Page } from '@playwright/test';
import { expect, KESTREL, signIn, test, workspaceUrl } from './helpers';
import { clearLimits } from './limits';

const STAMP = Date.now();
const ADMIN_NAME = 'Maya Iyer';
const MEMBER_NAME = 'Dev Menon';

const kestrelUrl = (pathname: string): string => workspaceUrl(KESTREL.slug, pathname);
const conversations = (page: Page) => page.getByRole('navigation', { name: 'Conversations' });
const messages = (page: Page) => page.getByRole('log', { name: 'Messages' });
const bar = (page: Page) => page.getByRole('region', { name: 'Unsaved changes' });

/**
 * Calls the API from the page: Node can't resolve *.localhost, the browser can, and it holds the cookies. A dev
 * server reload can replace the page mid-call; anything but a POST is then tried once more (the others repeat
 * safely).
 */
async function apiCall<T>(page: Page, method: string, path: string, body?: unknown): Promise<T> {
  for (let attempt = 0; ; attempt += 1) {
    try {
      return await page.evaluate(
        async ({ method, path, body }) => {
          const refreshed = (await (await fetch('/api/v2/auth/refresh', { method: 'POST' })).json()) as {
            data?: { csrf_token?: string };
          };
          const response = await fetch(path, {
            method,
            headers: { 'X-CSRF-Token': refreshed.data?.csrf_token ?? '', 'Content-Type': 'application/json' },
            body: body === undefined ? undefined : JSON.stringify(body)
          });
          return (await response.json().catch(() => null)) as T;
        },
        { method, path, body }
      );
    } catch (error) {
      const reloaded = String(error).includes('Execution context was destroyed');
      if (!reloaded || method === 'POST' || attempt > 0) throw error;
      await page.waitForLoadState('load');
    }
  }
}

async function signedIn(browser: Browser, email: string): Promise<{ context: BrowserContext; page: Page }> {
  clearLimits(['rl:login:*']);
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();
  await signIn(page, KESTREL.slug, email);
  return { context, page };
}

/** Opens #general from the Chat page's list. */
async function openGeneral(page: Page): Promise<void> {
  await page.goto(kestrelUrl('/app/chat'));
  await expect(page.getByRole('heading', { name: 'Team chat', level: 1 })).toBeVisible();
  await conversations(page)
    .getByRole('link', { name: /^general/ })
    .click();
  await expect(page.getByRole('heading', { name: 'general', level: 2 })).toBeVisible();
}

/** What the run gave the member, so the end can put it back. */
interface Grant {
  userId: number;
  roleId: number;
  before: number[];
}

/**
 * The plain member role gives no rights (plan 07), so the run gives the member a role of its own holding Read Chat
 * and Post in Chat (catalogue ids 67 and 68) before they sign in, and takes it away again at the end.
 */
async function giveMemberChat(page: Page): Promise<Grant> {
  const found = await apiCall<{ data?: { id: number; email: string; roles: { id: number }[] }[] }>(
    page,
    'GET',
    `/api/v2/members?q=${encodeURIComponent(KESTREL.member)}`
  );
  const person = found?.data?.find((item) => item.email === KESTREL.member);
  expect(person, JSON.stringify(found)).toBeTruthy();
  const role = await apiCall<{ data?: { id: number } }>(page, 'POST', '/api/v2/roles', {
    name: `Team chat e2e ${STAMP}`,
    description: 'Read and post in Team chat, for one end-to-end run',
    permission_ids: [67, 68]
  });
  expect(role?.data?.id, JSON.stringify(role)).toBeTruthy();
  const before = person!.roles.map((item) => item.id);
  const patched = await apiCall<{ success?: boolean }>(page, 'PATCH', `/api/v2/members/${person!.id}`, {
    role_ids: [...before, role!.data!.id]
  });
  expect(patched?.success, JSON.stringify(patched)).toBe(true);
  return { userId: person!.id, roleId: role!.data!.id, before };
}

async function send(page: Page, placeholder: string, text: string): Promise<void> {
  const box = page.getByRole('textbox', { name: placeholder });
  await box.fill(text);
  await box.press('Enter');
  await expect(messages(page).getByText(text)).toBeVisible();
}

test.describe.serial('Team chat: two members, live', () => {
  // Two windows side by side: the desktop project only (each person is signed in on one device).
  test.skip(({ isMobile }) => isMobile, 'runs on the desktop project');

  let admin: { context: BrowserContext; page: Page };
  let member: { context: BrowserContext; page: Page };
  let grant: Grant | undefined;

  test.beforeAll(async ({ browser }) => {
    admin = await signedIn(browser, KESTREL.admin);
    grant = await giveMemberChat(admin.page);
    member = await signedIn(browser, KESTREL.member);
  });

  test.afterAll(async () => {
    // The run's messages go (the admin holds Manage Chat); the group setting is back on whatever happened.
    const page = admin?.page;
    if (page) {
      // Off the app first (a plain API reply on the same origin), so nothing on the page reloads mid-cleanup.
      await page.goto(kestrelUrl('/api/v2/chat/me'));
      await apiCall(page, 'PUT', '/api/v2/chat/settings', { allow_group_dms: true });
      const list = await apiCall<{ data?: { id: number; kind: string }[] }>(page, 'GET', '/api/v2/chat/conversations');
      for (const conversation of list?.data ?? []) {
        const page_ = await apiCall<{ data?: { items: { id: number; text: string; deleted: boolean }[] } }>(
          page,
          'GET',
          `/api/v2/chat/conversations/${conversation.id}/messages?limit=100`
        );
        for (const message of page_?.data?.items ?? []) {
          if (!message.deleted && message.text.includes(String(STAMP))) {
            await apiCall(page, 'DELETE', `/api/v2/chat/messages/${message.id}`);
          }
        }
      }
      // The member's roles as they were, and the run's role gone.
      if (grant) {
        await apiCall(page, 'PATCH', `/api/v2/members/${grant.userId}`, { role_ids: grant.before });
        await apiCall(page, 'DELETE', `/api/v2/roles/${grant.roleId}`);
      }
    }
    await admin?.context.close();
    await member?.context.close();
  });

  test('a channel: what one member sends shows for the other without a reload', async () => {
    await openGeneral(admin.page);
    await openGeneral(member.page);

    const hello = `Morning all, revenue is up ${STAMP}`;
    await send(admin.page, 'Message #general', hello);
    await expect(messages(member.page).getByText(hello)).toBeVisible({ timeout: 20_000 });

    const reply = `Nice, which region? ${STAMP}`;
    await send(member.page, 'Message #general', reply);
    await expect(messages(admin.page).getByText(reply)).toBeVisible({ timeout: 20_000 });
    // Grouped under the author's name and avatar.
    await expect(messages(admin.page).getByText(MEMBER_NAME).first()).toBeVisible();
  });

  test('a direct message: started from New message and delivered live', async () => {
    const page = admin.page;
    await page.goto(kestrelUrl('/app/chat'));
    await page.getByRole('button', { name: 'New message' }).first().click();
    const dialog = page.getByRole('dialog', { name: 'New message' });
    await expect(dialog.getByText(/^Message one person, or start a group/)).toBeVisible();
    await expect(dialog.getByRole('button', { name: 'Start conversation' })).toBeDisabled();
    await dialog.getByRole('textbox', { name: 'Search people by name' }).fill('Dev');
    await dialog.getByRole('button', { name: new RegExp(MEMBER_NAME) }).click();
    await dialog.getByRole('button', { name: 'Start conversation' }).click();
    await expect(page.getByRole('heading', { name: MEMBER_NAME, level: 2 })).toBeVisible();

    const text = `Can you check the Q4 numbers? ${STAMP}`;
    await send(page, `Message ${MEMBER_NAME}`, text);

    // The member, still on #general, gets the conversation in DIRECT MESSAGES and opens it.
    const row = conversations(member.page).getByRole('link', { name: new RegExp(`^${ADMIN_NAME}`) });
    await expect(row).toBeVisible({ timeout: 20_000 });
    await row.click();
    await expect(messages(member.page).getByText(text)).toBeVisible();

    const answer = `On it ${STAMP}`;
    await send(member.page, `Message ${ADMIN_NAME}`, answer);
    await expect(messages(page).getByText(answer)).toBeVisible({ timeout: 20_000 });
  });

  test("a mention shows in the other member's bell and opens the message", async () => {
    await openGeneral(admin.page);
    // The member reads elsewhere, so the mention stays unread.
    await member.page.goto(kestrelUrl('/app'));

    const box = admin.page.getByRole('textbox', { name: 'Message #general' });
    await box.fill('Please look at this @De');
    const people = admin.page.getByRole('listbox', { name: 'People to mention' });
    await people.getByRole('option', { name: new RegExp(MEMBER_NAME) }).click();
    await box.pressSequentially(` ${STAMP}`);
    await box.press('Enter');
    await expect(messages(admin.page).getByText(`@${MEMBER_NAME}`).last()).toBeVisible();

    const bell = member.page.getByRole('button', { name: /^Notifications, \d+ unread$/ });
    await expect(bell).toBeVisible({ timeout: 20_000 });
    await bell.click();
    const row = member.page
      .getByRole('button', { name: new RegExp(`${ADMIN_NAME} mentioned you in #general`) })
      .first();
    await expect(row).toBeVisible();
    await row.click();
    await expect(member.page).toHaveURL(/\/app\/chat\/\d+\?m=\d+/);
    await expect(messages(member.page).getByText(String(STAMP)).last()).toBeVisible();
  });

  test('Team chat settings save and take effect', async () => {
    const page = admin.page;
    await page.goto(kestrelUrl('/app/settings/chat'));
    await expect(page.getByRole('heading', { name: 'Conversations' })).toBeVisible();
    await expect(page.getByText(/Version \d+ · created/)).toBeVisible();

    const groups = page.getByRole('switch', { name: 'Group messages' });
    await expect(groups).toBeChecked();
    await groups.click();
    await bar(page).getByRole('button', { name: 'Save changes' }).click();
    await expect(page.getByRole('status').filter({ hasText: 'Settings saved' })).toBeVisible();
    await expect(bar(page)).toHaveCount(0);

    // The member's New message dialog now offers one person only.
    await member.page.goto(kestrelUrl('/app/chat'));
    await member.page.getByRole('button', { name: 'New message' }).first().click();
    const dialog = member.page.getByRole('dialog', { name: 'New message' });
    await expect(dialog.getByText('A direct message to one person.', { exact: true })).toBeVisible();
    await dialog.getByRole('button', { name: 'Cancel' }).click();

    // Back on.
    await page.reload();
    await page.getByRole('switch', { name: 'Group messages' }).click();
    await bar(page).getByRole('button', { name: 'Save changes' }).click();
    await expect(page.getByRole('switch', { name: 'Group messages' })).toBeChecked();
  });
});
