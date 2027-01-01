/**
 * Sign-up, sign-in, password reset, sign-out and the one-device rule (plan 00, 7.3 item 14).
 */
import { AVOCET, codeFor, newestMailTo, rootUrl, SEED_PASSWORD, signIn, workspaceUrl, expect, test } from './helpers';

test('sign-up: the email code opens the new workspace at its own address', async ({ page }, testInfo) => {
  // Each run makes a workspace; one per run is enough.
  test.skip(testInfo.project.name === 'phone', 'desktop only');
  const stamp = Date.now().toString(36);
  const email = `e2e-${stamp}@example.test`;
  const workspace = `E2E Check ${stamp}`;

  await page.goto(rootUrl('/signup'));
  await expect(page.getByRole('heading', { name: 'Create Account' })).toBeVisible();
  await page.getByLabel('First Name').fill('Eve');
  await page.getByLabel('Last Name').fill('Tester');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Mobile number').fill('98765 43210');
  await page.getByLabel('Workspace name').fill(workspace);
  await expect(page.getByText(`e2e-check-${stamp}.localhost:5173`)).toBeVisible();
  await page.getByLabel('Password').fill('Correct-Horse-9');
  await page.getByRole('checkbox').click();
  const sentAfter = new Date();
  await page.getByRole('button', { name: 'Create Account' }).click();

  await expect(page.getByRole('heading', { name: 'Confirm your details' })).toBeVisible();
  await expect(page.getByText('Account created - confirm your details to finish.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Verify' })).toBeDisabled();

  await page.getByLabel('6-digit code').fill('000000');
  await page.getByRole('button', { name: 'Verify' }).click();
  await expect(page.getByText("That code isn't right. Check it and try again.")).toBeVisible();

  await page.getByLabel('6-digit code').fill(await codeFor(email, sentAfter));
  await page.getByRole('button', { name: 'Verify' }).click();
  await page.waitForURL(new RegExp(`e2e-check-${stamp}\\.localhost:5173/app$`));
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/^Good (morning|afternoon|evening), Eve Tester$/);
});

test('sign-in on the root host: a wrong password, then the right one hands off to the workspace', async ({ page }) => {
  await page.goto(rootUrl('/login'));
  await expect(page.getByRole('heading', { name: 'Welcome back' })).toBeVisible();
  await page.getByLabel('Email address').fill(AVOCET.member);
  await page.getByLabel('Password', { exact: true }).fill('not-the-password-1');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByRole('alert').filter({ hasText: 'Invalid email or password' })).toBeVisible();

  await page.getByLabel('Password', { exact: true }).fill(SEED_PASSWORD);
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.waitForURL(workspaceUrl(AVOCET.slug, '/app'));
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
  // the badge is upper case through CSS only
  await expect(page.getByText(AVOCET.name, { exact: true }).filter({ visible: true }).first()).toBeVisible();
});

test('forgot password: the reset email arrives', async ({ page }) => {
  const since = new Date();
  await page.goto(workspaceUrl(AVOCET.slug, '/forgot-password'));
  await page.getByLabel('Email').fill(AVOCET.member);
  await page.getByRole('button', { name: 'Send reset link' }).click();
  await expect(page.getByRole('heading', { name: 'Check your email' })).toBeVisible();
  expect(await newestMailTo(AVOCET.member, since)).toContain('/reset-password#token=');
});

test('a signed-out deep link comes back to the page after sign-in', async ({ page }) => {
  await page.goto(workspaceUrl(AVOCET.slug, '/app/settings/general'));
  await page.waitForURL(/\/login\?next=%2Fapp%2Fsettings%2Fgeneral$/);
  await page.getByLabel('Email address').fill(AVOCET.admin);
  await page.getByLabel('Password', { exact: true }).fill(SEED_PASSWORD);
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.waitForURL(workspaceUrl(AVOCET.slug, '/app/settings/general'));
});

test('sign out from the account menu', async ({ page }) => {
  await signIn(page, AVOCET.slug, AVOCET.member);
  await page.getByRole('button', { name: /^Account:/ }).click();
  await page.getByRole('menuitem', { name: 'Sign out' }).click();
  await page.waitForURL(workspaceUrl(AVOCET.slug, '/login'));
  // The session is gone: the app sends us back to sign-in.
  await page.goto(workspaceUrl(AVOCET.slug, '/app'));
  await page.waitForURL(/\/login$/);
});

test('signing in on a second device signs the first one out', async ({ browser }) => {
  const first = await (await browser.newContext()).newPage();
  const second = await (await browser.newContext()).newPage();
  await signIn(first, AVOCET.slug, AVOCET.member);
  await signIn(second, AVOCET.slug, AVOCET.member);

  await first.reload();
  await first.waitForURL(/\/login$/);
  await expect(first.getByText('You were signed out because your account signed in on another device.')).toBeVisible();
});
