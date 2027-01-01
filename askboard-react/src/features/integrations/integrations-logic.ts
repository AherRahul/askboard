/**
 * Settings > Integrations' channel cards (plan 10, 3.10 to 3.13 and 4.11), kept apart from the page so they can be
 * tested: the workspace settings keys of WhatsApp, Slack and Email (SMTP), the draft the three dialogs edit, what the
 * Save changes bar sends (one PUT /workspace/settings with the changed keys), the field rules, when a card counts as
 * connected, the summary line and the cards' footers, and the test requests.
 *
 * Secrets (the SMTP password, the Slack webhook URL and bot token, the WhatsApp access token) never come back from the
 * server: a saved one shows as a mask, the field starts empty, and leaving it empty keeps the saved value.
 */

// ── Keys (4.11) ─────────────────────────────────────────────────────────────────────────────────

export const INTEGRATION_KEYS = [
  'smtp.host',
  'smtp.port',
  'smtp.user',
  'smtp.from',
  'smtp.password',
  'smtp.tls',
  'slack.webhook_url',
  'slack.bot_token',
  'whatsapp.phone_number_id',
  'whatsapp.access_token',
  'whatsapp.template_name',
  'whatsapp.template_language'
] as const;

export type IntegrationKey = (typeof INTEGRATION_KEYS)[number];

export const SECRET_KEYS: IntegrationKey[] = [
  'smtp.password',
  'slack.webhook_url',
  'slack.bot_token',
  'whatsapp.access_token'
];

export const isSecret = (key: IntegrationKey): boolean => SECRET_KEYS.includes(key);

/** Defaults the dialogs fill in: port 587, TLS on, language "en". */
export const DEFAULTS: Partial<Record<IntegrationKey, string>> = {
  'smtp.port': '587',
  'smtp.tls': 'true',
  'whatsapp.template_language': 'en'
};

/** A row of GET /workspace/settings (secret rows carry no value, only whether one is set). */
export interface ISettingRow {
  key: string;
  value?: string | null;
  is_secret?: boolean;
  is_set?: boolean;
  /** Another name for `is_set`, read when `is_set` is missing. */
  configured?: boolean;
}

/** The values the dialogs edit: plain keys hold their value; secret keys hold a new value, '' keeps the saved one. */
export type IntegrationDraft = Record<IntegrationKey, string>;

/** What is saved: the plain values (secrets as ''), and which secrets have a value. */
export interface IIntegrationSaved {
  values: IntegrationDraft;
  secretsSet: Partial<Record<IntegrationKey, boolean>>;
}

function rowFor(rows: ISettingRow[], key: string): ISettingRow | undefined {
  return rows.find((row) => row.key === key);
}

export function savedFrom(rows: ISettingRow[] | undefined): IIntegrationSaved {
  const list = rows ?? [];
  const values = {} as IntegrationDraft;
  const secretsSet: Partial<Record<IntegrationKey, boolean>> = {};
  for (const key of INTEGRATION_KEYS) {
    const row = rowFor(list, key);
    if (isSecret(key)) {
      values[key] = '';
      secretsSet[key] = Boolean(
        row && (row.is_set ?? row.configured ?? (row.value !== null && row.value !== undefined && row.value !== ''))
      );
    } else {
      values[key] = row?.value ?? DEFAULTS[key] ?? '';
    }
  }
  return { values, secretsSet };
}

// ── What Save sends ─────────────────────────────────────────────────────────────────────────────

export interface ISettingChange {
  key: IntegrationKey;
  value: string | null;
}

/**
 * The changed keys for PUT /workspace/settings: a plain key that differs from what is saved (cleared means `null`,
 * which deletes it), and every secret that was typed. A secret left empty is not sent, so the saved one stays.
 */
export function integrationChanges(saved: IIntegrationSaved, draft: IntegrationDraft): ISettingChange[] {
  const changes: ISettingChange[] = [];
  for (const key of INTEGRATION_KEYS) {
    const value = draft[key].trim();
    if (isSecret(key)) {
      if (value) changes.push({ key, value });
    } else if (value !== saved.values[key].trim()) {
      changes.push({ key, value: value || null });
    }
  }
  return changes;
}

export function integrationsDirty(saved: IIntegrationSaved, draft: IntegrationDraft): boolean {
  return integrationChanges(saved, draft).length > 0;
}

// ── Field rules (3.11 to 3.13) ──────────────────────────────────────────────────────────────────

const HOST =
  /^(?=.{1,253}$)([A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)(\.[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$/;
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export const SLACK_URL_PREFIX = 'https://hooks.slack.com/';

/** The address in a sender written with a name, "Reports <reports@acme.com>" (the server takes both forms). */
export function senderAddress(value: string): string {
  const match = /<([^<>]+)>\s*$/.exec(value);
  return (match ? match[1] : value).trim();
}

/** The message under each field whose value can't be saved. */
export function integrationProblems(draft: IntegrationDraft): Partial<Record<IntegrationKey, string>> {
  const problems: Partial<Record<IntegrationKey, string>> = {};
  const text = (key: IntegrationKey): string => draft[key].trim();

  if (text('smtp.host') && !HOST.test(text('smtp.host'))) {
    problems['smtp.host'] = 'Enter a host name, such as smtp.yourcompany.com.';
  }
  const port = text('smtp.port');
  if (port && (!/^\d+$/.test(port) || Number(port) < 1 || Number(port) > 65535)) {
    problems['smtp.port'] = 'Use a port from 1 to 65535.';
  }
  if (text('smtp.from') && !EMAIL.test(senderAddress(text('smtp.from')))) {
    problems['smtp.from'] = 'Enter the sender address, such as reports@yourcompany.com.';
  }
  if (text('slack.webhook_url') && !text('slack.webhook_url').startsWith(SLACK_URL_PREFIX)) {
    problems['slack.webhook_url'] = 'Paste the webhook URL Slack gave you. It starts with https://hooks.slack.com/.';
  }
  if (text('slack.bot_token') && !text('slack.bot_token').startsWith('xox')) {
    problems['slack.bot_token'] = 'Paste the bot token Slack gave you. It starts with xoxb-.';
  }
  if (text('whatsapp.phone_number_id') && !/^\d{10,20}$/.test(text('whatsapp.phone_number_id'))) {
    problems['whatsapp.phone_number_id'] =
      'The phone number ID is the long number under WhatsApp > API Setup, 10 to 20 digits.';
  }
  if (text('whatsapp.template_name') && !/^[a-z0-9_]{1,512}$/.test(text('whatsapp.template_name'))) {
    problems['whatsapp.template_name'] =
      "Use the template's name as Meta shows it: lower-case letters, digits and underscores.";
  }
  if (text('whatsapp.template_language') && !/^[a-z]{2,3}(_[A-Z]{2})?$/.test(text('whatsapp.template_language'))) {
    problems['whatsapp.template_language'] = "Use Meta's language code, such as en, en_US or hi.";
  }
  return problems;
}

// ── Cards (3.10) ────────────────────────────────────────────────────────────────────────────────

export type ChannelCard = 'whatsapp' | 'slack' | 'smtp';

/** A card is connected when its required keys are saved (4.11). */
export function isCardConnected(card: ChannelCard, saved: IIntegrationSaved): boolean {
  const value = (key: IntegrationKey): boolean => Boolean(saved.values[key].trim());
  const secret = (key: IntegrationKey): boolean => Boolean(saved.secretsSet[key]);
  switch (card) {
    case 'smtp':
      return value('smtp.host') && value('smtp.user');
    case 'slack':
      return secret('slack.webhook_url') || secret('slack.bot_token');
    case 'whatsapp':
      return value('whatsapp.phone_number_id') && secret('whatsapp.access_token');
  }
}

/** "0 of 4 integrations connected for alerts and digests." */
export function summaryLine(connected: number, total = 4): string {
  return `${connected} of ${total} integrations connected for alerts and digests.`;
}

/** Whether the workspace's plan includes the card (`features["integration.slack"]`...); unknown counts as included. */
export function inPlan(card: ChannelCard, features: Record<string, boolean> | undefined): boolean {
  return features?.[`integration.${card}`] !== false;
}

export interface ICardFooter {
  status: string;
  action: string;
}

/** The footer's status text and action, for a card that is connected or not. */
export function cardFooter(card: ChannelCard, saved: IIntegrationSaved): ICardFooter {
  const connected = isCardConnected(card, saved);
  switch (card) {
    case 'whatsapp':
      return connected
        ? { status: `Phone number ID ${saved.values['whatsapp.phone_number_id'].trim()}`, action: 'Manage' }
        : { status: 'Needs a phone number ID and token', action: 'Connect' };
    case 'slack':
      return connected ? { status: 'Active', action: 'Manage' } : { status: 'Inactive', action: 'Connect' };
    case 'smtp':
      return connected
        ? {
            status: `${saved.values['smtp.host'].trim()}:${saved.values['smtp.port'].trim() || DEFAULTS['smtp.port']}`,
            action: 'Configure'
          }
        : { status: 'Needs a host and user', action: 'Configure' };
  }
}

// ── Tests (3.11 to 3.13) ────────────────────────────────────────────────────────────────────────

/** A secret for a test: the one typed, else nothing (the server fills in the saved one). */
function typedSecret(draft: IntegrationDraft, key: IntegrationKey): string | undefined {
  return draft[key].trim() || undefined;
}

export interface ISmtpTestBody {
  host: string;
  port: number;
  user: string;
  from: string;
  password?: string;
  tls: boolean;
}

export function smtpTestBody(draft: IntegrationDraft): ISmtpTestBody {
  const body: ISmtpTestBody = {
    host: draft['smtp.host'].trim(),
    port: Number(draft['smtp.port'].trim() || DEFAULTS['smtp.port']),
    user: draft['smtp.user'].trim(),
    from: draft['smtp.from'].trim(),
    tls: draft['smtp.tls'] !== 'false'
  };
  const password = typedSecret(draft, 'smtp.password');
  if (password) body.password = password;
  return body;
}

export function slackTestBody(draft: IntegrationDraft): { webhook_url?: string; bot_token?: string } {
  const body: { webhook_url?: string; bot_token?: string } = {};
  const webhook = typedSecret(draft, 'slack.webhook_url');
  const token = typedSecret(draft, 'slack.bot_token');
  if (webhook) body.webhook_url = webhook;
  if (token) body.bot_token = token;
  return body;
}

export function whatsappTestBody(draft: IntegrationDraft): {
  phone_number_id: string;
  access_token?: string;
  template_name?: string;
  template_language?: string;
} {
  const body: { phone_number_id: string; access_token?: string; template_name?: string; template_language?: string } = {
    phone_number_id: draft['whatsapp.phone_number_id'].trim()
  };
  const token = typedSecret(draft, 'whatsapp.access_token');
  if (token) body.access_token = token;
  if (draft['whatsapp.template_name'].trim()) body.template_name = draft['whatsapp.template_name'].trim();
  if (draft['whatsapp.template_language'].trim()) body.template_language = draft['whatsapp.template_language'].trim();
  return body;
}

/** "Test connection" needs the phone number ID and a token (typed or saved); it stays disabled until both are there. */
export function canTestWhatsapp(saved: IIntegrationSaved, draft: IntegrationDraft): boolean {
  const token = Boolean(draft['whatsapp.access_token'].trim()) || Boolean(saved.secretsSet['whatsapp.access_token']);
  return Boolean(draft['whatsapp.phone_number_id'].trim()) && token;
}

/** "Send Test Message" needs a webhook URL or bot token, typed or saved; it stays disabled until one is there. */
export function canTestSlack(saved: IIntegrationSaved, draft: IntegrationDraft): boolean {
  return (
    Boolean(draft['slack.webhook_url'].trim() || draft['slack.bot_token'].trim()) ||
    Boolean(saved.secretsSet['slack.webhook_url'] || saved.secretsSet['slack.bot_token'])
  );
}

/** A test's reply (200 either way; plan 6.2). */
export interface ITestResult {
  ok: boolean;
  message?: string | null;
  sent_to?: string | null;
  display_phone_number?: string | null;
  verified_name?: string | null;
}

/** The green or red line under the fields after a test. */
export function testLine(card: ChannelCard, reply: ITestResult): { ok: boolean; text: string } {
  if (!reply.ok) {
    const fallback =
      card === 'slack'
        ? 'Slack refused the message.'
        : card === 'whatsapp'
          ? 'Meta refused the token.'
          : 'The SMTP server refused the test.';
    return { ok: false, text: reply.message || fallback };
  }
  if (card === 'whatsapp' && reply.display_phone_number) {
    const name = reply.verified_name ? ` (${reply.verified_name})` : '';
    return { ok: true, text: `Connected. Messages will come from ${reply.display_phone_number}${name}.` };
  }
  if (card === 'smtp' && !reply.message && reply.sent_to)
    return { ok: true, text: `Test email sent to ${reply.sent_to}.` };
  return { ok: true, text: reply.message || (card === 'slack' ? 'Test message sent.' : 'Connected.') };
}

/** Test SMTP with no host says so without asking the server (3.13). */
export const SMTP_NO_HOST = 'Enter the SMTP host first.';

/** The page's toast after Save. */
export const SAVED_TOAST = 'Integrations saved';

/** The footnote of every dialog: its changes are part of the page's draft. */
export const STAGED_NOTE = 'Nothing is saved yet. Use Save changes at the bottom of the page to keep these changes.';
