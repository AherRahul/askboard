/**
 * Words several integration pages share, so a fact is written once: what a live connection, a synced app and an
 * AI client over MCP do, how their secrets are kept, and the docs pages they point to.
 *
 * Sources: askboard-server/app/connections (engines.py, tester.py, guard.py, secrets.py), app/sqllab/checker.py,
 * app/connectors (sync.py, common.py, oauth.py) and the AI connectors docs (src/site/docs/pages/ai-connectors.md,
 * mcp-setup.md).
 */
import { PRODUCT_NAME } from '../../../shared/brand';
import { IIconItem, ILink } from '../types';
import { IIntegration } from './types';

/** Every page carries the same date until its content changes. */
export const UPDATED = '2026-12-26';

// ── Docs pages ──────────────────────────────────────────────────────────────────────────────────

export const GUIDE = {
  connect: { label: 'Connect a database', href: '/docs/connect-a-database' },
  upload: { label: 'Upload a file', href: '/docs/upload-a-file' },
  apps: { label: 'Google Sheets, Excel and Tally', href: '/docs/google-sheets-excel-tally' },
  integrations: { label: 'Integrations settings', href: '/docs/settings-integrations' },
  alerts: { label: 'Alerts & digests', href: '/docs/alerts-and-reports' },
  workflows: { label: 'Automations', href: '/docs/workflows' },
  sharing: { label: 'Sharing and embedding', href: '/docs/sharing-and-embedding' },
  rules: { label: 'Access rules', href: '/docs/row-and-column-security' },
  sqlLab: { label: 'SQL editor', href: '/docs/sql-lab' },
  datasets: { label: 'Create a dataset', href: '/docs/datasets' },
  dashboards: { label: 'Boards', href: '/docs/dashboards' },
  mcpClients: { label: 'Connect an AI client', href: '/docs/mcp-connect-clients' },
  mcpSetup: { label: 'Turn on AI connectors', href: '/docs/mcp-setup' },
  mcpOverview: { label: 'How AI connectors work', href: '/docs/ai-connectors' },
  mcpKeys: { label: 'API keys and connections', href: '/docs/mcp-keys' },
  mcpTools: { label: 'Tools and prompts', href: '/docs/mcp-tools' },
  aiSetup: { label: 'Set up Ask AI', href: '/docs/insight-ai-setup' },
  insightAi: { label: 'Ask questions with Ask AI', href: '/docs/insight-ai' }
} satisfies Record<string, ILink>;

// ── Live connections (databases, warehouses, engines) ───────────────────────────────────────────

/** What every live connection is for, after its own first item. */
export const LIVE_USES: IIconItem[] = [
  {
    icon: 'layout-dashboard',
    title: 'Datasets, charts and boards',
    text: 'Turn a table or a query into a dataset, chart it and pin the charts to a board. Row and column rules apply to everyone who looks.'
  },
  {
    icon: 'sparkles',
    title: 'Questions in plain words',
    text: 'Ask AI and connected AI clients answer from the datasets on this connection, held to the same rules as the person asking.'
  }
];

export const LIVE_CURRENT: IIntegration['current'] = {
  eyebrow: 'How data stays current',
  title: 'Nothing is copied.',
  accent: 'Each chart asks.',
  text: `${PRODUCT_NAME} keeps no copy of this data. Charts, the SQL editor and Ask AI send a query when they need an answer, so what you see is as current as the source. To spare a busy server, a connection can reuse recent answers for a while.`,
  mode: 'live',
  points: [
    'A query runs when someone opens a chart, runs SQL or asks a question.',
    'Under Advanced, Chart cache timeout sets how long an answer is reused, and -1 turns the cache off.',
    'Schema and table lists are kept until their timeout, a refresh or an edit of the connection.'
  ]
};

/** The parse check every database query passes (app/sqllab/checker.py). */
export const SEC_PARSED =
  "Every query is parsed in this database's own SQL dialect before it is sent, and anything that would change data is refused while Allow DDL and DML stays off, as it does by default.";

export const SEC_SECRETS =
  "Passwords, keys and tokens are encrypted with your workspace's own key before they are saved, and never sent back to the browser.";

/** The private network guard (app/connections/guard.py), for types with a host. */
export const SEC_GUARD =
  'Hosts on private networks, localhost included, are refused unless your installation allows them, and the connection goes to the very address that was checked.';

/** A live connection's last three steps (the first, making the login, is each page's own). */
export function liveSteps(name: string, form: string): { title: string; text: string }[] {
  return [
    {
      title: `Pick ${name}`,
      text: `In ${PRODUCT_NAME}, open Sources, choose Add source and pick ${name}. Name the connection so your team can tell it apart.`
    },
    { title: 'Fill in the form', text: form },
    {
      title: 'Test, then connect',
      text: 'Test connection checks each step in turn and names the one that fails. When it passes, choose Connect, then build a dataset or open the SQL editor.'
    }
  ];
}

// ── Synced apps ─────────────────────────────────────────────────────────────────────────────────

export const USE_QUERY_COPY: IIconItem = {
  icon: 'terminal',
  title: 'Query it like a database',
  text: 'The copy is queried with DuckDB, so the SQL editor, datasets, charts and row rules treat it exactly like an uploaded file.'
};

export const USE_ASK: IIconItem = {
  icon: 'sparkles',
  title: 'Ask about it',
  text: 'Build datasets on the tables and Ask AI answers from them, held to the same rules as the person asking.'
};

/** The "Keep it up to date" choices (registry.py SYNC_INTERVALS). */
export const SYNC_CHOICES =
  'Every 5, 15 or 30 minutes, every hour, every 6 or 12 hours, every day, or only when you ask.';

export const SYNC_CURRENT: IIntegration['current'] = {
  eyebrow: 'How data stays current',
  title: 'A fresh copy,',
  accent: 'on your schedule',
  text: "Each update reads the source, writes new tables and swaps them in at once. If an update fails, the last good copy stays in place, the connection's card says why, and the next update tries again.",
  mode: 'sync',
  points: [
    SYNC_CHOICES,
    'Update now on the connection runs one straight away.',
    'After each update, datasets on the connection pick up new columns and their caches are cleared.',
    'The history of updates is kept for 90 days.'
  ]
};

export const SEC_OWN_ACCOUNT =
  'A sign-in with your own account belongs to you. If you leave the workspace, its updates stop until someone connects the file again.';

export const SEC_OPEN_LINK =
  'An open link needs no sign-in, which also means anyone with the link can read the file. Choose it only for data that is public already.';

export const SEC_STORAGE = 'The copy is kept as Parquet files in storage that belongs to your workspace alone.';

// ── AI clients over MCP ─────────────────────────────────────────────────────────────────────────

export const MCP_USES: IIconItem[] = [
  {
    icon: 'search',
    title: 'Answers from your data',
    text: `The client looks up datasets and runs queries through ${PRODUCT_NAME}, so the numbers come from your workspace, not from a guess.`
  },
  {
    icon: 'layout-dashboard',
    title: 'Charts and boards',
    text: 'Ask for a chart and it is made in your workspace. A new board waits for your approval before it is added.'
  },
  {
    icon: 'calendar',
    title: 'Digests on a schedule',
    text: 'Ask for a board by email every Monday and the schedule is set up for you, after your approval if it sends to other people.'
  }
];

export const MCP_CURRENT: IIntegration['current'] = {
  eyebrow: 'How it connects',
  title: 'It acts as you,',
  accent: 'never more',
  text: 'Every call the client makes is checked against your permissions, your data scopes and your row and column rules, as if you did the same thing in the app. Sharing, deleting, sending to others and adding a board pause for your approval.',
  points: [
    'Each connection has an access level (Read, Write or Admin) and the toolsets you pick.',
    'A connection may make up to 120 requests a minute, 4 at a time.',
    'Every call lands in the AI log, refused ones included.',
    'Revoke a key or disconnect an app and it stops at once.'
  ]
};

export const MCP_SECURITY: string[] = [
  'AI connectors stay off until an admin switches them on and sets the workspace policy, which caps every connection.',
  'Connecting asks for a one-time code, from your authenticator app or by email.',
  "A client never sees database ids and can't reach another workspace: each connection belongs to one.",
  "It can't send SQL of its own unless an admin allows raw SQL and the connection holds that toolset."
];

export const MCP_FIRST_STEP = {
  title: 'Turn AI connectors on',
  text: 'An admin switches on Allow AI connectors under Settings > AI connectors (MCP) and saves the workspace policy.'
};

export const MCP_URL_FIELD = {
  name: 'MCP server URL',
  note: "Your workspace's own address with /mcp on the end, copied from Settings > AI connectors (MCP) > Setup.",
  required: true
};
