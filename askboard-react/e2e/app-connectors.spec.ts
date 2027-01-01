/**
 * The app connectors (plan 13, 3.13 to 3.15), in the Wren Labs workspace. Nothing here reaches Google, Microsoft,
 * tally.so or a Tally computer: the server's readers are covered by recorded replies in tests/test_connectors.py.
 *
 * 1. TallyPrime through the program: the form, Connect, and the card's "Waiting for the Tally program" line, with
 *    "Get the Tally program" in place of "Update now".
 * 2. "Get the Tally program": three steps, the key note, and "Download for Windows" saves AskboardTally.zip.
 * 3. Google Sheets: choosing "An open link" shows the caution (the form is closed unsaved: connecting would read
 *    the spreadsheet from Google).
 *
 * Every name carries the run's stamp; whatever this spec made is removed at the end, a failed run's leftovers too.
 */
import { readFile } from 'node:fs/promises';
import { Page } from '@playwright/test';
import { expect, signIn, test, WREN, workspaceUrl } from './helpers';
import { apiCall, toast } from './store-board';

const stamp = Date.now();
const TALLY = `Tally ${stamp}`;

interface IListed {
  id: number;
  name: string;
}

async function removeRunConnections(page: Page): Promise<void> {
  const listed = await apiCall<{ data?: IListed[] }>(page, 'GET', '/api/v2/connections?page_size=100');
  for (const connection of listed.data ?? []) {
    if (/^Tally \d{13}$/.test(connection.name)) await apiCall(page, 'DELETE', `/api/v2/connections/${connection.id}`);
  }
}

async function openPicker(page: Page) {
  await page.getByRole('button', { name: 'Add source' }).first().click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByText('Add a source')).toBeVisible();
  return dialog;
}

test('TallyPrime through the program, its download, and the open-link caution', async ({ page }) => {
  test.setTimeout(90_000);
  await signIn(page, WREN.slug, WREN.admin);
  try {
    await page.goto(workspaceUrl(WREN.slug, '/app/databases'));
    await expect(page.getByRole('heading', { level: 1, name: 'Sources' })).toBeVisible();

    // 1. TallyPrime, reached by the program (the default way).
    let dialog = await openPicker(page);
    await dialog.getByLabel('Search sources').fill('tally');
    await dialog.getByRole('button', { name: 'TallyPrime' }).click();
    await expect(dialog.getByLabel('How to reach Tally')).toContainText('A helper program on the Tally computer');
    await expect(dialog.getByLabel('Host', { exact: true })).toHaveCount(0);
    await dialog.getByLabel('Name', { exact: true }).fill(TALLY);
    await dialog.getByLabel('Company', { exact: true }).fill('Wren Traders');
    await dialog.getByRole('button', { name: 'Connect', exact: true }).click();
    await expect(toast(page, 'Source connected')).toBeVisible();

    await page.getByLabel('Search by name, engine or file').fill(TALLY);
    await page.getByRole('button', { name: 'Grid view' }).click();
    const card = page.getByRole('article', { name: TALLY });
    await expect(card.getByText('Waiting for the Tally program')).toBeVisible();
    await expect(card.getByRole('button', { name: 'Update now' })).toHaveCount(0);

    // 2. The program's dialog and its download.
    await card.getByRole('button', { name: 'Get the Tally program' }).click();
    const tally = page.getByRole('dialog', { name: 'Get the Tally program' });
    await expect(tally.getByRole('listitem')).toHaveCount(3);
    await expect(tally.getByText('The program carries a key that only works for this connection, so keep it to yourself.')).toBeVisible();
    const [download] = await Promise.all([
      page.waitForEvent('download'),
      tally.getByRole('button', { name: 'Download for Windows' }).click()
    ]);
    expect(download.suggestedFilename()).toBe('AskboardTally.zip');
    const zip = await readFile(await download.path());
    expect(zip.subarray(0, 2).toString('latin1')).toBe('PK');
    await expect(toast(page, 'The Tally program is downloading. Run it on the Tally computer.')).toBeVisible();
    await tally.getByRole('button', { name: 'Close', exact: true }).first().click();
    await expect(tally).toHaveCount(0);
    await expect(card.getByText('Waiting for the Tally program')).toBeVisible();

    // 3. Google Sheets: the open-link caution, then close without connecting.
    dialog = await openPicker(page);
    await dialog.getByLabel('Search sources').fill('sheets');
    await dialog.getByRole('button', { name: 'Google Sheets' }).click();
    await expect(dialog.getByRole('note')).toHaveCount(0);
    await dialog.getByLabel('Open it as').click();
    await page.getByRole('option', { name: 'An open link' }).click();
    await expect(dialog.getByRole('note')).toHaveText(
      'The file is readable by anyone with the link, so choose this only for data that is public already.'
    );
    await expect(dialog.getByLabel('Service account key (JSON)')).toHaveCount(0);
    await page.keyboard.press('Escape');
    const ask = page.getByRole('dialog', { name: 'Discard changes?' });
    await ask.getByRole('button', { name: 'Discard' }).click();
    await expect(page.getByRole('dialog')).toHaveCount(0);
  } finally {
    await removeRunConnections(page);
  }
  const left = await apiCall<{ data?: IListed[] }>(page, 'GET', '/api/v2/connections?page_size=100');
  expect((left.data ?? []).filter((connection) => /^Tally \d{13}$/.test(connection.name))).toHaveLength(0);
});
