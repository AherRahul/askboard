/**
 * Documents for Ask AI (plan 13, 3.10 to 3.12): card and row texts, the checks before upload, the Ask AI
 * choice of documents and the cited passages.
 */
import { describe, expect, it } from 'vitest';
import {
  addChosen,
  addedMessage,
  anyPending,
  cardMeta,
  collectionCheck,
  contentHref,
  deleteCollectionText,
  documentsLabel,
  fileKind,
  fileProblem,
  fileStatusText,
  MAX_FILE_BYTES,
  pageLabel,
  passagesLine,
  passagesOf,
  SearchableCollection,
  shortDate,
  statusPills,
  stillListed,
  toggleCollection,
  toggleFile,
  updatedText,
  uploadable,
  uploadLabel
} from './documents-logic';

function file(name: string, size = 10, lastModified = 1): File {
  const made = new File([new Uint8Array(Math.min(size, 16))], name, { lastModified });
  Object.defineProperty(made, 'size', { value: size });
  return made;
}

const HR: SearchableCollection = {
  collection_id: 1,
  name: 'HR policies',
  files: [
    { id: 11, file_name: 'Leave policy.pdf', page_count: 12 },
    { id: 12, file_name: 'Handbook.md', page_count: 1 }
  ]
};
const LEGAL: SearchableCollection = {
  collection_id: 2,
  name: 'Contracts',
  files: [{ id: 21, file_name: 'Lease.pdf', page_count: 4 }]
};

describe('checks before upload (3.11)', () => {
  it('refuses other types, files over 25 MB and empty files with the server messages', () => {
    expect(fileProblem(file('Leave policy.pdf'))).toBeNull();
    expect(fileProblem(file('Notes.MARKDOWN'))).toBeNull();
    expect(fileProblem(file('Slides.pptx'))).toBe("Slides.pptx isn't a PDF, text or Markdown file.");
    expect(fileProblem(file('Big.pdf', MAX_FILE_BYTES + 1))).toBe('Big.pdf is larger than 25 MB.');
    expect(fileProblem(file('Empty.txt', 0))).toBe('Empty.txt is empty.');
  });

  it('lists each picked file once, and only the acceptable ones go up', () => {
    const first = addChosen([], [file('a.pdf'), file('b.docx')]);
    const again = addChosen(first, [file('a.pdf'), file('c.md')]);
    expect(again.map((item) => item.file.name)).toEqual(['a.pdf', 'b.docx', 'c.md']);
    expect(again[1]).toMatchObject({ state: 'failed', error: "b.docx isn't a PDF, text or Markdown file." });
    expect(uploadable(again).map((item) => item.file.name)).toEqual(['a.pdf', 'c.md']);
    expect(uploadLabel(1)).toBe('Upload 1 file');
    expect(uploadLabel(3)).toBe('Upload 3 files');
    expect(addedMessage(3)).toBe('3 files added. Indexing has started.');
    expect(addedMessage(1)).toBe('1 file added. Indexing has started.');
  });
});

describe('cards and the file table (3.10)', () => {
  it('writes the card line, the date and the pills', () => {
    expect(cardMeta({ file_count: 3, size_bytes: 1_468_006 })).toBe('3 files · 1.4 MB');
    expect(cardMeta({ file_count: 1, size_bytes: 900 })).toBe('1 file · 900 B');
    expect(shortDate('2026-12-21T10:00:00Z', 'en-GB', 'UTC')).toBe('21 Dec 2026');
    expect(updatedText('2026-12-21T10:00:00Z', 'en-GB', 'UTC')).toBe('Updated 21 Dec 2026');
    expect(statusPills({ pending: 0, failed: 0 })).toEqual([]);
    expect(statusPills({ pending: 2, failed: 1 })).toEqual([
      { tone: 'amber', text: 'Indexing 2 files' },
      { tone: 'red', text: '1 file failed' }
    ]);
    expect(anyPending([{ pending: 0 }, { pending: 1 }])).toBe(true);
    expect(anyPending(undefined)).toBe(false);
  });

  it('writes the file status, the kind and the delete confirm', () => {
    expect(fileStatusText({ status: 'ready', error: null })).toBe('Ready');
    expect(fileStatusText({ status: 'queued', error: null })).toBe('Indexing');
    expect(fileStatusText({ status: 'indexing', error: null })).toBe('Indexing');
    expect(fileStatusText({ status: 'failed', error: "No text found. Scanned PDFs aren't read." })).toBe(
      "Failed: No text found. Scanned PDFs aren't read."
    );
    expect(fileKind('application/pdf')).toBe('pdf');
    expect(fileKind('text/markdown')).toBe('markdown');
    expect(fileKind('text/plain')).toBe('text');
    expect(deleteCollectionText('HR policies', 3)).toBe(
      'Delete HR policies and its 3 files? Ask AI will no longer answer from them.'
    );
    expect(deleteCollectionText('HR policies', 1)).toBe(
      'Delete HR policies and its 1 file? Ask AI will no longer answer from it.'
    );
    expect(deleteCollectionText('Empty', 0)).toBe('Delete Empty? It has no files.');
  });
});

describe('choosing documents in Ask AI (3.12)', () => {
  it('labels the button with the count', () => {
    expect(documentsLabel(0)).toBe('Documents');
    expect(documentsLabel(2)).toBe('Documents (2)');
  });

  it('toggles files and whole collections', () => {
    expect(toggleFile([], 11)).toEqual([11]);
    expect(toggleFile([11, 12], 11)).toEqual([12]);
    expect(collectionCheck([], HR)).toBe('none');
    expect(collectionCheck([11], HR)).toBe('some');
    expect(collectionCheck([12, 11], HR)).toBe('all');
    expect(toggleCollection([11, 21], HR)).toEqual([11, 21, 12]);
    expect(toggleCollection([11, 12, 21], HR)).toEqual([21]);
    expect(collectionCheck([], { ...LEGAL, files: [] })).toBe('none');
  });

  it('drops chosen files that are no longer listed', () => {
    expect(stillListed([11, 99, 21], [HR, LEGAL])).toEqual([11, 21]);
  });
});

describe('cited passages (3.12)', () => {
  const passage = { file_id: 11, file_name: 'Leave policy.pdf', page: 3, quote: 'Parents get 26 weeks...' };

  it('collects the passages of every document search once', () => {
    const steps = [
      { tool: 'run_sql', row_count: 4 },
      { tool: 'search_documents', passages: [passage, { ...passage, page: 5 }] },
      { tool: 'search_documents', passages: [passage] }
    ];
    expect(passagesOf(steps)).toEqual([passage, { ...passage, page: 5 }]);
    expect(passagesOf(null)).toEqual([]);
    expect(passagesLine(passagesOf(steps))).toBe('2 passages from 1 document');
    expect(passagesLine([passage, { ...passage, file_id: 12 }, { ...passage, file_id: 12, page: 1 }])).toBe(
      '3 passages from 2 documents'
    );
  });

  it('links a source to its page', () => {
    expect(contentHref(11, 3)).toBe('/api/v2/documents/files/11/content#page=3');
    expect(contentHref(11)).toBe('/api/v2/documents/files/11/content');
    expect(pageLabel(3)).toBe('p. 3');
  });
});
