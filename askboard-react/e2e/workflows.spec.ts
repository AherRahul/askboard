/**
 * Workflows (plan 10, 3.15 to 3.29; 7.3 item 8), signed in as the Wren Labs admin on the desktop window:
 *
 * 1. Create a workflow from the list's "Create New Workflow" dialog; the builder opens on an empty canvas.
 * 2. Validate the empty canvas: "A workflow needs at least one input step and one output step".
 * 3. Add an API input (click in the palette) and a Visual Transform (dragged onto the canvas), fill their fields,
 *    and link them by dragging from handle to handle; add an Email output and link it.
 * 4. Validate ("Workflow is valid") and Save ("Workflow saved"); a reload shows the saved steps and links.
 * 5. Dry run: the run panel shows the run, its end toast arrives, and Run History lists it.
 * 6. A save over someone else's newer save is refused with the version conflict sentence.
 * 7. Leaving with unsaved changes asks first: "Keep editing" stays, "Leave without saving" goes.
 *
 * Every workflow it makes is deleted at the end, also when a step fails.
 */
import { Locator, Page } from '@playwright/test';
import { expect, signIn, test, workspaceUrl, WREN } from './helpers';
import { apiCall } from './store-board';

const NAME = `Study pipeline ${Date.now()}`;
const wrenUrl = (path: string): string => workspaceUrl(WREN.slug, path);

/** A toast: errors are alerts, the rest status messages. */
const toast = (page: Page, text: string | RegExp): Locator =>
  page.getByRole('alert').or(page.getByRole('status')).filter({ hasText: text });

/** The card of a step on the canvas, by its type. */
const card = (page: Page, type: string): Locator =>
  page.locator('.react-flow__node').filter({ has: page.getByTestId(`step-${type}`) });

/** Waits until a card stops moving (Fit to view animates the canvas). */
async function settled(target: Locator): Promise<void> {
  let last = '';
  await expect
    .poll(async () => {
      const box = JSON.stringify(await target.boundingBox());
      const same = box === last;
      last = box;
      return same;
    })
    .toBe(true);
}

/** Drags a link from one card's right handle to another's left handle. */
async function link(page: Page, from: string, to: string): Promise<void> {
  await settled(card(page, to));
  const source = await card(page, from).locator('.react-flow__handle.source').boundingBox();
  const target = await card(page, to).locator('.react-flow__handle.target').boundingBox();
  if (!source || !target) throw new Error(`No handles to link ${from} to ${to}`);
  await page.mouse.move(source.x + source.width / 2, source.y + source.height / 2);
  await page.mouse.down();
  await page.mouse.move(target.x + target.width / 2, target.y + target.height / 2, { steps: 12 });
  await page.mouse.up();
}

/** Clears the selection so Properties shows the Workflow settings cards. */
async function workflowSettings(page: Page): Promise<void> {
  await page.getByRole('button', { name: 'Automation settings' }).click();
  await expect(page.getByText('Automation settings', { exact: true })).toBeVisible();
}

test('build, validate, save, dry run and leave a workflow', async ({ page }) => {
  test.setTimeout(180_000);
  const made: number[] = [];
  await signIn(page, WREN.slug, WREN.admin);
  try {
    // 1. Create from the list.
    await page.goto(wrenUrl('/app/workflows'));
    await expect(page.getByRole('heading', { level: 1, name: 'Automations' })).toBeVisible();
    await page.getByRole('button', { name: 'Create automation' }).first().click();
    const dialog = page.getByRole('dialog', { name: 'Create new automation' });
    await expect(dialog.getByText('Name your pipeline and choose what starts it')).toBeVisible();
    await dialog.getByLabel(/AUTOMATION NAME/).fill(NAME);
    await dialog.getByRole('button', { name: 'Create automation' }).click();
    await page.waitForURL(/\/app\/workflows\/\d+$/);
    made.push(Number(/\/app\/workflows\/(\d+)$/.exec(page.url())![1]));

    await expect(page.getByRole('navigation', { name: 'Breadcrumb' })).toContainText(/automations/i);
    await expect(page.getByRole('heading', { level: 1, name: NAME })).toBeVisible();
    await expect(page.getByText('DRAFT', { exact: true }).first()).toBeVisible();
    await expect(page.getByText('The canvas is empty', { exact: true })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Start from a template' })).toBeVisible();
    await expect(page.getByText('No links created yet.')).toBeVisible();
    await expect(page.getByText('Unsaved changes')).toBeHidden();

    // 2. Validate with nothing on the canvas.
    await page.getByRole('button', { name: 'Validate', exact: true }).click();
    await expect(toast(page, 'An automation needs at least one input step and one output step')).toBeVisible();

    // 3. API by a click: it lands in the input layer, selected, with its form open.
    await page.getByRole('button', { name: /^API REST, webhook/ }).click();
    await expect(card(page, 'api')).toBeVisible();
    await expect(page.getByText('Input node settings')).toBeVisible();
    await expect(page.getByText('Input Configuration')).toBeVisible();
    await page.getByLabel('Endpoint URL').fill('https://api.company.com/orders');
    await expect(page.getByText('Unsaved changes')).toBeVisible();

    // Visual Transform dragged onto the canvas, right of the API card.
    const canvas = page.locator('.react-flow').first();
    const box = (await canvas.boundingBox())!;
    await page
      .getByRole('button', { name: /^Visual Transform Select, group/ })
      .dragTo(canvas, { targetPosition: { x: Math.min(560, box.width - 200), y: 200 } });
    await expect(card(page, 'visual_transform')).toBeVisible();
    await expect(page.getByText('Processing node settings')).toBeVisible();
    await expect(page.getByText('Format for Filter:')).toBeVisible();
    await page.getByLabel('Expression').fill('status = Done');

    await link(page, 'api', 'visual_transform');

    // Email by a click, then linked from the Visual Transform.
    await page.getByRole('button', { name: /^Email Send report/ }).click();
    await page.getByLabel('Recipients').fill('ops@wren.example');
    await page.getByRole('button', { name: 'Fit to view' }).click();
    await link(page, 'visual_transform', 'email');

    await workflowSettings(page);
    await expect(page.getByRole('region', { name: 'Active Connections (2)' })).toBeVisible();
    await expect(page.getByText('API → Visual Transform')).toBeVisible();
    await expect(page.getByText('Visual Transform → Email')).toBeVisible();

    // 4. Validate and Save.
    await page.getByRole('button', { name: 'Validate', exact: true }).click();
    await expect(toast(page, 'Automation is valid')).toBeVisible();
    await page.getByRole('button', { name: 'Save', exact: true }).click();
    await expect(toast(page, 'Automation saved')).toBeVisible();
    await expect(page.getByText('Unsaved changes')).toBeHidden();

    await page.reload();
    await expect(card(page, 'api')).toBeVisible();
    await expect(card(page, 'visual_transform')).toBeVisible();
    await expect(card(page, 'email')).toBeVisible();
    await expect(page.getByRole('region', { name: 'Active Connections (2)' })).toBeVisible();

    // 5. Dry run: the run panel, the end toast, and Run History.
    await page.getByRole('button', { name: 'Dry run', exact: true }).click();
    await expect(toast(page, 'Dry run started')).toBeVisible();
    const panel = page.getByRole('region', { name: 'Run #1' });
    await expect(panel).toBeVisible();
    await expect(toast(page, /^Dry run (succeeded|failed|skipped|cancelled)/)).toBeVisible({ timeout: 60_000 });
    await expect(panel.getByText('Skipped in a dry run')).toBeVisible();

    await page.getByRole('button', { name: 'Runs', exact: true }).click();
    const sheet = page.getByRole('dialog', { name: 'Run History' });
    await expect(sheet.getByRole('listitem', { name: 'Run #1' })).toBeVisible();
    await expect(sheet.getByText(/^Dry run by /)).toBeVisible();
    await sheet.getByPlaceholder('Search by status or trigger...').fill('schedule');
    await expect(sheet.getByText('No runs match.')).toBeVisible();
    await sheet.getByRole('button', { name: 'Close' }).click();
    await page.getByRole('button', { name: 'Close run panel' }).click();

    // The schedule dialog: off by default; switched on, a draft gets the note that drafts don't run.
    await page.getByRole('button', { name: 'Schedule: Manual' }).click();
    const schedule = page.getByRole('dialog', { name: 'Automation schedule' });
    await expect(schedule.getByText(/^No schedule is set, so this automation runs only when/)).toBeVisible();
    await schedule.getByRole('switch', { name: 'Automated Schedule' }).click();
    await expect(
      schedule.getByText("Drafts don't run on their schedule. Publish the automation to start it.")
    ).toBeVisible();
    await schedule.getByRole('button', { name: 'Cancel' }).click();
    await expect(schedule).toBeHidden();

    // Keys: a Python Script opens its Monaco editor; Delete removes the selected step, Ctrl+Z brings it back,
    // Ctrl+Shift+Z removes it again.
    const python = page.getByRole('button', { name: /^Python Script Pandas-style/ });
    await python.click();
    await expect(page.locator('.monaco-editor .view-lines')).toContainText('transform(input_df');
    await python.focus();
    await page.keyboard.press('Delete');
    await expect(card(page, 'python')).toHaveCount(0);
    await page.keyboard.press('Control+z');
    await expect(card(page, 'python')).toHaveCount(1);
    await page.keyboard.press('Control+Shift+z');
    await expect(card(page, 'python')).toHaveCount(0);
    await expect(page.getByText('Unsaved changes')).toBeHidden();

    // 6. Someone else saves first: our save is refused.
    const current = await apiCall<{ data: { version: number } }>(page, 'GET', `/api/v2/workflows/${made[0]}`);
    await apiCall(page, 'PUT', `/api/v2/workflows/${made[0]}`, {
      version: current.data.version,
      description: 'Changed by someone else'
    });
    await page.getByRole('button', { name: /^Slack Post to channel/ }).click();
    await expect(page.getByText('Unsaved changes')).toBeVisible();
    await page.getByRole('button', { name: 'Save', exact: true }).click();
    await expect(toast(page, 'Someone else saved this automation. Reload to see their changes.')).toBeVisible();

    // 7. Leave with unsaved changes.
    await page.getByRole('navigation', { name: 'Breadcrumb' }).getByRole('link', { name: 'Automations' }).click();
    const leave = page.getByRole('dialog', { name: 'Leave without saving?' });
    await expect(leave.getByText('This automation has unsaved changes. Leaving now throws them away.')).toBeVisible();
    await leave.getByRole('button', { name: 'Keep editing' }).click();
    await expect(leave).toBeHidden();
    await expect(page).toHaveURL(/\/app\/workflows\/\d+$/);

    await page.getByRole('navigation', { name: 'Breadcrumb' }).getByRole('link', { name: 'Automations' }).click();
    await page
      .getByRole('dialog', { name: 'Leave without saving?' })
      .getByRole('button', { name: 'Leave without saving' })
      .click();
    await expect(page).toHaveURL(/\/app\/workflows$/);
    await expect(page.getByText(NAME)).toBeVisible();
  } finally {
    for (const id of made) await apiCall(page, 'DELETE', `/api/v2/workflows/${id}`).catch(() => undefined);
  }
});
