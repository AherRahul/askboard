/**
 * The Settings frame's lists and rules (plan 00, 3.21), kept apart from the page so they can be tested.
 */
import {
  Building2,
  Coins,
  LucideIcon,
  MessagesSquare,
  Palette,
  Plug,
  PlugZap,
  Shield,
  SlidersVertical,
  ToggleRight,
  TriangleAlert
} from 'lucide-react';

export interface ISettingsSection {
  slug: string;
  title: string;
  subtitle: string;
  icon: LucideIcon;
  /** The phase that fills the section; later ones open a placeholder. */
  phase: number;
  /** Rights that open this one section to a member who holds no settings right: a member's own AI keys live under
   *  AI connectors, so Connect AI Clients must reach it. */
  alsoFor?: string[];
}

export const SETTINGS_SECTIONS: ISettingsSection[] = [
  {
    slug: 'general',
    title: 'General & regional',
    subtitle: 'Workspace name, time zone, fiscal year and currency',
    icon: Building2,
    phase: 0
  },
  {
    // Currencies and exchange rates: converting tagged money columns into the currency a chart or board shows.
    slug: 'currencies',
    title: 'Currencies & exchange rates',
    subtitle: 'Base currency, rates, CSV import, daily feed',
    icon: Coins,
    phase: 13
  },
  {
    slug: 'governance',
    title: 'Governance & guardrails',
    subtitle: 'Query limits, caching, retention',
    icon: SlidersVertical,
    phase: 7
  },
  {
    slug: 'security',
    title: 'Security & access',
    subtitle: 'Passwords, sessions, invite domains',
    icon: Shield,
    phase: 7
  },
  {
    slug: 'integrations',
    title: 'Integrations',
    subtitle: 'AI services, Slack, WhatsApp and email',
    icon: Plug,
    // The AI card is phase 08's; the page's other cards come with phase 10.
    phase: 8
  },
  {
    slug: 'mcp',
    title: 'AI connectors (MCP)',
    subtitle: 'Connect Claude, ChatGPT or Gemini',
    icon: PlugZap,
    phase: 9,
    alsoFor: ['mcp.execute', 'mcp.manage']
  },
  {
    slug: 'chat',
    title: 'Team chat',
    subtitle: 'Channels, DMs, @mentions',
    icon: MessagesSquare,
    phase: 13,
    alsoFor: ['chat.manage']
  },
  {
    slug: 'features',
    title: 'Workspace features',
    subtitle: 'Turn whole features on or off',
    icon: ToggleRight,
    phase: 7
  },
  {
    slug: 'appearance',
    title: 'Appearance & branding',
    subtitle: 'Theme, accent, density, logo',
    icon: Palette,
    phase: 7
  },
  { slug: 'danger', title: 'Danger zone', subtitle: 'Suspend or delete the workspace', icon: TriangleAlert, phase: 7 }
];

export function sectionFor(slug: string | undefined): ISettingsSection | undefined {
  return SETTINGS_SECTIONS.find((section) => section.slug === slug);
}

/** The workspace's settings rights: holding either opens every section. */
export const SETTINGS_RIGHTS = ['organization.read', 'organization.manage'];

/**
 * The sections a member can open: every one with a settings right, otherwise only those a right of theirs opens on
 * its own (AI connectors for Connect AI Clients, Team chat for Manage Team chat). Empty: Settings is closed to them.
 */
export function openSections(can: (code: string) => boolean): ISettingsSection[] {
  if (SETTINGS_RIGHTS.some((code) => can(code))) return SETTINGS_SECTIONS;
  return SETTINGS_SECTIONS.filter((section) => section.alsoFor?.some((code) => can(code)));
}

// ── Search ──────────────────────────────────────────────────────────────────────────────────────

/** One setting a person can search for: its label, its section, and the id of its field on the page. */
export interface ISettingEntry {
  label: string;
  section: string;
  anchor: string;
}

/** Each phase adds its section's settings here as it builds them. */
export const SETTINGS_INDEX: ISettingEntry[] = [
  { label: 'Plan', section: 'general', anchor: 'setting-plan' },
  { label: 'Workspace name', section: 'general', anchor: 'setting-name' },
  { label: 'Workspace address', section: 'general', anchor: 'setting-address' },
  { label: 'Number Format Locale', section: 'general', anchor: 'setting-locale' },
  { label: 'Primary Timezone', section: 'general', anchor: 'setting-timezone' },
  { label: 'Fiscal Year Start Month', section: 'general', anchor: 'setting-fiscal-start' },
  { label: 'First Day of Week', section: 'general', anchor: 'setting-week-start' },
  { label: 'Default Currency Format', section: 'general', anchor: 'setting-currency' },
  // Currencies & exchange rates
  { label: 'Base currency', section: 'currencies', anchor: 'setting-fx-base' },
  { label: 'Rate used for each row (rate mode)', section: 'currencies', anchor: 'setting-fx-mode' },
  { label: 'Exchange rates', section: 'currencies', anchor: 'setting-fx-rates' },
  { label: 'Import or export rates (CSV)', section: 'currencies', anchor: 'setting-fx-csv' },
  { label: 'Currency converter', section: 'currencies', anchor: 'setting-fx-converter' },
  { label: 'Daily rate feed', section: 'currencies', anchor: 'setting-fx-feed' },
  // Phase 07: Governance & guardrails (3.17)
  { label: 'Statement Timeout Limit', section: 'governance', anchor: 'setting-query-timeout' },
  { label: 'Default Data Freshness', section: 'governance', anchor: 'setting-default-freshness' },
  { label: 'Maximum Row Return Limit', section: 'governance', anchor: 'setting-max-rows' },
  { label: 'Python Execution Timeout (seconds)', section: 'governance', anchor: 'setting-python-timeout' },
  { label: 'Python Memory Ceiling (MB)', section: 'governance', anchor: 'setting-python-memory' },
  { label: 'Python Max Result Rows', section: 'governance', anchor: 'setting-python-rows' },
  { label: 'Run History Retention (days)', section: 'governance', anchor: 'setting-query-history-retention' },
  { label: 'Audit Trail Retention (days)', section: 'governance', anchor: 'setting-audit-retention' },
  { label: 'Import Version Retention', section: 'governance', anchor: 'setting-import-versions' },
  // Phase 07: Security & access (3.18)
  { label: 'Require two-step sign-in', section: 'security', anchor: 'setting-two-step-required' },
  { label: 'Allowed Invite Domains', section: 'security', anchor: 'setting-invite-domains' },
  { label: 'Members must confirm their email', section: 'security', anchor: 'setting-email-verification' },
  { label: 'Minimum password length', section: 'security', anchor: 'setting-min-password' },
  { label: 'Idle session timeout', section: 'security', anchor: 'setting-idle-timeout' },
  // Phase 07: Workspace features (3.19), Appearance & branding (3.20), Danger zone (3.21)
  { label: 'Switch features on or off', section: 'features', anchor: 'setting-features' },
  { label: 'Theme', section: 'appearance', anchor: 'setting-theme' },
  { label: 'Accent colour', section: 'appearance', anchor: 'setting-accent' },
  { label: 'Density', section: 'appearance', anchor: 'setting-density' },
  { label: 'Logo URL', section: 'appearance', anchor: 'setting-logo' },
  { label: 'Footer line on emailed digests', section: 'appearance', anchor: 'setting-footer' },
  { label: 'Suspend workspace', section: 'danger', anchor: 'setting-suspend' },
  { label: 'Permanently delete workspace', section: 'danger', anchor: 'setting-delete' },
  // Phase 08: Integrations, the AI services card (3.1)
  { label: 'AI services', section: 'integrations', anchor: 'setting-ai-services' },
  // Phase 10: Integrations, the channel cards (3.10 to 3.13)
  { label: 'WhatsApp Business', section: 'integrations', anchor: 'setting-whatsapp' },
  { label: 'Slack Workspace (webhook, bot token)', section: 'integrations', anchor: 'setting-slack' },
  { label: 'Email (SMTP) server', section: 'integrations', anchor: 'setting-smtp' },
  // Phase 09: AI connectors (MCP) (3.4 to 3.17). The page picks its section from the anchor
  // (ANCHOR_SECTIONS in features/mcp/mcp-logic.ts), so each anchor here must be listed there too.
  { label: 'MCP server URL', section: 'mcp', anchor: 'setting-mcp-url' },
  { label: 'Personal API keys', section: 'mcp', anchor: 'setting-mcp-keys' },
  { label: 'Connected AI clients', section: 'mcp', anchor: 'setting-mcp-clients' },
  { label: 'Allow AI connectors', section: 'mcp', anchor: 'setting-mcp-enabled' },
  { label: 'Let CLI and desktop apps sign in', section: 'mcp', anchor: 'setting-mcp-loopback' },
  { label: 'Allow admin tools', section: 'mcp', anchor: 'setting-mcp-admin-tools' },
  { label: 'Let AI clients run their own SQL', section: 'mcp', anchor: 'setting-mcp-raw-sql' },
  { label: 'How AI edits are handled', section: 'mcp', anchor: 'setting-mcp-write-policy' },
  { label: 'Toolsets AI clients can use', section: 'mcp', anchor: 'setting-mcp-allowed-toolsets' },
  { label: 'Access levels AI clients can have', section: 'mcp', anchor: 'setting-mcp-allowed-scopes' },
  { label: 'Toolsets a new connection starts with', section: 'mcp', anchor: 'setting-mcp-default-toolsets' },
  { label: 'Extra allowed client hosts', section: 'mcp', anchor: 'setting-mcp-client-hosts' },
  { label: 'Email domains for AI-made digests', section: 'mcp', anchor: 'setting-mcp-report-domains' },
  { label: 'Turned-off tools', section: 'mcp', anchor: 'setting-mcp-disabled-tools' },
  { label: 'Daily tool call limit per connection', section: 'mcp', anchor: 'setting-mcp-daily-cap' },
  { label: 'Personal key lifetime (days, max)', section: 'mcp', anchor: 'setting-mcp-pat-days' },
  { label: 'Sign-in token lifetime (minutes)', section: 'mcp', anchor: 'setting-mcp-token-minutes' },
  { label: 'Stay signed in for (days)', section: 'mcp', anchor: 'setting-mcp-refresh-days' },
  { label: 'Who uses AI connectors', section: 'mcp', anchor: 'setting-mcp-members' },
  { label: 'OAuth clients', section: 'mcp', anchor: 'setting-mcp-oauth-clients' },
  { label: 'AI log and changes', section: 'mcp', anchor: 'setting-mcp-activity' },
  // Team chat (plan 13, 3.8)
  { label: 'Team chat on or off', section: 'chat', anchor: 'setting-chat-enabled' },
  { label: 'Direct messages', section: 'chat', anchor: 'setting-chat-dms' },
  { label: 'Group messages', section: 'chat', anchor: 'setting-chat-group-dms' },
  { label: 'Group size', section: 'chat', anchor: 'setting-chat-group-size' },
  { label: 'Editing window (minutes)', section: 'chat', anchor: 'setting-chat-edit-window' },
  { label: 'People can delete their own messages', section: 'chat', anchor: 'setting-chat-delete-own' },
  { label: 'Allow @all', section: 'chat', anchor: 'setting-chat-allow-all' },
  { label: '@all per person per hour', section: 'chat', anchor: 'setting-chat-all-per-hour' },
  { label: '@all for the workspace per day', section: 'chat', anchor: 'setting-chat-all-per-day' },
  { label: 'Email people about messages they missed', section: 'chat', anchor: 'setting-chat-email' },
  { label: 'Email delay', section: 'chat', anchor: 'setting-chat-email-delay' },
  { label: 'Mobile push', section: 'chat', anchor: 'setting-chat-push' },
  { label: 'Include message text in notifications', section: 'chat', anchor: 'setting-chat-push-text' },
  { label: 'Keep chat messages for (days)', section: 'chat', anchor: 'setting-chat-retention' },
  { label: 'Default channels', section: 'chat', anchor: 'setting-chat-channels' },
  { label: 'Team chat encryption key', section: 'chat', anchor: 'setting-chat-key' },
  { label: 'Team chat usage', section: 'chat', anchor: 'setting-chat-usage' }
];

/** Settings whose label (or section title) holds every word typed, in any order. */
export function searchSettings(query: string, index: ISettingEntry[] = SETTINGS_INDEX): ISettingEntry[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (words.length === 0) return [];
  return index.filter((entry) => {
    const haystack = `${entry.label} ${sectionFor(entry.section)?.title ?? ''}`.toLowerCase();
    return words.every((word) => haystack.includes(word));
  });
}

// ── Unsaved changes ─────────────────────────────────────────────────────────────────────────────

/** The fields of `draft` that differ from `saved`: what Save sends. */
export function changedFields<T extends object>(saved: T, draft: T): Partial<T> {
  const changes: Partial<T> = {};
  for (const key of Object.keys(draft) as (keyof T)[]) {
    if (!Object.is(saved[key], draft[key])) changes[key] = draft[key];
  }
  return changes;
}

export function hasChanges<T extends object>(saved: T, draft: T): boolean {
  return Object.keys(changedFields(saved, draft)).length > 0;
}
