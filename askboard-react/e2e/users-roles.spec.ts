/**
 * Users & access, Roles and the invitation page (plan 07, 3.1 to 3.9; 7.3). Kestrel Labs' admin, desktop only.
 *
 * Every person and role made here has a run suffix and is removed again at the end of its test. Accounts
 * themselves stay (removing a member keeps their account, as the product does).
 */
import { Page } from '@playwright/test';
import { expect, KESTREL, signIn, test, workspaceUrl } from './helpers';

const run = Date.now().toString(36);
const PASSWORD = 'Joiner-Pass-2026!';

test.skip(({ isMobile }) => isMobile, 'Desktop only: the phone layout is the same table as cards.');

async function openUsers(page: Page): Promise<void> {
  await page.goto(workspaceUrl(KESTREL.slug, '/app/users'));
  await expect(page.getByRole('heading', { level: 1, name: 'Team & roles' })).toBeVisible();
  await expect(page.getByText('(you)').first()).toBeVisible();
}

async function search(page: Page, text: string): Promise<void> {
  await page.getByRole('searchbox', { name: 'Search name, email or role' }).fill(text);
}

async function inviteFrom(page: Page, email: string): Promise<string> {
  await page.getByRole('button', { name: 'Invite user' }).click();
  const dialog = page.getByRole('dialog', { name: 'Invite User' });
  await dialog.getByLabel('Email').fill(email);
  await dialog.getByRole('button', { name: 'Send invite' }).click();
  // Sent by email when the workspace has a mail server, otherwise the link is for the admin to pass on.
  await expect(dialog.getByText(new RegExp(`Invite sent to ${email}|Email isn't set up`))).toBeVisible();
  const link = await dialog.getByRole('textbox', { name: 'Invite link' }).inputValue();
  expect(link).toMatch(/\/invite#token=/);
  await dialog.getByRole('button', { name: 'Done' }).click();
  return link;
}

async function removeMember(page: Page, email: string, name: string): Promise<void> {
  await openUsers(page);
  await search(page, email);
  await page.getByRole('button', { name: `Actions for ${name}` }).click();
  await page.getByRole('menuitem', { name: 'Remove member' }).click();
  await page
    .getByRole('dialog', { name: `Remove ${name}?` })
    .getByRole('button', { name: 'Remove member' })
    .click();
  await expect(page.getByText(`${name} was removed.`)).toBeVisible();
}

test.beforeEach(async ({ page }) => {
  await signIn(page, KESTREL.slug, KESTREL.admin);
});

test('invite someone, find the invite under Pending, and cancel it', async ({ page }) => {
  const email = `invitee-${run}@kestrel.example`;
  await openUsers(page);
  const pendingCard = page.getByRole('button', { name: /Pending invites/ });
  await expect(pendingCard).toHaveText(/\d/);
  const before = Number((await pendingCard.textContent())?.replace(/\D/g, ''));

  await inviteFrom(page, email);
  await expect(pendingCard).toContainText(String(before + 1));

  await page.getByRole('group', { name: 'Status' }).getByRole('button', { name: 'Pending' }).click();
  await search(page, email);
  const row = page.getByRole('row', { name: new RegExp(email) });
  await expect(row).toContainText('Pending');
  await expect(row).toContainText('Invited by');

  await page.getByRole('button', { name: `Actions for the invite to ${email}` }).click();
  await page.getByRole('menuitem', { name: 'Cancel invite' }).click();
  await page.getByRole('dialog', { name: 'Cancel invite?' }).getByRole('button', { name: 'Cancel invite' }).click();
  await expect(page.getByText('Invite cancelled.')).toBeVisible();
  await expect(page.getByText('No members match your search.')).toBeVisible();
});

test('create a user, see the password once, switch their sign-in off, see their reach, remove them', async ({
  page
}) => {
  const email = `made-${run}@kestrel.example`;
  const name = `Riya Made${run}`;
  await openUsers(page);

  await page.getByRole('button', { name: 'Create user' }).click();
  const create = page.getByRole('dialog', { name: 'Create new user' });
  await expect(create.getByRole('button', { name: 'Create User' })).toBeDisabled();
  await create.getByLabel('Full Name').fill(name);
  await create.getByLabel('Email').fill(email);
  await create.getByRole('button', { name: 'Create User' }).click();
  await expect(create.getByText(`${name} can sign in now`)).toBeVisible();
  const temporary = await create.getByRole('textbox', { name: 'Temporary password' }).inputValue();
  expect(temporary.length).toBeGreaterThanOrEqual(16);
  await create.getByRole('button', { name: 'Done' }).click();

  await search(page, email);
  const row = page.getByRole('row', { name: new RegExp(email) });
  await expect(row).toContainText('Active');
  await expect(row).toContainText(/member/i);

  // Sign-in off.
  await page.getByRole('button', { name: `Actions for ${name}` }).click();
  await page.getByRole('menuitem', { name: 'Edit user details' }).click();
  const edit = page.getByRole('dialog', { name: 'Edit user details' });
  await expect(edit.getByLabel('Email')).toHaveValue(email);
  await edit.getByRole('switch', { name: 'Can sign in' }).click();
  await edit.getByRole('button', { name: 'Save changes' }).click();
  await expect(page.getByText('Changes saved.')).toBeVisible();
  await expect(row).toContainText('Sign-in off');

  // What can they reach? A member role gives no rights.
  await page.getByRole('button', { name: `Actions for ${name}` }).click();
  await page.getByRole('menuitem', { name: 'Check their access' }).click();
  const reach = page.getByRole('dialog', { name: `What ${name} can reach` });
  await expect(reach.getByText('Row and column rules that cover them')).toBeVisible();
  await reach.getByRole('button', { name: 'Close' }).click();

  await removeMember(page, email, name);
});

test('make a role with one right, change it, limit its scope, and delete it', async ({ page }) => {
  const name = `QA analyst ${run}`;
  await page.goto(workspaceUrl(KESTREL.slug, '/app/users/roles'));
  await expect(page.getByRole('heading', { level: 1, name: 'Roles' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Open admin' })).toBeVisible();

  await page.getByRole('link', { name: 'Create role' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'New role' })).toBeVisible();
  const bar = page.getByRole('region', { name: 'Save the role' });
  await expect(bar.getByRole('button', { name: 'Create role' })).toBeDisabled();
  await page.getByLabel('Name', { exact: true }).fill(name);
  await page.getByRole('checkbox', { name: /^Boards \(read\)/ }).click();
  await expect(bar).toContainText('1 right selected');
  await expect(page.getByTestId('rights-group-dashboards').filter({ visible: true })).toContainText(/1\/\d/);
  await bar.getByRole('button', { name: 'Create role' }).click();

  await expect(page.getByText('Role created.')).toBeVisible();
  await expect(page).toHaveURL(/\/app\/users\/roles\/\d+$/);
  await expect(page.getByRole('heading', { level: 1, name })).toBeVisible();
  await expect(page.getByText('0 members have this role.')).toBeVisible();
  await expect(page.getByText('Reaches everything of each kind it has rights to')).toBeVisible();

  // A change brings the bar; saving puts it away.
  await page.getByLabel('Description').fill('Reads dashboards for the e2e run');
  const saveBar = page.getByRole('region', { name: 'Save the role' });
  await saveBar.getByRole('button', { name: 'Save changes' }).click();
  await expect(page.getByText('Role saved.')).toBeVisible();
  await expect(saveBar).toBeHidden();

  // Scopes: limit it to one item when the workspace has any, otherwise keep Everything.
  await page.getByRole('button', { name: 'Limit what it reaches' }).click();
  const scopes = page.getByRole('dialog', { name: `Resource scopes for ${name}` });
  await scopes.getByRole('radio', { name: 'Only these' }).click();
  const items = scopes.getByRole('list').getByRole('checkbox');
  await expect(items.first().or(scopes.getByText('Nothing here.'))).toBeVisible();
  if ((await items.count()) > 0) {
    await items.first().click();
    await expect(scopes.getByText(/^1 source, 0 datasets, 0 charts, 0 boards selected$/)).toBeVisible();
    await scopes.getByRole('button', { name: 'Save scopes' }).click();
    await expect(page.getByText('Scopes saved.')).toBeVisible();
    await expect(page.getByText('Limited to 1 source')).toBeVisible();
  } else {
    await scopes.getByRole('radio', { name: 'Everything' }).click();
    await scopes.getByRole('button', { name: 'Save scopes' }).click();
    await expect(page.getByText('Scopes saved.')).toBeVisible();
  }

  await page.getByRole('button', { name: 'Delete role' }).click();
  const confirm = page.getByRole('dialog', { name: `Delete ${name}?` });
  await expect(confirm.getByText(/0 members hold it\./)).toBeVisible();
  await confirm.getByRole('button', { name: 'Delete role' }).click();
  await expect(page.getByText('Role deleted.')).toBeVisible();
  await expect(page).toHaveURL(/\/app\/users\/roles$/);
});

test('a built-in role opens read-only', async ({ page }) => {
  await page.goto(workspaceUrl(KESTREL.slug, '/app/users/roles'));
  await page.getByRole('button', { name: 'Open member' }).click();
  await expect(
    page.getByText('This role comes with Askboard. You can assign it to members but not edit it.')
  ).toBeVisible();
  await expect(page.getByLabel('Name', { exact: true })).toBeDisabled();
  await expect(page.getByRole('switch', { name: 'Switched on' })).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Limit what it reaches' })).toHaveCount(0);
  await expect(page.getByRole('region', { name: 'Save the role' })).toHaveCount(0);
});

test('an invite link opens the join page and signs a new person in', async ({ page, browser }) => {
  const email = `joiner-${run}@kestrel.example`;
  await openUsers(page);
  const link = await inviteFrom(page, email);

  // The invitee, in a browser of their own.
  const context = await browser.newContext();
  const guest = await context.newPage();
  try {
    await guest.goto(link);
    await expect(guest.getByRole('heading', { name: 'Join Kestrel Labs' })).toBeVisible();
    // The token leaves the address bar once read.
    await expect.poll(() => guest.url()).not.toContain('token=');
    await expect(guest.getByLabel('Email')).toHaveValue(email);
    await guest.getByRole('button', { name: 'Join workspace' }).click();
    await expect(guest.getByText('Accept the terms to continue.')).toBeVisible();
    await guest.getByLabel('First Name').fill('Jo');
    await guest.getByLabel('Last Name').fill(`Joiner${run}`);
    await guest.getByLabel('Password', { exact: true }).fill(PASSWORD);
    await guest.getByRole('checkbox', { name: /I agree to the/ }).click();
    await guest.getByRole('button', { name: 'Join workspace' }).click();
    await guest.waitForURL(/kestrel-labs\.localhost:\d+\/app/);
    await expect(guest.getByRole('heading', { level: 1 })).toBeVisible();

    // The same link no longer works.
    const again = await browser.newContext();
    const late = await again.newPage();
    await late.goto(link);
    await expect(late.getByRole('heading', { name: "This invite doesn't work" })).toBeVisible();
    await again.close();
  } finally {
    await context.close();
  }

  await removeMember(page, email, `Jo Joiner${run}`);
});
