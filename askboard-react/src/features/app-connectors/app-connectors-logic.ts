/**
 * App connectors on the Sources page (plan 13, 3.13 to 3.15 and 4.10 to 4.12): the pure parts. Which sign-in a
 * type's "Your own account" uses and the pop-up's reply, the card's status line for the copy ("Updating...",
 * "{n} tables · {rows} rows · updated {time ago}", "Update failed: {reason}", the Tally program's "Waiting for
 * the Tally program" and "Last sent {time ago}"), the note when a MongoDB copy stopped early, which card actions
 * apply, and the "Get the Tally program" texts.
 * Kept free of React so app-connectors-logic.test.ts covers them.
 */
import type { Schemas } from '../../shared/api/client';
import { timeAgo } from '../databases/databases-logic';

export type SyncState = Schemas['ConnectionSyncState'];
export type SyncStarted = Schemas['ConnectorSyncStarted'];
export type ConnectorGrant = Schemas['ConnectorGrantOut'];

// ── "Your own account" (plan 13, 3.13 and 4.10) ──────────────────────────────────────────────────

export type Provider = 'google' | 'microsoft';

const PROVIDERS: Record<string, Provider> = {
  google_sheets: 'google',
  google_forms: 'google',
  excel_online: 'microsoft'
};
const PROVIDER_LABEL: Record<Provider, string> = { google: 'Google', microsoft: 'Microsoft' };

/** The OAuth app a type signs in with, or null for types without "Your own account". */
export function providerOf(dbType: string): Provider | null {
  return PROVIDERS[dbType] ?? null;
}

export function signInLabel(provider: Provider): string {
  return `Sign in to ${PROVIDER_LABEL[provider]}`;
}

export function signedInText(email: string): string {
  return `Signed in as ${email}`;
}

export const OWN_ACCOUNT_NOTE =
  'Nobody else can add files through your account. If you leave the workspace, this connection stops using it.';
export const POPUP_BLOCKED = 'Allow pop-ups for this site to sign in.';
export const POPUP_FEATURES = 'popup,width=520,height=680';

/** The pop-up's first page: the server remembers who asked, then sends it on to Google or Microsoft. */
export function oauthStartUrl(provider: Provider): string {
  return `/api/v2/connectors/oauth/${provider}/start`;
}

export interface IOAuthReply {
  grantId: number;
  email: string;
}

/** The message the callback page posts to this window, or null for any other message. */
export function oauthReply(data: unknown): IOAuthReply | null {
  if (!data || typeof data !== 'object') return null;
  const message = data as Record<string, unknown>;
  if (message.type !== 'connector-oauth') return null;
  if (typeof message.grant_id !== 'number' || typeof message.account_email !== 'string') return null;
  return { grantId: message.grant_id, email: message.account_email };
}

// ── The card's status line (plan 13, 3.14 and 3.15) ───────────────────────────────────────────────

export type SyncTone = 'busy' | 'ok' | 'error' | 'muted';

export interface ISyncLine {
  tone: SyncTone;
  text: string;
}

export const UPDATING = 'Updating...';
export const WAITING_FOR_PROGRAM = 'Waiting for the Tally program';
export const NOT_COPIED = 'Not copied yet';

function counted(n: number, one: string, many: string): string {
  return `${n.toLocaleString('en-US')} ${n === 1 ? one : many}`;
}

/** "6 tables · 1,204 rows" (the middle dot, as the card shows it). */
export function copyText(sync: Pick<SyncState, 'table_count' | 'row_count'>): string {
  return `${counted(sync.table_count ?? 0, 'table', 'tables')} · ${counted(sync.row_count ?? 0, 'row', 'rows')}`;
}

/** What an app connection's card says about its copy; null for a server or file connection. */
export function syncLine(sync: SyncState | null | undefined, now: number): ISyncLine | null {
  if (!sync) return null;
  if (sync.status === 'running') return { tone: 'busy', text: UPDATING };
  if (sync.status === 'failed')
    return { tone: 'error', text: `Update failed: ${sync.error ?? 'the reason was not recorded.'}` };
  if (sync.program) {
    if (!sync.program.last_seen_at) return { tone: 'muted', text: WAITING_FOR_PROGRAM };
    const sent = `Last sent ${timeAgo(sync.program.last_seen_at, now)}`;
    return { tone: 'ok', text: sync.synced_at ? `${sent} · ${copyText(sync)}` : sent };
  }
  if (sync.status === 'success' && sync.synced_at)
    return { tone: 'ok', text: `${copyText(sync)} · updated ${timeAgo(sync.synced_at, now)}` };
  return { tone: 'muted', text: NOT_COPIED };
}

// ── A copy that stopped early (MongoDB) ──────────────────────────────────────────────────────────────
// One update copies at most so many documents of each collection, and stops reading when its time runs out. The
// copy is still good, but a chart over it would quietly leave rows out, so the card says which collections stopped.

export type CutShortTable = Schemas['CutShortTable'];

export interface ICutShortNote {
  /** The line on the card: the whole sentence for one collection, the names for several. */
  text: string;
  /** Every collection's sentence, one per line, for the line's tooltip. */
  detail: string;
}

/** "app_events: only the newest 1,000,000 of 1,307,086 documents were copied, the most one update copies." */
export function cutShortSentence(table: CutShortTable): string {
  // A view can't be read newest first, so its copy holds the first documents it gives back
  const which = table.newest ? 'newest' : 'first';
  const of = table.total != null && table.total > table.rows ? ` of ${table.total.toLocaleString('en-US')}` : '';
  const copied = `only the ${which} ${table.rows.toLocaleString('en-US')}${of} documents were copied`;
  const why = table.reason === 'time' ? ' before the update ran out of time' : ', the most one update copies';
  return `${table.table}: ${copied}${why}.`;
}

/** The amber line under the status line when the last good copy left documents out; null when it didn't. */
export function cutShortNote(sync: SyncState | null | undefined): ICutShortNote | null {
  const tables = sync?.cut_short ?? [];
  if (tables.length === 0) return null;
  const detail = tables.map(cutShortSentence).join('\n');
  if (tables.length === 1) return { text: detail, detail };
  const names = tables.map((table) => table.table);
  const listed = `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`;
  return { text: `${tables.length} collections were only partly copied: ${listed}.`, detail };
}

/** "Update now" applies to app connections the server reads itself (the Tally program sends on its own). */
export function canUpdateNow(sync: SyncState | null | undefined): boolean {
  return Boolean(sync) && !sync?.program;
}

/** "Get the Tally program": TallyPrime reached through the program. */
export function usesTallyProgram(sync: SyncState | null | undefined): boolean {
  return Boolean(sync?.program);
}

/** While any copy is being made, the list refreshes itself every few seconds. */
export function anySyncRunning(connections: { sync?: SyncState | null }[]): boolean {
  return connections.some((connection) => connection.sync?.status === 'running');
}

export const SYNC_POLL_MS = 2_000;

// ── "Get the Tally program" (plan 13, 3.15) ─────────────────────────────────────────────────────────

export const TALLY_TITLE = 'Get the Tally program';
export const TALLY_STEPS = [
  'Allow Tally to talk to other programs. In TallyPrime, go to F1 > Settings > Connectivity and set it to Both or Server mode with port 9000.',
  'Download the program and run it on the Windows computer where Tally runs.',
  'Keep that computer on and Tally open. The program sends the data every 15 minutes.'
] as const;
export const TALLY_KEY_NOTE =
  'The program carries a key that only works for this connection, so keep it to yourself. A fresh download gets a new key and turns the old one off.';
export const TALLY_DOWNLOAD = 'Download for Windows';
export const TALLY_ZIP_NAME = 'AskboardTally.zip';
export const TALLY_DOWNLOADED = 'The Tally program is downloading. Run it on the Tally computer.';

export function updatingToast(name: string): string {
  return `Updating ${name}...`;
}
