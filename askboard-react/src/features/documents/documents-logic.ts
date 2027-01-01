/**
 * Documents for Ask AI (plan 13, 3.10 to 3.12): the pure parts. Card and file-row texts, the checks on chosen
 * files before upload, the Ask AI "Documents" choice (collections with their files), and the passages an answer
 * cites under "Sources and steps". Kept free of React so documents-logic.test.ts covers them.
 */
import type { Schemas } from '../../shared/api/client';
import { formatBytes } from '../databases/databases-logic';

export type DocumentCollection = Schemas['DocumentCollectionOut'];
export type DocumentFile = Schemas['DocumentFileOut'];
export type DocumentUpload = Schemas['DocumentUploadOut'];
export type SearchableCollection = Schemas['SearchableCollectionOut'];

// ── Limits and texts (plan 13, 3.11; the server checks the same) ────────────────────────────────

export const MAX_FILE_MB = 25;
export const MAX_FILE_BYTES = MAX_FILE_MB * 1024 * 1024;
export const DOCUMENT_EXTENSIONS = ['.pdf', '.txt', '.md', '.markdown'];
export const ACCEPT = [...DOCUMENT_EXTENSIONS, 'application/pdf', 'text/plain', 'text/markdown'].join(',');

export const DOCUMENTS_EMPTY = 'Nothing here yet. Start a collection, then add PDF, text or Markdown files to it.';
export const DOCUMENTS_SUBTITLE =
  'Reference files for Ask AI. Nothing else reads them, and it only reads the files someone picks for a question.';
export const DIALOG_DESCRIPTION =
  'A set of PDF, text or Markdown files, such as policies, contracts or manuals. Ask AI answers from the files someone picks and names the page it used. Charts and boards never use them.';
export const DROP_HEADLINE = 'Drop PDF, text or Markdown files here, or browse';
export const NEVER_CHARTS = 'Charts and boards never use them.';

/** "1 file" / "3 files". */
export function files(n: number): string {
  return `${n.toLocaleString('en-US')} ${n === 1 ? 'file' : 'files'}`;
}

/** Why a chosen file can't be uploaded, or null (plan 13, 3.11 messages; the server's say the same). */
export function fileProblem(file: { name: string; size: number }): string | null {
  const lower = file.name.toLowerCase();
  if (!DOCUMENT_EXTENSIONS.some((extension) => lower.endsWith(extension)))
    return `${file.name} isn't a PDF, text or Markdown file.`;
  if (file.size > MAX_FILE_BYTES) return `${file.name} is larger than ${MAX_FILE_MB} MB.`;
  if (file.size === 0) return `${file.name} is empty.`;
  return null;
}

// ── Files chosen in step 2 ──────────────────────────────────────────────────────────────────────

export type ChosenState = 'waiting' | 'uploading' | 'done' | 'failed';

export interface IChosenFile {
  key: string;
  file: File;
  /** A local refusal, or the server's reason after a failed upload. */
  error: string | null;
  state: ChosenState;
  /** 0 to 1 while it uploads. */
  progress: number;
}

function keyOf(file: File): string {
  return `${file.name}:${file.size}:${file.lastModified}`;
}

/** Add newly picked or dropped files; the same file twice is listed once. */
export function addChosen(current: IChosenFile[], picked: File[]): IChosenFile[] {
  const seen = new Set(current.map((item) => item.key));
  const added: IChosenFile[] = [];
  for (const file of picked) {
    const key = keyOf(file);
    if (seen.has(key)) continue;
    seen.add(key);
    const error = fileProblem(file);
    added.push({ key, file, error, state: error ? 'failed' : 'waiting', progress: 0 });
  }
  return [...current, ...added];
}

/** The files that will go up: no local refusal and not sent yet. */
export function uploadable(chosen: IChosenFile[]): IChosenFile[] {
  return chosen.filter((item) => item.state === 'waiting');
}

/** "Upload 1 file" / "Upload 3 files". */
export function uploadLabel(n: number): string {
  return `Upload ${files(n)}`;
}

/** The toast after uploading: "3 files added. Indexing has started." */
export function addedMessage(n: number): string {
  return `${files(n)} added. Indexing has started.`;
}

// ── Cards and the file table (plan 13, 3.10) ────────────────────────────────────────────────────

/** "3 files · 1.4 MB". */
export function cardMeta(collection: Pick<DocumentCollection, 'file_count' | 'size_bytes'>): string {
  return `${files(collection.file_count)} · ${formatBytes(collection.size_bytes)}`;
}

const DAY_FORMAT: Intl.DateTimeFormatOptions = { day: 'numeric', month: 'short', year: 'numeric' };

/** "21 Dec 2026" in the browser's locale and zone. */
export function shortDate(iso: string, locale?: string, timeZone?: string): string {
  return new Intl.DateTimeFormat(locale, { ...DAY_FORMAT, timeZone }).format(new Date(iso));
}

export function updatedText(iso: string, locale?: string, timeZone?: string): string {
  return `Updated ${shortDate(iso, locale, timeZone)}`;
}

export interface IPill {
  tone: 'amber' | 'red';
  text: string;
}

/** "Indexing 2 files" (amber) while work is pending; "1 file failed" (red) when some failed. */
export function statusPills(collection: Pick<DocumentCollection, 'pending' | 'failed'>): IPill[] {
  const pills: IPill[] = [];
  if (collection.pending > 0) pills.push({ tone: 'amber', text: `Indexing ${files(collection.pending)}` });
  if (collection.failed > 0) pills.push({ tone: 'red', text: `${files(collection.failed)} failed` });
  return pills;
}

export function isPending(file: Pick<DocumentFile, 'status'>): boolean {
  return file.status === 'queued' || file.status === 'indexing';
}

/** Whether the tab keeps asking for news: some file is still waiting or being read. */
export function anyPending(collections: Pick<DocumentCollection, 'pending'>[] | undefined): boolean {
  return (collections ?? []).some((collection) => collection.pending > 0);
}

/** The file row's status: "Ready", "Indexing" (queued too), "Failed: {reason}". */
export function fileStatusText(file: Pick<DocumentFile, 'status' | 'error'>): string {
  if (file.status === 'ready') return 'Ready';
  if (file.status === 'failed') return `Failed: ${file.error ?? "This file couldn't be read."}`;
  return 'Indexing';
}

export type FileKind = 'pdf' | 'markdown' | 'text';

export function fileKind(mediaType: string): FileKind {
  if (mediaType === 'application/pdf') return 'pdf';
  if (mediaType === 'text/markdown') return 'markdown';
  return 'text';
}

/** The delete confirm: "Delete HR policies and its 3 files? Ask AI will no longer answer from them." */
export function deleteCollectionText(name: string, fileCount: number): string {
  if (fileCount === 0) return `Delete ${name}? It has no files.`;
  const its = fileCount === 1 ? 'its 1 file' : `its ${fileCount.toLocaleString('en-US')} files`;
  return `Delete ${name} and ${its}? Ask AI will no longer answer from ${fileCount === 1 ? 'it' : 'them'}.`;
}

export function deleteFileText(fileName: string): string {
  return `Delete ${fileName}? Ask AI will no longer answer from it.`;
}

/** The original file at a page, for a source link (PDF viewers read `#page=`). */
export function contentHref(fileId: number, page?: number | null): string {
  const base = `/api/v2/documents/files/${fileId}/content`;
  return page ? `${base}#page=${page}` : base;
}

// ── Ask AI: choosing documents (plan 13, 3.12) ──────────────────────────────────────────────────

/** "Documents" with nothing chosen, "Documents (2)" with two. */
export function documentsLabel(chosen: number): string {
  return chosen > 0 ? `Documents (${chosen})` : 'Documents';
}

/** The chosen ids that are still listed (a deleted or failed file drops out). */
export function stillListed(chosen: number[], searchable: SearchableCollection[]): number[] {
  const listed = new Set(searchable.flatMap((collection) => collection.files.map((file) => file.id)));
  return chosen.filter((id) => listed.has(id));
}

export function toggleFile(chosen: number[], fileId: number): number[] {
  return chosen.includes(fileId) ? chosen.filter((id) => id !== fileId) : [...chosen, fileId];
}

export type CollectionCheck = 'all' | 'some' | 'none';

export function collectionCheck(chosen: number[], collection: SearchableCollection): CollectionCheck {
  const ids = collection.files.map((file) => file.id);
  const picked = ids.filter((id) => chosen.includes(id)).length;
  if (ids.length > 0 && picked === ids.length) return 'all';
  return picked > 0 ? 'some' : 'none';
}

/** A collection's box: all its files when not all were chosen, none of them when all were. */
export function toggleCollection(chosen: number[], collection: SearchableCollection): number[] {
  const ids = collection.files.map((file) => file.id);
  if (collectionCheck(chosen, collection) === 'all') return chosen.filter((id) => !ids.includes(id));
  return [...chosen, ...ids.filter((id) => !chosen.includes(id))];
}

// ── Ask AI: the passages an answer cites ────────────────────────────────────────────────────────

export interface IPassage {
  file_id: number;
  file_name: string;
  page: number;
  quote: string;
}

interface IStepWithPassages {
  passages?: IPassage[] | null;
}

/** Every passage the answer's document searches returned, once each, in order. */
export function passagesOf(steps: IStepWithPassages[] | null | undefined): IPassage[] {
  const seen = new Set<string>();
  const out: IPassage[] = [];
  for (const step of steps ?? []) {
    for (const passage of step.passages ?? []) {
      const key = `${passage.file_id}:${passage.page}:${passage.quote}`;
      if (seen.has(key)) continue;
      seen.add(key);
      out.push(passage);
    }
  }
  return out;
}

/** "p. 3". */
export function pageLabel(page: number): string {
  return `p. ${page}`;
}

/** After "Sources and steps": "3 passages from 2 documents". */
export function passagesLine(passages: IPassage[]): string {
  const documents = new Set(passages.map((passage) => passage.file_id)).size;
  const n = passages.length;
  return `${n} ${n === 1 ? 'passage' : 'passages'} from ${documents} ${documents === 1 ? 'document' : 'documents'}`;
}
