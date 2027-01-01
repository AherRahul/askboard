/**
 * Team chat rules (plan 13, 3.1 to 3.9, 4.1 to 4.8): sections, unread styles, grouping, text, composer, dialogs,
 * notifications, settings and the cache updates.
 */
import { describe, expect, it } from 'vitest';
import {
  anythingUnread,
  applyMention,
  badgeText,
  buildRows,
  canDeleteMessage,
  canEditMessage,
  canStart,
  canStartConversations,
  cardDashboardPath,
  channelLine,
  channelNameValid,
  chartTrigger,
  composerHint,
  composerPlaceholder,
  commentsPath,
  conversationAfterMessage,
  conversationAfterRead,
  dayLabel,
  decodeMentions,
  draftFrom,
  emailChoices,
  encodeMentions,
  filterConversations,
  filterSummary,
  fullTitle,
  isDefault,
  keyLine,
  lastEditable,
  launcherRows,
  lengthCounter,
  listFromPage,
  maxPicks,
  mentionedIds,
  mentionTrigger,
  MUTE_FOREVER,
  mutedLine,
  muteUntil,
  mergeMessages,
  neighbour,
  newestSeq,
  newMessageSubtitle,
  normaliseChannelName,
  notificationLine,
  notificationTarget,
  parseBody,
  parseInline,
  pendingMessage,
  plainText,
  rowStyle,
  safeHref,
  settingsChanges,
  settingsProblems,
  shortAgo,
  splitSections,
  summaryAfterMessage,
  summaryAfterRead,
  withChanged,
  withDefault,
  withDeleted,
  withNewer,
  withOlder,
  withPendingState,
  withUnread
} from './chat-logic';
import type { IChatSettingsValues, IConversation, IMessage, INotification, IUnreadSummary } from './chat-types';

const NOW = new Date(2026, 11, 25, 15, 0, 0).getTime(); // Fri 25 Dec 2026, 15:00 local

function conversation(over: Partial<IConversation>): IConversation {
  return {
    id: 1,
    kind: 'channel',
    name: 'general',
    slug: 'general',
    title: '#general',
    topic: 'Everyone in the workspace',
    is_private: false,
    resource_type: null,
    resource_id: null,
    archived: false,
    member_count: 1,
    last_seq: 0,
    last_message_at: null,
    people: [],
    me: { joined: true, role: 'member', last_read_seq: 0, notify_level: 'mentions', muted_until: null },
    unread: 0,
    mentions: 0,
    ...over
  };
}

function message(seq: number, over: Partial<IMessage> = {}): IMessage {
  return {
    id: seq * 10,
    seq,
    author: { id: 18, name: 'Priya Shah', initials: 'PS' },
    text: `Message ${seq}`,
    mentions: [],
    mentions_all: false,
    card: null,
    source: 'user',
    edited_at: null,
    deleted: false,
    created_at: new Date(NOW - (100 - seq) * 60_000).toISOString(),
    ...over
  };
}

const priya = { user_id: 18, name: 'Priya Shah', initials: 'PS' };
const arun = { user_id: 21, name: 'Arun Rao', initials: 'AR' };

describe('the left column (3.1)', () => {
  const general = conversation({ id: 11 });
  const sales = conversation({ id: 12, name: 'sales', title: '#sales' });
  const old = conversation({ id: 13, name: 'archive-me', title: '#archive-me', archived: true });
  const dm = conversation({
    id: 20,
    kind: 'dm',
    name: null,
    title: 'Priya Shah',
    people: [priya],
    last_message_at: '2026-12-24T10:00:00Z'
  });
  const group = conversation({
    id: 21,
    kind: 'group',
    name: null,
    title: 'Priya Shah, Arun Rao',
    people: [priya, arun],
    last_message_at: '2026-12-25T10:00:00Z'
  });
  const thread = conversation({
    id: 30,
    kind: 'thread',
    name: null,
    title: 'Sales',
    resource_type: 'dashboard',
    resource_id: 4
  });

  it('splits channels (by name, archived last) from DMs and groups (newest first) and leaves threads out', () => {
    const { channels, direct } = splitSections([old, dm, sales, general, group, thread]);
    expect(channels.map((c) => c.id)).toEqual([11, 12, 13]);
    expect(direct.map((c) => c.id)).toEqual([21, 20]);
  });

  it('names conversations', () => {
    expect(fullTitle(general)).toBe('#general');
    expect(fullTitle(group)).toBe('Priya Shah, Arun Rao');
    expect(composerPlaceholder(general)).toBe('Message #general');
    expect(composerPlaceholder(dm)).toBe('Message Priya Shah');
    expect(composerPlaceholder(thread)).toBe('Comment on this board');
  });

  it('finds a conversation by channel or person name', () => {
    const all = [general, sales, dm, group];
    expect(filterConversations(all, 'SAL').map((c) => c.id)).toEqual([12]);
    expect(filterConversations(all, 'arun').map((c) => c.id)).toEqual([21]);
    expect(filterConversations(all, '  ')).toHaveLength(4);
  });

  it('styles unread rows: mentions teal, DMs counted, mentions-only channels bold without a count, muted grey', () => {
    expect(rowStyle(conversation({ unread: 3, mentions: 1 }), NOW)).toEqual({
      bold: true,
      count: 1,
      tone: 'mention',
      muted: false
    });
    expect(rowStyle(conversation({ unread: 3 }), NOW)).toEqual({ bold: true, count: null, tone: null, muted: false });
    expect(rowStyle({ ...dm, unread: 2, me: { ...dm.me!, notify_level: 'all' } }, NOW)).toEqual({
      bold: true,
      count: 2,
      tone: 'plain',
      muted: false
    });
    const muted = conversation({
      unread: 5,
      mentions: 2,
      me: { ...general.me!, muted_until: new Date(NOW + 60_000).toISOString() }
    });
    expect(rowStyle(muted, NOW)).toEqual({ bold: false, count: null, tone: null, muted: true });
    const nothing = conversation({ unread: 5, me: { ...general.me!, notify_level: 'none' } });
    expect(rowStyle(nothing, NOW).bold).toBe(false);
    expect(rowStyle(conversation({}), NOW).bold).toBe(false);
  });

  it('shows the sidebar dot and the bell badge text', () => {
    const empty: IUnreadSummary = { conversations: [], badge: 0, mentions: 0 };
    expect(anythingUnread(undefined)).toBe(false);
    expect(anythingUnread(empty)).toBe(false);
    expect(
      anythingUnread({
        ...empty,
        conversations: [
          { id: 1, last_seq: 2, last_read_seq: 1, unread: 1, mentions: 0, kind: 'channel', notify_level: 'mentions' }
        ]
      })
    ).toBe(true);
    expect(anythingUnread({ ...empty, badge: 1 })).toBe(true);
    expect(badgeText(3)).toBe('3');
    expect(badgeText(9)).toBe('9');
    expect(badgeText(10)).toBe('9+');
  });

  it('moves to the previous or next conversation with Alt+arrows', () => {
    const ordered = [general, sales, dm];
    expect(neighbour(ordered, 11, 1)?.id).toBe(12);
    expect(neighbour(ordered, 11, -1)).toBeNull();
    expect(neighbour(ordered, null, 1)?.id).toBe(11);
    expect(neighbour([], 1, 1)).toBeNull();
  });

  it('builds Quick Launcher rows for channels and people', () => {
    const rows = launcherRows([general, sales, old, dm, group], 'pri');
    expect(rows.map((row) => row.label)).toEqual(['Message Priya Shah, Arun Rao', 'Message Priya Shah']);
    expect(launcherRows([general, sales, old], '#gen').map((row) => [row.label, row.path])).toEqual([
      ['Go to #general', '/app/chat/11']
    ]);
    expect(launcherRows([general, sales, old], '')).toHaveLength(2);
  });
});

describe('the composer words and dialogs (3.2 to 3.5)', () => {
  it('words the hint and the member line', () => {
    expect(composerHint(true)).toBe('Enter sends · Shift+Enter adds a line · @ mentions someone · # shares a chart');
    expect(composerHint(false)).toBe('Enter sends · Shift+Enter adds a line · @ mentions someone');
    expect(channelLine({ member_count: 1, topic: 'Sales numbers' })).toBe('1 member · Sales numbers');
    expect(channelLine({ member_count: 1200, topic: null })).toBe('1,200 members');
  });

  it('normalises and checks channel names', () => {
    expect(normaliseChannelName('Sales Weekly!')).toBe('sales-weekly');
    expect(normaliseChannelName('Q4_targets 2026')).toBe('q4_targets-2026');
    expect(normaliseChannelName('x'.repeat(90))).toHaveLength(80);
    expect(channelNameValid('sales-weekly')).toBe(true);
    expect(channelNameValid('')).toBe(false);
    expect(channelNameValid('Sales')).toBe(false);
  });

  it('limits New message picks to the group size and the switches', () => {
    const on = { allow_dms: true, allow_group_dms: true, group_dm_max_members: 8 };
    expect(maxPicks(on)).toBe(7);
    expect(canStart(0, on)).toBe(false);
    expect(canStart(1, on)).toBe(true);
    expect(canStart(7, on)).toBe(true);
    expect(canStart(8, on)).toBe(false);
    expect(maxPicks({ ...on, allow_group_dms: false })).toBe(1);
    expect(canStart(1, { ...on, allow_dms: false })).toBe(false);
    expect(canStart(2, { ...on, allow_dms: false })).toBe(true);
    expect(newMessageSubtitle(on)).toBe('Message one person, or start a group with as many as 8 people, counting you.');
    expect(canStartConversations({ post: true }, on)).toBe(true);
    expect(canStartConversations({ post: false }, on)).toBe(false);
    expect(canStartConversations({ post: true }, { allow_dms: false, allow_group_dms: false })).toBe(false);
    expect(canStartConversations({ post: true }, on, true)).toBe(false);
  });

  it('counts past 4,000 characters', () => {
    expect(lengthCounter(4000)).toBeNull();
    expect(lengthCounter(4012)).toBe('4,012 / 4,000');
  });
});

describe('the @ popup and mention tokens (3.2, 4.3, 4.4)', () => {
  it('opens on "@" at the start or after a space', () => {
    expect(mentionTrigger('@', 1)).toEqual({ start: 0, query: '' });
    expect(mentionTrigger('hi @pri', 7)).toEqual({ start: 3, query: 'pri' });
    expect(mentionTrigger('hi @Priya Sh', 12)).toEqual({ start: 3, query: 'Priya Sh' });
    expect(mentionTrigger('mail a@b.com', 12)).toBeNull();
    expect(mentionTrigger('hi @pri\nyes', 11)).toBeNull();
    expect(mentionTrigger('hi @ x', 6)).toBeNull();
    expect(mentionTrigger('no at', 5)).toBeNull();
  });

  it('opens the chart picker on "#" after a space', () => {
    expect(chartTrigger('#', 1)).toBe(true);
    expect(chartTrigger('see #', 5)).toBe(true);
    expect(chartTrigger('C#', 2)).toBe(false);
    expect(chartTrigger('', 0)).toBe(false);
  });

  it('puts the picked name in place of the query', () => {
    const text = 'hi @pri how are you';
    expect(applyMention(text, { start: 3, query: 'pri' }, 7, 'Priya Shah')).toEqual({
      text: 'hi @Priya Shah how are you',
      caret: 15
    });
  });

  it('turns names into tokens and back', () => {
    const picked = [
      { id: 18, name: 'Priya' },
      { id: 19, name: 'Priya Shah' }
    ];
    expect(encodeMentions('@Priya Shah and @Priya, @all look', picked, true)).toBe('<@19> and <@18>, <!all> look');
    expect(encodeMentions('@all here', picked, false)).toBe('@all here');
    expect(encodeMentions('mail@Priya.com', picked, true)).toBe('mail@Priya.com');
    const names = (id: number): string => ({ 18: 'Priya', 19: 'Priya Shah' })[id] ?? 'someone';
    expect(decodeMentions('<@19> and <!all>', names)).toBe('@Priya Shah and @all');
    expect(mentionedIds('<@19> <@18> <@19>')).toEqual([19, 18]);
    expect(plainText('**Hi** <@19>, see `x` <!all>', names)).toBe('Hi @Priya Shah, see x @all');
  });
});

describe('the Markdown subset (4.3)', () => {
  it('reads bold, italic, code, links, mentions and @all', () => {
    expect(parseInline('**big** and _small_ and *also* `code` <@18> <!all>')).toEqual([
      { type: 'bold', text: 'big' },
      { type: 'text', text: ' and ' },
      { type: 'italic', text: 'small' },
      { type: 'text', text: ' and ' },
      { type: 'italic', text: 'also' },
      { type: 'text', text: ' ' },
      { type: 'code', text: 'code' },
      { type: 'text', text: ' ' },
      { type: 'mention', id: 18 },
      { type: 'text', text: ' ' },
      { type: 'all' }
    ]);
  });

  it('makes links safe: http(s) only', () => {
    expect(parseInline('see https://example.com/a?b=1.')).toEqual([
      { type: 'text', text: 'see ' },
      { type: 'link', text: 'https://example.com/a?b=1', href: 'https://example.com/a?b=1' },
      { type: 'text', text: '.' }
    ]);
    expect(parseInline('[docs](https://x.io)')).toEqual([{ type: 'link', text: 'docs', href: 'https://x.io' }]);
    expect(parseInline('[bad](javascript:alert(1))')).toEqual([{ type: 'text', text: '[bad](javascript:alert(1))' }]);
    expect(safeHref('javascript:alert(1)')).toBeNull();
    expect(parseInline('snake_case_name stays')).toEqual([{ type: 'text', text: 'snake_case_name stays' }]);
  });

  it('keeps code blocks and line breaks', () => {
    expect(parseBody('one\ntwo')).toEqual([
      {
        type: 'lines',
        lines: [[{ type: 'text', text: 'one' }], [{ type: 'text', text: 'two' }]]
      }
    ]);
    expect(parseBody('before\n```sql\nselect **1**\n```\nafter')).toEqual([
      { type: 'lines', lines: [[{ type: 'text', text: 'before' }]] },
      { type: 'code', text: 'select **1**' },
      { type: 'lines', lines: [[{ type: 'text', text: 'after' }]] }
    ]);
    expect(parseBody('open ```fence')).toEqual([{ type: 'lines', lines: [[{ type: 'text', text: 'open ```fence' }]] }]);
  });
});

describe('message rows (3.2)', () => {
  it('groups by author within 5 minutes, divides days and marks the first unread', () => {
    const yesterday = new Date(NOW - 24 * 3600_000).toISOString();
    const items = [
      message(1, { created_at: yesterday }),
      message(2, { created_at: new Date(NOW - 10 * 60_000).toISOString() }),
      message(3, { created_at: new Date(NOW - 8 * 60_000).toISOString() }),
      message(4, { created_at: new Date(NOW - 1 * 60_000).toISOString() }),
      message(5, { created_at: new Date(NOW - 30_000).toISOString(), author: { id: 7, name: 'Me', initials: 'ME' } })
    ];
    const rows = buildRows(items, { now: NOW, readSeq: 2, meId: 7 });
    expect(
      rows.map((row) =>
        row.type === 'message' ? `${row.message.seq}${row.head ? '*' : ''}` : row.type === 'day' ? row.label : 'NEW'
      )
    ).toEqual(['Yesterday', '1*', 'Today', '2*', 'NEW', '3*', '4*', '5*']);
    // the member's own unread message doesn't start the divider
    const own = buildRows([message(1, { author: { id: 7, name: 'Me', initials: 'ME' } })], {
      now: NOW,
      readSeq: 0,
      meId: 7
    });
    expect(own.some((row) => row.type === 'new')).toBe(false);
  });

  it('labels days and times', () => {
    expect(dayLabel(new Date(NOW).toISOString(), NOW)).toBe('Today');
    expect(dayLabel(new Date(2026, 11, 21, 9).toISOString(), NOW)).toBe('Mon 21 Dec');
    expect(dayLabel(new Date(2025, 11, 21, 9).toISOString(), NOW)).toBe('Sun 21 Dec 2025');
    expect(shortAgo(new Date(NOW - 20_000).toISOString(), NOW)).toBe('now');
    expect(shortAgo(new Date(NOW - 5 * 60_000).toISOString(), NOW)).toBe('5 min');
    expect(shortAgo(new Date(NOW - 3 * 3600_000).toISOString(), NOW)).toBe('3 h');
    expect(shortAgo(new Date(NOW - 24 * 3600_000).toISOString(), NOW)).toBe('Yesterday');
    expect(shortAgo(new Date(2026, 11, 2).toISOString(), NOW)).toBe('2 Dec');
  });

  it('offers Edit inside the window and Delete by the rules', () => {
    const mine = message(1, {
      author: { id: 7, name: 'Me', initials: 'ME' },
      created_at: new Date(NOW - 10 * 60_000).toISOString()
    });
    expect(canEditMessage(mine, 7, 15, NOW, true)).toBe(true);
    expect(canEditMessage(mine, 7, 5, NOW, true)).toBe(false);
    expect(canEditMessage(mine, 7, 0, NOW, true)).toBe(true);
    expect(canEditMessage(mine, 8, 0, NOW, true)).toBe(false);
    expect(canEditMessage(mine, 7, 0, NOW, false)).toBe(false);
    expect(canEditMessage({ ...mine, deleted: true }, 7, 0, NOW, true)).toBe(false);
    expect(canDeleteMessage(mine, 7, true, false)).toBe(true);
    expect(canDeleteMessage(mine, 7, false, false)).toBe(false);
    expect(canDeleteMessage(mine, 8, false, true)).toBe(true);
    expect(lastEditable([mine, message(2)], 7, 15, NOW, true)?.seq).toBe(1);
  });
});

describe('the message list in the cache', () => {
  const page = {
    items: [message(3), message(4)],
    has_more_before: true,
    has_more_after: false,
    last_seq: 4,
    conversation_id: 11
  };

  it('merges pages, new messages, edits and deletes by seq', () => {
    let list = listFromPage(page);
    list = withOlder(list, { ...page, items: [message(1), message(2)], has_more_before: false });
    expect(list.items.map((m) => m.seq)).toEqual([1, 2, 3, 4]);
    expect(list.has_more_before).toBe(false);
    list = withNewer(list, [message(5), message(4)]);
    expect(list.items.map((m) => m.seq)).toEqual([1, 2, 3, 4, 5]);
    expect(list.last_seq).toBe(5);
    list = withChanged(list, { ...message(5), text: 'edited', edited_at: new Date(NOW).toISOString() });
    expect(list.items[4].text).toBe('edited');
    expect(withChanged(list, message(99))).toBe(list);
    list = withDeleted(list, 5, new Date(NOW).toISOString());
    expect(list.items[4]).toMatchObject({ deleted: true, text: '', card: null });
  });

  it('replaces a pending message with the server copy of the same client id', () => {
    const me = { id: 7, name: 'Me', initials: 'ME' };
    let list = listFromPage(page);
    list = { ...list, items: [...list.items, pendingMessage('abc', 'hello', null, me, NOW)] };
    expect(newestSeq(list.items)).toBe(4);
    list = withPendingState(list, 'abc', 'failed');
    expect(list.items[2]).toMatchObject({ pending: 'failed' });
    list = withNewer(list, [message(5, { client_id: 'abc', text: 'hello', author: me })]);
    expect(list.items.map((m) => ('pending' in m ? 'pending' : m.seq))).toEqual([3, 4, 5]);
    expect(mergeMessages([pendingMessage('x', 'a', null, me, NOW)], [message(1)]).map((m) => m.seq)).toEqual([
      1,
      Number.MAX_SAFE_INTEGER
    ]);
    expect(withPendingState({ ...list, items: [pendingMessage('x', 'a', null, me, NOW)] }, 'x', null).items).toEqual(
      []
    );
  });

  it('clears unread counts after reading', () => {
    const summary: IUnreadSummary = {
      conversations: [
        { id: 11, last_seq: 9, last_read_seq: 5, unread: 4, mentions: 1, kind: 'channel', notify_level: 'mentions' },
        { id: 20, last_seq: 3, last_read_seq: 1, unread: 2, mentions: 0, kind: 'dm', notify_level: 'all' }
      ],
      badge: 3,
      mentions: 1
    };
    const afterChannel = summaryAfterRead(summary, 11, 9);
    expect(afterChannel).toMatchObject({ badge: 2, mentions: 0 });
    expect(summaryAfterRead(afterChannel, 20, 3)).toMatchObject({ badge: 0, mentions: 0 });
    // reading only part of it changes nothing until the server's next summary
    expect(summaryAfterRead(summary, 11, 7).badge).toBe(3);

    const c = conversation({ id: 11, last_seq: 9, unread: 4, mentions: 1 });
    expect(conversationAfterRead(c, 9)).toMatchObject({ unread: 0, mentions: 0, me: { last_read_seq: 9 } });
    expect(conversationAfterRead(c, 8)).toBe(c);

    // a live message from someone else adds one unread; the member's own doesn't
    const live = conversationAfterMessage(c, message(10), 7);
    expect(live).toMatchObject({ last_seq: 10, unread: 5 });
    expect(conversationAfterMessage(c, message(10, { author: { id: 7, name: 'Me', initials: 'ME' } }), 7).unread).toBe(
      4
    );
    expect(conversationAfterMessage(c, message(9), 7)).toBe(c);
    const bumped = summaryAfterMessage(summary, 11, message(10), 7);
    expect(bumped.conversations[0]).toMatchObject({ last_seq: 10, unread: 5 });
    expect(summaryAfterMessage(summary, 99, message(10), 7)).toBe(summary);

    const list = [c, conversation({ id: 12 })];
    const next = withUnread(list, { ...summary, conversations: [{ ...summary.conversations[0], unread: 6 }] });
    expect(next[0].unread).toBe(6);
    expect(next[1]).toBe(list[1]);
    expect(withUnread(next, { ...summary, conversations: [{ ...summary.conversations[0], unread: 6 }] })).toBe(next);
  });
});

describe('notifications (3.6)', () => {
  const base: INotification = {
    id: 1,
    kind: 'mention',
    conversation_id: 11,
    conversation_title: '#general',
    conversation_kind: 'channel',
    message_seq: 4,
    actor: { id: 18, name: 'Priya Shah', initials: 'PS' },
    snippet: 'Look at this',
    created_at: new Date(NOW).toISOString(),
    read: false
  };

  it('words each kind of row', () => {
    expect(notificationLine(base)).toBe('Priya Shah mentioned you in #general');
    expect(notificationLine({ ...base, conversation_title: 'general' })).toBe('Priya Shah mentioned you in #general');
    expect(notificationLine({ ...base, kind: 'all' })).toBe('Priya Shah used @all in #general');
    expect(notificationLine({ ...base, kind: 'dm', conversation_kind: 'dm', conversation_title: 'Priya Shah' })).toBe(
      'Priya Shah sent you a message'
    );
    expect(
      notificationLine({
        ...base,
        kind: 'group',
        conversation_kind: 'group',
        conversation_title: 'Priya Shah, Arun Rao'
      })
    ).toBe('Priya Shah in Priya Shah, Arun Rao');
    expect(notificationLine({ ...base, source: 'alert', source_name: 'Low revenue' })).toBe(
      'Low revenue alert in #general'
    );
    // A scheduled report is called a digest.
    expect(notificationLine({ ...base, source: 'report', source_name: 'Weekly sales' })).toBe(
      'Weekly sales digest in #general'
    );
  });

  it('opens the message, or the board for comments', () => {
    expect(notificationTarget(base)).toEqual({ kind: 'chat', path: '/app/chat/11?m=4' });
    expect(
      notificationTarget({
        ...base,
        kind: 'thread',
        resource_type: 'dashboard',
        resource_id: 4,
        conversation_title: 'Sales'
      })
    ).toEqual({
      kind: 'dashboard',
      dashboardId: 4,
      slug: null,
      name: 'Sales'
    });
    expect(commentsPath('sales')).toBe('/app/dashboards/sales?comments=1');
  });
});

describe('chart cards (4.5)', () => {
  it('summarises filters and links to the board with them', () => {
    expect(
      filterSummary({ region: ['North', 'South'], date: { preset: 'last_90_days' }, empty: null }, { region: 'Region' })
    ).toBe('Region: North, South · Last 90 days');
    expect(filterSummary({})).toBe('');
    expect(cardDashboardPath('sales', {})).toBe('/app/dashboards/sales');
    expect(cardDashboardPath('sales', { region: 'North' })).toMatch(/^\/app\/dashboards\/sales\?f=[\w-]+$/);
  });
});

describe('Settings > Team chat (3.8)', () => {
  const settings: IChatSettingsValues = {
    allow_dms: true,
    allow_group_dms: true,
    group_dm_max_members: 8,
    allow_mention_all: true,
    mention_all_per_hour: 3,
    mention_all_per_day: 10,
    retention_days: 0,
    default_channels: [11],
    edit_window_minutes: 15,
    allow_delete_own: true,
    email_default: 'immediate',
    email_delay_minutes: 5,
    push_default: true,
    push_show_text: true,
    chart_cards_enabled: true
  };
  const plan = { history_days: null, all_mentions_per_day: null, group_dm_max_members: null, email: true, push: true };

  it('checks the ranges, with the plan caps', () => {
    const draft = draftFrom(settings, true);
    expect(settingsProblems(draft, plan)).toEqual({});
    expect(
      settingsProblems({ ...draft, group_dm_max_members: '2', edit_window_minutes: '', retention_days: '4000' }, plan)
    ).toEqual({
      group_dm_max_members: 'Enter a number from 3 to 50.',
      edit_window_minutes: 'Enter a number from 0 to 1,440.',
      retention_days: 'Enter a number from 0 to 3,650.'
    });
    expect(settingsProblems({ ...draft, group_dm_max_members: '12' }, { ...plan, group_dm_max_members: 10 })).toEqual({
      group_dm_max_members: 'Enter a number from 3 to 10.'
    });
    expect(settingsProblems(draft, { ...plan, history_days: 90 }).retention_days).toBe('Enter a number from 1 to 90.');
  });

  it('sends only what changed, in the stored types', () => {
    const saved = draftFrom(settings, true);
    let draft = { ...saved, enabled: false, allow_dms: false, group_dm_max_members: '6', email_default: false };
    draft = withDefault(draft, 14, true);
    expect(isDefault(draft, 14)).toBe(true);
    expect(isDefault(withDefault(draft, 11, false), 11)).toBe(false);
    expect(settingsChanges(saved, draft)).toEqual({
      allow_dms: false,
      group_dm_max_members: 6,
      email_default: 'off',
      default_channels: [11, 14]
    });
    expect(settingsChanges(saved, withDefault(withDefault(saved, 11, false), 11, false))).toEqual({
      default_channels: []
    });
  });

  it('words the key line and the email choices', () => {
    const key = { current_version: 1, created_at: '2026-12-21T15:29:04.812419+00:00', rotating: false };
    expect(keyLine(key)).toBe('Version 1 · created 21/12/2026');
    expect(keyLine({ ...key, current_version: 2, rotating: true, progress: 42.4 })).toBe(
      'Version 2 · created 21/12/2026 · moving older messages (42%)'
    );
    expect(emailChoices('immediate', 5).map((choice) => choice.label)).toEqual([
      'Workspace default (on)',
      'On, once unread for 5 minutes',
      'Off'
    ]);
    expect(emailChoices('off', 1)[0].label).toBe('Workspace default (off)');
    expect(emailChoices('off', 1)[1].label).toBe('On, once unread for 1 minute');
  });

  it('works out mute times and the header note', () => {
    const now = new Date(2026, 11, 25, 14, 0, 0);
    expect(Date.parse(muteUntil('hour', now)) - now.getTime()).toBe(3_600_000);
    const tomorrow = new Date(muteUntil('tomorrow', now));
    expect([tomorrow.getDate(), tomorrow.getHours(), tomorrow.getMinutes()]).toEqual([26, 8, 0]);
    expect(muteUntil('forever', now)).toBe(MUTE_FOREVER);
    expect(mutedLine(null, now.getTime())).toBeNull();
    expect(mutedLine(new Date(2026, 11, 25, 13, 0).toISOString(), now.getTime())).toBeNull();
    expect(mutedLine(MUTE_FOREVER, now.getTime())).toBe('Muted');
    expect(mutedLine(new Date(2026, 11, 25, 15, 30).toISOString(), now.getTime())).toBe('Muted until 15:30');
    expect(mutedLine(tomorrow.toISOString(), now.getTime())).toBe('Muted until Sat 26 Dec 08:00');
  });
});
