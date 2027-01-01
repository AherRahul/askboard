/**
 * Team chat rules without React (plan 13, sections 3.1 to 3.9 and 4.1 to 4.8), so they can be tested on their own:
 * the left column's sections and unread styles, message grouping and dividers, the Markdown subset and mention
 * tokens, the composer's @ popup and length limit, the dialogs' rules, notification lines, the settings ranges,
 * the stream's cache updates and the Quick Launcher rows.
 */
import { encodeState } from '../dashboards/dashboards-logic';
import type {
  IBrowseChannel,
  IChatEffectiveSettings,
  IChatPlanCaps,
  IChatSettingsValues,
  IConversation,
  IMessage,
  IMessageList,
  IMessagePage,
  INotification,
  IPendingMessage,
  IUnreadSummary,
  ListMessage
} from './chat-types';

// ── Conversations: the left column (3.1) ────────────────────────────────────────────────────────

/** A conversation as the left column and the header name it: "general" (with "#" drawn apart), "Priya Shah". */
export function displayName(conversation: Pick<IConversation, 'kind' | 'name' | 'title' | 'people'>): string {
  if (conversation.kind === 'channel') return conversation.name ?? conversation.title.replace(/^#/, '');
  if (conversation.people.length > 0) return conversation.people.map((person) => person.name).join(', ');
  return conversation.title;
}

/** The title with its "#" for channels ("#general"), the names for the others. */
export function fullTitle(conversation: Pick<IConversation, 'kind' | 'name' | 'title' | 'people'>): string {
  return conversation.kind === 'channel' ? `#${displayName(conversation)}` : displayName(conversation);
}

const byName = (a: IConversation, b: IConversation): number =>
  displayName(a).localeCompare(displayName(b), undefined, { sensitivity: 'base' });

const byActivity = (a: IConversation, b: IConversation): number => {
  const at = a.last_message_at ? Date.parse(a.last_message_at) : 0;
  const bt = b.last_message_at ? Date.parse(b.last_message_at) : 0;
  return bt - at || b.id - a.id;
};

/**
 * The two sections of the left column. CHANNELS: open channels by name, archived ones last (4.2). DIRECT MESSAGES:
 * DMs and groups, newest activity first. Threads (dashboard comments) are never listed here (3.9).
 */
export function splitSections(list: IConversation[]): { channels: IConversation[]; direct: IConversation[] } {
  const channels = list.filter((c) => c.kind === 'channel');
  const open = channels.filter((c) => !c.archived).sort(byName);
  const archived = channels.filter((c) => c.archived).sort(byName);
  const direct = list.filter((c) => c.kind === 'dm' || c.kind === 'group').sort(byActivity);
  return { channels: [...open, ...archived], direct };
}

/** "Find a conversation": channel or people names that hold the typed text, case-insensitive (3.1, 4.3). */
export function filterConversations(list: IConversation[], query: string): IConversation[] {
  const needle = query.trim().toLowerCase();
  if (!needle) return list;
  return list.filter((c) => {
    const names = [displayName(c), c.title, ...c.people.map((person) => person.name)];
    return names.some((name) => name.toLowerCase().includes(needle));
  });
}

/** Muted until a time still to come (4.7 `muted_until`). */
export function isMuted(conversation: Pick<IConversation, 'me'>, now: number): boolean {
  const until = conversation.me?.muted_until;
  return Boolean(until && Date.parse(until) > now);
}

export type MuteChoice = 'hour' | 'tomorrow' | 'forever';

/** "Until I turn it back on": a time far enough away that it never comes (`muted_until` is a time, 6.3). */
export const MUTE_FOREVER = '2999-12-31T00:00:00.000Z';

/** The `muted_until` of a "Mute" choice (3.2): an hour from now, 08:00 tomorrow (local), or never ending. */
export function muteUntil(choice: MuteChoice, now: Date): string {
  if (choice === 'hour') return new Date(now.getTime() + 3_600_000).toISOString();
  if (choice === 'forever') return MUTE_FOREVER;
  const tomorrow = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1, 8, 0, 0, 0);
  return tomorrow.toISOString();
}

/** The header's grey note for a muted conversation: "Muted", "Muted until 15:30", "Muted until Sat 26 Dec". */
export function mutedLine(until: string | null | undefined, now: number, locale = 'en-GB'): string | null {
  if (!until) return null;
  const at = Date.parse(until);
  if (!(at > now)) return null;
  if (at - now > 365 * 86_400_000) return 'Muted';
  const when = new Date(at);
  const sameDay = new Date(now).toDateString() === when.toDateString();
  const label = sameDay
    ? when.toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' })
    : `${when.toLocaleDateString(locale, { weekday: 'short', day: 'numeric', month: 'short' }).replace(',', '')} ${when.toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' })}`;
  return `Muted until ${label}`;
}

export interface IRowStyle {
  /** The name in bold: something unread that the member wants to hear about. */
  bold: boolean;
  /** The pill at the right, or null. */
  count: number | null;
  /** 'mention': the teal pill (mentions); 'plain': grey. */
  tone: 'mention' | 'plain' | null;
  /** Muted conversations are grey (3.1). */
  muted: boolean;
}

/**
 * Unread styles of a row (3.1, 4.7): bold with a count pill, the pill teal when it counts mentions. A muted
 * conversation shows nothing until it is unmuted. Channels set to "Mentions only" are bold but count only
 * mentions; DMs, groups and channels set to "All messages" count every unread message.
 */
export function rowStyle(conversation: IConversation, now: number): IRowStyle {
  const muted = isMuted(conversation, now);
  if (muted) return { bold: false, count: null, tone: null, muted };
  if (conversation.mentions > 0) return { bold: true, count: conversation.mentions, tone: 'mention', muted };
  const level = conversation.me?.notify_level ?? (conversation.kind === 'channel' ? 'mentions' : 'all');
  if (conversation.unread <= 0 || level === 'none') return { bold: false, count: null, tone: null, muted };
  const counts = conversation.kind !== 'channel' || level === 'all';
  return { bold: true, count: counts ? conversation.unread : null, tone: counts ? 'plain' : null, muted };
}

/** The Team chat sidebar item's dot (3.6): anything unread that the member wants to hear about. */
export function anythingUnread(summary: IUnreadSummary | undefined): boolean {
  if (!summary) return false;
  return (
    summary.badge > 0 ||
    summary.mentions > 0 ||
    summary.conversations.some((c) => c.unread > 0 && c.notify_level !== 'none')
  );
}

/** The bell's badge text (3.6): "9+" above 9. */
export function badgeText(count: number): string {
  return count > 9 ? '9+' : String(count);
}

/** The newest-first conversation id after or before the current one, for Alt+Up / Alt+Down (3.2 keyboard). */
export function neighbour(ordered: IConversation[], currentId: number | null, step: 1 | -1): IConversation | null {
  if (ordered.length === 0) return null;
  const index = ordered.findIndex((c) => c.id === currentId);
  if (index === -1) return ordered[0];
  const next = index + step;
  return next < 0 || next >= ordered.length ? null : ordered[next];
}

// ── Header and composer words (3.2) ─────────────────────────────────────────────────────────────

/** The composer's placeholder: "Message #general", "Message Priya Shah", "Comment on this dashboard". */
export function composerPlaceholder(
  conversation: Pick<IConversation, 'kind' | 'name' | 'title' | 'people'> | null
): string {
  if (!conversation || conversation.kind === 'thread') return 'Comment on this board';
  return `Message ${fullTitle(conversation)}`;
}

/** The hint under the composer; "# shares a chart" only while chart cards are on (4.5). */
export function composerHint(chartCards: boolean): string {
  const parts = ['Enter sends', 'Shift+Enter adds a line', '@ mentions someone'];
  if (chartCards) parts.push('# shares a chart');
  return parts.join(' · ');
}

/** "1 member", "12 members". */
export function memberCount(count: number): string {
  return `${count.toLocaleString('en-US')} ${count === 1 ? 'member' : 'members'}`;
}

/** The Browse channels row's second line (3.3): "12 members · " and the channel's topic, when it has one. */
export function channelLine(channel: Pick<IBrowseChannel, 'member_count' | 'topic'>): string {
  const topic = channel.topic?.trim();
  return topic ? `${memberCount(channel.member_count)} · ${topic}` : memberCount(channel.member_count);
}

// ── Messages: grouping and dividers (3.2) ───────────────────────────────────────────────────────

/** Messages by the same author within 5 minutes share one avatar and name (3.2). */
export const GROUP_MS = 5 * 60_000;

export type MessageRow =
  | { type: 'day'; key: string; label: string }
  | { type: 'new'; key: string }
  | { type: 'message'; key: string; message: ListMessage; head: boolean };

function dayKey(date: Date): string {
  return `${date.getFullYear()}-${date.getMonth()}-${date.getDate()}`;
}

/** "Today", "Yesterday", "Mon 21 Dec" (and the year when it isn't this one), in the browser's time zone. */
export function dayLabel(iso: string, now: number, locale?: string): string {
  const date = new Date(iso);
  const today = new Date(now);
  if (dayKey(date) === dayKey(today)) return 'Today';
  const yesterday = new Date(now);
  yesterday.setDate(yesterday.getDate() - 1);
  if (dayKey(date) === dayKey(yesterday)) return 'Yesterday';
  const options: Intl.DateTimeFormatOptions = { weekday: 'short', day: 'numeric', month: 'short' };
  if (date.getFullYear() !== today.getFullYear()) options.year = 'numeric';
  // en-GB puts the day before the month ("Mon 21 Dec"); the browser's language decides when given.
  return date.toLocaleDateString(locale ?? 'en-GB', options).replace(/,/g, '');
}

/** "14:32" in the browser's locale. */
export function timeLabel(iso: string, locale?: string): string {
  return new Date(iso).toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' });
}

function authorId(message: ListMessage): number | null {
  return message.author?.id ?? null;
}

/**
 * The message area's rows: a day divider when the day changes, the "New messages" divider above the first message
 * after the member's read position that someone else wrote, and each message marked `head` when it starts a group
 * (another author, more than 5 minutes after the last one, after a divider, or not a member's own message).
 */
export function buildRows(
  items: ListMessage[],
  options: { now: number; readSeq: number | null; meId: number; locale?: string }
): MessageRow[] {
  const rows: MessageRow[] = [];
  let previous: ListMessage | null = null;
  let newShown = false;
  for (const message of items) {
    const at = new Date(message.created_at);
    const newDay = !previous || dayKey(at) !== dayKey(new Date(previous.created_at));
    if (newDay)
      rows.push({
        type: 'day',
        key: `day-${dayKey(at)}`,
        label: dayLabel(message.created_at, options.now, options.locale)
      });
    const isNew =
      !newShown &&
      options.readSeq !== null &&
      !('pending' in message) &&
      message.seq > options.readSeq &&
      authorId(message) !== options.meId;
    if (isNew) {
      rows.push({ type: 'new', key: 'new-messages' });
      newShown = true;
    }
    const head =
      newDay ||
      isNew ||
      !previous ||
      message.source !== 'user' ||
      previous.source !== 'user' ||
      authorId(previous) !== authorId(message) ||
      authorId(message) === null ||
      at.getTime() - Date.parse(previous.created_at) > GROUP_MS;
    rows.push({ type: 'message', key: messageKey(message), message, head });
    previous = message;
  }
  return rows;
}

/** A stable React key: the server's id, or the sender's temporary id while it waits. */
export function messageKey(message: ListMessage): string {
  return 'pending' in message ? `pending-${message.client_id}` : `m-${message.id}`;
}

/** The highest seq the server has given in the list (pending ones have none). */
export function newestSeq(items: ListMessage[]): number {
  let seq = 0;
  for (const message of items) if (!('pending' in message) && message.seq > seq) seq = message.seq;
  return seq;
}

/** Edit: the author only, within the edit window (0: any time), not deleted, not an alert's post (4.3). */
export function canEditMessage(
  message: ListMessage,
  meId: number,
  editWindowMinutes: number,
  now: number,
  canPost: boolean
): boolean {
  if (!canPost || message.deleted || 'pending' in message || message.source !== 'user') return false;
  if (authorId(message) !== meId) return false;
  if (editWindowMinutes <= 0) return true;
  return now - Date.parse(message.created_at) <= editWindowMinutes * 60_000;
}

/** Delete: the author when "People can delete their own messages" is on, or Manage Team chat at any time (4.3). */
export function canDeleteMessage(
  message: ListMessage,
  meId: number,
  allowDeleteOwn: boolean,
  manage: boolean
): boolean {
  if (message.deleted || 'pending' in message) return false;
  if (manage) return true;
  return allowDeleteOwn && authorId(message) === meId && message.source === 'user';
}

/** The member's newest own message they may still edit (Up arrow in an empty composer, 3.2). */
export function lastEditable(
  items: ListMessage[],
  meId: number,
  editWindowMinutes: number,
  now: number,
  canPost: boolean
): IMessage | null {
  for (let index = items.length - 1; index >= 0; index--) {
    const message = items[index];
    if (canEditMessage(message, meId, editWindowMinutes, now, canPost)) return message;
  }
  return null;
}

/** "Copy link": `/app/chat/{id}?m={seq}` (3.2). */
export function messageLink(conversationId: number, seq: number, origin = ''): string {
  return `${origin}/app/chat/${conversationId}?m=${seq}`;
}

// ── The message list in the browser's cache ─────────────────────────────────────────────────────

const isPending = (message: ListMessage): message is IPendingMessage => 'pending' in message;

/**
 * Messages from the server merged into what the browser holds: one row per seq (the newer copy wins), a pending
 * message replaced by the server's copy with the same client id, server rows in seq order, pending ones last.
 */
export function mergeMessages(items: ListMessage[], incoming: IMessage[]): ListMessage[] {
  const bySeq = new Map<number, IMessage>();
  const pending: IPendingMessage[] = [];
  for (const message of items) {
    if (isPending(message)) pending.push(message);
    else bySeq.set(message.seq, message);
  }
  const arrived = new Set<string>();
  for (const message of incoming) {
    bySeq.set(message.seq, message);
    if (message.client_id) arrived.add(message.client_id);
  }
  const server = [...bySeq.values()].sort((a, b) => a.seq - b.seq);
  return [...server, ...pending.filter((message) => !message.client_id || !arrived.has(message.client_id))];
}

/** The first page of a conversation as the cached list. */
export function listFromPage(page: IMessagePage): IMessageList {
  return { items: mergeMessages([], page.items), has_more_before: page.has_more_before, last_seq: page.last_seq };
}

/** An older page (scrolling to the top) added in front. */
export function withOlder(list: IMessageList, page: IMessagePage): IMessageList {
  return { ...list, items: mergeMessages(list.items, page.items), has_more_before: page.has_more_before };
}

/** Newer messages (a stream event, a reply to Send, a catch-up after a reconnect) added at the end. */
export function withNewer(list: IMessageList, messages: IMessage[]): IMessageList {
  const items = mergeMessages(list.items, messages);
  return { ...list, items, last_seq: Math.max(list.last_seq, newestSeq(items)) };
}

/** A message changed (edited or deleted) in place; unknown seqs are ignored. */
export function withChanged(list: IMessageList, message: IMessage): IMessageList {
  if (!list.items.some((item) => !isPending(item) && item.seq === message.seq)) return list;
  return { ...list, items: list.items.map((item) => (!isPending(item) && item.seq === message.seq ? message : item)) };
}

/** A deleted message keeps its row: "This message was deleted." (3.2). */
export function withDeleted(list: IMessageList, seq: number, at: string): IMessageList {
  return {
    ...list,
    items: list.items.map((item) =>
      !isPending(item) && item.seq === seq
        ? { ...item, deleted: true, text: '', card: null, edited_at: item.edited_at ?? at }
        : item
    )
  };
}

/** A message the member just sent, shown at once in the pending style. */
export function pendingMessage(
  clientId: string,
  text: string,
  card: IMessage['card'],
  author: IMessage['author'],
  now: number
): IPendingMessage {
  return {
    id: -1,
    seq: Number.MAX_SAFE_INTEGER,
    author,
    text,
    mentions: [],
    mentions_all: false,
    card,
    source: 'user',
    edited_at: null,
    deleted: false,
    created_at: new Date(now).toISOString(),
    client_id: clientId,
    pending: 'sending'
  };
}

/** A pending message's state changed (failed, or sending again on Retry). */
export function withPendingState(
  list: IMessageList,
  clientId: string,
  state: IPendingMessage['pending'] | null
): IMessageList {
  const items: ListMessage[] = [];
  for (const item of list.items) {
    if (isPending(item) && item.client_id === clientId) {
      if (state) items.push({ ...item, pending: state });
    } else items.push(item);
  }
  return { ...list, items };
}

// ── Message text: the Markdown subset and mention tokens (4.3) ──────────────────────────────────

export type InlinePart =
  | { type: 'text'; text: string }
  | { type: 'bold'; text: string }
  | { type: 'italic'; text: string }
  | { type: 'code'; text: string }
  | { type: 'link'; text: string; href: string }
  | { type: 'mention'; id: number }
  | { type: 'all' };

export type TextBlock = { type: 'code'; text: string } | { type: 'lines'; lines: InlinePart[][] };

/** Links are safe: http(s) only (4.3). */
export function safeHref(url: string): string | null {
  return /^https?:\/\/[^\s<>"]+$/i.test(url) ? url : null;
}

// Order matters: tokens and code first, so nothing inside them is read as Markdown.
const INLINE =
  /<@(\d+)>|<!all>|`([^`\n]+)`|\*\*([^*\n]+)\*\*|\*([^*\n]+)\*|(?<![\w])_([^_\n]+)_(?![\w])|\[([^\]\n]+)\]\(([^)\s]+)\)|(https?:\/\/[^\s<>"]+[^\s<>".,;:!?)\]])/g;

/** One line of text as parts: mentions, @all, `code`, **bold**, *italic* or _italic_, [links](url) and bare URLs. */
export function parseInline(line: string): InlinePart[] {
  const parts: InlinePart[] = [];
  let last = 0;
  const push = (part: InlinePart): void => {
    const previous = parts[parts.length - 1];
    if (part.type === 'text' && previous?.type === 'text') previous.text += part.text;
    else parts.push(part);
  };
  for (const match of line.matchAll(INLINE)) {
    const index = match.index ?? 0;
    if (index > last) push({ type: 'text', text: line.slice(last, index) });
    const [whole, mention, code, bold, starItalic, lineItalic, linkText, linkUrl, bare] = match;
    if (mention !== undefined) push({ type: 'mention', id: Number(mention) });
    else if (whole === '<!all>') push({ type: 'all' });
    else if (code !== undefined) push({ type: 'code', text: code });
    else if (bold !== undefined) push({ type: 'bold', text: bold });
    else if (starItalic !== undefined || lineItalic !== undefined)
      push({ type: 'italic', text: (starItalic ?? lineItalic)! });
    else if (linkText !== undefined && linkUrl !== undefined) {
      const href = safeHref(linkUrl);
      push(href ? { type: 'link', text: linkText, href } : { type: 'text', text: whole });
    } else if (bare !== undefined) {
      const href = safeHref(bare);
      push(href ? { type: 'link', text: bare, href } : { type: 'text', text: whole });
    }
    last = index + whole.length;
  }
  if (last < line.length) push({ type: 'text', text: line.slice(last) });
  return parts;
}

/** A message's text as blocks: fenced code blocks (```) kept as they are, everything else as lines of parts. */
export function parseBody(text: string): TextBlock[] {
  const blocks: TextBlock[] = [];
  const pieces = text.split(/```/);
  // An unclosed fence stays plain text: the last fence and what follows it join the text before.
  if (pieces.length % 2 === 0) pieces.splice(-2, 2, `${pieces[pieces.length - 2]}\`\`\`${pieces[pieces.length - 1]}`);
  pieces.forEach((piece, index) => {
    if (index % 2 === 1) {
      // "```sql" names a language: the word after the fence isn't part of the code.
      const body = piece.startsWith('\n') ? piece.slice(1) : piece.replace(/^[\w+-]{1,20}\n/, '');
      blocks.push({ type: 'code', text: body.replace(/\n$/, '') });
      return;
    }
    const trimmed = piece.replace(/^\n/, '').replace(/\n$/, '');
    if (!trimmed) return;
    blocks.push({ type: 'lines', lines: trimmed.split('\n').map(parseInline) });
  });
  return blocks;
}

/** The text with tokens as names and Markdown marks dropped: notification snippets, copy, the launcher. */
export function plainText(text: string, names: (id: number) => string): string {
  return text
    .replace(/<@(\d+)>/g, (_, id: string) => `@${names(Number(id))}`)
    .replace(/<!all>/g, '@all')
    .replace(/```/g, '')
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/`([^`]+)`/g, '$1');
}

// ── The composer (3.2) ──────────────────────────────────────────────────────────────────────────

/** Max message length (4.3). */
export const MAX_MESSAGE = 4000;

/** "4,012 / 4,000" past the limit; null below it. */
export function lengthCounter(length: number): string | null {
  if (length <= MAX_MESSAGE) return null;
  return `${length.toLocaleString('en-US')} / ${MAX_MESSAGE.toLocaleString('en-US')}`;
}

export interface IMentionTrigger {
  /** Where the "@" is. */
  start: number;
  /** What follows it, up to the caret. */
  query: string;
}

/**
 * The "@" being typed at the caret, or null: an "@" at the start or after a space or bracket, then up to 40
 * characters with no line break and at most two spaces ("@Priya Sh" still searches).
 */
export function mentionTrigger(text: string, caret: number): IMentionTrigger | null {
  const before = text.slice(0, caret);
  const at = before.lastIndexOf('@');
  if (at === -1) return null;
  const prior = at === 0 ? '' : before[at - 1];
  if (prior && !/[\s([{]/.test(prior)) return null;
  const query = before.slice(at + 1);
  if (query.length > 40 || /\n/.test(query) || (query.match(/ /g) ?? []).length > 2) return null;
  if (query.startsWith(' ')) return null;
  return { start: at, query };
}

/** The "#" just typed at the caret opens the chart picker: "#" at the start or after a space. */
export function chartTrigger(text: string, caret: number): boolean {
  if (caret < 1 || text[caret - 1] !== '#') return false;
  const prior = caret >= 2 ? text[caret - 2] : '';
  return !prior || /\s/.test(prior);
}

/** The picked name put in place of "@query", with a space after it; the new caret. */
export function applyMention(
  text: string,
  trigger: IMentionTrigger,
  caret: number,
  label: string
): { text: string; caret: number } {
  const insert = `@${label} `;
  const next = `${text.slice(0, trigger.start)}${insert}${text.slice(caret).replace(/^ /, '')}`;
  return { text: next, caret: trigger.start + insert.length };
}

export interface IPicked {
  id: number;
  name: string;
}

const escapeRegex = (value: string): string => value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

/**
 * The draft with "@Name" turned into the stored tokens (4.3): `<@18>` for each person picked in the popup (longest
 * names first, so "@Priya Shah" wins over "@Priya"), `<!all>` for "@all" when it was offered.
 */
export function encodeMentions(text: string, picked: IPicked[], allowAll: boolean): string {
  let out = text;
  const names = [...picked].sort((a, b) => b.name.length - a.name.length);
  for (const person of names) {
    out = out.replace(new RegExp(`(^|[\\s([{])@${escapeRegex(person.name)}(?![\\w])`, 'g'), `$1<@${person.id}>`);
  }
  if (allowAll) out = out.replace(/(^|[\s([{])@all(?![\w])/g, '$1<!all>');
  return out;
}

/** Stored text back to what the edit box shows: "@Priya Shah" for `<@18>`, "@all" for `<!all>`. */
export function decodeMentions(text: string, names: (id: number) => string): string {
  return text.replace(/<@(\d+)>/g, (_, id: string) => `@${names(Number(id))}`).replace(/<!all>/g, '@all');
}

/** The people mentioned in a stored text, so an edit keeps them as tokens. */
export function mentionedIds(text: string): number[] {
  return [...new Set([...text.matchAll(/<@(\d+)>/g)].map((match) => Number(match[1])))];
}

// ── Dialogs (3.3 to 3.5) ────────────────────────────────────────────────────────────────────────

/** Channel names: lower case, spaces to "-", only a-z 0-9 - _ (4.2), at most 80 characters. */
export function normaliseChannelName(raw: string): string {
  return raw
    .toLowerCase()
    .replace(/\s/g, '-')
    .replace(/[^a-z0-9_-]/g, '')
    .slice(0, 80);
}

export const TOPIC_MAX = 250;

/** Whether "Create channel" may be pressed (3.5). */
export function channelNameValid(name: string): boolean {
  return /^[a-z0-9_-]{1,80}$/.test(name);
}

/** How many people New message may pick besides the member (3.4): DMs only 1, else group size minus one. */
export function maxPicks(
  settings: Pick<IChatEffectiveSettings, 'allow_dms' | 'allow_group_dms' | 'group_dm_max_members'>
): number {
  if (!settings.allow_group_dms) return settings.allow_dms ? 1 : 0;
  return Math.max(1, settings.group_dm_max_members - 1);
}

/** Whether "Start conversation" may be pressed with this many people picked. */
export function canStart(
  count: number,
  settings: Pick<IChatEffectiveSettings, 'allow_dms' | 'allow_group_dms' | 'group_dm_max_members'>
): boolean {
  if (count === 0 || count > maxPicks(settings)) return false;
  return count === 1 ? settings.allow_dms : settings.allow_group_dms;
}

/** The New message subtitle (3.4); the number is the effective group size. */
export function newMessageSubtitle(
  settings: Pick<IChatEffectiveSettings, 'allow_dms' | 'allow_group_dms' | 'group_dm_max_members'>
): string {
  const size = settings.group_dm_max_members;
  if (!settings.allow_group_dms) return 'A direct message to one person.';
  if (!settings.allow_dms) return `A group message for up to ${size} people, counting you.`;
  return `Message one person, or start a group with as many as ${size} people, counting you.`;
}

/** "New message" shows when the member may post and DMs or groups are on (3.1). */
export function canStartConversations(
  can: { post: boolean },
  settings: Pick<IChatEffectiveSettings, 'allow_dms' | 'allow_group_dms'>,
  supportSession = false
): boolean {
  return can.post && !supportSession && (settings.allow_dms || settings.allow_group_dms);
}

// ── Notifications (3.6) ─────────────────────────────────────────────────────────────────────────

/** "#general" whether the server sent "general" or "#general". */
function channelTitle(title: string): string {
  return title.startsWith('#') ? title : `#${title}`;
}

/** The row's first line (3.6). */
export function notificationLine(notification: INotification): string {
  const who = notification.actor?.name ?? 'Someone';
  const where = notification.conversation_title;
  if ((notification.source === 'alert' || notification.source === 'report') && notification.source_name) {
    const what = notification.source === 'report' ? 'digest' : notification.source;
    return `${notification.source_name} ${what} in ${channelTitle(where)}`;
  }
  switch (notification.kind) {
    case 'mention':
      return notification.conversation_kind === 'channel' || notification.conversation_kind == null
        ? `${who} mentioned you in ${channelTitle(where)}`
        : `${who} mentioned you in ${where}`;
    case 'all':
      return `${who} used @all in ${channelTitle(where)}`;
    case 'dm':
      return `${who} sent you a message`;
    case 'group':
      return `${who} in ${where}`;
    case 'thread':
      return `${who} commented on ${where}`;
    default:
      return `${who} in ${where}`;
  }
}

export type NotificationTarget =
  { kind: 'chat'; path: string } | { kind: 'dashboard'; dashboardId: number; slug: string | null; name: string };

/**
 * Where a notification opens (3.6, 3.9): the conversation scrolled to the message, or for comments the dashboard with
 * its panel open. Boards open by slug; when the server doesn't send it the caller looks it up by name.
 */
export function notificationTarget(notification: INotification): NotificationTarget {
  const isThread = notification.kind === 'thread' || notification.resource_type === 'dashboard';
  if (isThread && typeof notification.resource_id === 'number') {
    return {
      kind: 'dashboard',
      dashboardId: notification.resource_id,
      slug: notification.resource_slug ?? null,
      name: notification.conversation_title
    };
  }
  return { kind: 'chat', path: messageLink(notification.conversation_id, notification.message_seq) };
}

/** A dashboard's address with its comments panel open (3.9). */
export function commentsPath(slug: string): string {
  return `/app/dashboards/${slug}?comments=1`;
}

/** "now", "5 min", "3 h", "Yesterday", then the date ("21 Dec") (3.6). */
export function shortAgo(iso: string, now: number, locale?: string): string {
  const then = Date.parse(iso);
  const minutes = Math.floor((now - then) / 60_000);
  if (minutes < 1) return 'now';
  if (minutes < 60) return `${minutes} min`;
  const date = new Date(then);
  if (dayKey(date) === dayKey(new Date(now))) return `${Math.floor(minutes / 60)} h`;
  const yesterday = new Date(now);
  yesterday.setDate(yesterday.getDate() - 1);
  if (dayKey(date) === dayKey(yesterday)) return 'Yesterday';
  const options: Intl.DateTimeFormatOptions = { day: 'numeric', month: 'short' };
  if (date.getFullYear() !== new Date(now).getFullYear()) options.year = 'numeric';
  return date.toLocaleDateString(locale ?? 'en-GB', options);
}

// ── Chart cards (4.5) ───────────────────────────────────────────────────────────────────────────

function valueText(value: unknown): string | null {
  if (value === null || value === undefined || value === '') return null;
  if (Array.isArray(value)) {
    const items = value.map(valueText).filter((item): item is string => Boolean(item));
    return items.length ? items.join(', ') : null;
  }
  if (typeof value === 'object') {
    const record = value as Record<string, unknown>;
    if (typeof record.label === 'string') return record.label;
    if (typeof record.preset === 'string') return presetText(record.preset);
    const from = valueText(record.from ?? record.start ?? record.min);
    const to = valueText(record.to ?? record.end ?? record.max);
    if (from || to) return `${from ?? '...'} to ${to ?? '...'}`;
    return null;
  }
  return String(value);
}

/** "last_90_days" -> "Last 90 days". */
function presetText(preset: string): string {
  const words = preset.replace(/[_-]+/g, ' ').trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** "Region: North, South · Last 90 days" (3.2): each set filter, with its label when known. */
export function filterSummary(filters: Record<string, unknown>, labels: Record<string, string> = {}): string {
  const parts: string[] = [];
  for (const [key, value] of Object.entries(filters)) {
    const text = valueText(value);
    if (!text) continue;
    const label = labels[key];
    // A date preset reads on its own ("Last 90 days"); other filters say what they filter when the label is known.
    const isPreset = typeof value === 'object' && value !== null && !Array.isArray(value) && 'preset' in value;
    parts.push(isPreset || !label ? text : `${label}: ${text}`);
  }
  return parts.join(' · ');
}

/** "Open in dashboard": the dashboard with the card's filters in `?f=` (Phase 05's address state). */
export function cardDashboardPath(slug: string, filters: Record<string, unknown> | null | undefined): string {
  const encoded = encodeState({ filters: filters ?? {}, cross: [] });
  return encoded ? `/app/dashboards/${slug}?f=${encoded}` : `/app/dashboards/${slug}`;
}

// ── Settings > Team chat (3.8) ──────────────────────────────────────────────────────────────────

export type NumberSetting =
  | 'group_dm_max_members'
  | 'edit_window_minutes'
  | 'mention_all_per_hour'
  | 'mention_all_per_day'
  | 'email_delay_minutes'
  | 'retention_days';

/** The editable values, numbers as typed (so a half-typed value can be shown red). */
export interface IChatSettingsDraft {
  enabled: boolean;
  allow_dms: boolean;
  allow_group_dms: boolean;
  group_dm_max_members: string;
  edit_window_minutes: string;
  allow_delete_own: boolean;
  allow_mention_all: boolean;
  mention_all_per_hour: string;
  mention_all_per_day: string;
  email_default: boolean;
  email_delay_minutes: string;
  push_default: boolean;
  push_show_text: boolean;
  retention_days: string;
  /** Default channel ids, sorted, joined by "," (compared as text). */
  default_channels: string;
}

export function draftFrom(settings: IChatSettingsValues, enabled: boolean): IChatSettingsDraft {
  return {
    enabled,
    allow_dms: settings.allow_dms,
    allow_group_dms: settings.allow_group_dms,
    group_dm_max_members: String(settings.group_dm_max_members),
    edit_window_minutes: String(settings.edit_window_minutes),
    allow_delete_own: settings.allow_delete_own,
    allow_mention_all: settings.allow_mention_all,
    mention_all_per_hour: String(settings.mention_all_per_hour),
    mention_all_per_day: String(settings.mention_all_per_day),
    email_default: settings.email_default !== 'off',
    email_delay_minutes: String(settings.email_delay_minutes),
    push_default: settings.push_default,
    push_show_text: settings.push_show_text,
    retention_days: String(settings.retention_days),
    default_channels: [...settings.default_channels].sort((a, b) => a - b).join(',')
  };
}

/** The ranges of 3.8 "Validation"; the plan's caps lower some maxima (and raise the history minimum). */
export function settingRange(key: NumberSetting, plan: IChatPlanCaps | null): { min: number; max: number } {
  switch (key) {
    case 'group_dm_max_members':
      return { min: 3, max: Math.min(50, plan?.group_dm_max_members ?? 50) };
    case 'edit_window_minutes':
      return { min: 0, max: 1440 };
    case 'mention_all_per_hour':
      return { min: 1, max: 100 };
    case 'mention_all_per_day':
      return { min: 1, max: Math.min(1000, plan?.all_mentions_per_day ?? 1000) };
    case 'email_delay_minutes':
      return { min: 1, max: 1440 };
    case 'retention_days':
      return plan?.history_days ? { min: 1, max: plan.history_days } : { min: 0, max: 3650 };
  }
}

export const NUMBER_SETTINGS: NumberSetting[] = [
  'group_dm_max_members',
  'edit_window_minutes',
  'mention_all_per_hour',
  'mention_all_per_day',
  'email_delay_minutes',
  'retention_days'
];

/** "Enter a number from {min} to {max}." for each value out of its range (3.8). */
export function settingsProblems(
  draft: IChatSettingsDraft,
  plan: IChatPlanCaps | null
): Partial<Record<NumberSetting, string>> {
  const problems: Partial<Record<NumberSetting, string>> = {};
  for (const key of NUMBER_SETTINGS) {
    const { min, max } = settingRange(key, plan);
    const text = draft[key].trim();
    const value = Number(text);
    if (!/^\d+$/.test(text) || value < min || value > max) {
      problems[key] = `Enter a number from ${min.toLocaleString('en-US')} to ${max.toLocaleString('en-US')}.`;
    }
  }
  return problems;
}

/** What `PUT /chat/settings` takes for the changed values (the Team chat switch goes elsewhere). */
export function settingsChanges(saved: IChatSettingsDraft, draft: IChatSettingsDraft): Partial<IChatSettingsValues> {
  const out: Partial<Record<keyof IChatSettingsValues, unknown>> = {};
  for (const key of Object.keys(draft) as (keyof IChatSettingsDraft)[]) {
    if (key === 'enabled' || saved[key] === draft[key]) continue;
    if (key === 'email_default') out.email_default = draft.email_default ? 'immediate' : 'off';
    else if (key === 'default_channels')
      out.default_channels = draft.default_channels ? draft.default_channels.split(',').map(Number) : [];
    else if ((NUMBER_SETTINGS as string[]).includes(key)) out[key] = Number(draft[key]);
    else out[key] = draft[key];
  }
  return out as Partial<IChatSettingsValues>;
}

/** A channel's Default switch in the draft. */
export function withDefault(draft: IChatSettingsDraft, channelId: number, on: boolean): IChatSettingsDraft {
  const ids = new Set(draft.default_channels ? draft.default_channels.split(',').map(Number) : []);
  if (on) ids.add(channelId);
  else ids.delete(channelId);
  return { ...draft, default_channels: [...ids].sort((a, b) => a - b).join(',') };
}

export function isDefault(draft: IChatSettingsDraft, channelId: number): boolean {
  return draft.default_channels.split(',').includes(String(channelId));
}

/** "Version 1 · created 21/12/2026", with the progress while older messages move (3.8 card 7). */
export function keyLine(
  key: { current_version: number; created_at: string; rotating: boolean; progress?: number | null },
  locale?: string
): string {
  const made = new Date(key.created_at).toLocaleDateString(locale ?? 'en-GB', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric'
  });
  const base = `Version ${key.current_version} · created ${made}`;
  if (!key.rotating) return base;
  const progress = typeof key.progress === 'number' ? ` (${Math.round(key.progress)}%)` : '';
  return `${base} · moving older messages${progress}`;
}

/** "1 minute", "5 minutes". */
export function minutes(count: number): string {
  return `${count} ${count === 1 ? 'minute' : 'minutes'}`;
}

/** The User Settings email choices (3.7): "(on)" follows the workspace, "5" is its Email delay. */
export function emailChoices(workspaceEmail: string, delayMinutes: number): { value: string; label: string }[] {
  const on = workspaceEmail !== 'off';
  return [
    { value: 'default', label: `Workspace default (${on ? 'on' : 'off'})` },
    { value: 'delayed', label: `On, once unread for ${minutes(delayMinutes)}` },
    { value: 'off', label: 'Off' }
  ];
}

// ── Unread summary in the cache (4.7) ───────────────────────────────────────────────────────────

/** The summary after the member read a conversation up to `seq`: its unread and mentions gone, the badge lowered. */
export function summaryAfterRead(summary: IUnreadSummary, conversationId: number, seq: number): IUnreadSummary {
  let badge = summary.badge;
  let mentions = summary.mentions;
  const conversations = summary.conversations.map((c) => {
    if (c.id !== conversationId || seq < c.last_seq) return c;
    const countsAll = c.kind !== 'channel' && c.notify_level === 'all';
    badge -= (countsAll ? c.unread : 0) + c.mentions;
    mentions -= c.mentions;
    return { ...c, last_read_seq: seq, unread: 0, mentions: 0 };
  });
  return { conversations, badge: Math.max(0, badge), mentions: Math.max(0, mentions) };
}

/** A conversation in the list after it was read: no unread, no mentions, the new read position. */
export function conversationAfterRead(conversation: IConversation, seq: number): IConversation {
  if (seq < conversation.last_seq) return conversation;
  return {
    ...conversation,
    unread: 0,
    mentions: 0,
    me: conversation.me
      ? { ...conversation.me, last_read_seq: Math.max(conversation.me.last_read_seq, seq) }
      : conversation.me
  };
}

/**
 * A new message in the list's row (stream `message.created`): newer activity and seq, and one more unread when
 * someone else wrote it after the member's read position. Mentions arrive with the next unread summary.
 */
export function conversationAfterMessage(conversation: IConversation, message: IMessage, meId: number): IConversation {
  if (message.seq <= conversation.last_seq) return conversation;
  const mine = message.author?.id === meId;
  const readSeq = conversation.me?.last_read_seq ?? 0;
  return {
    ...conversation,
    last_seq: message.seq,
    last_message_at: message.created_at,
    unread: !mine && message.seq > readSeq ? conversation.unread + 1 : conversation.unread
  };
}

/** The same in the unread summary (plain channel messages send no `unread.changed`: plan contract). */
export function summaryAfterMessage(
  summary: IUnreadSummary,
  conversationId: number,
  message: IMessage,
  meId: number
): IUnreadSummary {
  const mine = message.author?.id === meId;
  let changed = false;
  const conversations = summary.conversations.map((c) => {
    if (c.id !== conversationId || message.seq <= c.last_seq) return c;
    changed = true;
    return { ...c, last_seq: message.seq, unread: !mine && message.seq > c.last_read_seq ? c.unread + 1 : c.unread };
  });
  return changed ? { ...summary, conversations } : summary;
}

/** Unread counts from the summary laid onto the conversation list (each poll or stream event brings new ones). */
export function withUnread(list: IConversation[], summary: IUnreadSummary): IConversation[] {
  const byId = new Map(summary.conversations.map((c) => [c.id, c]));
  let changed = false;
  const next = list.map((c) => {
    const found = byId.get(c.id);
    if (!found) return c;
    if (found.unread === c.unread && found.mentions === c.mentions && found.last_seq === c.last_seq) return c;
    changed = true;
    return {
      ...c,
      unread: found.unread,
      mentions: found.mentions,
      last_seq: found.last_seq,
      me: c.me ? { ...c.me, last_read_seq: found.last_read_seq } : c.me
    };
  });
  return changed ? next : list;
}

// ── Quick Launcher (3.19) ───────────────────────────────────────────────────────────────────────

export interface IChatLauncherRow {
  id: string;
  label: string;
  hint: string;
  path: string;
  kind: 'channel' | 'person';
}

/** "Go to #general" for each channel, "Message Priya Shah" for each DM or group whose name holds the text. */
export function launcherRows(list: IConversation[], query: string, limit = 5): IChatLauncherRow[] {
  const needle = query.trim().toLowerCase().replace(/^#/, '');
  const match = (text: string): boolean => !needle || text.toLowerCase().includes(needle);
  const { channels, direct } = splitSections(list);
  const channelRows = channels
    .filter((c) => !c.archived && match(displayName(c)))
    .slice(0, limit)
    .map((c) => ({
      id: `chat-${c.id}`,
      label: `Go to #${displayName(c)}`,
      hint: c.topic ?? 'Channel',
      path: `/app/chat/${c.id}`,
      kind: 'channel' as const
    }));
  const personRows = direct
    .filter((c) => match(displayName(c)))
    .slice(0, limit)
    .map((c) => ({
      id: `chat-${c.id}`,
      label: `Message ${displayName(c)}`,
      hint: c.kind === 'group' ? 'Group message' : 'Direct message',
      path: `/app/chat/${c.id}`,
      kind: 'person' as const
    }));
  return [...channelRows, ...personRows];
}
