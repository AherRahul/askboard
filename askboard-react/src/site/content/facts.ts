/**
 * Facts about our own build that the website states (plan 12, 4.12 "Facts must be ours"). Every number and
 * list the pages print comes from here, and here comes from the app or mirrors the server's registry, so the
 * site can't claim more than the product does.
 *
 * - Chart types: the web app's chart registry. The site counts the types the renderers draw (BATCH_A), so a type
 *   the picker lists but the renderers can't draw is never counted.
 * - Data sources: askboard-server/app/connections/registry.py. DATABASES holds its server, document database,
 *   warehouse, query engine and analytical types, APPS its app connectors (the "Apps & spreadsheets" group) and
 *   FILE_TYPES its uploads. MongoDB and the apps are copied on a schedule rather than queried where they are,
 *   which their integrations pages say (content/integrations/databases.ts and apps.ts). The "databases and
 *   warehouses" counts read DATABASES alone; a sentence that lists every kind of source names the apps too.
 * - Python packages: the Python editor base set, askboard-server/pylab-runtime/requirements.txt ("The docs' list").
 * - AI: Ask AI ships the Anthropic adapter only (askboard-server/app/ai/model); the MCP clients are the ones
 *   the AI connectors page sets up (src/features/mcp).
 * - Delivery channels: Email, Slack and WhatsApp (src/features/alerts), and team chat channels, which alerts and
 *   reports can post to (askboard-server/app/alerts/checks.py).
 */
import { BATCH_A, TYPE_NAMES } from '../../features/charts/renderers/chart-types';

// ── Charts ──────────────────────────────────────────────────────────────────────────────────────

/** The chart types this build draws, in the registry's order. */
export const DRAWN_CHART_TYPES: string[] = Object.keys(TYPE_NAMES)
  .filter((key) => BATCH_A.has(key))
  .map((key) => TYPE_NAMES[key]);

/** How many chart types the site says we have (plan 12, 3.12: one constant, never typed by hand). */
export const CHART_TYPE_COUNT: number = DRAWN_CHART_TYPES.length;

// ── Data sources ────────────────────────────────────────────────────────────────────────────────

export type SourceKind =
  'Relational database' | 'Document database' | 'Cloud data warehouse' | 'Query engine' | 'Analytical database';

export interface IDataSource {
  name: string;
  kind: SourceKind;
  /** Named on the features page's product map; the others are counted there as "+N more". */
  headline?: boolean;
}

/** The databases and warehouses, in the connector picker's order. */
export const DATABASES: IDataSource[] = [
  { name: 'PostgreSQL', kind: 'Relational database', headline: true },
  { name: 'MySQL', kind: 'Relational database', headline: true },
  { name: 'MariaDB', kind: 'Relational database', headline: true },
  { name: 'Microsoft SQL Server', kind: 'Relational database' },
  { name: 'Oracle Database', kind: 'Relational database' },
  { name: 'MongoDB', kind: 'Document database' },
  { name: 'Snowflake', kind: 'Cloud data warehouse', headline: true },
  { name: 'Google BigQuery', kind: 'Cloud data warehouse', headline: true },
  { name: 'Amazon Redshift', kind: 'Cloud data warehouse' },
  { name: 'Amazon Athena', kind: 'Query engine' },
  { name: 'ClickHouse', kind: 'Analytical database', headline: true }
];

/**
 * The app connectors, in the registry's order. Each is kept as a copy that syncs on a schedule. The registry's
 * "Microsoft Excel (OneDrive, SharePoint)" is written without its comma so the name reads well inside a list.
 */
export const APPS: string[] = [
  'Google Sheets',
  'Google Forms',
  'Excel in OneDrive or SharePoint',
  'TallyPrime',
  'Tally forms (tally.so)'
];

/** The file types an upload accepts. */
export const FILE_TYPES: string[] = ['CSV', 'Excel (.xlsx)', 'JSON', 'Parquet', 'SQLite'];

export const DATABASE_COUNT: number = DATABASES.length;

/** "PostgreSQL, MySQL, ... and ClickHouse" */
export const DATABASE_LIST: string = listText(DATABASES.map((source) => source.name));

/** "Google Sheets, Google Forms, ... and Tally forms (tally.so)" */
export const APP_LIST: string = listText(APPS);

/** "CSV, Excel (.xlsx), JSON, Parquet and SQLite" */
export const FILE_LIST: string = listText(FILE_TYPES);

// ── Python editor ──────────────────────────────────────────────────────────────────────────────────

export const PYTHON_PACKAGES: string[] = [
  'pandas',
  'NumPy',
  'SciPy',
  'scikit-learn',
  'statsmodels',
  'Polars',
  'Matplotlib',
  'seaborn',
  'Plotly'
];

export const PYTHON_PACKAGE_LIST: string = listText(PYTHON_PACKAGES);

// ── AI ──────────────────────────────────────────────────────────────────────────────────────────

/** The provider Ask AI runs on in this build (the organization's own key). */
export const INSIGHT_AI_PROVIDER = 'Anthropic (Claude)';

/** The AI clients the AI connectors page has set-up steps for. */
export const MCP_CLIENTS: string[] = ['Claude', 'Claude Code', 'ChatGPT', 'Gemini', 'Gemini CLI'];

/** Where alerts and reports can be delivered. */
export const DELIVERY_CHANNELS: string[] = ['email', 'Slack', 'WhatsApp', 'team chat'];

// ── Plans ───────────────────────────────────────────────────────────────────────────────────────

/** The free trial and the grace period after it (plan 12, 4.6), in days. */
export const TRIAL_DAYS = 14;
export const GRACE_DAYS = 7;

// ── Helpers ─────────────────────────────────────────────────────────────────────────────────────

/** "a, b and c" */
export function listText(items: string[]): string {
  if (items.length <= 1) return items.join('');
  return `${items.slice(0, -1).join(', ')} and ${items[items.length - 1]}`;
}
