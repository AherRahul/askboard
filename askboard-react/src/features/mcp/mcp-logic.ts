/**
 * The rules of Settings > AI connectors (MCP) and the Connect an AI app page (plan 09, sections 3 and 4.2), kept
 * apart from the pages so they can be tested: which sections a member sees, the Setup tabs' exact steps, relative
 * times, the dialogs' footer summary, the policy draft (lists typed as comma-separated text, numbers with ranges),
 * the lock and fade rules of the check-card grids, and the texts of ended connections.
 */
import type { IMcpChoice, IMcpConnection, IMcpConnectRequest, IMcpPolicy, IMcpToolset } from './mcp-types';

// ── Sections (3.1, 3.3) ─────────────────────────────────────────────────────────────────────────

export type McpSection = 'setup' | 'keys' | 'policy' | 'members' | 'activity';

/** The section select's options, from setting up to reviewing what happened. */
export const SECTIONS: { key: McpSection; label: string }[] = [
  { key: 'setup', label: 'Setup' },
  { key: 'keys', label: 'Personal keys and clients' },
  { key: 'policy', label: 'Workspace policy' },
  { key: 'members', label: 'Who uses AI connectors' },
  { key: 'activity', label: 'Activity and changes' }
];

/**
 * The sections a member's rights show (3.1): Manage AI Connectors sees the policy and who uses them; Connect AI
 * Clients sees their own keys; either sees Activity and changes; everyone sees Setup.
 */
export function visibleSections(rights: { canConnect: boolean; canManage: boolean }): McpSection[] {
  return SECTIONS.map((section) => section.key).filter((key) => {
    if (key === 'setup') return true;
    if (key === 'keys') return rights.canConnect;
    if (key === 'policy' || key === 'members') return rights.canManage;
    return rights.canConnect || rights.canManage;
  });
}

/** The settings search's anchors on this page and the section each lives in (settings-logic SETTINGS_INDEX). */
export const ANCHOR_SECTIONS: Record<string, McpSection> = {
  'setting-mcp-url': 'setup',
  'setting-mcp-keys': 'keys',
  'setting-mcp-clients': 'keys',
  'setting-mcp-enabled': 'policy',
  'setting-mcp-loopback': 'policy',
  'setting-mcp-admin-tools': 'policy',
  'setting-mcp-raw-sql': 'policy',
  'setting-mcp-write-policy': 'policy',
  'setting-mcp-allowed-toolsets': 'policy',
  'setting-mcp-allowed-scopes': 'policy',
  'setting-mcp-default-toolsets': 'policy',
  'setting-mcp-client-hosts': 'policy',
  'setting-mcp-report-domains': 'policy',
  'setting-mcp-disabled-tools': 'policy',
  'setting-mcp-daily-cap': 'policy',
  'setting-mcp-pat-days': 'policy',
  'setting-mcp-token-minutes': 'policy',
  'setting-mcp-refresh-days': 'policy',
  'setting-mcp-members': 'members',
  'setting-mcp-oauth-clients': 'members',
  'setting-mcp-activity': 'activity'
};

/**
 * The section to show: `?section=` when the member may see it, else the section of a search result's anchor
 * (`#setting-mcp-...`), else Setup.
 */
export function pickSection(param: string | null, hash: string, visible: McpSection[]): McpSection {
  if (param && (visible as string[]).includes(param)) return param as McpSection;
  const fromAnchor = ANCHOR_SECTIONS[decodeURIComponent(hash.replace(/^#/, ''))];
  if (!param && fromAnchor && visible.includes(fromAnchor)) return fromAnchor;
  return 'setup';
}

// ── Status banner (3.2) ─────────────────────────────────────────────────────────────────────────

export function bannerText(enabled: boolean, canManage: boolean): { title: string; text: string } {
  if (enabled) {
    return {
      title: 'AI connectors are switched on',
      text:
        "Claude, ChatGPT, Gemini and CLIs can work here through the MCP server - always with the connecting member's " +
        'own permissions, and risky actions wait for their approval.'
    };
  }
  return {
    title: 'AI connectors are switched off',
    text: canManage
      ? 'Turn them on under Workspace policy. Until then, no AI app can connect.'
      : 'AI connectors are switched off. Ask an admin to turn them on.'
  };
}

export const NO_CONNECT_RIGHT = "Your role doesn't include Connect AI Clients. Ask an admin if you need it.";

/** The MCP server URL: the workspace's own address from the overview, else this page's origin + /mcp. */
export function serverUrl(mcpUrl: string | null | undefined, origin: string): string {
  return mcpUrl || `${origin}/mcp`;
}

// ── Setup tabs (3.4, 3.5) ───────────────────────────────────────────────────────────────────────

export type SetupTab = 'claude-code' | 'gemini-cli' | 'claude' | 'chatgpt' | 'gemini' | 'other';

export const SETUP_TABS: { key: SetupTab; label: string }[] = [
  { key: 'claude-code', label: 'Claude Code' },
  { key: 'gemini-cli', label: 'Gemini CLI' },
  { key: 'claude', label: 'Claude (web & desktop)' },
  { key: 'chatgpt', label: 'ChatGPT' },
  { key: 'gemini', label: 'Gemini' },
  { key: 'other', label: 'Other clients' }
];

/** A run of step text: plain, bold (a menu path or app name to look for), or inline code (mono). */
export interface ISegment {
  text: string;
  style?: 'bold' | 'code';
}

export interface ISetupStep {
  parts: ISegment[];
  /** A code block under the step, copied exactly as shown. */
  code?: string;
}

/** The placeholder the commands carry, with our personal key prefix. */
export const KEY_PLACEHOLDER = 'aidv_pat_YOUR_KEY';

/** `claude mcp add ...` with a line break and the trailing backslash, as the block shows it. */
export function claudeCodeCommand(url: string, key: string): string {
  return `claude mcp add --transport http askboard ${url} \\\n  --header "Authorization: Bearer ${key}"`;
}

/** The Gemini CLI's settings.json entry, pretty-printed with 2-space indents. */
export function geminiSettings(url: string, key: string): string {
  return JSON.stringify(
    { mcpServers: { askboard: { httpUrl: url, headers: { Authorization: `Bearer ${key}` } } } },
    null,
    2
  );
}

const KEY_STEP: ISetupStep = { parts: [{ text: 'Under Personal keys and clients, make a new key and copy it.' }] };

/** Each tab's steps (3.5); `url` is the MCP server URL field's value. */
export function setupSteps(tab: SetupTab, url: string): ISetupStep[] {
  switch (tab) {
    case 'claude-code':
      return [
        KEY_STEP,
        {
          parts: [{ text: 'Paste this into a terminal and swap the placeholder for your key:' }],
          code: claudeCodeCommand(url, KEY_PLACEHOLDER)
        }
      ];
    case 'gemini-cli':
      return [
        KEY_STEP,
        {
          parts: [
            { text: 'Put this in ' },
            { text: '~/.gemini/settings.json', style: 'code' },
            { text: ', or in ' },
            { text: '.gemini/settings.json', style: 'code' },
            { text: ' inside the project:' }
          ],
          code: geminiSettings(url, KEY_PLACEHOLDER)
        }
      ];
    case 'claude':
      return [
        {
          parts: [
            { text: 'In Claude, go to ' },
            { text: 'Settings → Connectors → Add custom connector', style: 'bold' },
            { text: '.' }
          ]
        },
        { parts: [{ text: 'Enter the MCP server URL shown above, then add the connector.' }] },
        {
          parts: [
            {
              text: "Press Connect and sign in to Askboard. Pick what Claude may use, then type the code that proves it's you."
            }
          ]
        }
      ];
    case 'chatgpt':
      return [
        {
          parts: [
            { text: 'In ChatGPT, switch on ' },
            { text: 'Developer mode', style: 'bold' },
            { text: ' under Settings → Apps & Connectors → Advanced.' }
          ]
        },
        {
          parts: [
            { text: 'Make a new connector that uses the MCP server URL shown above, with OAuth as its authentication.' }
          ]
        },
        {
          parts: [
            {
              text: "When ChatGPT asks, sign in to Askboard and type the code that proves it's you. Whether write tools work depends on your ChatGPT plan."
            }
          ]
        }
      ];
    case 'gemini':
      return [
        {
          parts: [
            { text: 'Gemini app:', style: 'bold' },
            {
              text: ' on an eligible personal account, add a custom connected app that points at the MCP server URL, then sign in to Askboard.'
            }
          ]
        },
        {
          parts: [
            { text: 'Gemini Enterprise:', style: 'bold' },
            {
              text: ' an admin of this workspace creates an OAuth client here, and a Google Workspace admin uses its client ID and secret to add a custom MCP connection.'
            }
          ]
        }
      ];
    case 'other':
      return [
        {
          parts: [
            { text: 'You can use any MCP client that supports ' },
            { text: 'Streamable HTTP', style: 'bold' },
            { text: '. Give it the URL above and have it send the header ' },
            { text: 'Authorization: Bearer <your key>', style: 'code' },
            { text: '.' }
          ]
        },
        {
          parts: [{ text: 'To test the connection, start the MCP Inspector and pick Streamable HTTP:' }],
          code: 'npx @modelcontextprotocol/inspector'
        }
      ];
  }
}

/** The text of a step without its styling (tests and the screen reader read the same words). */
export function stepText(step: ISetupStep): string {
  return step.parts.map((part) => part.text).join('');
}

/** Arrow keys, Home and End along the tab bar (ARIA tablist): the tab to move to. */
export function nextTab(current: SetupTab, key: string): SetupTab | null {
  const index = SETUP_TABS.findIndex((tab) => tab.key === current);
  const last = SETUP_TABS.length - 1;
  let next: number;
  if (key === 'ArrowRight') next = index === last ? 0 : index + 1;
  else if (key === 'ArrowLeft') next = index === 0 ? last : index - 1;
  else if (key === 'Home') next = 0;
  else if (key === 'End') next = last;
  else return null;
  return SETUP_TABS[next].key;
}

// ── Relative times (3.7) ────────────────────────────────────────────────────────────────────────

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

/**
 * "Never", "Just now", "1 minute ago", "14 days ago", "In 7 days", "In 3 months". Rounded to the nearest
 * unit, so a 90-day key made a minute ago expires "In 3 months".
 */
export function relativeTime(iso: string | null | undefined, now: number): string {
  if (!iso) return 'Never';
  const diff = Date.parse(iso) - now;
  const future = diff > 0;
  const ms = Math.abs(diff);
  if (ms < 45_000) return future ? 'In less than a minute' : 'Just now';
  let amount = Math.max(1, Math.round(ms / MINUTE));
  let unit = 'minute';
  if (amount >= 60) {
    amount = Math.round(ms / HOUR);
    unit = 'hour';
    if (amount >= 24) {
      amount = Math.round(ms / DAY);
      unit = 'day';
      if (amount >= 30) {
        const days = amount;
        amount = Math.round(days / 30);
        unit = 'month';
        if (amount >= 12) {
          amount = Math.max(1, Math.round(days / 365));
          unit = 'year';
        }
      }
    }
  }
  const span = `${amount} ${unit}${amount === 1 ? '' : 's'}`;
  return future ? `In ${span}` : `${span} ago`;
}

/** The same time inside a sentence ("Connected 2 days ago", "Connected just now"). */
export function relativeInline(iso: string | null | undefined, now: number): string {
  const text = relativeTime(iso, now);
  return /^[A-Z][a-z]/.test(text) ? text[0].toLowerCase() + text.slice(1) : text;
}

/** An expiry within 3 days shows in amber, so a key about to stop working stands out. */
export function expiresSoon(iso: string, now: number): boolean {
  return Date.parse(iso) - now <= 3 * DAY;
}

// ── Keys: prefixes, masks, expiry (3.7 to 3.9) ──────────────────────────────────────────────────

/** "aidv_pat_3UcG…": the stored prefix and an ellipsis. */
export function prefixText(prefix: string | null | undefined): string {
  return prefix ? `${prefix}…` : '';
}

/** "aidv_pat_••••••••••••••••": a secret shown masked. Even a new key is masked, so it can't be read off the screen. */
export function maskSecret(secret: string): string {
  const cut = secret.lastIndexOf('_');
  return `${cut >= 0 ? secret.slice(0, cut + 1) : ''}${'•'.repeat(16)}`;
}

/** The ready command with its key masked the same way, for the screen; the copy button copies the real one. */
export function maskCommand(command: string, secret: string): string {
  return secret ? command.split(secret).join(maskSecret(secret)) : command;
}

export const EXPIRY_CHOICES = [7, 30, 60, 90];

/** "Expires after" options: 7, 30, 60 and 90 days, none longer than the workspace's cap; a cap that isn't one is added. */
export function expiryOptions(cap: number): number[] {
  const options = EXPIRY_CHOICES.filter((days) => days <= cap);
  if (cap >= 1 && !EXPIRY_CHOICES.includes(cap)) options.push(cap);
  return options;
}

/** 30 days, or the longest allowed when the cap is under 30. */
export function defaultExpiry(cap: number): number {
  const options = expiryOptions(cap);
  return options.includes(30) ? 30 : (options[options.length - 1] ?? 1);
}

export function daysText(days: number): string {
  return `${days} day${days === 1 ? '' : 's'}`;
}

export function maxDaysText(cap: number): string {
  return `This workspace allows keys for up to ${cap} days.`;
}

// ── Access levels and toolsets (4.2) ────────────────────────────────────────────────────────────

export const LEVEL_ORDER = ['read', 'write', 'admin'];

/** The access levels' card texts. */
export const LEVELS: { key: string; title: string; description: string }[] = [
  { key: 'read', title: 'Read', description: 'See the data, charts and boards you already have access to.' },
  {
    key: 'write',
    title: 'Write',
    description: 'Make and edit things on your behalf. Risky changes still need your approval first.'
  },
  {
    key: 'admin',
    title: 'Admin',
    description: 'Work with admin tools for members, roles, access rules and audit history.'
  }
];

export function levelTitle(key: string): string {
  return LEVELS.find((level) => level.key === key)?.title ?? key;
}

/** The OAuth scope of a level ("aidv:write"); the policy's `allowed_scopes` holds these. */
export const scopeOf = (level: string): string => `aidv:${level}`;

/** Keys in catalogue order, unknown ones last, no duplicates. */
export function inOrder(keys: string[], order: string[]): string[] {
  const unique = [...new Set(keys)];
  return [...order.filter((key) => unique.includes(key)), ...unique.filter((key) => !order.includes(key))];
}

/** Add or take away one key, keeping catalogue order. */
export function toggled(keys: string[], key: string, on: boolean, order: string[]): string[] {
  return inOrder(on ? [...keys, key] : keys.filter((item) => item !== key), order);
}

/** "Core, Charts, Boards, Schedules": titles joined with ", " in registry order. */
export function toolsetTitles(keys: string[], catalogue: Pick<IMcpToolset, 'key' | 'title'>[]): string {
  const order = catalogue.map((toolset) => toolset.key);
  return inOrder(keys, order)
    .map((key) => catalogue.find((toolset) => toolset.key === key)?.title ?? key)
    .join(', ');
}

/** "Read · 1 toolset · 30 days": the levels joined with " + ", the toolset count, then the tail. */
export function choiceSummary(access: string[], toolsets: string[], tail: string): string {
  const levels = inOrder(access, LEVEL_ORDER).map(levelTitle).join(' + ');
  const count = toolsets.length;
  return `${levels} · ${count} toolset${count === 1 ? '' : 's'} · ${tail}`;
}

/** How one card of the Access row or the Toolsets grid looks and behaves. */
export interface ICardState {
  key: string;
  title: string;
  /** The description, or the reason it can't be picked. */
  text: string;
  checked: boolean;
  /** Can't be ticked or unticked here. */
  disabled: boolean;
  /** Drawn pale (locked, or not available). */
  faded: boolean;
}

/**
 * The key dialog's and the consent page's cards (3.8, 3.18): Read and Core always ticked, faded and locked; a level
 * or toolset the member can't have is faded with its reason in place of the description.
 */
export function pickCards(choices: IMcpChoice[], chosen: string[], always: string): ICardState[] {
  return choices.map((choice) => {
    if (choice.key === always) {
      return {
        key: choice.key,
        title: choice.title,
        text: choice.description,
        checked: true,
        disabled: true,
        faded: true
      };
    }
    if (!choice.allowed) {
      return {
        key: choice.key,
        title: choice.title,
        text: choice.reason ?? choice.description,
        checked: false,
        disabled: true,
        faded: true
      };
    }
    const checked = chosen.includes(choice.key);
    return { key: choice.key, title: choice.title, text: choice.description, checked, disabled: false, faded: false };
  });
}

/** Edit key (3.7): only what the key holds can be unticked; nothing can be added. Read and Core stay locked. */
export function narrowCards(
  catalogue: { key: string; title: string; description: string }[],
  held: string[],
  chosen: string[],
  always: string
): ICardState[] {
  return catalogue.map((item) => {
    const locked = item.key === always;
    const has = held.includes(item.key);
    return {
      key: item.key,
      title: item.title,
      text: item.description,
      checked: locked || chosen.includes(item.key),
      disabled: locked || !has,
      faded: locked || !has
    };
  });
}

/** "Use workspace defaults" and the consent page's start: Read, Write when allowed, the allowed default toolsets. */
export function defaultChoice(
  levels: IMcpChoice[],
  toolsets: IMcpChoice[],
  defaults?: { access: string[]; toolsets: string[] } | null
): { access: string[]; toolsets: string[] } {
  if (defaults) {
    return {
      access: inOrder(['read', ...defaults.access], LEVEL_ORDER),
      toolsets: inOrder(
        ['core', ...defaults.toolsets],
        toolsets.map((toolset) => toolset.key)
      )
    };
  }
  const access = levels.filter((level) => level.allowed && (level.key === 'read' || level.key === 'write'));
  const sets = toolsets.filter(
    (toolset) => toolset.allowed && ((toolset as { default?: boolean | null }).default || toolset.key === 'core')
  );
  return {
    access: inOrder(['read', ...access.map((level) => level.key)], LEVEL_ORDER),
    toolsets: inOrder(
      ['core', ...sets.map((toolset) => toolset.key)],
      toolsets.map((toolset) => toolset.key)
    )
  };
}

// ── Confirm it's you (4.9) ──────────────────────────────────────────────────────────────────────

/** Digits only, at most six. */
export function cleanCode(text: string): string {
  return text.replace(/\D/g, '').slice(0, 6);
}

export const isFullCode = (code: string): boolean => /^\d{6}$/.test(code);

/** Errors that belong under the code box rather than at the top of the dialog. */
export const CODE_ERRORS = new Set(['invalid_code', 'code_expired', 'too_many_attempts', 'code_rate_limited']);

/** The resend button: "Email me a code", "Sent. Resend in 42 s", then "Resend code". */
export function sendButtonText(sent: boolean, secondsLeft: number): string {
  if (!sent) return 'Email me a code';
  return secondsLeft > 0 ? `Sent. Resend in ${secondsLeft} s` : 'Resend code';
}

/** The wait a 429 names ("Wait 42 s before asking for another code."), or null. */
export function waitSeconds(message: string): number | null {
  const match = /(\d+)\s*s\b/.exec(message);
  return match ? Number(match[1]) : null;
}

// ── Workspace policy (3.11 to 3.14) ─────────────────────────────────────────────────────────────

export const RAW_SQL_OPTIONS = [
  { value: 'off', label: 'Off' },
  { value: 'policy_gated', label: 'Allowed where no access rule applies' }
];

export const WRITE_POLICY_OPTIONS = [
  { value: 'drafts_direct', label: 'Make private drafts without asking' },
  { value: 'approval_required', label: 'Ask before every change' }
];

/** "Also needs “Allow admin tools” above." while admin tools are off (the setting's name in curly quotes). */
export const NEEDS_ADMIN_TOOLS = 'Also needs “Allow admin tools” above.';
export const NOT_ALLOWED_ABOVE = 'Not allowed above.';

export type ListField = 'allowed_client_hosts' | 'report_allowed_domains' | 'disabled_tools';
export type NumberField = 'daily_tool_call_cap' | 'pat_max_days' | 'access_token_minutes' | 'refresh_token_days';

export const NUMBER_RANGES: Record<NumberField, [number, number]> = {
  daily_tool_call_cap: [0, 1_000_000],
  pat_max_days: [1, 365],
  access_token_minutes: [5, 1440],
  refresh_token_days: [1, 90]
};

const LIST_FIELDS: ListField[] = ['allowed_client_hosts', 'report_allowed_domains', 'disabled_tools'];
const NUMBER_FIELDS = Object.keys(NUMBER_RANGES) as NumberField[];

/** The policy as the form edits it: lists as comma-separated text, numbers as typed. */
export interface IPolicyDraft {
  enabled: boolean;
  allow_loopback_clients: boolean;
  admin_tools_enabled: boolean;
  raw_sql_mode: IMcpPolicy['raw_sql_mode'];
  write_policy: IMcpPolicy['write_policy'];
  allowed_toolsets: string[];
  allowed_scopes: string[];
  default_toolsets: string[];
  allowed_client_hosts: string;
  report_allowed_domains: string;
  disabled_tools: string;
  daily_tool_call_cap: string;
  pat_max_days: string;
  access_token_minutes: string;
  refresh_token_days: string;
}

export function policyDraftFrom(policy: IMcpPolicy): IPolicyDraft {
  return {
    enabled: policy.enabled,
    allow_loopback_clients: policy.allow_loopback_clients,
    admin_tools_enabled: policy.admin_tools_enabled,
    raw_sql_mode: policy.raw_sql_mode,
    write_policy: policy.write_policy,
    allowed_toolsets: [...policy.allowed_toolsets],
    allowed_scopes: [...policy.allowed_scopes],
    default_toolsets: [...policy.default_toolsets],
    allowed_client_hosts: policy.allowed_client_hosts.join(', '),
    report_allowed_domains: policy.report_allowed_domains.join(', '),
    disabled_tools: policy.disabled_tools.join(', '),
    daily_tool_call_cap: String(policy.daily_tool_call_cap),
    pat_max_days: String(policy.pat_max_days),
    access_token_minutes: String(policy.access_token_minutes),
    refresh_token_days: String(policy.refresh_token_days)
  };
}

/** "a.com, b.com" -> ["a.com", "b.com"]: commas or new lines, trimmed, empty ones dropped, no duplicates. */
export function parseList(text: string, lower = false): string[] {
  const items = text
    .split(/[,\n]/)
    .map((item) => (lower ? item.trim().toLowerCase() : item.trim()))
    .filter(Boolean);
  return [...new Set(items)];
}

const parseListField = (field: ListField, text: string): string[] => parseList(text, field !== 'disabled_tools');

function sameSet(a: string[], b: string[]): boolean {
  return a.length === b.length && a.every((item) => b.includes(item));
}

function sameList(a: string[], b: string[]): boolean {
  return a.length === b.length && a.every((item, index) => item === b[index]);
}

/** "Enter a whole number from 5 to 1,440." for a number that is out of range or not whole. */
export function numberProblem(field: NumberField, text: string): string | null {
  const [low, high] = NUMBER_RANGES[field];
  const trimmed = text.trim();
  const value = Number(trimmed);
  if (/^\d+$/.test(trimmed) && value >= low && value <= high) return null;
  return `Enter a whole number from ${low.toLocaleString('en-US')} to ${high.toLocaleString('en-US')}.`;
}

/** The form's own checks (numbers only; the server checks host names, domains and tool names). */
export function policyProblems(draft: IPolicyDraft): Partial<Record<NumberField, string>> {
  const problems: Partial<Record<NumberField, string>> = {};
  for (const field of NUMBER_FIELDS) {
    const problem = numberProblem(field, draft[field]);
    if (problem) problems[field] = problem;
  }
  return problems;
}

/** What Save sends: only the fields that changed, lists as arrays, numbers as numbers. */
export function policyChanges(saved: IMcpPolicy, draft: IPolicyDraft): Partial<IMcpPolicy> {
  const body: Record<string, unknown> = {};
  for (const key of [
    'enabled',
    'allow_loopback_clients',
    'admin_tools_enabled',
    'raw_sql_mode',
    'write_policy'
  ] as const) {
    if (saved[key] !== draft[key]) body[key] = draft[key];
  }
  for (const key of ['allowed_toolsets', 'allowed_scopes', 'default_toolsets'] as const) {
    if (!sameSet(saved[key], draft[key])) body[key] = draft[key];
  }
  for (const key of LIST_FIELDS) {
    const list = parseListField(key, draft[key]);
    if (!sameList(saved[key], list)) body[key] = list;
  }
  for (const key of NUMBER_FIELDS) {
    const text = draft[key].trim();
    if (numberProblem(key, text) === null && Number(text) !== saved[key]) body[key] = Number(text);
  }
  return body as Partial<IMcpPolicy>;
}

/** Something differs from what was saved (a number typed out of range counts too). */
export function policyDirty(saved: IMcpPolicy, draft: IPolicyDraft): boolean {
  if (Object.keys(policyChanges(saved, draft)).length > 0) return true;
  return NUMBER_FIELDS.some((key) => draft[key].trim() !== String(saved[key]));
}

/** Turning an allowed toolset off also takes it out of the defaults (3.13). */
export function setAllowedToolset(draft: IPolicyDraft, key: string, on: boolean, order: string[]): IPolicyDraft {
  return {
    ...draft,
    allowed_toolsets: toggled(draft.allowed_toolsets, key, on, order),
    default_toolsets: on ? draft.default_toolsets : draft.default_toolsets.filter((item) => item !== key)
  };
}

/** "Toolsets AI clients can use": Core locked; Workspace admin faded while admin tools are off. */
export function allowedToolsetCard(toolset: IMcpToolset, draft: IPolicyDraft): ICardState {
  const base = { key: toolset.key, title: toolset.title, text: toolset.description };
  if (toolset.key === 'core') return { ...base, checked: true, disabled: true, faded: true };
  const checked = draft.allowed_toolsets.includes(toolset.key);
  if (toolset.key === 'admin' && !draft.admin_tools_enabled) {
    // It keeps its tick, so the choice is still there when admin tools come back, but can't be changed until then.
    return { ...base, text: NEEDS_ADMIN_TOOLS, checked, disabled: true, faded: true };
  }
  return { ...base, checked, disabled: false, faded: false };
}

/** "Access levels AI clients can have": Read locked; Admin faded while admin tools are off. */
export function allowedScopeCard(
  level: { key: string; title: string; description: string },
  draft: IPolicyDraft
): ICardState {
  const base = { key: level.key, title: level.title, text: level.description };
  if (level.key === 'read') return { ...base, checked: true, disabled: true, faded: true };
  const checked = draft.allowed_scopes.includes(scopeOf(level.key));
  if (level.key === 'admin' && !draft.admin_tools_enabled) {
    return { ...base, text: NEEDS_ADMIN_TOOLS, checked, disabled: true, faded: true };
  }
  return { ...base, checked, disabled: false, faded: false };
}

/** "Toolsets a new connection starts with": Core locked; one not allowed above is unticked and disabled. */
export function defaultToolsetCard(toolset: IMcpToolset, draft: IPolicyDraft): ICardState {
  const base = { key: toolset.key, title: toolset.title, text: toolset.description };
  if (toolset.key === 'core') return { ...base, checked: true, disabled: true, faded: true };
  if (!draft.allowed_toolsets.includes(toolset.key)) {
    return { ...base, text: NOT_ALLOWED_ABOVE, checked: false, disabled: true, faded: true };
  }
  return { ...base, checked: draft.default_toolsets.includes(toolset.key), disabled: false, faded: false };
}

// ── Who uses AI connectors (3.15) ───────────────────────────────────────────────────────────────

/** "1 member, 1 active connection". */
export function membersSummary(members: number, active: number): string {
  return `${members} member${members === 1 ? '' : 's'}, ${active} active connection${active === 1 ? '' : 's'}`;
}

/** Ended, or past its expiry and not yet swept by the job. */
export function isEnded(connection: Pick<IMcpConnection, 'ended_at' | 'expires_at'>, now: number): boolean {
  return connection.ended_at !== null || Date.parse(connection.expires_at) <= now;
}

/** Why an ended connection stopped, shown in the Access column (3.15; texts ours where the plan is silent). */
export function endedText(
  connection: Pick<IMcpConnection, 'ended_at' | 'ended_reason' | 'ended_by' | 'expires_at'>,
  meId: number
): string {
  const by = connection.ended_by;
  const byWhom = by ? (by.id === meId ? 'Revoked by you' : `Revoked by ${by.name || by.email}`) : 'Revoked';
  switch (connection.ended_reason) {
    case 'revoked':
    case 'revoked_by_admin':
      return byWhom;
    case 'disconnected':
      return 'Disconnected';
    case 'expired':
      return 'Expired';
    case 'signed_out':
      return 'Signed out (stay-signed-in time ended)';
    case 'member_removed':
      return 'Member removed';
    case 'client_deleted':
      return 'OAuth client deleted';
    case 'replaced':
      return 'Replaced by a new sign-in';
    case 'token_reuse':
      return 'Ended: an old sign-in was used again';
    default:
      return connection.ended_at ? 'Ended' : 'Expired';
  }
}

/** The second line of "Connected app": "Personal key aidv_pat_3UcG…" or "Signed in through Claude". */
export function appSubline(connection: Pick<IMcpConnection, 'kind' | 'key_prefix' | 'client' | 'name'>): {
  label: string;
  mono: string;
} {
  if (connection.kind === 'personal_key') return { label: 'Personal key', mono: prefixText(connection.key_prefix) };
  return { label: `Signed in through ${connection.client?.name ?? connection.name}`, mono: '' };
}

/** "14 days ago · 172.18.0.1", or "Never". */
export function lastUsedText(connection: Pick<IMcpConnection, 'last_used_at' | 'last_ip'>, now: number): string {
  const when = relativeTime(connection.last_used_at, now);
  return connection.last_used_at && connection.last_ip ? `${when} · ${connection.last_ip}` : when;
}

// ── OAuth clients (3.16) ────────────────────────────────────────────────────────────────────────

export const SECRET_METHOD_OPTIONS = [
  { value: 'client_secret_basic', label: 'In the Authorization header (Basic)' },
  { value: 'client_secret_post', label: 'In the request body' }
];

/** One URI per line, trimmed, empty lines dropped. */
export function parseRedirectUris(text: string): string[] {
  return text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
}

function goodRedirect(uri: string): boolean {
  let url: URL;
  try {
    url = new URL(uri);
  } catch {
    return false;
  }
  if (url.protocol === 'https:') return Boolean(url.hostname);
  return url.protocol === 'http:' && (url.hostname === 'localhost' || url.hostname === '127.0.0.1');
}

/** Each line an https:// address (or http://localhost, http://127.0.0.1), at least one (3.16). */
export function redirectProblem(uris: string[]): string | null {
  if (uris.length === 0) return 'Enter at least one redirect URI.';
  const bad = uris.find((uri) => !goodRedirect(uri));
  return bad ? `${bad} isn't an https address.` : null;
}

export function redirectCount(count: number): string {
  return `${count} redirect URI${count === 1 ? '' : 's'}`;
}

// ── Connect an AI app (3.18) ────────────────────────────────────────────────────────────────────

/** Where the consent page starts: the workspace defaults the member may have. */
export function connectStart(request: IMcpConnectRequest): { access: string[]; toolsets: string[] } {
  return defaultChoice(request.levels, request.toolsets, request.defaults);
}

export function signedInFor(days: number): string {
  return `Signed in for up to ${daysText(days)}`;
}

export const EXPIRED_REQUEST = 'This sign-in request has expired. Start again from your AI app.';
