/**
 * Unit tests for the AI connectors (MCP) page's pure rules (plan 09, sections 3 and 4.2, 4.9): which sections a
 * member sees, the banner, the Setup tabs' texts and commands, relative times, key masking, the access and toolset
 * cards, the Confirm it's you box, the workspace policy draft, the members table and OAuth redirect URIs.
 */
import { describe, expect, it } from 'vitest';
import { searchSettings, SETTINGS_INDEX } from '../settings/settings-logic';
import {
  allowedScopeCard,
  ANCHOR_SECTIONS,
  allowedToolsetCard,
  appSubline,
  bannerText,
  choiceSummary,
  claudeCodeCommand,
  cleanCode,
  defaultChoice,
  defaultExpiry,
  defaultToolsetCard,
  endedText,
  expiresSoon,
  expiryOptions,
  geminiSettings,
  isEnded,
  isFullCode,
  lastUsedText,
  maskCommand,
  maskSecret,
  membersSummary,
  narrowCards,
  NEEDS_ADMIN_TOOLS,
  nextTab,
  NOT_ALLOWED_ABOVE,
  numberProblem,
  parseList,
  parseRedirectUris,
  pickCards,
  pickSection,
  policyChanges,
  policyDirty,
  policyDraftFrom,
  policyProblems,
  prefixText,
  redirectCount,
  redirectProblem,
  relativeInline,
  relativeTime,
  sendButtonText,
  serverUrl,
  setAllowedToolset,
  setupSteps,
  stepText,
  toggled,
  toolsetTitles,
  visibleSections,
  waitSeconds
} from './mcp-logic';
import type { IMcpChoice, IMcpPolicy, IMcpToolset } from './mcp-types';

const NOW = Date.parse('2026-12-24T12:00:00Z');
const MIN = 60_000;
const DAY = 24 * 60 * MIN;
const at = (offset: number): string => new Date(NOW + offset).toISOString();

const CATALOGUE: IMcpToolset[] = [
  { key: 'core', title: 'Core', default: true, description: 'Who you are...' },
  { key: 'charts', title: 'Charts', default: true, description: 'Charts...' },
  { key: 'dashboards', title: 'Boards', default: true, description: 'Boards...' },
  { key: 'schedules', title: 'Schedules', default: true, description: 'Schedules...' },
  { key: 'workflows', title: 'Automations', default: false, description: 'Automations...' },
  { key: 'admin', title: 'Workspace admin', default: false, description: 'Members, roles...' }
];
const ORDER = CATALOGUE.map((toolset) => toolset.key);

/** The GET /mcp/settings defaults, with aidv:* scopes and a version. */
const POLICY: IMcpPolicy = {
  enabled: false,
  allowed_client_hosts: [],
  allow_loopback_clients: true,
  admin_tools_enabled: false,
  raw_sql_mode: 'off',
  default_toolsets: ['core', 'charts', 'dashboards', 'schedules'],
  allowed_toolsets: ['core', 'charts', 'dashboards', 'schedules', 'workflows', 'admin'],
  allowed_scopes: ['aidv:read', 'aidv:write', 'aidv:admin'],
  disabled_tools: [],
  write_policy: 'drafts_direct',
  report_allowed_domains: [],
  daily_tool_call_cap: 0,
  pat_max_days: 90,
  access_token_minutes: 60,
  refresh_token_days: 30,
  version: 3
};

describe('sections (3.1, 3.3)', () => {
  it('shows each member the sections their rights allow, in the select order', () => {
    expect(visibleSections({ canConnect: true, canManage: true })).toEqual([
      'setup',
      'keys',
      'policy',
      'members',
      'activity'
    ]);
    expect(visibleSections({ canConnect: true, canManage: false })).toEqual(['setup', 'keys', 'activity']);
    expect(visibleSections({ canConnect: false, canManage: false })).toEqual(['setup']);
    expect(visibleSections({ canConnect: false, canManage: true })).toEqual(['setup', 'policy', 'members', 'activity']);
  });

  it('opens ?section=, a search result anchor, or Setup', () => {
    const all = visibleSections({ canConnect: true, canManage: true });
    expect(pickSection('policy', '', all)).toBe('policy');
    expect(pickSection('nope', '', all)).toBe('setup');
    expect(pickSection(null, '#setting-mcp-daily-cap', all)).toBe('policy');
    expect(pickSection(null, '#setting-mcp-keys', ['setup'])).toBe('setup');
    // A section the member can't see falls back to Setup.
    expect(pickSection('members', '', ['setup', 'keys', 'activity'])).toBe('setup');
    expect(pickSection(null, '', all)).toBe('setup');
  });

  it('knows the section of every search result on this page', () => {
    const anchors = SETTINGS_INDEX.filter((entry) => entry.section === 'mcp').map((entry) => entry.anchor);
    expect(anchors.sort()).toEqual(Object.keys(ANCHOR_SECTIONS).sort());
    expect(searchSettings('own sql').map((entry) => entry.anchor)).toEqual(['setting-mcp-raw-sql']);
  });
});

describe('status banner (3.2)', () => {
  it('points managers at Workspace policy and others at an admin', () => {
    expect(bannerText(false, true)).toEqual({
      title: 'AI connectors are switched off',
      text: 'Turn them on under Workspace policy. Until then, no AI app can connect.'
    });
    expect(bannerText(false, false).text).toBe('AI connectors are switched off. Ask an admin to turn them on.');
  });

  it('says what "on" means, with a plain hyphen and no long dash', () => {
    const { title, text } = bannerText(true, false);
    expect(title).toBe('AI connectors are switched on');
    expect(text).toContain('through the MCP server - always with');
    expect(text).not.toMatch(/—/);
  });
});

describe('setup tabs (3.5)', () => {
  const url = 'https://acme.example.com/mcp';

  it('builds the Claude Code command with the line break, the backslash and our key prefix', () => {
    expect(claudeCodeCommand(url, 'aidv_pat_YOUR_KEY')).toBe(
      'claude mcp add --transport http askboard https://acme.example.com/mcp \\\n' +
        '  --header "Authorization: Bearer aidv_pat_YOUR_KEY"'
    );
    const [first, second] = setupSteps('claude-code', url);
    expect(stepText(first)).toBe('Under Personal keys and clients, make a new key and copy it.');
    expect(stepText(second)).toBe('Paste this into a terminal and swap the placeholder for your key:');
    expect(second.code).toContain('aidv_pat_YOUR_KEY');
  });

  it('pretty-prints the Gemini CLI settings with 2-space indents', () => {
    expect(geminiSettings(url, 'K')).toBe(
      [
        '{',
        '  "mcpServers": {',
        '    "askboard": {',
        '      "httpUrl": "https://acme.example.com/mcp",',
        '      "headers": {',
        '        "Authorization": "Bearer K"',
        '      }',
        '    }',
        '  }',
        '}'
      ].join('\n')
    );
    expect(stepText(setupSteps('gemini-cli', url)[1])).toBe(
      'Put this in ~/.gemini/settings.json, or in .gemini/settings.json inside the project:'
    );
  });

  it('writes each tab’s steps, with menu paths and app names in bold', () => {
    const claude = setupSteps('claude', url);
    expect(claude.map(stepText)).toEqual([
      'In Claude, go to Settings → Connectors → Add custom connector.',
      'Enter the MCP server URL shown above, then add the connector.',
      "Press Connect and sign in to Askboard. Pick what Claude may use, then type the code that proves it's you."
    ]);
    expect(claude[0].parts.find((part) => part.style === 'bold')?.text).toBe(
      'Settings → Connectors → Add custom connector'
    );
    expect(setupSteps('chatgpt', url).map(stepText)).toEqual([
      'In ChatGPT, switch on Developer mode under Settings → Apps & Connectors → Advanced.',
      'Make a new connector that uses the MCP server URL shown above, with OAuth as its authentication.',
      "When ChatGPT asks, sign in to Askboard and type the code that proves it's you. Whether write tools work depends on your ChatGPT plan."
    ]);
    expect(setupSteps('gemini', url).map(stepText)).toEqual([
      'Gemini app: on an eligible personal account, add a custom connected app that points at the MCP server URL, then sign in to Askboard.',
      'Gemini Enterprise: an admin of this workspace creates an OAuth client here, and a Google Workspace admin uses its client ID and secret to add a custom MCP connection.'
    ]);
    const other = setupSteps('other', url);
    expect(other.map(stepText)).toEqual([
      'You can use any MCP client that supports Streamable HTTP. Give it the URL above and have it send the header Authorization: Bearer <your key>.',
      'To test the connection, start the MCP Inspector and pick Streamable HTTP:'
    ]);
    expect(other[1].code).toBe('npx @modelcontextprotocol/inspector');
  });

  it('moves along the tab bar with the arrow keys, wrapping, and Home and End', () => {
    expect(nextTab('claude-code', 'ArrowRight')).toBe('gemini-cli');
    expect(nextTab('claude-code', 'ArrowLeft')).toBe('other');
    expect(nextTab('other', 'ArrowRight')).toBe('claude-code');
    expect(nextTab('chatgpt', 'Home')).toBe('claude-code');
    expect(nextTab('chatgpt', 'End')).toBe('other');
    expect(nextTab('chatgpt', 'Enter')).toBeNull();
  });

  it('falls back to this page’s address when the overview has no URL', () => {
    expect(serverUrl('https://a.example.com/mcp', 'http://x')).toBe('https://a.example.com/mcp');
    expect(serverUrl(null, 'http://kestrel-labs.localhost:5173')).toBe('http://kestrel-labs.localhost:5173/mcp');
  });
});

describe('relative times (3.7)', () => {
  it('reads as Never, Just now, then minutes to years ago or ahead', () => {
    expect(relativeTime(null, NOW)).toBe('Never');
    expect(relativeTime(at(-10_000), NOW)).toBe('Just now');
    expect(relativeTime(at(-MIN), NOW)).toBe('1 minute ago');
    expect(relativeTime(at(-14 * DAY), NOW)).toBe('14 days ago');
    expect(relativeTime(at(-31 * DAY), NOW)).toBe('1 month ago');
    expect(relativeTime(at(7 * DAY - MIN), NOW)).toBe('In 7 days');
    expect(relativeTime(at(60 * DAY - MIN), NOW)).toBe('In 2 months');
    expect(relativeTime(at(90 * DAY - MIN), NOW)).toBe('In 3 months');
    expect(relativeTime(at(3 * 60 * MIN), NOW)).toBe('In 3 hours');
    expect(relativeTime(at(-400 * DAY), NOW)).toBe('1 year ago');
  });

  it('lower-cases the time inside a sentence, but not a number', () => {
    expect(relativeInline(at(-5_000), NOW)).toBe('just now');
    expect(relativeInline(at(2 * DAY), NOW)).toBe('in 2 days');
    expect(relativeInline(at(-2 * DAY), NOW)).toBe('2 days ago');
    expect(relativeInline(null, NOW)).toBe('never');
  });

  it('marks an expiry within 3 days', () => {
    expect(expiresSoon(at(3 * DAY), NOW)).toBe(true);
    expect(expiresSoon(at(3 * DAY + MIN), NOW)).toBe(false);
  });
});

describe('keys (3.7 to 3.9)', () => {
  it('shows the prefix with an ellipsis and masks a secret after its last underscore', () => {
    expect(prefixText('aidv_pat_3UcG')).toBe('aidv_pat_3UcG…');
    expect(prefixText(null)).toBe('');
    expect(maskSecret('aidv_pat_AbCdEf123')).toBe(`aidv_pat_${'•'.repeat(16)}`);
    expect(maskSecret('aidv_ocs_xyz')).toBe(`aidv_ocs_${'•'.repeat(16)}`);
  });

  it('masks the key inside the ready command, everywhere it appears', () => {
    const key = 'aidv_pat_SECRET123';
    const command = claudeCodeCommand('https://a.example.com/mcp', key);
    const shown = maskCommand(command, key);
    expect(shown).not.toContain('SECRET123');
    expect(shown).toContain(`Bearer aidv_pat_${'•'.repeat(16)}"`);
  });

  it('offers expiries up to the workspace cap and starts at 30 days', () => {
    expect(expiryOptions(90)).toEqual([7, 30, 60, 90]);
    expect(expiryOptions(365)).toEqual([7, 30, 60, 90, 365]);
    expect(expiryOptions(45)).toEqual([7, 30, 45]);
    expect(expiryOptions(14)).toEqual([7, 14]);
    expect(expiryOptions(3)).toEqual([3]);
    expect(defaultExpiry(90)).toBe(30);
    expect(defaultExpiry(14)).toBe(14);
    expect(defaultExpiry(3)).toBe(3);
  });

  it('summarises a choice as "Read · 1 toolset · 30 days"', () => {
    expect(choiceSummary(['read'], ['core'], '30 days')).toBe('Read · 1 toolset · 30 days');
    expect(choiceSummary(['write', 'read'], ['core', 'charts'], '7 days')).toBe('Read + Write · 2 toolsets · 7 days');
    expect(choiceSummary(['read'], ['core'], 'Signed in for up to 30 days')).toBe(
      'Read · 1 toolset · Signed in for up to 30 days'
    );
  });

  it('lists toolset titles in registry order', () => {
    expect(toolsetTitles(['schedules', 'core', 'charts', 'dashboards'], CATALOGUE)).toBe(
      'Core, Charts, Boards, Schedules'
    );
    expect(toggled(['core', 'schedules'], 'charts', true, ORDER)).toEqual(['core', 'charts', 'schedules']);
    expect(toggled(['core', 'charts'], 'charts', false, ORDER)).toEqual(['core']);
  });
});

describe('access and toolset cards (3.8, 4.2)', () => {
  const levels: IMcpChoice[] = [
    { key: 'read', title: 'Read', description: 'Read data...', allowed: true, reason: null },
    { key: 'write', title: 'Write', description: 'Create and change...', allowed: true, reason: null },
    {
      key: 'admin',
      title: 'Admin',
      description: 'Use the admin tools...',
      allowed: false,
      reason: 'Turned off by the workspace (admin tools are off).'
    }
  ];

  it('locks Read, fades what the member can’t have with its reason, and ticks the chosen', () => {
    const [read, write, admin] = pickCards(levels, ['read'], 'read');
    expect(read).toMatchObject({ checked: true, disabled: true, faded: true });
    expect(write).toMatchObject({ checked: false, disabled: false, faded: false, text: 'Create and change...' });
    expect(admin).toMatchObject({
      checked: false,
      disabled: true,
      faded: true,
      text: 'Turned off by the workspace (admin tools are off).'
    });
  });

  it('starts at the workspace defaults: Read, Write when allowed, the allowed default toolsets', () => {
    const toolsets: IMcpChoice[] = [
      { key: 'core', title: 'Core', description: '', allowed: true, reason: null, default: true },
      { key: 'charts', title: 'Charts', description: '', allowed: true, reason: null, default: true },
      { key: 'schedules', title: 'Schedules', description: '', allowed: false, reason: 'x', default: true },
      { key: 'workflows', title: 'Workflows', description: '', allowed: true, reason: null, default: false }
    ];
    expect(defaultChoice(levels, toolsets)).toEqual({ access: ['read', 'write'], toolsets: ['core', 'charts'] });
    // The server's own defaults win when it sends them.
    expect(defaultChoice(levels, toolsets, { access: ['write'], toolsets: ['charts'] })).toEqual({
      access: ['read', 'write'],
      toolsets: ['core', 'charts']
    });
  });

  it('lets Edit key untick what the key holds but never add', () => {
    const cards = narrowCards(CATALOGUE, ['core', 'charts'], ['core'], 'core');
    expect(cards.find((card) => card.key === 'core')).toMatchObject({ checked: true, disabled: true });
    expect(cards.find((card) => card.key === 'charts')).toMatchObject({ checked: false, disabled: false });
    expect(cards.find((card) => card.key === 'dashboards')).toMatchObject({ checked: false, disabled: true });
  });
});

describe('confirm it’s you (4.9)', () => {
  it('keeps six digits and counts the resend down', () => {
    expect(cleanCode(' 12a 34-567 8')).toBe('123456');
    expect(isFullCode('123456')).toBe(true);
    expect(isFullCode('12345')).toBe(false);
    expect(sendButtonText(false, 0)).toBe('Email me a code');
    expect(sendButtonText(true, 60)).toBe('Sent. Resend in 60 s');
    expect(sendButtonText(true, 0)).toBe('Resend code');
    expect(waitSeconds('Wait 42 s before asking for another code.')).toBe(42);
    expect(waitSeconds('Something else.')).toBeNull();
  });
});

describe('workspace policy (3.11 to 3.14)', () => {
  it('has nothing to save until something changes', () => {
    const draft = policyDraftFrom(POLICY);
    expect(policyDirty(POLICY, draft)).toBe(false);
    expect(policyChanges(POLICY, draft)).toEqual({});
  });

  it('sends only what changed, lists as arrays and numbers as numbers', () => {
    const draft = {
      ...policyDraftFrom(POLICY),
      enabled: true,
      allowed_client_hosts: 'AI.example.com, ai.example.com ,  other.example',
      disabled_tools: 'run_sql,delete_dashboard',
      daily_tool_call_cap: ' 500 '
    };
    expect(policyChanges(POLICY, draft)).toEqual({
      enabled: true,
      allowed_client_hosts: ['ai.example.com', 'other.example'],
      disabled_tools: ['run_sql', 'delete_dashboard'],
      daily_tool_call_cap: 500
    });
  });

  it('parses comma-separated lists, dropping blanks and repeats', () => {
    expect(parseList(' a.com, , b.com,a.com ')).toEqual(['a.com', 'b.com']);
    expect(parseList('A.com', true)).toEqual(['a.com']);
    expect(parseList('')).toEqual([]);
  });

  it('checks whole numbers within each range', () => {
    expect(numberProblem('access_token_minutes', '4')).toBe('Enter a whole number from 5 to 1,440.');
    expect(numberProblem('daily_tool_call_cap', '1000001')).toBe('Enter a whole number from 0 to 1,000,000.');
    expect(numberProblem('pat_max_days', '1.5')).toBe('Enter a whole number from 1 to 365.');
    expect(numberProblem('refresh_token_days', '')).toBe('Enter a whole number from 1 to 90.');
    expect(numberProblem('pat_max_days', '365')).toBeNull();
    const draft = { ...policyDraftFrom(POLICY), pat_max_days: '0' };
    expect(policyProblems(draft)).toEqual({ pat_max_days: 'Enter a whole number from 1 to 365.' });
    // An out-of-range number makes the form dirty but isn't sent.
    expect(policyDirty(POLICY, draft)).toBe(true);
    expect(policyChanges(POLICY, draft)).toEqual({});
  });

  it('takes a toolset turned off out of the defaults too', () => {
    const next = setAllowedToolset(policyDraftFrom(POLICY), 'charts', false, ORDER);
    expect(next.allowed_toolsets).not.toContain('charts');
    expect(next.default_toolsets).toEqual(['core', 'dashboards', 'schedules']);
    const back = setAllowedToolset(next, 'charts', true, ORDER);
    expect(back.allowed_toolsets).toContain('charts');
    expect(back.default_toolsets).not.toContain('charts');
  });

  it('locks Core and Read, and fades admin while admin tools are off (keeping its tick)', () => {
    const draft = policyDraftFrom(POLICY);
    const admin = CATALOGUE.find((toolset) => toolset.key === 'admin') as IMcpToolset;
    expect(allowedToolsetCard(CATALOGUE[0], draft)).toMatchObject({ checked: true, disabled: true, faded: true });
    expect(allowedToolsetCard(admin, draft)).toMatchObject({ checked: true, disabled: true, text: NEEDS_ADMIN_TOOLS });
    expect(allowedToolsetCard(admin, { ...draft, admin_tools_enabled: true })).toMatchObject({
      checked: true,
      disabled: false,
      faded: false
    });
    const level = { key: 'admin', title: 'Admin', description: 'Use the admin tools' };
    expect(allowedScopeCard(level, draft)).toMatchObject({ disabled: true, text: NEEDS_ADMIN_TOOLS });
    expect(allowedScopeCard({ ...level, key: 'read' }, draft)).toMatchObject({ checked: true, disabled: true });
    expect(allowedScopeCard({ ...level, key: 'write' }, draft)).toMatchObject({ checked: true, disabled: false });
  });

  it('disables a default that isn’t allowed above', () => {
    const draft = { ...policyDraftFrom(POLICY), allowed_toolsets: ['core', 'dashboards'] };
    expect(defaultToolsetCard(CATALOGUE[1], draft)).toMatchObject({
      checked: false,
      disabled: true,
      text: NOT_ALLOWED_ABOVE
    });
    expect(defaultToolsetCard(CATALOGUE[2], draft)).toMatchObject({ checked: true, disabled: false });
  });
});

describe('who uses AI connectors (3.15)', () => {
  const base = {
    id: 1,
    kind: 'personal_key' as const,
    name: 'Claude Code on my laptop',
    key_prefix: 'aidv_pat_3UcG',
    client: null,
    access: ['read'],
    toolsets: ['core'],
    created_at: at(-30 * DAY),
    last_used_at: at(-14 * DAY),
    expires_at: at(60 * DAY),
    ended_at: null,
    ended_reason: null,
    ended_by: null,
    last_ip: '172.18.0.1'
  };

  it('counts members and active connections', () => {
    expect(membersSummary(1, 1)).toBe('1 member, 1 active connection');
    expect(membersSummary(3, 5)).toBe('3 members, 5 active connections');
  });

  it('shows the app line and last use with the IP', () => {
    expect(appSubline(base)).toEqual({ label: 'Personal key', mono: 'aidv_pat_3UcG…' });
    expect(appSubline({ ...base, kind: 'oauth', client: { name: 'Claude', family: 'claude' } })).toEqual({
      label: 'Signed in through Claude',
      mono: ''
    });
    expect(lastUsedText(base, NOW)).toBe('14 days ago · 172.18.0.1');
    expect(lastUsedText({ ...base, last_used_at: null }, NOW)).toBe('Never');
  });

  it('says why an ended connection stopped', () => {
    expect(isEnded(base, NOW)).toBe(false);
    expect(isEnded({ ...base, expires_at: at(-MIN) }, NOW)).toBe(true);
    const me = { id: 7, name: 'Maya Iyer', email: 'maya@example.com' };
    const other = { id: 8, name: 'Ravi Shah', email: 'ravi@example.com' };
    const ended = { ...base, ended_at: at(-DAY) };
    expect(endedText({ ...ended, ended_reason: 'revoked_by_admin', ended_by: me }, 7)).toBe('Revoked by you');
    expect(endedText({ ...ended, ended_reason: 'revoked_by_admin', ended_by: other }, 7)).toBe('Revoked by Ravi Shah');
    expect(endedText({ ...ended, ended_reason: 'disconnected' }, 7)).toBe('Disconnected');
    expect(endedText({ ...ended, ended_reason: 'expired' }, 7)).toBe('Expired');
    expect(endedText({ ...ended, ended_reason: 'signed_out' }, 7)).toBe('Signed out (stay-signed-in time ended)');
    expect(endedText({ ...ended, ended_reason: 'member_removed' }, 7)).toBe('Member removed');
    // Past its expiry but not yet swept by the job.
    expect(endedText({ ...base, expires_at: at(-MIN) }, 7)).toBe('Expired');
  });
});

describe('OAuth clients (3.16)', () => {
  it('reads one redirect URI per line and checks each', () => {
    expect(parseRedirectUris(' https://a.example/cb \r\n\n http://localhost:8080/cb ')).toEqual([
      'https://a.example/cb',
      'http://localhost:8080/cb'
    ]);
    expect(redirectProblem([])).toBe('Enter at least one redirect URI.');
    expect(redirectProblem(['https://vertexaisearch.cloud.google.com/oauth-redirect'])).toBeNull();
    expect(redirectProblem(['http://127.0.0.1:3000/cb'])).toBeNull();
    expect(redirectProblem(['http://example.com/cb'])).toBe("http://example.com/cb isn't an https address.");
    expect(redirectProblem(['not a url'])).toBe("not a url isn't an https address.");
    expect(redirectCount(1)).toBe('1 redirect URI');
    expect(redirectCount(2)).toBe('2 redirect URIs');
  });
});
