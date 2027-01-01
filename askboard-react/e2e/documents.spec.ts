/**
 * Documents for Insight AI (plan 13, 3.10 to 3.12), in the Wren Labs workspace:
 *
 * 1. DOCUMENTS tab: "New collection" opens the dialog; "Create and add files" works once Name has text and moves to
 *    "Add files to {name}". A .docx is refused in the browser; a PNG named .pdf is refused by the server and stays
 *    listed with the reason; the PDF and the Markdown file go up with the toast "2 files added. Indexing has
 *    started.".
 * 2. The card shows "2 files", opens into the file table, and the PDF turns "Ready" with its 3 pages.
 * 3. Rename from the card's menu.
 * 4. Insight AI, on the scripted stand-in model (the AI settings are put back): the "Documents" select lists the
 *    collection, and choosing a file saves it on the chat ("Documents (1)").
 * 5. Deleting a file and the collection.
 *
 * Every name carries the run's stamp; whatever this spec made is removed at the end, a failed run's leftovers too.
 */
import { Page } from '@playwright/test';
import { expect, signIn, test, WREN, workspaceUrl } from './helpers';
import { apiCall, toast } from './store-board';

const stamp = Date.now();
const NAME = `Docs ${stamp}`;
const RENAMED = `Policies ${stamp}`;
const wrenUrl = (path: string): string => workspaceUrl(WREN.slug, path);

/** A small, valid PDF: one text line per entry, one page per list. */
function pdf(pages: string[][]): Buffer {
  const objects: string[] = [];
  const pageIds = pages.map((_, index) => 4 + 2 * index);
  objects.push('<< /Type /Catalog /Pages 2 0 R >>');
  objects.push(`<< /Type /Pages /Kids [${pageIds.map((id) => `${id} 0 R`).join(' ')}] /Count ${pages.length} >>`);
  objects.push('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>');
  pages.forEach((lines, index) => {
    objects.push(
      `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents ${pageIds[index] + 1} 0 R >>`
    );
    const stream = ['BT', '/F1 12 Tf', '72 720 Td', '14 TL', ...lines.map((line) => `(${line}) Tj T*`), 'ET'].join(
      '\n'
    );
    objects.push(`<< /Length ${stream.length} >>\nstream\n${stream}\nendstream`);
  });
  let out = '%PDF-1.4\n';
  const offsets: number[] = [];
  objects.forEach((body, index) => {
    offsets.push(out.length);
    out += `${index + 1} 0 obj\n${body}\nendobj\n`;
  });
  const xref = out.length;
  out += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`;
  for (const offset of offsets) out += `${String(offset).padStart(10, '0')} 00000 n \n`;
  out += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return Buffer.from(out, 'latin1');
}

const LEAVE_POLICY = pdf([
  ['Leave policy', 'This policy covers every employee.'],
  ['Public holidays', 'The office is closed on national holidays.'],
  ['Parental leave', 'Parents get twenty six weeks of paid parental leave.']
]);

interface ICollection {
  id: number;
  name: string;
}

interface IAssistant {
  enabled: boolean;
  provider: string;
  model: string;
}

async function removeRunCollections(page: Page): Promise<void> {
  const listed = await apiCall<{ data?: ICollection[] }>(page, 'GET', '/api/v2/documents/collections');
  for (const collection of listed.data ?? []) {
    if (/^(Docs|Policies) \d{13}$/.test(collection.name))
      await apiCall(page, 'DELETE', `/api/v2/documents/collections/${collection.id}`);
  }
}

test('collections, uploads, the file table, rename, the Insight AI choice and deleting', async ({ page }) => {
  test.setTimeout(120_000);
  await signIn(page, WREN.slug, WREN.admin);
  try {
    await page.goto(wrenUrl('/app/databases?tab=documents'));
    await expect(page.getByRole('heading', { name: 'Documents' })).toBeVisible();

    // 1. Create, then add files.
    await page.getByRole('button', { name: 'New collection' }).click();
    const dialog = page.getByRole('dialog', { name: 'Documents for Ask AI' });
    await expect(dialog.getByRole('button', { name: 'Create and add files' })).toBeDisabled();
    await dialog.getByLabel('Name', { exact: true }).fill(NAME);
    await dialog.getByRole('button', { name: 'Create and add files' }).click();

    const files = page.getByRole('dialog', { name: `Add files to ${NAME}` });
    await expect(files).toBeVisible();
    await files.locator('input[type="file"]').setInputFiles([
      { name: 'Leave policy.pdf', mimeType: 'application/pdf', buffer: LEAVE_POLICY },
      {
        name: 'Handbook.md',
        mimeType: 'text/markdown',
        buffer: Buffer.from('# Handbook\n\nClaims are paid in ten days.\n')
      },
      { name: 'Slides.docx', mimeType: 'application/octet-stream', buffer: Buffer.from('PK not really') },
      {
        name: 'Photo.pdf',
        mimeType: 'application/pdf',
        buffer: Buffer.from('\x89PNG\r\n\x1a\n0000000000000000', 'latin1')
      }
    ]);
    await expect(files.getByText("Slides.docx isn't a PDF, text or Markdown file.")).toBeVisible();
    await files.getByRole('button', { name: 'Upload 3 files' }).click();
    await expect(toast(page, '2 files added. Indexing has started.')).toBeVisible();
    // The server's refusal stays listed; the uploaded files leave the list.
    await expect(files.getByText("Photo.pdf isn't a PDF, text or Markdown file.")).toBeVisible();
    await expect(files.getByText('Handbook.md')).toHaveCount(0);
    await files.getByRole('button', { name: 'Skip for now' }).click();

    // 2. The card and its file table.
    const card = page.getByRole('listitem').filter({ hasText: NAME });
    await expect(card.getByText(/^2 files · /)).toBeVisible();
    await card.getByRole('button', { name: new RegExp(`^${NAME}`) }).click();
    const pdfRow = card.getByRole('row').filter({ hasText: 'Leave policy.pdf' });
    await expect(pdfRow.getByText('Ready')).toBeVisible({ timeout: 20_000 });
    await expect(pdfRow.getByRole('cell', { name: '3', exact: true })).toBeVisible();
    await expect(card.getByRole('row').filter({ hasText: 'Handbook.md' }).getByText('Ready')).toBeVisible();

    // 3. Rename.
    await card.getByRole('button', { name: `Actions for ${NAME}` }).click();
    await page.getByRole('menuitem', { name: 'Rename' }).click();
    const rename = page.getByRole('dialog', { name: 'Rename collection' });
    await rename.getByLabel('Name', { exact: true }).fill(RENAMED);
    await rename.getByRole('button', { name: 'Save' }).click();
    await expect(toast(page, 'Collection renamed.')).toBeVisible();
    const renamed = page.getByRole('listitem').filter({ hasText: RENAMED });
    await expect(renamed).toBeVisible();

    // 4. Insight AI's Documents select. The assistant runs on the scripted stand-in model for this step (it never
    //    reaches a provider); the workspace's own AI settings are put back afterwards.
    const settings = await apiCall<{ data?: { assistant: IAssistant } }>(page, 'GET', '/api/v2/ai/settings');
    const before = settings.data?.assistant ?? null;
    await apiCall(page, 'PUT', '/api/v2/ai/settings', { assistant: { enabled: true, model: 'fake-scripted' } });
    const chat = await apiCall<{ data: { id: number } }>(page, 'POST', '/api/v2/ai/conversations', {});
    try {
      await page.goto(wrenUrl(`/app/insight-ai/${chat.data.id}`));
      await page.getByRole('button', { name: 'Documents', exact: true }).click();
      await expect(page.getByText('Charts and boards never use them.')).toBeVisible();
      await page.getByRole('group', { name: RENAMED }).getByRole('checkbox', { name: 'Leave policy.pdf' }).click();
      await expect(page.getByRole('button', { name: 'Documents (1)' })).toBeVisible();
      const saved = await apiCall<{ data: { conversation: { document_ids: number[] } } }>(
        page,
        'GET',
        `/api/v2/ai/conversations/${chat.data.id}`
      );
      expect(saved.data.conversation.document_ids).toHaveLength(1);
    } finally {
      await apiCall(page, 'DELETE', `/api/v2/ai/conversations/${chat.data.id}`);
      if (before)
        await apiCall(page, 'PUT', '/api/v2/ai/settings', {
          assistant: { enabled: before.enabled, provider: before.provider, model: before.model }
        });
    }
    await page.goto(wrenUrl('/app/databases?tab=documents'));

    // 5. Delete a file, then the collection.
    const again = page.getByRole('listitem').filter({ hasText: RENAMED });
    await again.getByRole('button', { name: new RegExp(`^${RENAMED}`) }).click();
    await again.getByRole('button', { name: 'Delete Handbook.md' }).click();
    const confirmFile = page.getByRole('dialog', { name: 'Delete file' });
    await expect(confirmFile.getByText('Delete Handbook.md? Ask AI will no longer answer from it.')).toBeVisible();
    await confirmFile.getByRole('button', { name: 'Delete' }).click();
    await expect(toast(page, 'File deleted.')).toBeVisible();
    await expect(again.getByText(/^1 file · /)).toBeVisible();

    await again.getByRole('button', { name: `Actions for ${RENAMED}` }).click();
    await page.getByRole('menuitem', { name: 'Delete' }).click();
    const confirm = page.getByRole('dialog', { name: 'Delete collection' });
    await expect(
      confirm.getByText(`Delete ${RENAMED} and its 1 file? Ask AI will no longer answer from it.`)
    ).toBeVisible();
    await confirm.getByRole('button', { name: 'Delete' }).click();
    await expect(toast(page, 'Collection deleted.')).toBeVisible();
    await expect(page.getByRole('listitem').filter({ hasText: RENAMED })).toHaveCount(0);
  } finally {
    await removeRunCollections(page);
  }
});
